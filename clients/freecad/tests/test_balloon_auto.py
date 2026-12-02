"""Automatic picking policy and observer boundaries without native CAD."""

from types import SimpleNamespace as NS

import pytest

from freecad.forgepdm import (
    balloon_auto as auto,
    balloon_geometry as geometry,
    drawing_balloons as links,
)


def test_unmapped_geometry_never_silently_selects_a_neighbour(monkeypatch):
    monkeypatch.setattr(geometry, "pick", lambda _: [(object(), "a"), (object(), None)])
    with pytest.raises(ValueError, match="without a pinned"):
        geometry.candidates(None, {})


def test_missing_entry_in_an_overlap_is_not_discarded(monkeypatch):
    monkeypatch.setattr(geometry, "pick", lambda _: [(object(), "a"), (object(), "missing")])
    monkeypatch.setattr(links, "entries", lambda _: [{"component_revision_id": "a"}])
    with pytest.raises(ValueError, match="absent"):
        geometry.candidates(None, {})


def test_split_entries_and_repeated_instances_remain_candidates(monkeypatch):
    obj1, obj2 = object(), object()
    monkeypatch.setattr(geometry, "pick", lambda _: [(obj1, "a"), (obj2, "a")])
    monkeypatch.setattr(
        links,
        "entries",
        lambda _: [
            {"component_revision_id": "a", "position": 5},
            {"component_revision_id": "a", "position": 6},
        ],
    )
    assert len(geometry.candidates(None, {})) == 4


def test_no_geometry_contact_has_no_nearest_part_fallback(monkeypatch):
    monkeypatch.setattr(geometry, "pick", lambda _: [])
    with pytest.raises(ValueError, match="does not touch"):
        geometry.candidates(None, {})


@pytest.fixture
def observer():
    observer = object.__new__(auto.Observer)
    observer.pending = set()
    observer.suspended = False
    observer.timer = NS(start=lambda: None)
    return observer


@pytest.mark.parametrize("event", ["OriginX", "OriginY", "SourceView"])
def test_arrow_events_queue_managed_balloons(observer, event):
    doc = NS(Name="root", Restoring=False, getObject=lambda _: object())
    obj = NS(Name="Balloon", Document=doc, TypeId="TechDraw::DrawViewBalloon")
    observer.slotChangedObject(obj, event)
    assert observer.pending == {("root", "Balloon")}


@pytest.mark.parametrize("event", ["X", "Y", "Text", "PDMBOMBinding"])
def test_bubble_and_internal_updates_do_not_requeue(observer, event):
    observer.slotChangedObject(NS(), event)
    assert not observer.pending


def test_restoring_and_unmanaged_documents_are_never_adopted(observer):
    doc = NS(Name="root", Restoring=True, getObject=lambda _: object())
    obj = NS(Name="Balloon", Document=doc, TypeId="TechDraw::DrawViewBalloon")
    observer.slotCreatedObject(obj)
    assert not observer.pending
    doc.Restoring = False
    doc.getObject = lambda _: None
    observer.slotCreatedObject(obj)
    assert not observer.pending


def test_undo_redo_discard_only_affected_document(observer):
    observer.pending = {("root", "Balloon"), ("other", "Balloon")}
    observer.slotUndoDocument(NS(Name="root"))
    assert observer.pending == {("other", "Balloon")}
    observer.slotRedoDocument(NS(Name="other"))
    assert not observer.pending


def test_attachment_change_is_detected_without_document_mutation(monkeypatch):
    saved = {"view": "View", "origin": [1, 2]}
    binding = {
        "format": 2,
        "component_revision_id": "a",
        "attachment": {"geometry": saved, "component": "Part"},
    }
    monkeypatch.setattr(
        geometry, "evidence", lambda _, **kwargs: {"view": "View", "origin": [2, 2]}
    )
    with pytest.raises(ValueError, match="changed"):
        links.validate_attachment(object(), binding)
    assert binding["attachment"]["geometry"] == saved


@pytest.mark.parametrize(
    "field,message",
    [
        ("scale", "View scale changed"),
        ("rotation", "View rotation changed"),
        ("components", "Component geometry changed"),
    ],
)
def test_attachment_diagnostics_explain_the_changed_evidence(monkeypatch, field, message):
    saved = {field: "before"}
    binding = {"format": 2, "attachment": {"geometry": saved}}
    monkeypatch.setattr(geometry, "evidence", lambda _, **kwargs: {field: "after"})
    with pytest.raises(ValueError, match=message):
        links.validate_attachment(object(), binding)
    assert saved == {field: "before"}


@pytest.mark.parametrize("version", [2, 3])
def test_profile_dispatch_keeps_legacy_raw_validation_and_stable_validation_separate(
    monkeypatch, version
):
    from freecad.forgepdm.geometry_fingerprint import PROFILE

    calls = []
    evidence = {"view": "View", "components": [["Part", "a", "stored"]]}
    if version == 3:
        evidence["fingerprint"] = PROFILE
    binding = {
        "format": version,
        "component_revision_id": "a",
        "attachment": {"geometry": evidence, "component": "Part"},
    }

    def current(_, **kwargs):
        calls.append(kwargs.get("legacy", False))
        return evidence

    monkeypatch.setattr(geometry, "evidence", current)
    monkeypatch.setattr(geometry, "pick", lambda _: [(NS(Name="Part"), "a")])
    links.validate_attachment(object(), binding)
    assert calls == [version == 2]
    changed = dict(evidence, components=[["Part", "a", "different"]])
    monkeypatch.setattr(geometry, "evidence", lambda *a, **k: changed)
    with pytest.raises(ValueError, match="Component geometry changed"):
        links.validate_attachment(object(), binding)


def test_unknown_stable_fingerprint_is_rejected_without_geometry_guessing(monkeypatch):
    monkeypatch.setattr(geometry, "evidence", lambda _: pytest.fail("unexpected fallback"))
    with pytest.raises(ValueError, match="Unsupported"):
        links.validate_attachment(
            object(), {"format": 3, "attachment": {"geometry": {"fingerprint": "future"}}}
        )


@pytest.mark.parametrize(
    "event", ["Shape", "Placement", "LinkedObject", "Source", "Scale", "PDMTableData"]
)
def test_geometry_edits_queue_existing_links_in_editable_drawings(observer, monkeypatch, event):
    import sys
    from freecad.forgepdm import tree_observer, workspace

    doc = NS(
        Name="root", FileName="working.FCStd", Restoring=False, Objects=[NS(PDMBOMBinding="saved")]
    )
    monkeypatch.setitem(sys.modules, "FreeCAD", NS(listDocuments=lambda: {doc.Name: doc}))
    monkeypatch.setattr(tree_observer, "can_edit", lambda _: True)
    monkeypatch.setattr(workspace, "working_path", lambda *a: {"entry": {}})
    monkeypatch.setattr(auto.Session, "client", NS(base_url="http://fixture"))
    observer.slotChangedObject(NS(TypeId="Part::Feature", Document=doc), event)
    assert observer.pending == {("root", None)}


@pytest.mark.parametrize("blocked", ["restoring", "read_only", "staging", "suspended"])
def test_geometry_queue_preserves_restore_and_editing_boundaries(observer, monkeypatch, blocked):
    from freecad.forgepdm import tree_observer, workspace

    doc = NS(
        Name="root",
        FileName="working.FCStd",
        Restoring=blocked == "restoring",
        Objects=[NS(PDMBOMBinding="saved")],
    )
    observer.suspended = blocked == "suspended"
    monkeypatch.setattr(tree_observer, "can_edit", lambda _: blocked != "read_only")
    monkeypatch.setattr(
        workspace,
        "working_path",
        lambda *a: {"entry": {"publication_staging": blocked == "staging"}},
    )
    monkeypatch.setattr(auto.Session, "client", NS(base_url="http://fixture"))
    observer.queue_document(doc)
    assert not observer.pending


def test_binding_recompute_suppresses_recursive_refresh_and_restores_observer(monkeypatch):
    state = NS(suspended=False)
    monkeypatch.setattr(auto, "_observer", state)
    assert auto._mutate(lambda: state.suspended) is True
    assert state.suspended is False
    with pytest.raises(ValueError):
        auto._mutate(lambda: (_ for _ in ()).throw(ValueError("failed")))
    assert state.suspended is False


def test_frameforge_pid_balloon_is_not_adopted_by_automatic_workflow():
    balloon = NS(TargetName="Beam", Text="PID-1")
    assert list(auto.workflow(balloon)) == []
    assert balloon.Text == "PID-1" and balloon.TargetName == "Beam"


def test_frame_picker_uses_finished_members_and_keeps_unmanaged_obstructions(monkeypatch):
    from freecad.forgepdm import frameforge

    document = NS(Name="Frame", Objects=[])
    shape = NS(isNull=lambda: False)
    shape.copy = lambda: shape

    def obj(name, visible=True, children=()):
        return NS(
            Name=name, Document=document, Shape=shape, Group=list(children), Visibility=visible
        )

    base, trim, skeleton = obj("Base", False), obj("Trim", False), obj("Skeleton")
    final, repeated = obj("Finished", False), obj("Repeated")
    obstruction = obj("UnregisteredPart", False)
    assembly = obj("Assembly", children=[base, trim, final, repeated, skeleton, obstruction])
    view = NS(Source=[assembly, final], XSource=[trim])
    inspections = []

    def inspect(doc):
        inspections.append(doc)
        return dict(
            authoring=["Base", "Trim", "Finished", "Skeleton"],
            members=[dict(feature_name="Finished"), dict(feature_name="Finished")],
        )

    monkeypatch.setattr(frameforge, "inspect", inspect)
    monkeypatch.setattr(
        geometry, "revision", lambda o: "pinned-P" if o in (final, repeated) else None
    )
    rows = geometry.components(view)
    assert [o.Name for o, _, _ in rows] == ["Finished", "Repeated", "UnregisteredPart"]
    assert [rid for _, rid, _ in rows] == ["pinned-P", "pinned-P", None]
    assert inspections == [document]
    assert not final.Visibility  # Visibility does not determine membership.


def test_ordinary_drawing_geometry_is_not_filtered_by_frame_rules(monkeypatch):
    from freecad.forgepdm import frameforge

    document = NS(Name="Ordinary")
    shape = NS(isNull=lambda: False)
    shape.copy = lambda: shape
    component = NS(Name="Component", Document=document, Shape=shape)
    monkeypatch.setattr(frameforge, "inspect", lambda _: dict(authoring=[], members=[]))
    monkeypatch.setattr(geometry, "revision", lambda _: "part-A")
    assert geometry.components(NS(Source=[component], XSource=[])) == [(component, "part-A", shape)]
