"""Automatic CAD/PDF source freezing, durable recovery and command routing."""

import hashlib
import io
from pathlib import Path
from types import SimpleNamespace as NS
from zipfile import ZipFile

import pytest
from test_part_checkin import Client, case, journal, native

from freecad.forgepdm import automatic_drawings as automatic, part_checkin, workspace as ws
from freecad.forgepdm.api import ForgePDMClient, ForgePDMError

pytest_plugins = ("test_document_save",)

PDF = b"%PDF-1.4\nfixture\n%%EOF\n"


def rendered(tmp_path, path):
    directory = tmp_path / "pdfs"
    directory.mkdir()
    (directory / "page_0001.pdf").write_bytes(PDF)
    return dict(
        source_hash=ws.digest(path)[0],
        references=[],
        directory=str(directory),
        pages=[
            dict(
                page_name="Page",
                page_label="Drawing",
                filename="part.pdf",
                content_hash=hashlib.sha256(PDF).hexdigest(),
                byte_size=len(PDF),
            )
        ],
    )


class DrawingClient(Client):
    def upload_part_checkin(self, path, operation):
        bundle = Path(path).with_name(automatic.BUNDLE)
        assert ws.digest(bundle)[0] == operation["drawing_bundle_hash"]
        with ZipFile(bundle) as archive:
            assert archive.read("model.FCStd") == Path(path).read_bytes()
            with ZipFile(io.BytesIO(archive.read("drawings.zip"))) as pdfs:
                assert pdfs.read("page_0001.pdf") == PDF
        lost, self.lose_response = self.lose_response, False
        lease = self.checkout
        result = super().upload_part_checkin(path, operation)
        result["drawings"] = dict(
            operation_id=operation["operation_id"],
            revision_id=operation["revision_id"],
            source_dataset_id=result["dataset"]["id"],
            source_file_id=result["dataset"]["files"][0]["id"],
            source_content_hash=operation["content_hash"],
            pages=operation["drawing_pages"],
        )
        if operation.get("keep_checkout"):
            self.checkout = lease
        if lost:
            raise ForgePDMError("lost combined response", code="connection_failed")
        return result


def setup(tmp_path):
    original, path, args = case(tmp_path)
    client = DrawingClient(original.actor)
    return client, path, (client, *args[1:]), rendered(tmp_path, path)


@pytest.mark.parametrize("keep", [False, True])
def test_cad_and_pdf_bundle_recovery_preserves_original_bytes_after_local_edits(tmp_path, keep):
    client, path, args, pdfs = setup(tmp_path)
    client.lose_response = True
    with pytest.raises(ForgePDMError):
        part_checkin.checkin(*args, drawings=pdfs, keep_checkout=keep)
    operation = journal(path)
    path.write_bytes(native('<Note value="new local edit"/>'))
    # No rerender, no second upload, even when the original render source is gone.
    (Path(pdfs["directory"]) / "page_0001.pdf").unlink()
    result = part_checkin.resume(*args, keep_checkout=keep)
    assert (
        result["local_changes_remain"]
        and result["drawings"]["source_content_hash"] == operation["content_hash"]
    )
    assert len(client.sent) == 1 and journal(path)["state"] == "acknowledged"
    assert (client.checkout is not None) == keep
    assert ws.binding(path, client.base_url)["entry"]["working_hash"] == operation["content_hash"]


@pytest.mark.parametrize("fault", ["source", "pin", "pdf"])
def test_changes_after_rendering_stop_before_any_native_publication(tmp_path, fault):
    client, path, args, pdfs = setup(tmp_path)
    if fault == "source":
        path.write_bytes(native('<Note value="changed source"/>'))
    elif fault == "pin":
        pdfs["references"] = [{"object_name": "different"}]
    else:
        (Path(pdfs["directory"]) / "page_0001.pdf").write_bytes(b"changed")
    with pytest.raises(ws.WorkspaceError):
        part_checkin.checkin(*args, drawings=pdfs)
    assert not client.sent and client.checkout
    assert not (path.parent / part_checkin.JOURNAL).exists()


def test_corrupt_pending_bundle_is_not_replaced_and_wrong_command_cannot_resume(tmp_path):
    client, path, args, pdfs = setup(tmp_path)
    client.upload_part_checkin = lambda *args: (_ for _ in ()).throw(OSError("offline"))
    with pytest.raises(OSError):
        part_checkin.checkin(*args, drawings=pdfs, keep_checkout=True)
    with pytest.raises(ws.WorkspaceError, match="original command"):
        part_checkin.resume(*args, keep_checkout=False)
    bundle = (tmp_path / journal(path)["snapshot_path"]).with_name(automatic.BUNDLE)
    bundle.chmod(0o600)
    bundle.write_bytes(b"corrupt")
    with pytest.raises(ws.WorkspaceError, match="bundle changed"):
        part_checkin.resume(*args, keep_checkout=True)
    assert not client.sent


def test_inconsistent_server_pdf_result_is_not_acknowledged(tmp_path):
    client, path, args, pdfs = setup(tmp_path)
    send = client.upload_part_checkin

    def wrong(*args):
        result = send(*args)
        result["drawings"]["source_file_id"] = "wrong"
        return result

    client.upload_part_checkin = wrong
    with pytest.raises(ws.WorkspaceError, match="Published PDFs differ"):
        part_checkin.checkin(*args, drawings=pdfs)
    assert journal(path)["state"] == "prepared"
    assert ws.binding(path, client.base_url, False)["entry"].get("dataset_id") is None


@pytest.mark.parametrize("keep", [False, True])
def test_combined_transport_uses_new_endpoint_without_legacy_fallback(tmp_path, keep):
    client = ForgePDMClient("http://example.test")
    calls = []
    client._multipart_file = lambda *a: calls.append(a) or {}
    operation = dict(
        operation_id="op",
        revision_id="rev",
        expected_checkout_id="lease",
        expected_checkout_version=1,
        content_hash="a" * 64,
        byte_size=10,
        drawing_pages=[{"page_name": "Page"}],
        keep_checkout=keep,
    )
    client.upload_part_checkin(str(tmp_path / "model.FCStd"), operation)
    endpoint, path, fields = calls[0]
    assert endpoint.endswith("/" + ("save" if keep else "checkin") + "-native-with-drawings")
    assert Path(path).name == automatic.BUNDLE
    assert "drawing_pages_json" in dict(fields)


@pytest.mark.parametrize("enabled,pages", [(False, True), (True, False)])
def test_disabled_or_pageless_documents_skip_automatic_rendering(
    commands, monkeypatch, enabled, pages
):
    document = NS(getObject=lambda _: NS(AutomaticDrawingPDFs=enabled), Objects=[])
    monkeypatch.setattr(
        commands, "_require_metadata", lambda _: NS(ItemNumber="P1", RevisionLabel="A")
    )
    if not pages:
        document.Objects = []
    workflow = commands._prepare_automatic_drawings(NS(), document, [])
    with pytest.raises(StopIteration) as result:
        next(workflow)
    assert result.value.value is None


def test_automatic_export_failure_stops_before_any_transfer(commands, monkeypatch, tmp_path):
    from freecad.forgepdm import drawing_export

    path = tmp_path / "model.FCStd"
    path.write_bytes(b"CAD")
    metadata = NS(
        RevisionId="revision", ItemNumber="P1", RevisionLabel="A", AutomaticDrawingPDFs=True
    )
    document = NS(
        Name="doc",
        FileName=str(path),
        getObject=lambda _: metadata,
        Objects=[NS(Name="Page", Label="Drawing", isDerivedFrom=lambda _: True)],
    )
    monkeypatch.setattr(commands, "_require_metadata", lambda _: metadata)
    monkeypatch.setattr(commands, "_guard_document", lambda *a: document)
    monkeypatch.setattr(commands.cad, "document_modified", lambda _: False)
    monkeypatch.setattr(commands.cad, "capture", lambda _: [])
    monkeypatch.setattr(commands.cad, "capture_graph", lambda _: {})
    monkeypatch.setattr(
        automatic,
        "prepare",
        lambda *a: dict(source_hash=ws.digest(path)[0], configuration={}, directory=str(tmp_path)),
    )
    retained = []
    monkeypatch.setattr(commands.workspace, "incomplete", retained.append)

    def fail(*a):
        raise RuntimeError("broken drawing")

    monkeypatch.setattr(drawing_export, "export", fail)
    client = NS(native_drawing_capabilities=lambda: {"format": 1})
    workflow = commands._prepare_automatic_drawings(client, document, [])
    value = None
    with pytest.raises(RuntimeError, match="broken drawing"):
        while True:
            request = workflow.send(value)
            value = request.function(*request.args, **request.kwargs)
    assert retained == [{}]


def test_graph_recovers_combined_step_without_rerendering_or_losing_original_pins(tmp_path):
    from freecad.forgepdm import managed_session

    client, path, args, pdfs = setup(tmp_path)
    identity = dict(item_id=args[3], revision_id=args[2], item_number="A1", revision_label="A")
    value = ws.binding(path, client.base_url, False)
    value["entry"].update(identity)
    ws._atomic_json(value["directory"] / ws.MANIFEST, value["ledger"])
    nodes = {str(path): dict(identity=identity, references=[], standard_occurrences=[])}
    plan = managed_session.prepare_publication(client, nodes, str(path), args[-1], True)
    staged = managed_session.stage_publication(client, plan, str(path))
    pdfs["source_hash"] = ws.digest(staged)[0]
    client.lose_response = True
    with pytest.raises(ForgePDMError):
        managed_session.publish_step(client, plan, str(path), [], drawings=pdfs)
    (Path(pdfs["directory"]) / "page_0001.pdf").unlink()
    result = managed_session.recover_step(client, plan, str(path))
    assert result["drawings"]["source_content_hash"] == pdfs["source_hash"]
    assert len(client.sent) == 1 and plan["steps"][str(path)]["state"] == "published"
    assert client.checkout is None


def test_manual_publication_and_native_recovery_dispatch_keep_their_distinct_contracts(monkeypatch):
    from freecad.forgepdm import drawing_publication

    client = ForgePDMClient("http://example.test")
    calls = []
    monkeypatch.setattr(
        drawing_publication, "resume", lambda *a: calls.append(("manual", a)) or None
    )
    monkeypatch.setattr(
        part_checkin, "resume", lambda *a, **kw: calls.append(("native", kw)) or None
    )
    client.resume_drawings("path", "revision", "item", "actor")
    client.resume_part_checkin("path", "revision", "item", "actor")
    client.resume_native_save("path", "revision", "item", "actor")
    assert calls[0] == ("manual", (client, "path", "revision", "item", "actor"))
    assert calls[1:] == [("native", {"keep_checkout": False}), ("native", {"keep_checkout": True})]


def test_combined_pending_journal_uses_new_format_to_block_older_clients(tmp_path):
    client, path, args, pdfs = setup(tmp_path)
    client.upload_part_checkin = lambda *a: (_ for _ in ()).throw(OSError("offline"))
    with pytest.raises(OSError):
        part_checkin.checkin(*args, drawings=pdfs)
    pending = journal(path)
    assert pending["format"] == 2
    pending["format"] = 1
    ws._atomic_json(path.parent / part_checkin.JOURNAL, pending)
    with pytest.raises(ws.WorkspaceError, match="format-2"):
        part_checkin.resume(*args)
    assert not client.sent
