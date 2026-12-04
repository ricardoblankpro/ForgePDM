"""Real Qt column rendering: only PDM status hover changes, with live local facts."""

import importlib.util
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timedelta, timezone
from types import ModuleType, SimpleNamespace as NS
from uuid import uuid4

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from freecad.forgepdm.ui import QtCore, QtGui, QtWidgets  # noqa: E402


@pytest.fixture
def case(addon_root, monkeypatch, tmp_path):
    application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app, gui, ui = (
        ModuleType("FreeCAD"),
        ModuleType("FreeCADGui"),
        ModuleType("freecad.forgepdm.ui"),
    )
    ui.QtCore, ui.QtGui, ui.QtWidgets = QtCore, QtGui, QtWidgets
    monkeypatch.setitem(sys.modules, "FreeCAD", app)
    monkeypatch.setitem(sys.modules, "FreeCADGui", gui)
    monkeypatch.setitem(sys.modules, "freecad.forgepdm.ui", ui)
    spec = importlib.util.spec_from_file_location(
        "freecad.forgepdm._hover_qt", addon_root / "freecad/forgepdm/tree_status.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    item_id, revision_id = str(uuid4()), str(uuid4())
    description = "Descrição <img src=private> & geometry\n" + "full text " * 70
    metadata = NS(
        ItemId=item_id,
        RevisionId=revision_id,
        ItemNumber="A000003",
        RevisionLabel="A",
        ServerUrl="http://fixture",
        PDMDescriptionData=json.dumps(
            dict(version=2, revision_id=revision_id, description=description)
        ),
    )
    document = NS(
        Name="Fixture",
        Label="Assembly",
        FileName=str(tmp_path / "model.FCStd"),
        Objects=[],
        dirty=False,
    )
    document.getObject = lambda name: metadata if name == "ForgePDM_Metadata" else None
    app.listDocuments = lambda: {document.Name: document}
    app.ActiveDocument = document
    monkeypatch.setattr(module.cad, "document_modified", lambda doc: doc.dirty)

    class Tree(QtWidgets.QTreeWidget):
        def metaObject(self):
            return NS(className=lambda: "Gui::TreeWidget")

    tree = Tree()
    tree.setColumnCount(3)
    root = QtWidgets.QTreeWidgetItem(tree, [document.Label, "Native description", ""], 1000)
    root.setToolTip(0, "Native label tooltip")
    root.setToolTip(1, "Native Label2 tooltip")
    gui.getMainWindow = lambda: NS(findChildren=lambda _: [tree])
    client = NS(base_url="http://fixture", description_language=None)
    targets, rows = module.collect(client)
    key = rows[(document.Name, "")]
    snapshot = dict(
        checked_at=datetime.now(timezone.utc).isoformat(),
        local={
            key: dict(
                pin=("dataset-id", "file-id"), unsaved=False, saved_changes=False, dirty=False
            )
        },
        remote={
            revision_id: dict(
                available=True,
                item_id=item_id,
                item_number="A000003",
                revision_label="A",
                lifecycle_state="working",
                can_edit=True,
                checkout=dict(
                    is_mine=True,
                    display_name="Ana <img>",
                    expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                ),
                latest_snapshot=dict(
                    dataset_id="dataset-id", file_id="file-id", created_at="2026-11-30"
                ),
            )
        },
    )
    column = module.Column()
    yield NS(
        app=application,
        tree=tree,
        root=root,
        column=column,
        module=module,
        client=client,
        snapshot=snapshot,
        document=document,
        key=key,
        description=description,
    )
    column.clear()
    tree.deleteLater()
    application.processEvents()


def test_contextual_hover_is_only_on_pdm_status_column(case):
    c = case
    c.column.render(c.client, c.snapshot)
    assert (
        c.root.toolTip(0) == "Native label tooltip" and c.root.toolTip(1) == "Native Label2 tooltip"
    )
    assert c.root.text(4) == c.description
    assert "Next:" not in c.root.toolTip(4) and "full text " * 70 in c.root.toolTip(4)
    assert "Next:" in c.root.toolTip(3) and "Checkout: Yours" in c.root.toolTip(3)
    assert "<img" not in c.root.toolTip(3) and "dataset-id" not in c.root.toolTip(3)
    doc = QtGui.QTextDocument()
    doc.setHtml(c.root.toolTip(3))
    assert c.description in doc.toPlainText()


def test_current_unsaved_state_overrides_the_worker_capture(case):
    c = case
    c.document.dirty = True
    c.column.render(c.client, c.snapshot)
    assert "Changes: Unsaved edits" in c.root.toolTip(3)
    c.snapshot["local"][c.key]["dirty"] = True
    c.snapshot["local"][c.key]["unsaved"] = True
    c.document.dirty = False
    c.column.render(c.client, c.snapshot)
    assert "Unsaved edits" not in c.root.toolTip(3)
    assert "Changes: None" in c.root.toolTip(3)


def test_saved_file_change_invalidates_local_current_claim_before_next_fetch(case):
    c = case
    path = Path(c.document.FileName)
    path.write_bytes(b"saved uploaded")
    c.snapshot["local"][c.key]["stamp"] = c.module.pdm_status.file_stamp(path)
    c.column.render(c.client, c.snapshot)
    assert "Matches the latest upload" in c.root.toolTip(3)
    path.write_bytes(b"new saved edit with changed size")
    c.column.render(c.client, c.snapshot)
    assert "Matches the latest upload" not in c.root.toolTip(
        3
    ) and "Changes: None" not in c.root.toolTip(3)
    assert "Snapshot unknown" in c.root.text(3)


def test_stale_qt_hover_never_claims_checkout_or_current_copy(case):
    c = case
    c.document.dirty = True
    c.column.render(c.client, c.snapshot, "Private raw transport error")
    assert c.root.text(3) == "Stale status"
    assert "unconfirmed" in c.root.toolTip(3) and "Unsaved edits" in c.root.toolTip(3)
    assert "Checkout: Yours" not in c.root.toolTip(3) and "Matches" not in c.root.toolTip(3)
    assert "Private raw transport" not in c.root.toolTip(3)


def frame_fixture(c):
    metadata = c.document.getObject("ForgePDM_Metadata")
    mid, rid, item = str(uuid4()), str(uuid4()), str(uuid4())
    beam = NS(
        Name="Beam",
        Label="FrameForge profile",
        TypeId="Part::FeaturePython",
        Document=c.document,
        PropertiesList=[],
        InList=[],
        isDerivedFrom=lambda _: True,
    )
    repeat = NS(
        Name="Repeat",
        Label="Repeated profile",
        TypeId="App::Link",
        Document=c.document,
        LinkedObject=beam,
        PropertiesList=[],
    )
    group = NS(
        Name="Assembly",
        Label="Assembly",
        TypeId="Assembly::AssemblyObject",
        Document=c.document,
        Group=[beam, repeat],
    )
    beam.InList = [group]
    occurrences = []
    for obj in (beam, repeat):
        oid = str(uuid4())
        obj.PDMFrameIdentity = json.dumps(dict(format=1, member_id=mid, occurrence_id=oid))
        occurrences.append(dict(object_name=obj.Name, occurrence_id=oid))
    metadata.PDMFrameManifest = json.dumps(
        dict(
            format=1,
            adapter="0.2.1",
            revision_id=metadata.RevisionId,
            members=[
                dict(
                    member_id=mid,
                    item_id=item,
                    item_number="P000018",
                    revision_label="B",
                    target_revision_id=rid,
                    target_dataset_id="member-dataset",
                    target_file_id="member-file",
                    description="Tube <40> & steel",
                    occurrences=occurrences,
                )
            ],
        )
    )
    c.document.Objects = [group, beam, repeat]
    c.document.getObject = lambda name: (
        metadata
        if name == "ForgePDM_Metadata"
        else next((o for o in c.document.Objects if o.Name == name), None)
    )
    parent = QtWidgets.QTreeWidgetItem(c.root, [group.Label, "", group.Name])
    children = [
        QtWidgets.QTreeWidgetItem(parent, [obj.Label, "", obj.Name]) for obj in (beam, repeat)
    ]
    c.snapshot["remote"][rid] = dict(
        c.snapshot["remote"][metadata.RevisionId],
        item_id=item,
        item_number="P000018",
        revision_label="B",
        localized_description=dict(original_text="Tube <40> & steel", text="Tubo <40> & aço"),
    )
    return beam, repeat, children


def test_grouped_frame_tree_rows_show_part_number_and_localized_description_without_cad_writes(
    case,
):
    c = case
    beam, repeat, children = frame_fixture(c)
    c.client.description_language = c.snapshot["language"] = "pt-BR"
    c.column.render(c.client, c.snapshot)
    assert [item.text(0) for item in children] == ["P000018-B|1", "P000018-B|2"]
    assert all(item.text(4) == "Tubo <40> & aço" for item in children)
    assert all("Tubo &lt;40&gt; &amp; aço" in item.toolTip(4) for item in children)
    assert (beam.Label, repeat.Label, c.document.dirty) == (
        "FrameForge profile",
        "Repeated profile",
        False,
    )
    c.column.clear()
    assert [item.text(0) for item in children] == [beam.Label, repeat.Label]


def test_frame_tree_projection_does_not_keep_stale_identity_or_overwrite_native_label_edits(case):
    c = case
    beam, repeat, children = frame_fixture(c)
    c.column.render(c.client, c.snapshot)
    # Native CAD notification replaces the visible label while projected.
    children[0].setText(0, "Changed in FrameForge")
    c.column.render(c.client, c.snapshot)
    beam.PDMFrameIdentity = ""
    c.column.render(c.client, c.snapshot)
    assert children[0].text(0) == "Changed in FrameForge"
    assert children[1].text(0) == "P000018-B|1"
    c.column.clear()
    assert children[1].text(0) == repeat.Label
