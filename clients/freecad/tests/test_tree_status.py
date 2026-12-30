"""Tree collection and language fencing with fake CAD; no GUI or vendor imports."""

from concurrent.futures import Future
import importlib.util
import json
import sys
from types import ModuleType, SimpleNamespace as NS
from uuid import uuid4

import pytest
from test_fasteners import bolt

from freecad.forgepdm import fasteners
from freecad.forgepdm.jobs import Context
from freecad.forgepdm.session import Session


@pytest.fixture
def tree_module(monkeypatch, addon_root):
    app, gui, ui = (
        ModuleType("FreeCAD"),
        ModuleType("FreeCADGui"),
        ModuleType("freecad.forgepdm.ui"),
    )
    app.listDocuments = lambda: {}
    ui.QtCore, ui.QtGui = NS(), NS()
    ui.QtWidgets = NS(QStyledItemDelegate=object, QApplication=NS(activeModalWidget=lambda: None))
    monkeypatch.setitem(sys.modules, "FreeCAD", app)
    monkeypatch.setitem(sys.modules, "FreeCADGui", gui)
    monkeypatch.setitem(sys.modules, "freecad.forgepdm.ui", ui)
    spec = importlib.util.spec_from_file_location(
        "freecad.forgepdm._tree_test", addon_root / "freecad/forgepdm/tree_status.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_collect_fasteners_inside_containers_without_changing_status_ownership(
    tree_module, monkeypatch
):
    tree = tree_module
    client = NS(base_url="http://server")
    assembly = NS(Name="Assembly", TypeId="App::Part")
    obj = bolt()
    obj.Label = "M8x25-Screw"
    obj.InList = [assembly]
    obj.isDerivedFrom = lambda _: True
    revision = str(uuid4())
    fasteners.associate(obj, revision)
    source_revision = str(uuid4())
    metadata = NS(
        ItemId=str(uuid4()),
        RevisionId=source_revision,
        ServerUrl=client.base_url,
        PDMDescriptionData=json.dumps(
            dict(version=2, revision_id=source_revision, description="Assembly description")
        ),
    )
    document = NS(Name="Fixture", FileName="", Objects=[assembly, obj])
    document.getObject = lambda name: (
        metadata
        if name == "ForgePDM_Metadata"
        else next((o for o in document.Objects if o.Name == name), None)
    )
    obj.Document = assembly.Document = document
    monkeypatch.setattr(tree.App, "listDocuments", lambda: {document.Name: document})
    monkeypatch.setattr(tree.cad, "document_modified", lambda _: True)
    targets, rows = tree.collect(client)
    key = rows[(document.Name, obj.Name)]
    assert key == rows[(document.Name, "")]
    assert targets[key]["revision_id"] == source_revision
    assert targets[key]["fasteners"][obj.Name]["revision_id"] == revision
    assert "ISO4017" in targets[key]["fasteners"][obj.Name]["description"]
    obj.Length = "30"
    targets, rows = tree.collect(client)
    assert targets[key]["fasteners"][obj.Name]["revision_id"] is None
    assert "30" in targets[key]["fasteners"][obj.Name]["description"]
    obj.Proxy = None
    targets, _ = tree.collect(client)
    assert targets[key]["fasteners"][obj.Name] == dict(revision_id=None, description=obj.Label)


def test_language_change_rejects_pending_result_without_rebuilding_columns(
    tree_module, monkeypatch
):
    tree = tree_module
    client = NS(
        token="memory",
        description_language="pt-BR",
        is_expired=lambda: False,
        fetch_tree_status=lambda *a: None,
    )
    monkeypatch.setattr(Session, "client", client)
    monkeypatch.setattr(Session, "user", {"id": "actor"})
    monkeypatch.setattr(Session, "busy", False)
    paints, requests = [], []
    pending = Future()
    controller = tree.Controller.__new__(tree.Controller)
    controller.column = NS(render=lambda *args: paints.append(args))
    controller.future, controller.context = pending, Context()
    cancelled = controller.context
    controller.key, controller.language, controller.generation = tree.session_key(), "pt-BR", 1
    controller.request_key, controller.request_generation = controller.key, 1
    controller.snapshot, controller.hash_cache = {"language": "pt-BR"}, {}
    controller.pending, controller.next_refresh, controller.next_paint, controller.stale = (
        False,
        1e20,
        0,
        None,
    )
    controller.executor = NS(submit=lambda *args: requests.append(args) or Future())
    monkeypatch.setattr(tree, "collect", lambda client: ({"doc": {"foreign": False}}, {}))
    pending.set_result({"language": "pt-BR", "remote": {"obsolete-language": {}}})
    client.description_language = "en"
    controller._tick()
    assert cancelled.cancelled.is_set()
    assert controller.snapshot is None and controller.language == "en"
    assert paints[0][1] is None and len(requests) == 1
    assert controller.request_generation == 2


class DocumentRow:
    def __init__(self, label, bold=False):
        self.label, self.bold, self.roles = label, bold, {}

    def text(self, column):
        return self.label if column == 0 else ""

    def childCount(self):
        return 0

    def font(self, column):
        return NS(bold=lambda: self.bold)

    def data(self, column, role):
        return self.roles.get((column, role))

    def setData(self, column, role, value):
        self.roles[column, role] = value


def test_duplicate_document_rows_resolve_by_native_active_marker_and_survive_reordering(
    tree_module,
):
    first = NS(Name="snapshot", Label="A000003-A")
    second = NS(Name="working", Label="A000003-A")
    a, b = DocumentRow(first.Label), DocumentRow(second.Label, bold=True)
    rows = tree_module.documents_for_items([a, b], [first, second], second)
    assert rows == {id(a): first, id(b): second}
    a.bold, b.bold = True, False
    assert tree_module.documents_for_items([b, a], [second, first], first) == rows
    # Native labels are untouched; status projection cannot dirty a document.
    assert a.label == b.label == "A000003-A"


def test_identical_inactive_documents_remain_unresolved_until_activated(tree_module):
    docs = [NS(Name=str(i), Label="Same") for i in range(3)]
    rows = [DocumentRow("Same", bold=i == 2) for i in range(3)]
    resolved = tree_module.documents_for_items(rows, docs, docs[2])
    assert resolved == {id(rows[2]): docs[2]}
    rows[2].bold, rows[0].bold = False, True
    assert tree_module.documents_for_items(rows, docs, docs[0]) == dict(zip(map(id, rows), docs))


def test_stale_or_inconsistent_native_markers_never_guess_document_identity(tree_module):
    docs = [NS(Name=str(i), Label="Same") for i in range(2)]
    rows = [DocumentRow("Same"), DocumentRow("Same")]
    assert tree_module.documents_for_items(rows, docs, docs[0]) == {}
    rows[0].bold = rows[1].bold = True
    assert tree_module.documents_for_items(rows, docs, docs[0]) == {}
    rows[1].bold = False
    tree_module.documents_for_items(rows, docs, docs[0])
    replacements = [NS(Name=doc.Name, Label=doc.Label) for doc in docs]
    rows[0].bold = False
    assert tree_module.documents_for_items(rows, replacements, replacements[0]) == {}


def test_toolbar_status_requires_matching_session_revision_and_fresh_snapshot(
    tree_module, monkeypatch
):
    tree = tree_module
    client = NS(token="memory", base_url="http://test", is_expired=lambda: False)
    monkeypatch.setattr(Session, "client", client)
    doc = NS(Name="cad", FileName="/test")
    md = NS(ItemId="item", RevisionId="revision")
    key = (doc.Name, id(doc), doc.FileName, md.ItemId, md.RevisionId)
    snapshot = dict(
        checked_at=tree.datetime.now(tree.timezone.utc).isoformat(),
        remote={"revision": dict(available=True, item_id="item", lifecycle_state="released")},
        local={key: dict(resume_command="Upload All…")},
    )
    tree._controller = NS(key=tree.session_key(), snapshot=snapshot, stale=None)
    assert tree.document_status(doc, md) == (True, "Upload All…")
    doc.FileName = "/different"
    assert tree.document_status(doc, md) == (True, None)
    tree._controller.stale = "refreshing"
    assert tree.document_status(doc, md) == (False, None)
    tree._controller.stale = None
    snapshot["checked_at"] = "2001-01-01T00:00:00+00:00"
    assert tree.document_status(doc, md) == (False, None)
    doc.FileName = "/test"
    client.token = "new"
    assert tree.document_status(doc, md) == (False, None)


def test_tree_shortcut_only_for_active_document_and_managed_link(tree_module):
    tree = tree_module
    active = NS(Name="Active")
    tree.App.ActiveDocument = active
    root = NS(parent=lambda: None, data=lambda *_: [active.Name, id(active)])
    widget = NS(
        metaObject=lambda: NS(className=lambda: "Gui::TreeWidget"),
        isVisible=lambda: True,
        viewport=lambda: NS(mapFromGlobal=lambda pos: pos),
        itemAt=lambda _: root,
    )
    tree.Gui.getMainWindow = lambda: NS(findChildren=lambda _: [widget])
    tree.QtWidgets.QTreeWidget = object
    tree.QtGui.QCursor = NS(pos=lambda: 0)
    assert tree.active_tree_context() == "document"
    row = NS(parent=lambda: root, text=lambda _: "Link")
    widget.itemAt = lambda _: row
    source = NS(TypeId="Part::Feature", Document=NS(getObject=lambda _: object()))
    active.getObject = lambda _: NS(
        TypeId="App::Link", Document=active, Name="Link", LinkedObject=source
    )
    assert tree.active_tree_context() == "component"
    source.Document.getObject = lambda _: None
    assert tree.active_tree_context() is None
    root.data = lambda *_: ["Other", 123]
    widget.itemAt = lambda _: root
    assert tree.active_tree_context() is None
