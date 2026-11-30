"""Installed native hover checks with disposable CAD and fixture status transport."""


def run(App, Gui, directory):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timedelta, timezone
    from hashlib import sha256
    import json
    import os
    from pathlib import Path
    from uuid import uuid4

    from freecad.forgepdm import __version__, cad, commands, pdm_status, tree_status, workspace
    from freecad.forgepdm.session import Session
    from freecad.forgepdm.ui import QtCore, QtGui, QtWidgets

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-status-hover-qa")
    assert Path(os.environ["FREECAD_USER_HOME"]).is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    assert Path(tree_status.__file__).is_relative_to(case / "addon")
    checks, documents, remote = [], [], {}
    server = "http://fixture.invalid"
    description = "Descrição <img src=private> & proteção\n" + "Complete description " * 40
    now = datetime.now(timezone.utc)

    class Client:
        base_url = server
        description_language = None

        def _checkpoint(self):
            pass

        def revision_status(self, ids):
            return {"checked_at": now.isoformat(), "items": [remote[rev] for rev in ids]}

    client = Client()
    column = tree_status.Column()

    def create(name, number):
        doc = App.newDocument(name)
        doc.Label = number + "-A"
        item, revision = str(uuid4()), str(uuid4())
        commands._set_metadata(
            doc,
            ItemId=item,
            RevisionId=revision,
            ItemNumber=number,
            RevisionLabel="A",
            ServerUrl=server,
            PDMDescriptionData=json.dumps(
                dict(
                    version=2,
                    revision_id=revision,
                    description=description,
                    expected_token="original",
                )
            ),
        )
        path = Path(workspace.prepare_working(server, case / "workspace"))
        documents.append(doc)
        remote[revision] = dict(
            available=True,
            can_edit=True,
            item_id=item,
            revision_id=revision,
            item_number=number,
            revision_label="A",
            lifecycle_state="working",
            description=description,
            description_token="original",
            checkout=None,
            newer_revision=None,
            latest_snapshot=dict(
                dataset_id=str(uuid4()), file_id=str(uuid4()), created_at=now.isoformat()
            ),
        )
        return doc, path, remote[revision]

    def save(doc, path, row):
        doc.recompute()
        doc.saveAs(str(path))
        doc.Label = row["item_number"] + "-A"
        doc.save()
        if doc.HasPendingTransaction:
            doc.commitTransaction()
        Gui.getDocument(doc.Name).Modified = False
        binding = workspace.binding(path, server, require_uploaded=False)
        binding["entry"].update(
            item_id=row["item_id"],
            revision_id=row["revision_id"],
            dataset_id=row["latest_snapshot"]["dataset_id"],
            file_id=row["latest_snapshot"]["file_id"],
            working_hash=workspace.digest(path)[0],
        )
        workspace._atomic_json(binding["directory"] / workspace.MANIFEST, binding["ledger"])

    def paint(stale=None):
        Gui.updateGui()
        QtWidgets.QApplication.processEvents()
        column.render(client, snapshot, stale)

    def row_item(doc, name=""):
        for tree in column.trees:
            for i in range(tree.topLevelItemCount()):
                root = tree.topLevelItem(i)
                if root.text(0) != doc.Label:
                    continue
                if not name:
                    return tree, root
                todo = [root]
                while todo:
                    item = todo.pop()
                    if item.text(2) == name:
                        return tree, item
                    todo.extend(item.child(j) for j in range(item.childCount()))
        raise AssertionError("Native tree row missing: " + name)

    try:
        part, part_path, part_row = create("HoverPart", "P000001")
        box = part.addObject("Part::Box", "Box")
        save(part, part_path, part_row)
        parent, parent_path, parent_row = create("HoverAssembly", "A000001")
        save(parent, parent_path, parent_row)
        link = parent.addObject("App::Link", "Component")
        link.setLink(box)
        save(parent, parent_path, parent_row)
        App.setActiveDocument(parent.Name)
        Gui.updateGui()
        QtWidgets.QApplication.processEvents()
        targets, _ = tree_status.collect(client)
        with ThreadPoolExecutor(max_workers=1) as executor:
            snapshot = executor.submit(pdm_status.fetch, client, list(targets.values()), {}).result(
                timeout=10
            )
        hashes = {str(p): sha256(p.read_bytes()).hexdigest() for p in (part_path, parent_path)}
        original_state = [
            (
                d.Name,
                d.FileName,
                d.Label,
                cad.document_modified(d),
                [(o.Name, o.Label, str(getattr(o, "Placement", ""))) for o in d.Objects],
            )
            for d in documents
        ]
        paint()
        tree, root = row_item(parent)
        _, component = row_item(parent, link.Name)
        name_tooltip, description_tooltip = root.toolTip(0), root.toolTip(4)
        assert "Next: Open for Editing" in root.toolTip(3)
        assert "Matches the latest upload" in root.toolTip(3)
        checks.append("Native PDM status hover renders current-copy context from a worker snapshot")
        rich = QtGui.QTextDocument()
        rich.setHtml(root.toolTip(3))
        assert description in rich.toPlainText() and "<img" not in root.toolTip(3)
        assert "Next:" not in description_tooltip
        checks.append(
            "Full multiline description is escaped and retained; Description and label tooltips remain separate"
        )
        parent_row["checkout"] = dict(
            is_mine=True,
            display_name="Fixture Owner",
            username="fixture",
            expires_at=(now + timedelta(hours=1)).isoformat(),
        )
        parent.Label = "Unsaved native assembly label"
        paint()
        root = row_item(parent)[1]
        assert "Changes: Unsaved edits" in root.toolTip(
            3
        ) and "Next: Save your changes" in root.toolTip(3)
        parent.Label = "A000001-A"
        Gui.getDocument(parent.Name).Modified = False
        paint()
        root = row_item(parent)[1]
        assert "Unsaved edits" not in root.toolTip(3)
        checks.append(
            "Live native unsaved state overrides worker capture without persisting any edits"
        )
        part_row["latest_snapshot"] = dict(
            dataset_id=str(uuid4()), file_id=str(uuid4()), created_at=now.isoformat()
        )
        paint()
        component = row_item(parent, link.Name)[1]
        assert "Update Selected Components from Server" in component.toolTip(3)
        assert "Update from Server" in row_item(part)[1].toolTip(3)
        checks.append(
            "Repeated source context distinguishes component-update review from document-update review"
        )
        part_row.update(lifecycle_state="released", newer_revision=dict(label="B"))
        paint()
        component = row_item(parent, link.Name)[1]
        assert "Manage Component to review revision B" in component.toolTip(3)
        assert "Open revision B from ForgePDM" in row_item(part)[1].toolTip(3)
        checks.append("Successor revision and same-revision upload remain separate dimensions")
        parent_row["can_edit"] = False
        paint()
        root = row_item(parent)[1]
        assert "Access: Read-only" in root.toolTip(3) and "Next: Upload" not in root.toolTip(3)
        checks.append("Read-only access suppresses publication suggestions")
        paint("Injected offline transport")
        root = row_item(parent)[1]
        assert root.text(3) == "Stale status" and "unconfirmed" in root.toolTip(3)
        assert "Checkout: Yours" not in root.toolTip(3) and "Matches" not in root.toolTip(3)
        checks.append(
            "Offline cached remote facts cannot imply current checkout or snapshot availability"
        )
        paint()
        tree, root = row_item(parent)
        assert root.toolTip(0) == name_tooltip and root.toolTip(4) == description_tooltip
        final_state = [
            (
                d.Name,
                d.FileName,
                d.Label,
                cad.document_modified(d),
                [(o.Name, o.Label, str(getattr(o, "Placement", ""))) for o in d.Objects],
            )
            for d in documents
        ]
        (case / "state-comparison.json").write_text(
            json.dumps(dict(before=original_state, after=final_state), indent=2)
        )
        assert final_state == original_state
        assert all(
            sha256(Path(p).read_bytes()).hexdigest() == digest for p, digest in hashes.items()
        )
        assert App.ActiveDocument is parent
        checks.append(
            "Hover rendering preserves native objects, links, placements, labels, dirty flags, active document and saved bytes"
        )
        tree.grab().save(str(case / "native-tree.png"))
        report = dict(
            addon=__version__,
            freecad=App.Version()[:3],
            qt=QtCore.qVersion(),
            checks=checks,
            scope="Separate profile/process, native CAD and Qt with fixture read-only status transport; no production data or session",
        )
        (case / "native-report.json").write_text(json.dumps(report, indent=2) + "\n")
        return report
    finally:
        column.clear()
        for doc in reversed(documents):
            App.closeDocument(doc.Name)
