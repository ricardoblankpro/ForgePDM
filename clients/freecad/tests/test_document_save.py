"""Regression coverage for upload from read-only FreeCAD example documents."""

import importlib
import sys
from types import ModuleType, SimpleNamespace

import pytest


@pytest.fixture
def commands(addon_root, monkeypatch):
    monkeypatch.syspath_prepend(str(addon_root))
    before = set(sys.modules)
    app = ModuleType("FreeCAD")
    app.ActiveDocument = None
    app.listDocuments = lambda: {}
    gui = ModuleType("FreeCADGui")
    gui.getMainWindow = lambda: None
    qt = ModuleType("PySide")
    qt.QtCore = SimpleNamespace()
    qt.QtGui = SimpleNamespace()
    qt.QtWidgets = SimpleNamespace(QFileDialog=SimpleNamespace())
    for name, module in (("FreeCAD", app), ("FreeCADGui", gui), ("PySide", qt)):
        monkeypatch.setitem(sys.modules, name, module)
    module = importlib.import_module("freecad.forgepdm.commands")
    module._test_errors = []

    def run(action):
        workflow = action()
        value = None
        try:
            while True:
                request = workflow.send(value)
                value = request.function(*request.args, **request.kwargs)
        except StopIteration:
            pass
        except Exception as exception:
            module._test_errors.append(str(exception))

    monkeypatch.setattr(module, "_run", run)
    yield module
    for name in set(sys.modules) - before:
        if name == "freecad" or name.startswith("freecad."):
            del sys.modules[name]


class Document:
    Label = "Example"
    Objects = []
    HasPendingTransaction = False

    Name = "ExampleDocument"

    def __init__(self, path):
        self.FileName = str(path) if path else ""
        self.saved = []
        self.recomputes = 0

    def recompute(self):
        self.recomputes += 1

    def getObject(self, name):
        return None

    def save(self):
        self.saved.append(("save", self.FileName))

    def saveAs(self, path):
        from pathlib import Path

        self.saved.append(("saveAs", path))
        Path(path).write_bytes(b"saved CAD copy")
        self.FileName = path


def choose_file(commands, monkeypatch, result):
    calls = []
    monkeypatch.setattr(
        commands.QtWidgets.QFileDialog,
        "getSaveFileName",
        lambda *args: calls.append(args) or (str(result) if result else "", ""),
        raising=False,
    )
    return calls


def test_successful_addon_save_clears_gui_modified_flag(commands, monkeypatch, tmp_path):
    path = tmp_path / "saved.FCStd"
    path.write_bytes(b"saved")
    document = Document(path)
    gui_document = SimpleNamespace(Modified=True)
    monkeypatch.setattr(
        commands.FreeCADGui, "getDocument", lambda name: gui_document, raising=False
    )
    assert commands._save_document(document) == str(path)
    assert not gui_document.Modified


def test_retained_command_callback_resolves_current_implementation_and_keeps_state(
    commands, monkeypatch
):
    stale = commands.CheckInCommand()
    stale.local_state = object()
    original_state = stale.local_state
    original_action = stale.action
    current = type(
        "CheckInCommand",
        (commands.Command,),
        {
            "__module__": commands.__name__,
            "action": lambda self: self.local_state,
        },
    )
    monkeypatch.setattr(commands, "CheckInCommand", current)
    resolved = commands._current_action(original_action)
    assert resolved.__self__ is stale and type(stale) is current
    assert resolved() is original_state
    assert resolved.__func__ is current.action


def test_command_resolution_preserves_current_instances_and_unbound_workflows(commands):
    current = commands.CheckInCommand()
    action = current.action
    assert commands._current_action(action) is action

    def function():
        return "unbound workflow"

    assert commands._current_action(function) is function


def test_failed_addon_save_preserves_gui_modified_flag(commands, monkeypatch, tmp_path):
    path = tmp_path / "saved.FCStd"
    path.write_bytes(b"saved")
    document = Document(path)
    gui_document = SimpleNamespace(Modified=True)
    monkeypatch.setattr(
        commands.FreeCADGui, "getDocument", lambda name: gui_document, raising=False
    )

    def fail():
        raise RuntimeError("save failed")

    document.save = fail
    with pytest.raises(RuntimeError, match="Could not save"):
        commands._save_document(document)
    assert gui_document.Modified


@pytest.mark.parametrize("readonly", ["file", "directory"])
def test_readonly_document_prompts_for_copy(commands, monkeypatch, tmp_path, readonly):
    origin = tmp_path / "bundled"
    origin.mkdir()
    source = origin / "Example.FCStd"
    source.write_bytes(b"original CAD")
    destination = tmp_path / "copy"
    document = Document(source)
    blocked = str(source if readonly == "file" else origin)
    monkeypatch.setattr(commands.os, "access", lambda path, mode: str(path) != blocked)
    calls = choose_file(commands, monkeypatch, destination)
    result = commands._save_document(document)
    assert result == str(destination) + ".FCStd"
    assert document.saved == [("saveAs", result)]
    assert document.recomputes == 1
    assert calls[0][1] == "Save a writable FreeCAD copy"
    assert source.read_bytes() == b"original CAD"


def test_writable_document_saves_in_place(commands, monkeypatch, tmp_path):
    source = tmp_path / "working.FCStd"
    source.write_bytes(b"CAD")
    document = Document(source)
    calls = choose_file(commands, monkeypatch, None)
    assert commands._save_document(document) == str(source)
    assert document.saved == [("save", str(source))]
    assert not calls


@pytest.mark.parametrize("settles", [True, False])
def test_save_recomputes_dimensions_touched_after_background_hlr(
    commands, monkeypatch, tmp_path, settles
):
    source = tmp_path / "drawing.FCStd"
    source.write_bytes(b"previous saved drawing")
    document = Document(source)
    document.Objects = [SimpleNamespace(TypeId="TechDraw::DrawViewDimension")]
    touched = [True]
    document.isTouched = lambda: touched[0]
    gui = SimpleNamespace(Modified=True)
    waits = []

    def recompute():
        document.recomputes += 1
        touched[0] = False

    def settle(doc, timeout):
        waits.append(doc)
        # Native HLR finishes after recompute and touches dimension references.
        touched[0] = not settles or len(waits) == 1

    def save():
        assert not touched[0]
        document.saved.append("save")
        source.write_bytes(b"settled saved drawing")

    document.recompute = recompute
    document.save = save
    monkeypatch.setattr(commands.cad, "settle_techdraw", settle)
    monkeypatch.setattr(commands.FreeCADGui, "getDocument", lambda _: gui, raising=False)
    if settles:
        commands._save_document(document)
        assert document.recomputes == 2 and document.saved == ["save"]
        assert not gui.Modified
    else:
        with pytest.raises(commands.workspace.WorkspaceError, match="did not settle"):
            commands._save_document(document)
        assert document.recomputes == 5 and not document.saved
        assert gui.Modified and source.read_bytes() == b"previous saved drawing"


def setup_editing_state(commands, monkeypatch, document, root):
    from freecad.forgepdm import editing
    from pathlib import Path

    if not Path(document.FileName).exists():
        Path(document.FileName).write_bytes(b"test snapshot")

    def editable(*args):
        yield from ()

    def current(*args):
        yield from ()
        return (
            {
                "root": root,
                "directory": root,
                "entry": {"working_hash": commands.workspace.digest(document.FileName)[0]},
            },
            None,
            True,
        )

    original_binding = commands.workspace.binding

    def binding(*args):
        try:
            return dict(original_binding(*args), directory=root)
        except commands.workspace.WorkspaceError:
            return {"directory": root, "root": root, "entry": {}}

    monkeypatch.setattr(commands.workspace, "binding", binding)
    monkeypatch.setattr(commands, "_editable", editable)
    monkeypatch.setattr(editing, "current", current)


@pytest.mark.parametrize("dirty,labels_changed", [(False, False), (True, False), (False, True)])
def test_checkout_preserves_uploaded_bytes_and_unsaved_edits(
    commands, monkeypatch, tmp_path, dirty, labels_changed
):
    from freecad.forgepdm import workspace

    source = tmp_path / "model.FCStd"
    source.write_bytes(b"uploaded native snapshot")
    uploaded_hash = workspace.digest(source)[0]
    document = Document(source)
    metadata = SimpleNamespace(RevisionId="revision")
    checkout = {"expires_at": "2026-11-29T00:00:00+00:00"}
    client = SimpleNamespace(base_url="http://forgepdm.test", acquire_checkout=lambda _: checkout)
    authorized = []
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_require_metadata", lambda _: metadata)
    monkeypatch.setattr(commands, "_guard_document", lambda *args: document)
    monkeypatch.setattr(commands.workspace, "working_path", lambda *args: {"entry": {}})
    monkeypatch.setattr(commands.cad, "document_modified", lambda _: dirty)
    monkeypatch.setattr(commands.tree_observer, "allow_edit", lambda *args: authorized.append(args))
    monkeypatch.setattr(commands.tree_labels, "refresh", lambda _: {"changed": labels_changed})
    notices = []
    monkeypatch.setattr(
        commands.FreeCAD, "Console", SimpleNamespace(PrintMessage=notices.append), raising=False
    )
    monkeypatch.setattr(
        commands, "information", lambda *args: pytest.fail("Checkout opened a success dialog")
    )

    def save(doc):
        source.write_bytes(b"resaved native snapshot")
        doc.saved.append("save")

    monkeypatch.setattr(commands, "_save_document", save)
    setup_editing_state(commands, monkeypatch, document, tmp_path)
    commands.CheckoutCommand().Activated()
    assert not commands._test_errors
    assert len(notices) == 1 and "checkout renewed" in notices[0]
    assert authorized and authorized[0][:3] == (document, checkout, client)
    assert len(document.saved) == 0
    assert workspace.digest(source)[0] == uploaded_hash


def test_checkout_of_modified_configuration_preserves_edits_without_error_dialog(
    commands, monkeypatch, tmp_path
):
    source = tmp_path / "snapshot.FCStd"
    source.write_bytes(b"saved configuration")
    document = Document(source)
    document.Label = "Unsaved label"
    metadata = SimpleNamespace(RevisionId="revision")
    acquired, notices = [], []
    client = SimpleNamespace(
        base_url="http://forgepdm.test",
        acquire_checkout=lambda revision: acquired.append(revision) or {"expires_at": "later"},
    )
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_require_metadata", lambda _: metadata)
    monkeypatch.setattr(commands, "_guard_document", lambda *args: document)
    monkeypatch.setattr(commands.workspace, "working_path", lambda *args: None)
    monkeypatch.setattr(commands.cad, "document_modified", lambda _: True)
    monkeypatch.setattr(
        commands.FreeCAD, "Console", SimpleNamespace(PrintMessage=notices.append), raising=False
    )
    monkeypatch.setattr(
        commands, "information", lambda *args: pytest.fail("Checkout opened a success dialog")
    )
    monkeypatch.setattr(
        commands.tree_observer,
        "allow_edit",
        lambda *args: pytest.fail("Modified configuration was authorized as a working copy"),
    )

    setup_editing_state(commands, monkeypatch, document, tmp_path)
    choices = []
    monkeypatch.setattr(commands, "ask_choice", lambda *args: choices.append(args) or "Cancel")
    commands.CheckoutCommand().Activated()

    assert not commands._test_errors
    assert acquired == ["revision"]
    assert not notices and choices
    assert document.Label == "Unsaved label" and document.FileName == str(source)
    assert document.saved == [] and source.read_bytes() == b"saved configuration"


def test_checkin_uploads_and_releases_without_prompting_for_a_note(commands, monkeypatch):
    monkeypatch.setattr(commands.thumbnail_render, "optional", lambda document: {"png": b"preview"})
    document = Document("/tmp/managed.FCStd")
    metadata = SimpleNamespace(RevisionId="revision", ItemId="item")
    calls = []
    client = SimpleNamespace(
        base_url="http://forgepdm.test",
        resume_part_checkin=lambda *args: None,
        checkin_part=lambda *args: calls.append(("atomic", args[0])) or {},
        get_revision=lambda revision: {"item_id": "item", "item_kind": "assembly"},
    )

    def editable(*args):
        yield from ()

    def ensure_working(*args):
        yield from ()
        return document.FileName

    monkeypatch.setattr(commands, "_guard_document", lambda *args: document)
    monkeypatch.setattr(commands, "_authorize_tree_labels", editable)
    monkeypatch.setattr(commands.tree_labels, "refresh", lambda *args: None)
    monkeypatch.setattr(commands, "_save_document", lambda doc: doc.save())
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: False)

    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_require_metadata", lambda doc: metadata)
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_editable", editable)
    from freecad.forgepdm import editing

    def ensure(*args):
        yield from ()
        return document

    monkeypatch.setattr(editing, "ensure", ensure)
    monkeypatch.setattr(commands, "_ensure_working", ensure_working)
    monkeypatch.setattr(commands.cad, "capture", lambda doc: [])
    monkeypatch.setattr(commands, "ask_text", lambda *args: pytest.fail("unexpected note prompt"))
    monkeypatch.setattr(commands, "information", lambda *args: None)
    commands.CheckInCommand().Activated()
    assert not commands._test_errors
    assert calls == [("atomic", document.FileName)]
    assert document.saved == [("save", document.FileName)]


def test_tree_refresh_checks_checkout_before_changing_labels(commands, monkeypatch):
    from datetime import datetime, timedelta, timezone

    document = Document("/workspace/working/model.FCStd")
    metadata = SimpleNamespace(RevisionId="revision", ItemId="item")
    client = SimpleNamespace(
        base_url="http://localhost:8000",
        get_revision=lambda revision: {"item_id": "item", "lifecycle_state": "working"},
        get_checkout=lambda revision: {
            "user_id": "other",
            "revision_id": "revision",
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        },
    )
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_require_metadata", lambda doc: metadata)
    monkeypatch.setattr(commands, "_guard_document", lambda *args: document)
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands.Session, "user", {"id": "user"})
    monkeypatch.setattr(commands.workspace, "working_path", lambda *args: {"entry": {}})
    monkeypatch.setattr(
        commands.tree_labels, "refresh", lambda doc: pytest.fail("unauthorized label mutation")
    )
    commands.RefreshTreeLabelsCommand().Activated()
    assert len(commands._test_errors) == 1
    assert "own assembly checkout" in commands._test_errors[0]
    assert not document.saved


def test_unsaved_document_prompts_and_recomputes(commands, monkeypatch, tmp_path):
    document = Document(None)
    destination = tmp_path / "New.FCStd"
    calls = choose_file(commands, monkeypatch, destination)
    assert commands._save_document(document) == str(destination)
    assert document.saved == [("saveAs", str(destination))]
    assert document.recomputes == 1
    assert calls[0][1] == "Save FreeCAD document"


def test_cancelled_workspace_does_not_create_server_item(commands, monkeypatch, tmp_path):
    source = tmp_path / "example.FCStd"
    source.write_bytes(b"original CAD")
    document = Document(source)
    monkeypatch.setattr(commands.os, "access", lambda path, mode: str(path) != str(source))
    choose_file(commands, monkeypatch, None)
    monkeypatch.setattr(commands.FreeCAD, "ActiveDocument", document)
    calls = []
    client = SimpleNamespace(
        create_item=lambda *args: calls.append(args),
        base_url="http://localhost:8000",
        validate_references=lambda references: [],
        list_projects=lambda **kwargs: {
            "items": [{"id": "project", "project_number": "TEST", "name": "Test"}],
            "limit": 50,
            "offset": 0,
            "has_more": False,
        },
    )
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    errors = commands._test_errors
    monkeypatch.setattr(commands, "ask_choice", lambda title, prompt, choices, *args: choices[0])
    monkeypatch.setattr(commands, "_guard_document", lambda *args: document)
    monkeypatch.setattr(commands, "_choose_workspace", lambda *args: None)
    commands.UploadCommand().Activated()
    assert not errors
    assert not document.saved
    assert not calls
    assert document.FileName == str(source)


def test_readonly_destination_is_rejected(commands, monkeypatch, tmp_path):
    document = Document(None)
    destination = tmp_path / "unwritable" / "part.FCStd"
    choose_file(commands, monkeypatch, destination)
    monkeypatch.setattr(commands.os, "access", lambda path, mode: False)
    with pytest.raises(RuntimeError, match="Choose a writable location"):
        commands._save_document(document)
    assert not document.saved


def test_save_failure_reports_path_and_recovery(commands, monkeypatch, tmp_path):
    source = tmp_path / "working.FCStd"
    source.write_bytes(b"CAD")
    document = Document(source)

    def fail():
        raise OSError("Failed to open file")

    document.save = fail
    with pytest.raises(RuntimeError, match="working.FCStd.*Failed to open file.*Save As"):
        commands._save_document(document)


def test_cancelled_project_does_not_create_item(commands, monkeypatch):
    calls = []
    document = Document(None)
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_metadata", lambda doc: None)
    monkeypatch.setattr(
        commands,
        "ask_choice",
        lambda title, *args: "part" if title == "New ForgePDM Item" else None,
    )
    client = SimpleNamespace(
        create_item=lambda *args: calls.append(args),
        list_projects=lambda **kwargs: {
            "items": [{"id": "project", "project_number": "TEST", "name": "Test"}],
            "limit": 50,
            "offset": 0,
            "has_more": False,
        },
    )
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    commands.UploadCommand().Activated()
    assert not calls
    assert not commands._test_errors
    assert not document.saved


def test_project_id_accepts_uuid_and_optional_blank(commands):
    project = "d96e592c-d42c-4c88-8920-2bfa2c944c1f"
    assert commands._project_id("  " + project.upper() + "  ") == project
    assert commands._project_id("   ") is None


def test_logout_accepts_already_expired_server_session(commands, monkeypatch):
    client = SimpleNamespace(logout=lambda: None)
    monkeypatch.setattr(commands.Session, "clear", lambda: client)
    messages = []
    monkeypatch.setattr(commands, "information", lambda title, message: messages.append(message))
    workflow = commands.LogoutCommand().action()
    next(workflow)
    with pytest.raises(StopIteration):
        workflow.throw(commands.ForgePDMError("expired", 401))
    assert messages == ["Logged out"]


def test_managed_save_rebases_external_links_after_filename_changes(commands, tmp_path):
    from types import SimpleNamespace

    document = Document(tmp_path / "original.FCStd")
    target = SimpleNamespace(Document=object())
    events = []

    class Link:
        Name = "Link"
        TypeId = "App::Link"
        LinkedObject = target
        Placement = object()

        def setLink(self, value):
            events.append((document.FileName, value))
            self.LinkedObject = value

    document.Objects = [Link()]
    document.getObject = lambda name: document.Objects[0]
    destination = tmp_path / "working.FCStd"
    placement = document.Objects[0].Placement
    commands._save_managed_as(document, str(destination))
    assert events == [(str(destination), None), (str(destination), target)]
    assert document.Objects[0].Placement is placement
    assert document.saved == [("saveAs", str(destination)), ("save", str(destination))]


@pytest.mark.parametrize("save_as", [False, True])
@pytest.mark.parametrize("stale", [False, True])
def test_save_repairs_only_stale_serialized_paths(commands, monkeypatch, tmp_path, save_as, stale):
    path = tmp_path / "assembly.FCStd"
    path.write_bytes(b"original")
    document = Document(None if save_as else path)
    if save_as:
        choose_file(commands, monkeypatch, path)
    repairs = []

    def repair(doc):
        assert doc.saved == [("saveAs" if save_as else "save", str(path))]
        repairs.append(doc)
        return stale

    monkeypatch.setattr(commands.cad, "repair_saved_link_paths", repair)
    assert commands._save_document(document) == str(path)
    assert repairs == [document]
    assert len(document.saved) == 1 + int(stale)


def test_failed_reference_refresh_does_not_clear_modified_flag(commands, monkeypatch, tmp_path):
    path = tmp_path / "assembly.FCStd"
    path.write_bytes(b"original")
    document = Document(path)
    gui_document = SimpleNamespace(Modified=True)
    monkeypatch.setattr(
        commands.FreeCADGui, "getDocument", lambda name: gui_document, raising=False
    )

    def fail(document):
        raise RuntimeError("reference refresh failed")

    monkeypatch.setattr(commands.cad, "repair_saved_link_paths", fail)
    with pytest.raises(RuntimeError, match="reference refresh failed"):
        commands._save_document(document)
    assert gui_document.Modified
    assert path.read_bytes() == b"original"


def test_reference_change_during_preparation_stops_before_upload(commands, monkeypatch):
    from types import SimpleNamespace

    document = Document(None)
    monkeypatch.setattr(commands.cad, "capture", lambda doc: [{"changed": True}])
    workflow = commands._upload_native(SimpleNamespace(), document, "unused.FCStd", [])
    with pytest.raises(commands.workspace.WorkspaceError, match="references changed"):
        next(workflow)


def test_new_revision_opens_distinct_document_and_preserves_live_parent_targets(
    commands, monkeypatch, tmp_path
):
    source = Document(tmp_path / "source.FCStd")
    source_metadata = SimpleNamespace(
        ItemId="item", ItemNumber="PART", RevisionId="A", RevisionLabel="A"
    )
    source.getObject = lambda name: source_metadata
    clone = Document(tmp_path / "new.FCStd")
    clone.Name = "NewRevision"
    clone.HasPendingTransaction = True
    clone.commitTransaction = lambda: setattr(clone, "HasPendingTransaction", False)
    clone_metadata = SimpleNamespace(
        ItemId="item", ItemNumber="PART", RevisionId="A", RevisionLabel="A"
    )
    clone.getObject = lambda name: clone_metadata
    parent = SimpleNamespace(LinkedObject=SimpleNamespace(Document=source))
    events = []
    client = SimpleNamespace(
        base_url="http://forgepdm.test",
        get_item=lambda item: {
            "current_revision_id": "A",
            "current_revision": {"lifecycle_state": "released"},
        },
        validate_references=lambda refs: None,
        prepare_working=lambda root: clone.FileName,
        copy_revision_source=lambda *args: events.append(("copy", args)),
        resume_revision_creation=lambda *args: None,
        create_next_revision=lambda *args: {"id": "B", "label": "B"},
    )
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: source)
    monkeypatch.setattr(commands, "_guard_document", lambda *args: source)
    monkeypatch.setattr(commands, "ask_text", lambda *args: "New geometry")
    monkeypatch.setattr(commands, "_choose_workspace", lambda *args: str(tmp_path))
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: False)
    monkeypatch.setattr(commands.cad, "capture", lambda doc: [])
    monkeypatch.setattr(commands.FreeCAD, "openDocument", lambda path: clone, raising=False)
    monkeypatch.setattr(
        commands.FreeCAD,
        "setActiveDocument",
        lambda name: events.append(("active", name)),
        raising=False,
    )
    monkeypatch.setattr(
        commands,
        "_set_metadata",
        lambda doc, **values: vars(doc.getObject("metadata")).update(values),
    )
    monkeypatch.setattr(commands, "_save_document", lambda doc: events.append(("save", doc)))

    def upload(client, doc, path, refs):
        events.append(("upload", doc))
        yield from ()

    monkeypatch.setattr(commands, "_upload_native", upload)
    monkeypatch.setattr(commands, "information", lambda *args: None)
    monkeypatch.setattr(commands.FreeCAD, "listDocuments", lambda: {}, raising=False)
    commands.NewRevisionCommand().Activated()
    assert not commands._test_errors
    assert source_metadata.RevisionId == "A"
    assert source.FileName == str(tmp_path / "source.FCStd")
    assert parent.LinkedObject.Document is source
    assert clone_metadata.RevisionId == "B"
    assert not clone.HasPendingTransaction
    assert ("upload", clone) in events
    assert not source.saved


@pytest.mark.parametrize("dirty", [True, False])
def test_new_revision_rejects_dirty_or_historical_source_before_server_mutation(
    commands, monkeypatch, dirty
):
    source = Document("/tmp/source.FCStd")
    source.getObject = lambda name: SimpleNamespace(
        ItemId="item", ItemNumber="PART", RevisionId="A", RevisionLabel="A"
    )
    client = SimpleNamespace(get_item=lambda item: {"current_revision_id": "B"})
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: source)
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: dirty)
    monkeypatch.setattr(commands, "ask_text", lambda *args: "New revision")
    commands.NewRevisionCommand().Activated()
    assert len(commands._test_errors) == 1
    assert not source.saved


def test_bom_notice_preserves_pinned_revision_and_multilevel_formatting(commands):
    child = {
        "position": 1,
        "item_number": "PART",
        "item_name": "Part",
        "revision_label": "A",
        "quantity": "2",
        "lifecycle_state": "released",
        "component_revision_id": "part-A",
    }
    parent = dict(child, item_number="SUB", component_revision_id="sub-A", children=[child])
    text = commands._format_bom([parent], updates={"part-A": "B"})
    assert "PART Part RevA  x2  released  [Newer revision available: B]" in text
    assert "\n  1. PART" in text
    assert child["revision_label"] == "A"


@pytest.mark.parametrize("fault", ["dirty", "released", "checkout"])
def test_replace_revision_guards_parent_before_loading_replacement(commands, monkeypatch, fault):
    document = Document("/tmp/working/model.FCStd")
    metadata = SimpleNamespace(
        ItemId="assembly", ItemNumber="ASM", RevisionId="assembly-A", RevisionLabel="A"
    )
    document.getObject = lambda name: metadata
    client = SimpleNamespace(
        get_revision=lambda key: {
            "item_id": "assembly",
            "lifecycle_state": "released" if fault == "released" else "working",
        }
    )
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: fault == "dirty")

    def authorize(*args):
        raise commands.workspace.WorkspaceError("Acquire your own checkout")
        yield

    monkeypatch.setattr(commands, "_authorize_tree_labels", authorize)
    commands.ReplaceRevisionCommand().Activated()
    assert len(commands._test_errors) == 1
    assert not document.saved


def test_target_mapping_groups_repeated_occurrences_and_cancellation(commands, monkeypatch):
    from freecad.forgepdm import replacement

    source = Document("/tmp/source.FCStd")
    source.getObject = lambda name: SimpleNamespace(TypeId="App::Link")
    target = SimpleNamespace(Name="DifferentBody", Label="New Body", TypeId="PartDesign::Body")
    target_doc = SimpleNamespace()
    monkeypatch.setattr(replacement, "target_objects", lambda doc: [target])
    refs = [{"object_name": name, "target_object_name": "OldBody"} for name in ("First", "Repeat")]
    calls = []
    monkeypatch.setattr(commands, "ask_choice", lambda *args: calls.append(args) or args[2][0])
    assert commands._map_replacement_objects(source, refs, ["First", "Repeat"], target_doc) == {
        "First": "DifferentBody",
        "Repeat": "DifferentBody",
    }
    assert len(calls) == 1
    monkeypatch.setattr(commands, "ask_choice", lambda *args: None)
    assert commands._map_replacement_objects(source, refs, ["First"], target_doc) is None


def test_configured_workspace_is_used_without_opening_folder_picker(
    commands, monkeypatch, tmp_path
):
    from freecad.forgepdm import settings

    client = SimpleNamespace(base_url="http://forgepdm.test")
    monkeypatch.setattr(commands.Session, "user", {"id": "actor", "username": "alice"})
    monkeypatch.setattr(settings, "workspace_root", lambda *args: str(tmp_path))
    saved = []
    monkeypatch.setattr(settings, "save_workspace", lambda *args: saved.append(args))

    def forbidden(*args):
        raise AssertionError("unnecessary folder dialog")

    monkeypatch.setattr(
        commands.QtWidgets.QFileDialog, "getExistingDirectory", forbidden, raising=False
    )
    assert commands._choose_workspace(client) == str(tmp_path)
    assert saved == [(str(tmp_path), client.base_url, "actor")]


def test_open_exact_snapshot_activates_clean_historical_document_without_retrieval(
    commands, monkeypatch, tmp_path
):
    source = Document(tmp_path / "model.FCStd")
    monkeypatch.setattr(commands.cad, "document_modified", lambda _: False)
    source.getObject = lambda _: SimpleNamespace(RevisionId="revision")
    entry = {"path": "model.FCStd", "dataset_id": "dataset", "file_id": "file"}
    monkeypatch.setattr(
        commands.FreeCAD, "listDocuments", lambda: {source.Name: source}, raising=False
    )
    monkeypatch.setattr(commands.FreeCAD, "getDocument", lambda _: source, raising=False)
    activated = []
    monkeypatch.setattr(commands.FreeCAD, "setActiveDocument", activated.append, raising=False)
    monkeypatch.setattr(
        commands.workspace,
        "binding",
        lambda *args, **kwargs: {
            "root": tmp_path,
            "directory": tmp_path,
            "entry": entry,
            "ledger": {"historical": True},
        },
    )
    monkeypatch.setattr(commands, "_open_status", lambda _: None)
    client = SimpleNamespace(base_url="http://forgepdm.test", get_revision=lambda _: {})
    workflow = commands._open_selected_configuration(
        client,
        {
            "intent": "as_saved",
            "revision": {"id": "revision"},
            "dataset": {"id": "dataset"},
            "file": {"id": "file"},
            "workspace": str(tmp_path),
        },
    )
    request = next(workflow)
    assert request.function == client.get_revision
    with pytest.raises(StopIteration):
        workflow.send({})
    assert activated == [source.Name]
    assert source.saved == [] and source.recomputes == 0


@pytest.mark.parametrize("active", [False, True])
def test_cancel_handles_native_active_dialog_boolean(commands, monkeypatch, active):
    from freecad.forgepdm.jobs import Request

    client = SimpleNamespace(base_url="http://forgepdm.test", get_revision=lambda revision: None)
    document = SimpleNamespace(Name="model", FileName="/workspace/model.FCStd")
    metadata = SimpleNamespace(RevisionId="revision", ItemId="item")
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: document)
    monkeypatch.setattr(commands, "_require_metadata", lambda d: metadata)
    monkeypatch.setattr(commands, "_open_editing_document", lambda client, doc: doc)
    monkeypatch.setattr(
        commands.FreeCADGui, "Control", SimpleNamespace(activeDialog=lambda: active), raising=False
    )
    action = commands.CancelCheckoutCommand().action()
    if active:
        with pytest.raises(
            commands.workspace.WorkspaceError, match="Finish the active CAD operation"
        ):
            next(action)
    else:
        assert isinstance(next(action), Request)
        action.close()


@pytest.fixture
def editing_copies(commands, monkeypatch, tmp_path):
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: False)
    metadata = SimpleNamespace(
        ItemId="item",
        RevisionId="revision",
        ItemNumber="A000003",
        RevisionLabel="A",
        ServerUrl="http://server",
    )
    snapshot, working = Document(tmp_path / "snapshot.FCStd"), Document(tmp_path / "model.FCStd")
    snapshot.Name, working.Name = "snapshot", "working"
    for doc in (snapshot, working):
        doc.getObject = lambda name: metadata if name == "ForgePDM_Metadata" else None
    entry = dict(item_id="item", revision_id="revision", dataset_id="dataset", file_id="file")
    bound = dict(root=tmp_path, entry=entry)
    client = SimpleNamespace(
        base_url="http://server", get_revision=lambda revision: {"item_id": "item"}
    )
    monkeypatch.setattr(
        commands.FreeCAD, "listDocuments", lambda: {d.Name: d for d in (snapshot, working)}
    )
    activations = []
    monkeypatch.setattr(commands.FreeCAD, "setActiveDocument", activations.append, raising=False)
    monkeypatch.setattr(
        commands.workspace,
        "working_path",
        lambda path, server: bound if path == working.FileName else None,
    )
    monkeypatch.setattr(
        commands.workspace, "binding", lambda *args: dict(root=tmp_path, entry=dict(entry))
    )
    return client, snapshot, working, bound, activations


def test_checkout_reuses_matching_open_working_copy_without_forking_or_saving(
    commands, monkeypatch, editing_copies
):
    client, snapshot, working, bound, activations = editing_copies
    acquired = []
    client.acquire_checkout = lambda revision: acquired.append(revision) or {"expires_at": "later"}
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: snapshot)
    monkeypatch.setattr(commands, "_guard_document", lambda *args: working)
    monkeypatch.setattr(commands.cad, "document_modified", lambda doc: True)
    monkeypatch.setattr(commands.tree_observer, "allow_edit", lambda *args: None)
    monkeypatch.setattr(
        commands.tree_labels, "refresh", lambda *args: pytest.fail("Dirty copy relabeled")
    )
    monkeypatch.setattr(
        commands.FreeCAD, "Console", SimpleNamespace(PrintMessage=lambda text: None), raising=False
    )
    monkeypatch.setattr(commands, "ask_choice", lambda *args: working.FileName)
    setup_editing_state(commands, monkeypatch, working, bound["root"])
    commands.CheckoutCommand().Activated()
    assert not commands._test_errors
    assert activations == ["working"] and acquired == ["revision"]
    assert snapshot.saved == working.saved == []


def test_different_snapshot_requires_choice_before_using_existing_copy(
    commands, monkeypatch, editing_copies
):
    client, snapshot, working, bound, activations = editing_copies
    monkeypatch.setattr(
        commands.workspace,
        "binding",
        lambda *args: dict(root=bound["root"], entry={"dataset_id": "older", "file_id": "older"}),
    )
    choices = []
    monkeypatch.setattr(commands, "ask_choice", lambda *args: choices.append(args) or None)
    assert commands._open_editing_document(client, snapshot) is None
    assert choices and activations == []
    monkeypatch.setattr(commands, "ask_choice", lambda *args: working.FileName)
    assert commands._open_editing_document(client, snapshot) is working


def test_cancel_from_snapshot_reviews_matching_working_copy_without_releasing(
    commands, monkeypatch, editing_copies
):
    client, snapshot, working, bound, activations = editing_copies
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: snapshot)
    action = commands.CancelCheckoutCommand().action()
    request = next(action)
    assert request.args == ("revision",)
    request = action.send(request.function(*request.args))
    assert request.args[1:3] == (working.FileName, "revision")
    assert request.label == "Reviewing checkout cancellation…"
    assert activations == ["working"] and working.saved == []
    action.close()


def test_legacy_editing_alias_does_not_review_updates_or_save(commands, monkeypatch):
    doc = Document("/workspace/model.FCStd")
    client = SimpleNamespace(
        base_url="http://server", revision_status=lambda revisions: {"items": []}
    )

    def acquired(self):
        yield from ()

    monkeypatch.setattr(commands.CheckoutCommand, "action", acquired)
    monkeypatch.setattr(commands.Session, "require_client", lambda: client)
    monkeypatch.setattr(commands, "_require_document", lambda: doc)
    monkeypatch.setattr(
        commands, "_require_metadata", lambda doc: SimpleNamespace(ItemNumber="A000005")
    )
    monkeypatch.setattr(commands.workspace, "working_path", lambda *args: {"entry": {}})
    captures = []

    def capture(doc, **kwargs):
        captures.append(kwargs)
        return [
            dict(target_revision_id="member"),
            dict(target_revision_id="external", target_path="/external.FCStd"),
        ]

    monkeypatch.setattr(commands.cad, "capture_bom", capture)
    commands.OpenForEditingCommand().Activated()
    assert not commands._test_errors
    assert captures == [] and doc.saved == []
