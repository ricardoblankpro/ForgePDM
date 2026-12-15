"""Atomic metadata publication for a fenced, replayable native check-in."""

import hashlib
import json
import re
from contextlib import ExitStack
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile

from forgepdm.application import automatic_bom, native_baseline
from forgepdm.application import revisions as revision_clock
from forgepdm.application.bom import BOMService
from forgepdm.application.datasets import _media_type, _safe_filename
from forgepdm.application.descriptions import persist_native_description, read_native_description
from forgepdm.application.drawings import (
    MAX_BUNDLE_BYTES,
    DrawingService,
    LimitedReader,
)
from forgepdm.application.manifests import REFERENCE_FIELDS, ManifestService
from forgepdm.application.material_evidence import persist_material_evidence, read_material_evidence
from forgepdm.application.native_drawing_metadata import require_automatic_pages
from forgepdm.application.physical_materials import persist_mass, read_native_mass
from forgepdm.application.standard_parts import persist_occurrences, read_occurrences
from forgepdm.domain.entities import Conflict, Forbidden, NotFound


class CheckInService:
    def __init__(self, database, storage, authorization, revisions):
        self.database = database
        self.storage = storage
        self.authorization = authorization
        self.revisions = revisions

    def _existing(self, connection, user, operation_id, fingerprint):
        row = connection.execute(
            "SELECT fingerprint, result_json FROM checkin_operations WHERE actor_id=? AND operation_id=?",
            (user.id, operation_id),
        ).fetchone()
        if row is None:
            return None
        if row["fingerprint"] != fingerprint:
            raise Conflict(
                "check-in operation ID was already used with different content or intent"
            )
        return json.loads(row["result_json"])

    def _fence(self, connection, user, revision_id, checkout_id, checkout_version):
        actor = connection.execute("SELECT enabled FROM users WHERE id=?", (user.id,)).fetchone()
        if actor is None or not actor["enabled"]:
            raise Forbidden("an enabled user is required")
        self.authorization.require_edit_revision(user, revision_id, connection)
        checkout = self.revisions.require_checkout_owner(user, revision_id, connection)
        if checkout.id != checkout_id or checkout.version != checkout_version:
            raise Conflict("checkout changed; the original check-in lease is no longer valid")
        return checkout

    def status(self, user, revision_id, operation_id):
        operation_id = str(UUID(operation_id))
        with self.database.connection() as connection:
            self.authorization.require_read_revision(user, revision_id, connection)
            row = connection.execute(
                "SELECT result_json FROM checkin_operations WHERE actor_id=? AND operation_id=? AND revision_id=?",
                (user.id, operation_id, revision_id),
            ).fetchone()
        if row is None:
            raise NotFound("check-in operation not found")
        return json.loads(row["result_json"])

    def check_in(
        self,
        *,
        user,
        revision_id,
        operation_id,
        expected_checkout_id,
        expected_checkout_version,
        content_hash,
        byte_size,
        filename,
        media_type,
        source,
        change_note="",
        references=None,
        keep_checkout=False,
        drawing_pages=None,
        drawing_source=None,
        expected_baseline=None,
        bom_candidate=None,
        frame_bom_members=(),
    ):
        operation_id = str(UUID(operation_id))
        revision_id = str(UUID(revision_id))
        checkout_id = str(UUID(expected_checkout_id))
        if type(expected_checkout_version) is not int or expected_checkout_version < 1:
            raise ValueError("checkout version must be a positive integer")
        if type(byte_size) is not int or byte_size <= 0:
            raise ValueError("byte size must be positive")
        if re.fullmatch(r"[0-9a-f]{64}", content_hash) is None:
            raise ValueError("invalid SHA-256 content hash")
        filename, media_type = _safe_filename(filename), _media_type(media_type)
        change_note = change_note.strip()
        if len(change_note) > 2000:
            raise ValueError("check-in note must contain at most 2000 characters")
        references = ManifestService._references([] if references is None else references)
        intent = {
            "revision_id": revision_id,
            "checkout_id": checkout_id,
            "checkout_version": expected_checkout_version,
            "content_hash": content_hash,
            "byte_size": byte_size,
            "filename": filename,
            "media_type": media_type,
            "change_note": change_note,
        }
        if expected_baseline is not None:
            intent["expected_baseline"] = native_baseline.normalize(expected_baseline)
        if bom_candidate is not None:
            intent["automatic_bom"] = bom_candidate
        if references:
            intent["references"] = references
        if keep_checkout:
            intent["keep_checkout"] = True
        if drawing_pages is not None:
            drawing_pages = DrawingService.normalize_pages(drawing_pages)
            if drawing_source is None:
                raise ValueError("drawing PDF bytes are required")
            intent["drawing_pages"] = drawing_pages
        fingerprint = hashlib.sha256(
            json.dumps(intent, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        # Preflight avoids staging for invalid requests. The final gate is authoritative.
        with self.database.connection() as connection:
            self.authorization.require_read_revision(user, revision_id, connection)
            existing = self._existing(connection, user, operation_id, fingerprint)
            if existing is None:
                self._fence(connection, user, revision_id, checkout_id, expected_checkout_version)
        with ExitStack() as stack:
            drawing_service = DrawingService(
                self.database, self.storage, self.authorization, self.revisions
            )
            assets = (
                stack.enter_context(drawing_service.stage_pages(drawing_source, drawing_pages))
                if drawing_pages is not None
                else None
            )
            staged = self.storage.stage(source)
            if (staged.content_hash, staged.byte_size) != (content_hash, byte_size):
                staged.path.unlink(missing_ok=True)
                raise ValueError("uploaded bytes differ from the declared hash or size")
            try:
                require_automatic_pages(staged.path, drawing_pages)
                part_mass = read_native_mass(staged.path)
                simple_description = read_native_description(staged.path)
                material_evidence = (
                    read_material_evidence(staged.path) if simple_description is None else None
                )
                occurrences = read_occurrences(staged.path)
            except BaseException:
                staged.path.unlink(missing_ok=True)
                raise
            storage_key = self.storage.promote(staged)
            self.storage.verify(storage_key, content_hash, byte_size)
            with self.database.transaction() as connection:
                self.authorization.require_read_revision(user, revision_id, connection)
                existing = self._existing(connection, user, operation_id, fingerprint)
                if existing is not None:
                    return existing
                checkout = self._fence(
                    connection, user, revision_id, checkout_id, expected_checkout_version
                )
                native_baseline.require(connection, revision_id, expected_baseline)
                ManifestService.validate_targets(connection, user, self.authorization, references)
                now = revision_clock._now()
                timestamp = now.isoformat()
                dataset_id, file_id = str(uuid4()), str(uuid4())
                connection.execute(
                    "INSERT INTO files(id,content_hash,byte_size,media_type,original_filename,storage_key,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        file_id,
                        content_hash,
                        byte_size,
                        media_type,
                        filename,
                        storage_key,
                        user.id,
                        timestamp,
                    ),
                )
                connection.execute(
                    "INSERT INTO datasets(id,revision_id,dataset_type,name,created_by,created_at) VALUES (?,?,'native_cad','Native CAD',?,?)",
                    (dataset_id, revision_id, user.id, timestamp),
                )
                persist_occurrences(connection, self.authorization, user, dataset_id, occurrences)
                if simple_description is None:
                    persist_material_evidence(
                        connection,
                        self.database,
                        self.authorization,
                        self.revisions,
                        user,
                        revision_id,
                        dataset_id,
                        material_evidence,
                    )
                persist_native_description(
                    connection,
                    self.database,
                    self.authorization,
                    self.revisions,
                    user,
                    revision_id,
                    dataset_id,
                    simple_description,
                )
                persist_mass(connection, revision_id, dataset_id, part_mass)
                connection.execute(
                    "INSERT INTO dataset_files(dataset_id,file_id,position) VALUES (?,?,0)",
                    (dataset_id, file_id),
                )
                connection.execute(
                    "INSERT INTO dataset_manifests(dataset_id,source_file_id,profile,created_by,created_at) VALUES (?,?,?,?,?)",
                    (
                        dataset_id,
                        file_id,
                        "freecad-fasteners-v1"
                        if any(r["property_name"] == "BaseObject" for r in references)
                        else "freecad-app-link-v1",
                        user.id,
                        timestamp,
                    ),
                )
                for reference in references:
                    connection.execute(
                        "INSERT INTO dataset_references(id,dataset_id,object_name,property_name,"
                        "target_revision_id,target_dataset_id,target_file_id,target_object_name,target_subelement) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            str(uuid4()),
                            dataset_id,
                            *(reference[field] for field in REFERENCE_FIELDS),
                            reference.get("target_subelement"),
                        ),
                    )
                connection.execute(
                    "UPDATE item_revisions SET change_note=CASE WHEN ?='' THEN change_note ELSE ? END, modified_at=? WHERE id=?",
                    (change_note, change_note, timestamp, revision_id),
                )
                drawing_result = None
                if assets is not None:
                    drawing_intent = dict(
                        operation_id=operation_id,
                        source_dataset_id=dataset_id,
                        source_file_id=file_id,
                        source_content_hash=content_hash,
                        expected_checkout_id=checkout.id,
                        expected_checkout_version=checkout.version,
                        pages=drawing_pages,
                    )
                    # The native source and its PDFs share this fenced transaction.
                    drawing_service._gate(connection, user, revision_id, drawing_intent)
                    drawing_result = drawing_service.record(
                        connection, user, revision_id, drawing_intent, *assets, now
                    )
                bom_result = automatic_bom.publish(
                    BOMService(self.database, self.authorization, self.revisions),
                    connection,
                    user,
                    revision_id,
                    dataset_id,
                    references,
                    bom_candidate,
                    frame_bom_members,
                )
                if not keep_checkout:
                    connection.execute(
                        "UPDATE checkouts SET released_at=?,release_reason='checked in',version=version+1 WHERE id=?",
                        (timestamp, checkout.id),
                    )
                for event, entity, identifier, details in [
                    (
                        "dataset.file_attached",
                        "ItemRevision",
                        revision_id,
                        {
                            "dataset_id": dataset_id,
                            "file_id": file_id,
                            "content_hash": content_hash,
                            "byte_size": byte_size,
                        },
                    ),
                    (
                        "dataset.manifest_attached",
                        "Dataset",
                        dataset_id,
                        {"source_file_id": file_id, "references": len(references)},
                    ),
                    (
                        "revision.uploaded" if keep_checkout else "revision.checked_in",
                        "ItemRevision",
                        revision_id,
                        {
                            "change_note": change_note,
                            "operation_id": operation_id,
                            "checkout_id": checkout.id,
                            "checkout_version": checkout.version,
                        },
                    ),
                ]:
                    self.revisions._audit(
                        connection, user.id, event, entity, identifier, now, details
                    )
                result = {
                    "operation_id": operation_id,
                    "revision_id": revision_id,
                    "status": "completed",
                    "checkout_id": checkout.id,
                    "checkout_version": checkout.version,
                    "dataset": {
                        "id": dataset_id,
                        "revision_id": revision_id,
                        "dataset_type": "native_cad",
                        "name": "Native CAD",
                        "created_by": user.id,
                        "created_at": timestamp,
                        "files": [
                            {
                                "id": file_id,
                                "original_filename": filename,
                                "media_type": media_type,
                                "content_hash": content_hash,
                                "byte_size": byte_size,
                                "download_url": f"/api/v1/files/{file_id}",
                            }
                        ],
                    },
                }
                if bom_result is not None:
                    result["automatic_bom"] = bom_result
                if drawing_result is not None:
                    result["drawings"] = drawing_result
                connection.execute(
                    "INSERT INTO checkin_operations(actor_id,operation_id,revision_id,fingerprint,result_json,created_at) VALUES (?,?,?,?,?,?)",
                    (
                        user.id,
                        operation_id,
                        revision_id,
                        fingerprint,
                        json.dumps(result, sort_keys=True),
                        timestamp,
                    ),
                )
                return result

    def check_in_bundle(self, *, bundle_source, drawing_pages, **intent):
        """Accept a frozen native file plus PDF archive with no partial metadata."""
        pages = DrawingService.normalize_pages(drawing_pages)
        bundle = self.storage.stage(bundle_source)
        try:
            with ZipFile(bundle.path) as archive:
                infos = archive.infolist()
                if [info.filename for info in infos] != ["model.FCStd", "drawings.zip"]:
                    raise ValueError(
                        "native/drawing bundle must contain model.FCStd and drawings.zip"
                    )
                if (
                    infos[0].file_size != intent["byte_size"]
                    or infos[1].file_size > MAX_BUNDLE_BYTES + 65536
                ):
                    raise ValueError("native/drawing bundle member size differs from its intent")
                with archive.open(infos[0]) as native, archive.open(infos[1]) as pdfs:
                    return self.check_in(
                        source=LimitedReader(native, intent["byte_size"]),
                        drawing_pages=pages,
                        drawing_source=pdfs,
                        **intent,
                    )
        except (BadZipFile, RuntimeError) as error:
            raise ValueError("native/drawing bundle is unreadable") from error
        finally:
            bundle.path.unlink(missing_ok=True)
