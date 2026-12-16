"""Mocked document adapter tests; real FreeCAD evidence is separate."""

from types import SimpleNamespace as NS

import pytest

from freecad.forgepdm import cad
from freecad.forgepdm.workspace import WorkspaceError


@pytest.fixture(autouse=True)
def modification_adapter(monkeypatch):
    monkeypatch.setattr(cad, "document_modified", lambda document: document.isTouched())


def documents():
    child = NS(
        FileName="/tmp/child.FCStd",
        isTouched=lambda: False,
        getObject=lambda name: NS(ItemId="item", RevisionId="revision"),
    )
    root = NS(Objects=[])
    target = NS(TypeId="Part::Feature", Name="Box", Document=child)
    first = NS(TypeId="App::Link", Name="First", Document=root, LinkedObject=target)
    second = NS(TypeId="App::Link", Name="Second", Document=root, LinkedObject=first)
    root.Objects = [NS(TypeId="App::Part", Name="Group"), first, second]
    return root, child, first, second


def test_internal_repeated_link_resolves_to_same_exact_external_component():
    root, child, first, second = documents()
    references = cad.capture_bom(root)
    assert [ref["object_name"] for ref in references] == ["First", "Second"]
    assert {ref["target_object_name"] for ref in references} == {"Box"}
    assert {ref["target_revision_id"] for ref in references} == {"revision"}
    # A child document's assembly links are never traversed.
    child.Objects = [NS(TypeId="App::Link", LinkedObject=None)]
    assert cad.capture_bom(root) == references


def test_dirty_component_error_identifies_item_and_revision():
    root, child, first, second = documents()
    child.getObject = lambda name: NS(
        ItemId="item", RevisionId="revision", ItemNumber="P000004", RevisionLabel="B"
    )
    child.isTouched = lambda: True
    with pytest.raises(WorkspaceError, match="Component P000004 Rev B has unsaved changes"):
        cad.capture_bom(root)


def test_snapshot_update_can_capture_identities_without_changing_unsaved_sources():
    root, child, first, second = documents()
    expected = cad.capture_bom(root)
    child.isTouched = lambda: True
    assert cad.capture_bom(root, allow_modified_components=True) == expected
    assert child.isTouched()
    assert first.LinkedObject.Document is child
    with pytest.raises(WorkspaceError, match="unsaved changes"):
        cad.capture_bom(root)


@pytest.mark.parametrize("fault", ["array", "cycle", "missing", "subelement", "local", "proxy"])
def test_snapshot_identity_capture_keeps_other_reference_guards(fault):
    root, child, first, second = documents()
    child.isTouched = lambda: True
    if fault == "array":
        first.ElementCount = 2
    elif fault == "cycle":
        first.LinkedObject = second
    elif fault == "missing":
        first.LinkedObject = None
    elif fault == "subelement":
        first.LinkedObject = (first.LinkedObject, ["Face1"])
    elif fault == "local":
        first.LinkedObject.Document = root
    else:
        root.Objects[0].Proxy = object()
    with pytest.raises(WorkspaceError):
        cad.capture_bom(root, allow_modified_components=True)


@pytest.mark.parametrize(
    "fault", ["array", "cycle", "missing", "subelement", "local", "dirty", "proxy"]
)
def test_ambiguous_or_unpinned_structures_are_rejected(fault):
    root, child, first, second = documents()
    if fault == "array":
        first.ElementCount = 3
    elif fault == "cycle":
        first.LinkedObject = second
    elif fault == "missing":
        first.LinkedObject = None
    elif fault == "subelement":
        first.LinkedObject = (first.LinkedObject, ["Face1"])
    elif fault == "local":
        first.LinkedObject.Document = root
    elif fault == "dirty":
        child.isTouched = lambda: True
    else:
        root.Objects[0].Proxy = object()
    with pytest.raises(WorkspaceError):
        cad.capture_bom(root)


def builtin_document():
    root, child, first, second = documents()
    grounded = NS(
        Name="Grounded",
        TypeId="App::FeaturePython",
        Proxy=type("GroundedJoint", (), {"__module__": "JointObject"})(),
        ObjectToGround=first,
    )
    joint = NS(
        Name="Joint",
        TypeId="App::FeaturePython",
        Proxy=type("Joint", (), {"__module__": "JointObject"})(),
    )
    joints = NS(Name="Joints", TypeId="Assembly::JointGroup", Group=[grounded, joint])
    assembly = NS(
        Name="Assembly",
        TypeId="Assembly::AssemblyObject",
        Group=[joints, first, grounded, second, joint],
    )
    root.Objects = [assembly, joints, grounded, joint, first, second]
    return root, assembly, joints, grounded


def test_builtin_assembly_joints_are_not_components_or_duplicate_occurrences():
    root, assembly, joints, grounded = builtin_document()
    before = list(assembly.Group)
    references = cad.capture_bom(root)
    assert [ref["object_name"] for ref in references] == ["First", "Second"]
    assert assembly.Group == before
    assert grounded.ObjectToGround.Name == "First"


@pytest.mark.parametrize("in_assembly", [False, True])
def test_native_varset_links_are_saved_dependencies_but_not_bom_occurrences(in_assembly):
    root, assembly, _, _ = builtin_document()
    component = next(obj for obj in root.Objects if obj.Name == "First")
    owner = component.LinkedObject.Document
    parameters = NS(TypeId="App::VarSet", Name="Parameters", Document=owner)
    inputs = NS(TypeId="App::Link", Name="DesignInputs", Document=root, LinkedObject=parameters)
    root.Objects.append(inputs)
    if in_assembly:
        assembly.Group.append(inputs)

    assert [ref["object_name"] for ref in cad.capture_bom(root)] == ["First", "Second"]
    assert [(ref["object_name"], ref["target_object_name"]) for ref in cad.capture(root)] == [
        ("First", "Box"),
        ("DesignInputs", "Parameters"),
    ]


def test_pending_varset_owner_edit_blocks_pin_even_after_recompute(monkeypatch):
    root, owner, _, _ = documents()
    owner.Label = "Plate"
    parameters = NS(TypeId="App::VarSet", Name="Parameters", Document=owner)
    root.Objects = [NS(TypeId="App::Link", Name="DesignInputs", LinkedObject=parameters)]
    monkeypatch.setattr(cad, "document_modified", lambda doc: doc is owner)

    with pytest.raises(WorkspaceError, match="linked VarSet owner 'Plate' has unsaved changes"):
        cad.capture(root)
    assert cad.capture(root, allow_modified=True)[0]["target_object_name"] == "Parameters"


def test_builtin_rigid_group_counts_its_component_links_once_each():
    root, assembly, joints, _ = builtin_document()
    members = [obj for obj in assembly.Group if obj.TypeId == "App::Link"]
    rigid_group = NS(
        Name="RigidGroupJoint",
        TypeId="App::FeaturePython",
        Proxy=type("RigidGroupJoint", (), {"__module__": "JointObject"})(),
        ObjectsToRigidGroup=members,
    )
    joints.Group.append(rigid_group)
    root.Objects.append(rigid_group)

    references = cad.capture_bom(root)

    assert [ref["object_name"] for ref in references] == ["First", "Second"]
    assert {ref["target_revision_id"] for ref in references} == {"revision"}
    assert rigid_group.ObjectsToRigidGroup == members


@pytest.mark.parametrize("expanded", [False, True])
def test_native_linear_array_uses_the_direct_source_and_active_instances(expanded):
    root, assembly, _, _ = builtin_document()
    first = next(obj for obj in root.Objects if obj.Name == "First")
    first.Visibility = False
    elements = [
        NS(Name=f"Array_i{index}", TypeId="App::LinkElement", Document=root, LinkedObject=first)
        for index in range(3)
    ]
    array = NS(
        Name="Array",
        TypeId="Part::LinkArrayLinear",
        Document=root,
        LinkedObject=first,
        ElementCount=3,
        Occurrences=3,
        Occurrences2=1,
        State=["Up-to-date"],
        ShowElement=expanded,
        ElementList=elements if expanded else [],
        PlacementList=[] if expanded else [object()] * 3,
        ScaleList=[] if expanded else [(1.0, 1.0, 1.0)] * 3,
        getSubObjects=lambda: ("0.", "2.") if expanded else ("0.", "1.", "2."),
    )
    root.Objects.extend([array, *array.ElementList])
    assembly.Group.append(array)

    first_ref, second_ref = cad.capture_bom(root, include_linear_arrays=True)

    assert first_ref["object_name"] == "First"
    assert first_ref["array_occurrences"] == (
        ["Array[1]", "Array[3]"] if expanded else ["Array[1]", "Array[2]", "Array[3]"]
    )
    assert second_ref["object_name"] == "Second"
    assert "array_occurrences" not in second_ref
    with pytest.raises(WorkspaceError, match="Unsupported Assembly member 'Array'"):
        cad.capture_bom(root)
    array.LinkedObject = array
    with pytest.raises(WorkspaceError, match="must use a direct managed component link"):
        cad.capture_bom(root, include_linear_arrays=True)


@pytest.mark.parametrize(
    "fault",
    [
        "custom_joint",
        "custom_rigid_group",
        "custom_container",
        "custom_joint_group",
        "unknown_assembly_type",
        "nested_assembly",
        "stray_link",
        "local_member",
    ],
)
def test_builtin_adapter_rejects_ambiguous_members_with_context(fault):
    root, assembly, joints, grounded = builtin_document()
    if fault == "custom_joint":
        grounded.Proxy = type("GroundedJoint", (), {"__module__": "custom_addon"})()
        message = "Unsupported built-in Assembly joint 'Grounded'"
    elif fault == "custom_rigid_group":
        grounded.Proxy = type("RigidGroupJoint", (), {"__module__": "custom_addon"})()
        message = "Unsupported built-in Assembly joint 'Grounded'"
    elif fault == "custom_container":
        assembly.Proxy = object()
        message = "Custom native Assembly container proxies"
    elif fault == "custom_joint_group":
        joints.Proxy = object()
        message = "Custom Assembly joint-group proxies"
    elif fault == "unknown_assembly_type":
        root.Objects.append(NS(Name="Unknown", TypeId="Assembly::Unknown"))
        message = "Unsupported BOM object 'Unknown'"
    elif fault == "nested_assembly":
        root.Objects.append(NS(Name="Nested", TypeId="Assembly::AssemblyObject", Group=[]))
        message = "one built-in Assembly container"
    elif fault == "stray_link":
        assembly.Group = [obj for obj in assembly.Group if obj.Name != "Second"]
        message = "Component link 'Second' is outside"
    else:
        assembly.Group.append(NS(Name="LocalBody", TypeId="PartDesign::Body"))
        message = "Unsupported Assembly member 'LocalBody'"
    with pytest.raises(WorkspaceError, match=message):
        cad.capture_bom(root)


def test_native_subassembly_upload_captures_exact_document_pin():
    root, child, first, second = documents()
    first.TypeId = "Assembly::AssemblyLink"
    first.LinkedObject.TypeId = "Assembly::AssemblyObject"
    references = cad.capture(root)
    assert len(references) == 1
    assert references[0]["object_name"] == "First"
    assert references[0]["target_revision_id"] == "revision"
    assert references[0]["target_path"] == child.FileName


def test_native_subassembly_rebase_uses_property_and_invalidates_cached_path():
    root, child, first, second = documents()
    target = first.LinkedObject
    updates = []

    class NativeLink:
        Name = "Native"
        TypeId = "Assembly::AssemblyLink"
        Placement = object()
        _target = target

        @property
        def LinkedObject(self):
            return self._target

        @LinkedObject.setter
        def LinkedObject(self, value):
            updates.append(value)
            self._target = value

        def setLink(self, value):
            raise AttributeError("<no object bound to built-in method setLink>")

    link = NativeLink()
    placement = link.Placement
    root.Objects = [link]
    root.getObject = lambda name: link
    root.recompute = lambda: None
    cad.rebase_links(root)
    assert updates == [None, target]
    assert link.LinkedObject is target
    assert link.Placement is placement


def subassembly_document():
    root, assembly, joints, grounded = builtin_document()
    subdocument = NS(
        FileName="/tmp/sub.FCStd",
        isTouched=lambda: False,
        getObject=lambda name: NS(ItemId="sub", RevisionId="sub-revision"),
    )
    target = NS(Name="Assembly", TypeId="Assembly::AssemblyObject", Document=subdocument)
    projected = NS(
        Name="GeneratedPart",
        TypeId="App::Link",
        Document=root,
        LinkedObject=NS(Document=subdocument),
        Group=[],
    )
    projected_joints = NS(
        Name="GeneratedJoints", TypeId="Assembly::JointGroup", Document=root, Group=[]
    )
    sub = NS(
        Name="Sub",
        TypeId="Assembly::AssemblyLink",
        Document=root,
        LinkedObject=target,
        Group=[projected, projected_joints],
    )
    root.Objects.extend([sub, projected, projected_joints])
    assembly.Group.append(sub)
    return root, assembly, sub, projected


def test_native_bom_contains_direct_parts_and_subassembly_without_generated_children():
    root, assembly, sub, projected = subassembly_document()
    refs = cad.capture_bom(root)
    assert [r["object_name"] for r in refs] == ["First", "Second", "Sub"]
    assert refs[-1]["target_revision_id"] == "sub-revision"
    assert refs[-1]["target_object_name"] == "Assembly"
    repeat = NS(**vars(sub))
    repeat.Name = "RepeatedSub"
    repeat.Group = []
    root.Objects.append(repeat)
    assembly.Group.append(repeat)
    refs = cad.capture_bom(root)
    assert [r["target_revision_id"] for r in refs].count("sub-revision") == 2


@pytest.mark.parametrize("fault", ["local", "missing", "subelement", "array", "overlap", "stray"])
def test_native_bom_rejects_invalid_subassembly_boundaries(fault):
    root, assembly, sub, projected = subassembly_document()
    if fault == "local":
        sub.LinkedObject.Document = root
    elif fault == "missing":
        sub.LinkedObject = None
    elif fault == "subelement":
        sub.LinkedObject = (sub.LinkedObject, ["Face1"])
    elif fault == "array":
        sub.ElementCount = 2
    elif fault == "overlap":
        assembly.Group.append(projected)
    else:
        sub.Group.remove(projected)
    with pytest.raises(WorkspaceError):
        cad.capture_bom(root)


def test_native_subassembly_repeats_group_into_one_exact_revision_line():
    from uuid import uuid4
    from freecad.forgepdm import bom

    root, assembly, sub, projected = subassembly_document()
    revision = str(uuid4())
    sub.LinkedObject.Document.getObject = lambda name: NS(ItemId=str(uuid4()), RevisionId=revision)
    repeat = NS(**vars(sub))
    repeat.Name, repeat.Group = "RepeatedSub", []
    root.Objects.append(repeat)
    assembly.Group.append(repeat)
    refs = [r for r in cad.capture_bom(root) if r["object_name"] in ("Sub", "RepeatedSub")]
    proposal = bom.propose_lines(
        {"profile": "freecad-app-link-v1", "references": refs},
        [(r["object_name"], r["property_name"]) for r in refs],
    )
    assert [line.as_payload() for line in proposal] == [
        {"component_revision_id": revision, "quantity": 2, "position": 1}
    ]


def test_techdraw_pages_and_annotations_do_not_enter_native_assembly_bom():
    root, assembly, sub, projected = subassembly_document()
    before = cad.capture_bom(root)
    page = NS(Name="Page", TypeId="TechDraw::DrawPage")
    assembly.Group.append(page)
    root.Objects.extend(
        [
            page,
            NS(Name="Template", TypeId="TechDraw::DrawSVGTemplate"),
            NS(Name="View", TypeId="TechDraw::DrawViewPart"),
            NS(Name="Dimension", TypeId="TechDraw::DrawViewDimension"),
        ]
    )
    assert cad.capture_bom(root) == before


@pytest.mark.parametrize("unknown_proxy", [False, True])
def test_native_assembly_accepts_only_members_validated_by_frame_adapter(
    monkeypatch, unknown_proxy
):
    from freecad.forgepdm import frameforge

    root, assembly, _, _ = builtin_document()
    beam = NS(Name="FrameMember", TypeId="Part::FeaturePython", Proxy=object(), Document=root)
    assembly.Group.append(beam)
    root.Objects.append(beam)
    reference = dict(
        object_name=beam.Name,
        property_name="PDMFrameIdentity",
        target_revision_id="frame-member-revision",
    )
    monkeypatch.setattr(
        frameforge, "capture_bom", lambda *args, **kwargs: ([reference], {beam.Name})
    )
    if unknown_proxy:
        other = NS(Name="Unadapted", TypeId="Part::FeaturePython", Proxy=object(), Document=root)
        assembly.Group.append(other)
        root.Objects.append(other)
        with pytest.raises(WorkspaceError, match="Unsupported Assembly member 'Unadapted'"):
            cad.capture_bom(root)
    else:
        captured = cad.capture_bom(root)
        assert captured[0] == reference
        assert [row["object_name"] for row in captured] == ["FrameMember", "First", "Second"]


@pytest.mark.parametrize("builtin", [False, True])
@pytest.mark.parametrize("visible", [False, True])
def test_native_sketches_are_ignored_without_a_frameforge_consumer(builtin, visible):
    if builtin:
        root, assembly, _, _ = builtin_document()
    else:
        root, *_ = documents()
        assembly = None
    expected = cad.capture_bom(root)
    sketch = NS(
        Name="ConstructionSketch",
        TypeId="Sketcher::SketchObject",
        Document=root,
        ViewObject=NS(Visibility=visible),
    )
    root.Objects.append(sketch)
    if assembly:
        assembly.Group.append(sketch)
    for incomplete in (False, True):
        assert cad.capture_bom(root, allow_incomplete=incomplete) == expected
    assert sketch in root.Objects
    assert sketch.ViewObject.Visibility is visible


@pytest.mark.parametrize("builtin", [False, True])
def test_sketch_python_proxies_still_require_a_dedicated_adapter(builtin):
    if builtin:
        root, assembly, _, _ = builtin_document()
    else:
        root, *_ = documents()
        assembly = None
    sketch = NS(Name="CustomSketch", TypeId="Sketcher::SketchObject", Proxy=object())
    root.Objects.append(sketch)
    if assembly:
        assembly.Group.append(sketch)
    with pytest.raises(WorkspaceError, match="CustomSketch"):
        cad.capture_bom(root)


def test_frame_helpers_and_unrelated_native_sketches_are_ignored(monkeypatch):
    from freecad.forgepdm import frameforge

    root, assembly, _, _ = builtin_document()
    sketch = NS(Name="Skeleton", TypeId="Sketcher::SketchObject", Document=root)
    assembly.Group.append(sketch)
    root.Objects.append(sketch)
    monkeypatch.setattr(frameforge, "capture_bom", lambda *args, **kwargs: ([], {sketch.Name}))
    assert [r["object_name"] for r in cad.capture_bom(root)] == ["First", "Second"]
    other = NS(Name="UnrelatedSketch", TypeId="Sketcher::SketchObject", Document=root)
    assembly.Group.append(other)
    root.Objects.append(other)
    assert [r["object_name"] for r in cad.capture_bom(root)] == ["First", "Second"]
