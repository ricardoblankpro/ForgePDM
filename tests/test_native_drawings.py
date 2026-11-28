"""CAD/PDF sets commit atomically and preserve their exact intent across retries."""

import hashlib
import io
import json
import sqlite3
from zipfile import ZipFile

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient
from test_atomic_checkin import DATA, intent, service
from test_drawings import PDF, bundle

from forgepdm.application.drawings import DrawingService
from forgepdm.domain.entities import Conflict


@pytest.fixture(autouse=True)
def bundle_storage_limit(backend):
    backend.storage.max_upload_bytes = 16 * 1024**2


def pages():
    return [
        dict(
            page_name="Page",
            page_label="Drawing",
            filename="drawing.pdf",
            content_hash=hashlib.sha256(PDF).hexdigest(),
            byte_size=len(PDF),
        )
    ]


def combined(native=DATA, pdfs=None, extra=False):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("model.FCStd", native)
        archive.writestr("drawings.zip", bundle([PDF] if pdfs is None else pdfs).getvalue())
        if extra:
            archive.writestr("extra", b"bad")
    stream.seek(0)
    return stream


def call(backend, args, **changes):
    kwargs = dict(args)
    kwargs.pop("source")
    kwargs.update(bundle_source=combined(), drawing_pages=pages())
    kwargs.update(changes)
    return service(backend).check_in_bundle(**kwargs)


def counts(backend):
    with backend.database.connection() as connection:
        return tuple(
            connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in [
                "files",
                "datasets",
                "dataset_manifests",
                "checkin_operations",
                "drawing_publications",
                "drawing_pages",
            ]
        )


@pytest.mark.parametrize("keep", [False, True])
def test_atomic_native_and_pdf_match_source_and_checkout_semantics(backend, keep):
    item = create_item(backend)
    args = intent(backend, item)
    result = call(backend, args, keep_checkout=keep)
    assert counts(backend) == (2, 2, 1, 1, 1, 1)
    native = result["dataset"]["files"][0]
    drawing = result["drawings"]
    assert drawing["source_dataset_id"] == result["dataset"]["id"]
    assert drawing["source_file_id"] == native["id"]
    assert drawing["source_content_hash"] == args["content_hash"]
    assert drawing["pages"][0]["content_hash"] == pages()[0]["content_hash"]
    lease = backend.revisions.current_checkout(args["user"], item.current_revision_id)
    assert (lease is not None) == keep
    if lease:
        assert (lease.id, lease.version) == (
            args["expected_checkout_id"],
            args["expected_checkout_version"],
        )
    ds = DrawingService(backend.database, backend.storage, backend.authorization, backend.revisions)
    assert not ds.list_revision(args["user"], item.current_revision_id)[0][
        "newer_snapshot_available"
    ]
    assert call(backend, args, keep_checkout=keep) == result
    assert counts(backend) == (2, 2, 1, 1, 1, 1)


@pytest.mark.parametrize(
    "fault",
    ["native", "pdf_hash", "pdf_signature", "extra", "bad_zip", "drawing_page", "operation"],
)
def test_failure_exposes_no_partial_cad_pdf_or_checkout_release(backend, fault):
    item = create_item(backend)
    args = intent(backend, item)
    kwargs = {}
    if fault == "native":
        kwargs["bundle_source"] = combined(native=b"wrong")
    elif fault == "pdf_hash":
        kwargs["bundle_source"] = combined(pdfs=[PDF.replace(b"fixture", b"changed")])
    elif fault == "pdf_signature":
        invalid = b"bad pdf"
        kwargs.update(
            bundle_source=combined(pdfs=[invalid]),
            drawing_pages=[
                dict(
                    pages()[0],
                    content_hash=hashlib.sha256(invalid).hexdigest(),
                    byte_size=len(invalid),
                )
            ],
        )
    elif fault == "extra":
        kwargs["bundle_source"] = combined(extra=True)
    elif fault == "bad_zip":
        kwargs["bundle_source"] = io.BytesIO(b"not zip")
    else:
        table = "drawing_pages" if fault == "drawing_page" else "checkin_operations"
        with backend.database.connection() as connection:
            connection.execute(
                f"CREATE TRIGGER fail_combined BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT,'injected'); END"
            )
    with pytest.raises((ValueError, sqlite3.IntegrityError)):
        call(backend, args, **kwargs)
    assert counts(backend) == (0, 0, 0, 0, 0, 0)
    lease = backend.revisions.current_checkout(args["user"], item.current_revision_id)
    assert lease.id == args["expected_checkout_id"]
    assert not list((backend.storage.root / ".staging").glob("*.part"))


def test_replay_does_not_release_a_new_checkout_and_changed_pages_conflict(backend):
    item = create_item(backend)
    args = intent(backend, item)
    original = call(backend, args)
    lease = backend.revisions.acquire_checkout(args["user"], item.current_revision_id)
    assert call(backend, args) == original
    assert backend.revisions.current_checkout(args["user"], item.current_revision_id).id == lease.id
    with pytest.raises(Conflict):
        call(backend, args, drawing_pages=[dict(pages()[0], page_label="different")])
    assert counts(backend) == (2, 2, 1, 1, 1, 1)


def test_checkout_is_rechecked_after_pdf_blob_promotion(backend, monkeypatch):
    item = create_item(backend)
    args = intent(backend, item)
    promote = backend.storage.promote
    changed = False

    def renew(blob):
        nonlocal changed
        if not changed:
            changed = True
            backend.revisions.renew_checkout(args["user"], item.current_revision_id)
        return promote(blob)

    monkeypatch.setattr(backend.storage, "promote", renew)
    with pytest.raises(Conflict):
        call(backend, args)
    assert counts(backend) == (0, 0, 0, 0, 0, 0)


@pytest.mark.parametrize("mode", ["save", "checkin"])
def test_combined_api_and_capability_contract(backend, monkeypatch, mode):
    from forgepdm.main import create_app

    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(backend.storage.root))
    item = create_item(backend)
    args = intent(backend, item)
    token = backend.auth.login("editor", TEST_PASSWORD)[0]
    headers = {"Authorization": "Bearer " + token}
    fields = {
        k: str(args[k])
        for k in [
            "operation_id",
            "expected_checkout_id",
            "expected_checkout_version",
            "content_hash",
            "byte_size",
        ]
    }
    fields["drawing_pages_json"] = json.dumps(pages())
    with TestClient(create_app(backend.database.path)) as client:
        assert client.get("/api/v1/capabilities/native-drawings", headers=headers).json()[
            "atomic_native_drawings"
        ]
        endpoint = f"/api/v1/revisions/{item.current_revision_id}/{mode}-native-with-drawings"
        first = client.post(
            endpoint,
            headers=headers,
            data=fields,
            files={"file": ("native-drawings.zip", combined().getvalue())},
        )
        assert first.status_code == 200, first.text
        assert (
            first.json()["drawings"]["source_file_id"] == first.json()["dataset"]["files"][0]["id"]
        )
        retry = client.post(
            endpoint,
            headers=headers,
            data=fields,
            files={"file": ("native-drawings.zip", combined().getvalue())},
        )
        assert retry.json() == first.json()
        assert (
            client.post(
                endpoint, data=fields, files={"file": ("x.zip", combined().getvalue())}
            ).status_code
            == 401
        )


def configured_native(enabled=True, with_pages=True):
    stream = io.BytesIO()
    objects = '<Object name="Page" type="TechDraw::DrawPage"/>' if with_pages else ""
    xml = f'''<Document><Objects>{objects}</Objects><ObjectData>
<Object name="ForgePDM_Metadata"><Properties>
<Property name="AutomaticDrawingPDFs" type="App::PropertyBool"><Bool value="{str(enabled).lower()}"/></Property>
</Properties></Object></ObjectData></Document>'''
    with ZipFile(stream, "w") as archive:
        archive.writestr("Document.xml", xml)
    return stream.getvalue()


@pytest.mark.parametrize("transport", ["checkin", "upload"])
def test_legacy_cad_only_client_cannot_omit_enabled_document_pdfs(backend, transport):
    from forgepdm.domain.entities import DatasetType

    item = create_item(backend)
    data = configured_native()
    args = intent(
        backend,
        item,
        content_hash=hashlib.sha256(data).hexdigest(),
        byte_size=len(data),
        source=io.BytesIO(data),
    )
    with pytest.raises(ValueError, match="Automatic drawing PDFs are enabled"):
        if transport == "checkin":
            service(backend).check_in(**args)
        else:
            backend.datasets.attach_file(
                user=args["user"],
                revision_id=args["revision_id"],
                dataset_type=DatasetType.NATIVE_CAD,
                dataset_name="Native CAD",
                filename="model.FCStd",
                media_type="application/octet-stream",
                source=io.BytesIO(data),
            )
    assert counts(backend) == (0, 0, 0, 0, 0, 0)
    assert backend.revisions.current_checkout(args["user"], item.current_revision_id) is not None


@pytest.mark.parametrize("enabled,with_pages", [(False, True), (True, False)])
def test_disabled_and_pageless_documents_still_allow_legacy_checkin(backend, enabled, with_pages):
    item = create_item(backend)
    data = configured_native(enabled, with_pages)
    args = intent(
        backend,
        item,
        content_hash=hashlib.sha256(data).hexdigest(),
        byte_size=len(data),
        source=io.BytesIO(data),
    )
    assert service(backend).check_in(**args)["status"] == "completed"


def test_enabled_native_all_pages_are_required_in_combined_intent(backend):
    item = create_item(backend)
    data = configured_native()
    args = intent(backend, item, content_hash=hashlib.sha256(data).hexdigest(), byte_size=len(data))
    with pytest.raises(ValueError, match="Automatic drawing PDFs are enabled"):
        call(
            backend,
            args,
            bundle_source=combined(native=data),
            drawing_pages=[dict(pages()[0], page_name="Other")],
        )
    assert counts(backend) == (0, 0, 0, 0, 0, 0)
    result = call(backend, args, bundle_source=combined(native=data))
    assert result["drawings"]["source_content_hash"] == args["content_hash"]
