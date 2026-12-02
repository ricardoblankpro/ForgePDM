"""Conservative FrameForge feature resolution; no upstream implementation imported."""

from types import SimpleNamespace as NS

import pytest

from freecad.forgepdm import frameforge as ff


def feature(doc, name, kind="profile", **values):
    module, cls = next(key for key, value in ff.FEATURES.items() if value == kind)
    proxy = type(cls, (), {"__module__": module})()
    obj = NS(
        Name=name,
        Label=name,
        Document=doc,
        TypeId="Part::FeaturePython",
        Proxy=proxy,
        FrameforgeVersion="0.2.1",
        State=[],
        PropertiesList=[],
        Length=NS(Value=100),
        ProfileLength=100,
        Family="Square Hollow",
        SizeName="40x40x2",
        Material="Steel",
        PID="1",
        Shape=NS(isNull=lambda: False, isValid=lambda: True, Solids=[1], Volume=3000),
        ViewObject=NS(Visibility=True),
    )
    obj.__dict__.update(values)
    doc.Objects.append(obj)
    return obj


def test_final_members_exclude_trim_and_cutout_ancestors_and_keep_hidden_results():
    doc = NS(Objects=[])
    base = feature(doc, "Profile")
    trim = feature(doc, "Trim", "trim", TrimmedBody=base)
    cut = feature(doc, "Holes", "cutout", baseObject=(trim, ["Face1"]))
    cut.ViewObject.Visibility = False
    report = ff.inspect(doc)
    assert [m["object_name"] for m in report["members"]] == ["Holes"]
    assert report["members"][0]["base_name"] == "Profile"
    assert not report["members"][0]["visible"]
    assert len(report["authoring"]) == 3


def test_internal_repeated_links_are_occurrences_without_geometric_deduplication():
    doc = NS(Objects=[])
    base = feature(doc, "One")
    feature(doc, "Two")
    doc.Objects.append(
        NS(TypeId="App::Link", Name="Repeat", Label="Repeat", LinkedObject=base, Document=doc)
    )
    report = ff.inspect(doc)
    assert len(report["members"]) == 3
    assert len({m["feature_name"] for m in report["members"]}) == 2


@pytest.mark.parametrize(
    "problem", ["cycle", "missing", "version", "invalid", "empty", "external", "intermediate"]
)
def test_invalid_models_fail_instead_of_dropping_members(problem):
    doc = NS(Objects=[])
    base = feature(doc, "Profile")
    if problem == "cycle":
        base.Proxy = type(
            "TrimmedProfile", (), {"__module__": "freecad.frameforge.trimmed_profile"}
        )()
        base.TrimmedBody = base
    elif problem == "missing":
        feature(doc, "Trim", "trim", TrimmedBody=None)
    elif problem == "version":
        base.FrameforgeVersion = "0.1.7"
    elif problem == "invalid":
        base.State = ["Invalid"]
    elif problem == "empty":
        base.Shape.Solids = []
    elif problem == "external":
        base.PropertiesList = ["Target"]
        base.getTypeIdOfProperty = lambda _: "App::PropertyLinkSub"
        base.Target = (NS(Document=NS()), ["Edge1"])
    else:
        feature(doc, "Trim", "trim", TrimmedBody=base)
        doc.Objects.append(
            NS(TypeId="App::Link", Name="Repeat", Label="Repeat", LinkedObject=base, Document=doc)
        )
    with pytest.raises(ff.WorkspaceError):
        ff.inspect(doc)


def test_finished_length_does_not_use_nominal_profile_length_or_bounding_box():
    doc = NS(Objects=[])
    feature(doc, "Profile", Length=NS(Value=123), ProfileLength=150)
    row = ff.inspect(doc)["members"][0]
    assert row["finished_length_mm"] == 123 and row["nominal_length_mm"] == 150
    assert row["cut_angle_a"] is None and row["estimated_mass_kg"] is None


def test_inspection_is_read_only_and_accepts_empty_documents():
    doc = NS(Objects=[])
    assert ff.inspect(doc)["members"] == []
    obj = feature(doc, "Profile")
    before = vars(obj).copy()
    ff.inspect(doc)
    assert before == vars(obj)


def test_missing_runtime_never_silently_omits_a_managed_frame_member():
    doc = NS(Objects=[])
    obj = feature(doc, "Profile")
    obj.Proxy = None
    with pytest.raises(ff.WorkspaceError, match="must be installed"):
        ff.inspect(doc)


def test_trim_inherits_persistent_member_identity_without_relying_on_pid():
    import json
    from uuid import uuid4

    doc = NS(Objects=[])
    base = feature(doc, "Profile")
    base.PDMFrameIdentity = json.dumps(
        dict(format=1, member_id=str(uuid4()), occurrence_id=str(uuid4()))
    )
    feature(doc, "Trim", "trim", TrimmedBody=base, PID="regenerated PID")
    doc.getObject = lambda name: next((o for o in doc.Objects if o.Name == name), None)
    plan = ff.identity_plan(doc, ff.inspect(doc))
    assert plan["Trim"] == json.loads(base.PDMFrameIdentity)


def test_copied_identity_is_rejected_instead_of_rebinding_the_original():
    import json
    from uuid import uuid4

    doc = NS(Objects=[])
    a = feature(doc, "Original")
    b = feature(doc, "Copy")
    a.PDMFrameIdentity = b.PDMFrameIdentity = json.dumps(
        dict(format=1, member_id=str(uuid4()), occurrence_id=str(uuid4()))
    )
    doc.getObject = lambda name: next((o for o in doc.Objects if o.Name == name), None)
    with pytest.raises(ff.WorkspaceError, match="Copied"):
        ff.identity_plan(doc, ff.inspect(doc))


def test_grouped_member_geometry_divergence_requires_explicit_split(monkeypatch):
    import json
    from uuid import uuid4

    doc = NS(Objects=[])
    a = feature(doc, "One")
    b = feature(doc, "Two")
    mid = str(uuid4())
    for obj in (a, b):
        obj.PDMFrameIdentity = json.dumps(dict(format=1, member_id=mid, occurrence_id=str(uuid4())))
    metadata = NS(PDMFrameGroups=json.dumps({mid: ["One", "Two"]}))
    doc.getObject = lambda name: (
        metadata
        if name == "ForgePDM_Metadata"
        else next((o for o in doc.Objects if o.Name == name), None)
    )
    monkeypatch.setattr(ff, "geometry_hash", lambda obj: "same-geometry")
    assert len(ff.identity_plan(doc, ff.inspect(doc))) == 2
    b.Length = NS(Value=200)
    with pytest.raises(ff.WorkspaceError, match="different geometry"):
        ff.identity_plan(doc, ff.inspect(doc))


@pytest.mark.parametrize("custom_proxy", [False, True])
def test_consumed_native_skeleton_sketch_is_authoring_not_a_bom_member(custom_proxy):
    doc = NS(Objects=[])
    skeleton = NS(
        Name="Skeleton",
        TypeId="Sketcher::SketchObject",
        Document=doc,
        Proxy=object() if custom_proxy else None,
    )
    unrelated = NS(Name="Unrelated", TypeId="Sketcher::SketchObject", Document=doc)
    doc.Objects.extend([skeleton, unrelated])
    feature(
        doc,
        "Beam",
        Target=(skeleton, ["Edge1"]),
        PropertiesList=["Target"],
        getTypeIdOfProperty=lambda _: "App::PropertyLinkSub",
    )
    if custom_proxy:
        with pytest.raises(ff.WorkspaceError, match="Custom.*sketch"):
            ff.inspect(doc)
    else:
        report = ff.inspect(doc)
        assert report["authoring"] == ["Beam", "Skeleton"]
        assert [m["object_name"] for m in report["members"]] == ["Beam"]


@pytest.mark.parametrize("scale", [2, -1])
def test_scaled_or_reflected_links_cannot_claim_rigid_occurrence_evidence(scale):
    doc = NS(Objects=[])
    base = feature(doc, "Beam")
    doc.Objects.append(
        NS(
            TypeId="App::Link",
            Name="Scaled",
            Label="Scaled",
            LinkedObject=base,
            Document=doc,
            Scale=scale,
        )
    )
    with pytest.raises(ff.WorkspaceError, match="Scaled or mirrored"):
        ff.inspect(doc)
