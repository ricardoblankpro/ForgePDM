"""Disposable native checkout recovery acceptance; no production server requests.

Call run(App, Gui) only in a separate FreeCAD process with a temporary profile.
"""


def run(App, Gui):
    from pathlib import Path

    assert Path(App.getUserAppDataDir()).resolve().is_relative_to(Path("/tmp"))
    assert not App.listDocuments()
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace as NS
    from uuid import uuid4
    import Part
    from freecad.forgepdm import commands, editing, workspace as ws, cad

    original_active = App.ActiveDocument.Name if App.ActiveDocument else None
    original_docs = {
        d.Name: (
            d.FileName,
            d.Label,
            cad.document_modified(d),
            [(o.Name, str(getattr(o, "Placement", ""))) for o in d.Objects],
        )
        for d in App.listDocuments().values()
    }
    root = Path(tempfile.mkdtemp(prefix="forgepdm-checkout-native-"))
    server = "http://checkout-native.test"
    item, rid, ds, fid = [str(uuid4()) for _ in range(4)]
    ws.prepare_working(server, root)
    directory = root / "configurations" / uuid4().hex
    directory.mkdir(parents=True)
    doc = App.newDocument("CheckoutNativeSource")
    box = doc.addObject("PartDesign::Feature", "Box")
    box.Shape = Part.makeBox(10, 20, 30)
    commands._set_metadata(
        doc, ItemId=item, RevisionId=rid, ItemNumber="P009999", RevisionLabel="A", ServerUrl=server
    )
    doc.recompute()
    source = directory / "model.FCStd"
    doc.saveAs(str(source))
    entry = dict(
        item_id=item,
        revision_id=rid,
        item_number="P009999",
        revision_label="A",
        dataset_id=ds,
        file_id=fid,
        path="model.FCStd",
        working_hash=ws.digest(source)[0],
        content_hash=ws.digest(source)[0],
        byte_size=source.stat().st_size,
        references=[],
    )
    ws._atomic_json(
        directory / ws.MANIFEST,
        dict(format=1, id=directory.name, server_url=server, state="ready", documents=[entry]),
    )
    original_bytes = source.read_bytes()
    latest = dict(dataset_id=ds, file_id=fid)
    choices = []
    authorized = []
    answer = ["Carry Changes into Working Copy"]
    lease = dict(id=str(uuid4()), version=1, expires_at="2099-01-01T00:00:00+00:00")

    class Client:
        base_url = server

        def acquire_checkout(self, _):
            return lease

        def revision_status(self, _):
            return {"items": [dict(revision_id=rid, available=True, latest_snapshot=dict(latest))]}

        def get_revision(self, _):
            return dict(
                id=rid,
                item_id=item,
                item_number="P009999",
                label="A",
                lifecycle_state="working",
                item_kind="part",
            )

        def list_datasets(self, _):
            return [
                dict(
                    id=latest["dataset_id"],
                    dataset_type="native_cad",
                    files=[
                        dict(
                            id=latest["file_id"],
                            content_hash=ws.digest(source)[0],
                            byte_size=len(original_bytes),
                        )
                    ],
                )
            ]

        def get_manifest(self, _):
            return dict(source_file_id=latest["file_id"], profile=ws.PROFILE, references=[])

        def download_file(self, _, dest, **kwargs):
            Path(dest).write_bytes(original_bytes)

        def _checkpoint(self):
            pass

        def retrieve_configuration(self, *args):
            return ws.retrieve(self, *args)

        def finish_configuration(self, config):
            return ws.finish(self, config)

        def fork_working(self, *args):
            return ws.fork_working(self.base_url, *args)

    client = Client()

    def choose(*args):
        choices.append(args)
        return answer[0]

    def run(action):
        value = None
        while True:
            try:
                req = action.send(value)
            except StopIteration as r:
                return r.value
            value = req.function(*req.args, **req.kwargs)

    c = NS(
        FreeCAD=App,
        FreeCADGui=NS(),
        Session=commands.Session,
        _require_metadata=commands._require_metadata,
        _editable=commands._editable,
        _guard_document=commands._guard_document,
        _open_editing_document=lambda client, d: d,
        _set_metadata=commands._set_metadata,
        ask_choice=choose,
        tree_observer=NS(allow_edit=lambda *args: authorized.append(args)),
    )
    results = {}
    try:
        # Carry real unsaved geometry to a new document, preserving saved source.
        box.Shape = Part.makeBox(25, 20, 30)
        doc.recompute()
        working = run(editing.prepare(c, client, doc))
        assert working.Name != doc.Name and working.getObject("Box").Shape.Volume == 15000
        assert source.read_bytes() == original_bytes and doc.getObject("Box").Shape.Volume == 15000
        assert ws.working_path(working.FileName, server)
        results["carry_native_geometry"] = True
        # Quiet renewal retains unsaved geometry and saved bytes.
        before = Path(working.FileName).read_bytes()
        working.getObject("Box").Shape = Part.makeBox(30, 20, 30)
        working.recompute()
        count = len(choices)
        assert run(editing.prepare(c, client, working)) is working
        assert len(choices) == count and Path(working.FileName).read_bytes() == before
        assert working.getObject("Box").Shape.Volume == 18000
        results["renew_without_save"] = True
        # A current modified snapshot may explicitly restart from uploaded bytes.
        answer[0] = "Start from Uploaded Snapshot"
        restarted = run(editing.prepare(c, client, doc))
        assert restarted.Name != doc.Name and restarted.getObject("Box").Shape.Volume == 6000
        assert doc.getObject("Box").Shape.Volume == 15000
        results["start_from_current_uploaded_snapshot"] = True
        # Stale local edits can only synchronize or cancel.
        latest.update(dataset_id=str(uuid4()), file_id=str(uuid4()))
        answer[0] = "Cancel"
        assert run(editing.prepare(c, client, working)) is None
        assert choices[-1][2] == ["Use Latest Server Snapshot", "Cancel"]
        assert working.getObject("Box").Shape.Volume == 18000
        results["stale_cancel_preserves_edits"] = True
        answer[0] = "Use Latest Server Snapshot"
        synced = run(editing.prepare(c, client, working))
        assert synced.Name != working.Name and synced.getObject("Box").Shape.Volume == 6000
        assert working.getObject("Box").Shape.Volume == 18000
        assert editing.baseline(ws.binding(synced.FileName, server, False)["entry"]) == latest
        results["stale_sync_exact_pin"] = True
        assert len(list((root / ".forgepdm/recovery").glob("*/model.FCStd"))) == 3
        results["recovery_copies"] = True
        # Current edits may add external managed dependencies; retain exact links on carry.
        child = App.newDocument("CheckoutNativeChild")
        child_box = child.addObject("PartDesign::Feature", "Core")
        child_box.Shape = Part.makeBox(2, 3, 4)
        child_item, child_rid, child_ds, child_fid = [str(uuid4()) for _ in range(4)]
        commands._set_metadata(
            child,
            ItemId=child_item,
            RevisionId=child_rid,
            ItemNumber="P009998",
            RevisionLabel="A",
            ServerUrl=server,
        )
        child.recompute()
        child_path = ws.prepare_working(server, root)
        child.saveAs(child_path)
        child_binding = ws.binding(child_path, server, False)
        child_binding["ledger"]["documents"] = [
            dict(
                item_id=child_item,
                revision_id=child_rid,
                dataset_id=child_ds,
                file_id=child_fid,
                path="model.FCStd",
                working_hash=ws.digest(child_path)[0],
            )
        ]
        ws._atomic_json(child_binding["directory"] / ws.MANIFEST, child_binding["ledger"])
        App.setActiveDocument(doc.Name)
        link = doc.addObject("App::Link", "External")
        link.setLink(child_box)
        doc.recompute()
        recovered = root / "linked-recovery.FCStd"
        doc.saveCopy(str(recovered))
        refs = cad.capture(doc)
        linked_path = ws.fork_current(server, doc.FileName, str(recovered), refs)
        linked = App.openDocument(linked_path)
        assert linked.External.LinkedObject.Document.FileName == child.FileName
        assert linked.External.LinkedObject.Name == child_box.Name
        assert commands._require_metadata(linked).ItemId == item
        assert source.read_bytes() == original_bytes
        results["carry_exact_external_link"] = True
    finally:
        for d in list(App.listDocuments().values()):
            if d.Name not in original_docs:
                App.closeDocument(d.Name)
        if original_active:
            App.setActiveDocument(original_active)
        after = {
            d.Name: (
                d.FileName,
                d.Label,
                cad.document_modified(d),
                [(o.Name, str(getattr(o, "Placement", ""))) for o in d.Objects],
            )
            for d in App.listDocuments().values()
        }
        results["engineering_documents_preserved"] = after == original_docs

    assert all(results.values())
    return results
