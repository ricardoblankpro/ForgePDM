"""Frozen local rendering inputs and CAD/PDF bundles; no GUI or HTTP mutations."""

import os
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

from . import managed_session, workspace as ws

PROPERTY = "AutomaticDrawingPDFs"
BUNDLE = "native-drawings.zip"
MAX_PDF_BYTES = 25 * 1024**2
MAX_TOTAL_BYTES = 100 * 1024**2


def enabled(document):
    metadata = document.getObject("ForgePDM_Metadata")
    return bool(metadata is not None and getattr(metadata, PROPERTY, False))


def page_records(document, metadata):
    pages = [
        dict(
            page_name=o.Name,
            page_label=o.Label,
            filename="{}-{}-{}.pdf".format(metadata.ItemNumber, metadata.RevisionLabel, o.Name),
        )
        for o in document.Objects
        if o.isDerivedFrom("TechDraw::DrawPage")
    ]
    if len(pages) > 32:
        raise ws.WorkspaceError("Automatic PDF publication supports at most 32 pages")
    return pages


def serialized(references):
    return sorted(
        [{k: v for k, v in r.items() if k != "target_path"} for r in references],
        key=lambda r: (r["object_name"], r["property_name"]),
    )


def prepare(client, path, nodes):
    before = ws.digest(path)[0]
    # Every rendered dependency must correspond to an uploaded pin, not newer
    # local geometry. The root itself is the new snapshot being published.
    for node in nodes.values():
        ws.bind_references(client, node["references"])
    references = serialized(ws.bind_references(client, nodes[path]["references"]))
    configuration = managed_session.freeze(client.base_url, nodes, path)
    for entry in configuration["ledger"]["documents"]:
        # Render the descriptions actually saved in the source files. Retrieval
        # may project newer server text, which is inappropriate before upload.
        entry.pop("description_record", None)
    ws._atomic_json(Path(configuration["directory"]) / ws.MANIFEST, configuration["ledger"])
    if ws.digest(path)[0] != before:
        raise ws.WorkspaceError("The source changed while preparing automatic drawing PDFs")
    directory = Path(configuration["directory"]) / "automatic-pdfs"
    directory.mkdir(mode=0o700)
    return dict(
        source_hash=before,
        references=references,
        configuration=configuration,
        directory=str(directory),
    )


def finish(client, plan, pages):
    descriptors = []
    for i, page in enumerate(pages, 1):
        pdf = Path(plan["directory"]) / "page_{:04d}.pdf".format(i)
        digest, size = ws.digest(pdf, client._checkpoint)
        if not 0 < size <= MAX_PDF_BYTES:
            raise ws.WorkspaceError("Each drawing PDF must be between 1 byte and 25 MiB")
        with pdf.open("rb") as stream:
            head = stream.read(5)
            stream.seek(max(0, size - 1024))
            if head != b"%PDF-" or b"%%EOF" not in stream.read():
                raise ws.WorkspaceError("FreeCAD produced an incomplete drawing PDF")
        descriptors.append(dict(page, content_hash=digest, byte_size=size))
        pdf.chmod(0o400)
    if (
        not 1 <= len(descriptors) <= 32
        or sum(p["byte_size"] for p in descriptors) > MAX_TOTAL_BYTES
    ):
        raise ws.WorkspaceError("Automatic drawing PDFs exceed the page/size limits")
    ws.finish(client, plan["configuration"])
    return dict(
        source_hash=plan["source_hash"],
        references=plan["references"],
        directory=plan["directory"],
        pages=descriptors,
    )


def freeze_bundle(saved, drawings, references, checkpoint):
    if drawings["source_hash"] != saved["content_hash"] or drawings["references"] != serialized(
        references
    ):
        raise ws.WorkspaceError(
            "CAD source or exact dependency pins changed after PDF rendering; retry"
        )
    directory = Path(saved["directory"])
    pdf_archive = directory / "drawing-pages.zip"
    destination = directory / BUNDLE
    try:
        with ZipFile(pdf_archive, "x", compression=ZIP_STORED) as archive:
            for i, page in enumerate(drawings["pages"], 1):
                checkpoint()
                filename = "page_{:04d}.pdf".format(i)
                source = ws._safe_path(Path(drawings["directory"]), filename)
                before = ws.digest(source, checkpoint)
                if before != (page["content_hash"], page["byte_size"]):
                    raise ws.WorkspaceError(
                        "A rendered PDF changed before publication; no CAD was uploaded"
                    )
                archive.write(source, filename)
                if ws.digest(source, checkpoint) != before:
                    raise ws.WorkspaceError("A rendered PDF changed while freezing publication")
        with ZipFile(destination, "x", compression=ZIP_STORED) as archive:
            archive.write(saved["path"], "model.FCStd")
            archive.write(pdf_archive, "drawings.zip")
        with destination.open("rb") as stream:
            os.fsync(stream.fileno())
        destination.chmod(0o400)
        return dict(
            drawing_pages=drawings["pages"],
            drawing_bundle_hash=ws.digest(destination, checkpoint)[0],
        )
    finally:
        pdf_archive.unlink(missing_ok=True)


def initialize_new(document):
    """Only new-item registration calls this; never retrieval or revision copies."""
    from . import settings

    metadata = document.getObject("ForgePDM_Metadata")
    if metadata is not None and not hasattr(metadata, PROPERTY):
        metadata.addProperty("App::PropertyBool", PROPERTY, "ForgePDM")
        setattr(metadata, PROPERTY, settings.automatic_pdf_default())
        metadata.setEditorMode(PROPERTY, 1)
