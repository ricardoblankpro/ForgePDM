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


@pytest.fixture
def custom_face_frame():
    doc = NS(Objects=[])
    doc.getObject = lambda name: next((o for o in doc.Objects if o.Name == name), None)

    def helper(name, type_id, **links):
        obj = NS(
            Name=name,
            TypeId=type_id,
            Document=doc,
            Proxy=None,
            PropertiesList=list(links),
            getTypeIdOfProperty=lambda _: "App::PropertyLinkSubList",
            **links,
        )
        doc.Objects.append(obj)
        return obj

    skeleton = helper("Skeleton", "Sketcher::SketchObject")
    plane = helper(
        "AttachmentPlane", "Sketcher::SketchObject", AttachmentSupport=[(skeleton, [""])]
    )
    section = helper("Section", "Sketcher::SketchObject", AttachmentSupport=[(plane, [""])])
    face = helper("SectionFace", "Part::Face", Sources=[section])
    beam = feature(
        doc,
        "Beam",
        Target=(skeleton, ["Edge1"]),
        CustomProfile=face,
        PropertiesList=["Target", "CustomProfile"],
        getTypeIdOfProperty=lambda _: "App::PropertyLinkSub",
    )
    assembly = NS(
        Name="Assembly", TypeId="Assembly::AssemblyObject", Proxy=None, Group=list(doc.Objects)
    )
    doc.Objects.insert(0, assembly)
    return doc, assembly, skeleton, plane, section, face, beam


def test_native_face_sources_and_attachment_sketches_are_authoring(custom_face_frame):
    from freecad.forgepdm import cad

    doc, assembly, skeleton, plane, section, face, beam = custom_face_frame
    before = [(obj, vars(obj).copy()) for obj in doc.Objects]
    assert ff.inspect(doc)["authoring"] == [
        "AttachmentPlane",
        "Beam",
        "Section",
        "SectionFace",
        "Skeleton",
    ]
    assert cad.capture_bom(doc, allow_incomplete=True) == []
    assert all(vars(obj) == values for obj, values in before)


def test_face_helper_walk_does_not_hide_unrelated_physical_members(custom_face_frame):
    from freecad.forgepdm import cad

    doc, assembly, *_ = custom_face_frame
    other = NS(Name="Unrelated", TypeId="Part::Feature", Document=doc)
    doc.Objects.append(other)
    assembly.Group.append(other)
    assert "Unrelated" not in ff.inspect(doc)["authoring"]
    with pytest.raises(ff.WorkspaceError, match="Unsupported Assembly member 'Unrelated'"):
        cad.capture_bom(doc, allow_incomplete=True)


@pytest.mark.parametrize("index", [3, 4, 5])
def test_custom_proxies_in_native_face_helper_chain_require_an_adapter(custom_face_frame, index):
    custom_face_frame[index].Proxy = object()
    with pytest.raises(ff.WorkspaceError, match="Custom FrameForge"):
        ff.inspect(custom_face_frame[0])


@pytest.mark.parametrize("property_name", ["Sources", "ExternalGeometry"])
def test_external_links_below_native_face_do_not_become_unpinned_dependencies(
    custom_face_frame, property_name
):
    doc, _, _, _, section, face, _ = custom_face_frame
    external = NS(Name="External", TypeId="Sketcher::SketchObject", Document=NS())
    obj = face if property_name == "Sources" else section
    setattr(obj, property_name, [(external, ["Edge1"])])
    if property_name not in obj.PropertiesList:
        obj.PropertiesList.append(property_name)
    with pytest.raises(ff.WorkspaceError, match="External FrameForge"):
        ff.inspect(doc)


def test_cycle_in_native_authoring_helpers_is_rejected(custom_face_frame):
    doc, _, skeleton, _, _, face, _ = custom_face_frame
    skeleton.AttachmentSupport = [(face, [""])]
    skeleton.PropertiesList = ["AttachmentSupport"]
    with pytest.raises(ff.WorkspaceError, match="authoring dependency cycle"):
        ff.inspect(doc)


def test_shared_helper_and_legacy_support_do_not_look_like_a_cycle(custom_face_frame):
    doc, _, skeleton, plane, section, face, beam = custom_face_frame
    plane.Support = plane.AttachmentSupport
    del plane.AttachmentSupport
    plane.PropertiesList = ["Support"]
    face.Sources = [section, section]
    report = ff.inspect(doc)
    assert set(report["authoring"]) == {
        "Skeleton",
        "AttachmentPlane",
        "Section",
        "SectionFace",
        "Beam",
    }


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
