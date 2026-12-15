"""Atomic FrameForge source/member publication, without a CAD runtime dependency."""

import hashlib
import json
import math
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID, uuid5
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pydantic import BaseModel, ConfigDict, Field, model_validator

from forgepdm.application.authorization import AuthorizationService
from forgepdm.application.checkins import CheckInService
from forgepdm.application.descriptions import DescriptionService
from forgepdm.application.items import ItemService
from forgepdm.application.revisions import RevisionService
from forgepdm.domain.entities import Conflict, ItemKind, NotFound


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Occurrence(Strict):
    occurrence_id: UUID
    object_name: str = Field(min_length=1, max_length=200)
    feature_name: str = Field(min_length=1, max_length=200)
    placement: list[float] = Field(min_length=16, max_length=16)


class Member(Strict):
    member_id: UUID
    occurrences: list[Occurrence] = Field(min_length=1, max_length=10000)
    description: str = Field(min_length=1, max_length=1000)
    target_revision_id: UUID | None = None
    next_revision: bool = False
    reuse: bool = False
    target_dataset_id: UUID | None = None
    target_file_id: UUID | None = None
    expected_checkout_id: UUID | None = None
    expected_checkout_version: int | None = Field(default=None, ge=1)
    expected_description_token: str | None = None
    material_revision_id: UUID | None = None
    material_token: str | None = None
    keep_material_snapshot: bool = False
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(gt=0, le=1024**3)
    volume_mm3: float = Field(gt=0, le=1e18)
    fabrication: dict


class Intent(Strict):
    expected_baseline: dict | None = None
    format: int = Field(default=1, ge=1, le=1)
    adapter: str = Field(default="0.2.1", pattern=r"^0\.2\.1$")
    operation_id: UUID
    expected_checkout_id: UUID
    expected_checkout_version: int = Field(ge=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: int = Field(gt=0, le=1024**3)
    keep_checkout: bool
    members: list[Member] = Field(min_length=1, max_length=1000)
    references: list[dict] = Field(default_factory=list, max_length=10000)
    drawing_pages: list[dict] | None = None
    project_id: UUID | None = None


class MemberV2(Member):
    acquire_checkout: bool = False
    expected_native_dataset_id: UUID | None = None


class IntentV2(Intent):
    format: int = Field(default=2, ge=2, le=2)
    members: list[MemberV2] = Field(min_length=1, max_length=1000)
    previous_operation_id: UUID | None = None


class Comparison(Strict):
    algorithm: Literal["rigid-solid-v1"]
    tolerance_mm: Literal[0.000001]
    reference_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    topology: list[int] = Field(min_length=6, max_length=6)
    difference_volumes_mm3: list[float] = Field(min_length=2, max_length=2)
    volume_tolerance_mm3: float = Field(gt=0)
    boundary_verified: Literal[True]


def rigid_matrix(value):
    if len(value) != 16 or not all(math.isfinite(v) for v in value):
        raise ValueError("invalid rigid transform")
    if any(abs(value[12 + i] - target) > 1e-10 for i, target in enumerate((0, 0, 0, 1))):
        raise ValueError("invalid homogeneous transform")
    rows = [value[i * 4 : i * 4 + 3] for i in range(3)]
    if any(
        abs(sum(a * b for a, b in zip(rows[i], rows[j])) - int(i == j)) > 1e-9
        for i in range(3)
        for j in range(3)
    ):
        raise ValueError("transform contains scaling or shear")
    a, b, c = rows
    det = (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    if abs(det - 1) > 1e-9:
        raise ValueError("transform contains reflection")


class OccurrenceV3(Occurrence):
    fabrication: dict
    alignment: list[float] = Field(min_length=16, max_length=16)
    part_transform: list[float] = Field(min_length=16, max_length=16)
    comparison: Comparison
    material_revision_id: UUID | None
    physical_material: dict | None


class Grouping(Strict):
    mode: Literal["automatic", "manual", "keep_separate"]
    representative_occurrence_id: UUID
    reason: str = Field(min_length=1, max_length=1000)


class MemberV3(MemberV2):
    occurrences: list[OccurrenceV3] = Field(min_length=1, max_length=10000)
    grouping: Grouping
    physical_material: dict | None

    @model_validator(mode="after")
    def evidence(self):
        if self.grouping.representative_occurrence_id not in {
            o.occurrence_id for o in self.occurrences
        }:
            raise ValueError("group representative is missing")
        required = {"family", "size", "geometry_hash", "finished_length_mm", "finished_volume_mm3"}
        if self.material_revision_id is None and self.physical_material is not None:
            raise ValueError("unassigned member cannot carry assigned material properties")
        for row in [self.fabrication] + [o.fabrication for o in self.occurrences]:
            if not required.issubset(row) or len(json.dumps(row, allow_nan=False)) > 32000:
                raise ValueError("invalid occurrence fabrication evidence")
            for field in ("finished_length_mm", "finished_volume_mm3"):
                if (
                    not isinstance(row[field], (int, float))
                    or not math.isfinite(row[field])
                    or row[field] <= 0
                ):
                    raise ValueError("invalid fabrication dimensions")
        limit = max(1e-9, self.volume_mm3 * 1e-9)
        if self.volume_mm3 != self.fabrication["finished_volume_mm3"]:
            raise ValueError("representative volume differs from fabrication")
        for o in self.occurrences:
            for matrix in (o.placement, o.alignment, o.part_transform):
                rigid_matrix(matrix)
            combined = [
                sum(o.placement[r * 4 + k] * o.alignment[k * 4 + c] for k in range(4))
                for r in range(4)
                for c in range(4)
            ]
            if any(abs(a - b) > 1e-6 for a, b in zip(combined, o.part_transform)):
                raise ValueError("part transform differs from placement and alignment")
            proof, row = o.comparison, o.fabrication
            if (
                proof.reference_hash != self.fabrication["geometry_hash"]
                or proof.candidate_hash != row["geometry_hash"]
                or any(row[k] != self.fabrication[k] for k in ("family", "size"))
                or abs(row["finished_length_mm"] - self.fabrication["finished_length_mm"]) > 0.001
                or o.material_revision_id != self.material_revision_id
                or o.physical_material != self.physical_material
                or proof.volume_tolerance_mm3 > limit * (1 + 1e-9)
                or any(
                    v < 0 or v > proof.volume_tolerance_mm3 for v in proof.difference_volumes_mm3
                )
                or proof.topology[0] < 1
                or any(v < 1 for v in proof.topology)
            ):
                raise ValueError("incompatible grouped occurrence evidence")
        return self


class IntentV3(IntentV2):
    format: int = Field(default=3, ge=3, le=3)
    automatic_bom: dict | None = None
    members: list[MemberV3] = Field(min_length=1, max_length=1000)


def native_dataset(connection, revision_id):
    row = connection.execute(
        "SELECT id FROM datasets WHERE revision_id=? AND dataset_type='native_cad' ORDER BY created_at DESC,rowid DESC LIMIT 1",
        (revision_id,),
    ).fetchone()
    return row[0] if row else None


class EnlistedDatabase:
    """Connection-scoped service composition. Never commits or changes shared services."""

    def __init__(self, database, connection):
        self.path = database.path
        self._connection = connection

    @contextmanager
    def connection(self):
        yield self._connection

    transaction = connection


def native_xml(path):
    with ZipFile(path) as archive:
        if (
            archive.namelist().count("Document.xml") != 1
            or archive.getinfo("Document.xml").file_size > 16 * 1024**2
        ):
            raise ValueError("invalid native source XML")
        data = archive.read("Document.xml")
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("unsupported native XML declarations")
    try:
        return ET.fromstring(data)
    except ET.ParseError as error:
        raise ValueError("invalid native XML") from error


class FramePublicationService:
    def __init__(self, database, storage, authorization, revisions):
        self.database, self.storage, self.authorization, self.revisions = (
            database,
            storage,
            authorization,
            revisions,
        )

    def status(self, user, revision_id, operation_id):
        with self.database.connection() as c:
            self.authorization.require_read_revision(user, revision_id, c)
            row = c.execute(
                "SELECT result_json FROM frame_publications WHERE actor_id=? AND revision_id=? AND operation_id=?",
                (user.id, revision_id, str(UUID(operation_id))),
            ).fetchone()
            if row is None:
                raise NotFound("frame publication not found")
            value = json.loads(row[0])
            for member in value["manifest"]["members"]:
                self.authorization.require_read_revision(user, member["target_revision_id"], c)
            return value

    def manifest(self, user, dataset_id):
        with self.database.connection() as c:
            row = c.execute(
                "SELECT d.revision_id,m.manifest_json FROM datasets d LEFT JOIN frame_member_manifests m ON m.source_dataset_id=d.id WHERE d.id=?",
                (dataset_id,),
            ).fetchone()
            if row is None:
                raise NotFound("dataset not found")
            self.authorization.require_read_revision(user, row[0], c)
            value = json.loads(row[1]) if row[1] else None
            for member in (value or {}).get("members", []):
                self.authorization.require_read_revision(user, member["target_revision_id"], c)
            return value

    def preflight(self, user, revision_id, targets):
        """Read current member fences in one request; never acquire leases."""
        if len(targets) > 1000:
            raise ValueError("too many frame members")
        with self.database.connection() as c:
            self.authorization.require_edit_revision(user, revision_id, c)
            descriptions = DescriptionService(
                EnlistedDatabase(self.database, c), self.authorization, self.revisions
            )
            rows = {}
            for target in dict.fromkeys(str(UUID(str(t))) for t in targets):
                self.authorization.require_read_revision(user, target, c)
                revision = c.execute(
                    "SELECT lifecycle_state FROM item_revisions WHERE id=?", (target,)
                ).fetchone()
                if revision is None:
                    raise NotFound("member revision not found")
                lease = c.execute(
                    "SELECT * FROM checkouts WHERE revision_id=? AND released_at IS NULL AND expires_at>?",
                    (target, datetime.now(UTC).isoformat()),
                ).fetchone()
                rows[target] = dict(
                    lifecycle_state=revision[0],
                    native_dataset_id=native_dataset(c, target),
                    description=descriptions.read_in(c, target),
                    checkout=dict(lease) if lease else None,
                )
            return rows

    def publish(self, user, revision_id, payload, bundle_source):
        revision_id = str(UUID(revision_id))
        intent = (
            ({1: Intent, 2: IntentV2, 3: IntentV3}.get(payload.get("format", 1), Intent))
            .model_validate(payload)
            .model_dump(mode="json")
        )
        if "expected_baseline" not in payload:
            intent.pop("expected_baseline", None)
        if "automatic_bom" not in payload:
            intent.pop("automatic_bom", None)
        encoded = json.dumps(intent, sort_keys=True, separators=(",", ":"), allow_nan=False)
        fingerprint = hashlib.sha256((revision_id + encoded).encode()).hexdigest()
        with self.database.connection() as c:
            self.authorization.require_read_revision(user, revision_id, c)
            old = self._existing(c, user, intent, fingerprint)
            if old:
                return old
        mids, oids, names, revisions = set(), set(), set(), set()
        for member in intent["members"]:
            if member["target_revision_id"] is None and (
                member["next_revision"] or member["reuse"]
            ):
                raise ValueError("revision actions require an existing member target")
            if any(
                any(ord(ch) < 32 or ord(ch) == 127 or ch in "/\\" for ch in o[field])
                for o in member["occurrences"]
                for field in ("object_name", "feature_name")
            ):
                raise ValueError("invalid frame occurrence name")
            if (
                member["member_id"] in mids
                or member["target_revision_id"]
                and member["target_revision_id"] in revisions
            ):
                raise ValueError(
                    "duplicate frame member or target revision; group occurrences explicitly"
                )
            mids.add(member["member_id"])
            if member["target_revision_id"]:
                revisions.add(member["target_revision_id"])
            if len(json.dumps(member["fabrication"], allow_nan=False)) > 32000:
                raise ValueError("fabrication evidence exceeds limits")
            for occurrence in member["occurrences"]:
                if occurrence["occurrence_id"] in oids or occurrence["object_name"] in names:
                    raise ValueError("duplicate frame occurrence")
                oids.add(occurrence["occurrence_id"])
                names.add(occurrence["object_name"])
        # Stage and verify every byte before acquiring a metadata write lock.
        staged = self.storage.stage(bundle_source)
        try:
            with (
                TemporaryDirectory(prefix="forgepdm-frame-") as directory,
                ZipFile(staged.path) as archive,
            ):
                expected = {"frame.FCStd": (intent["content_hash"], intent["byte_size"])}
                expected.update(
                    {
                        "members/" + m["member_id"] + ".FCStd": (m["content_hash"], m["byte_size"])
                        for m in intent["members"]
                    }
                )
                if intent["drawing_pages"] is not None:
                    expected["drawings.zip"] = (None, None)
                infos = archive.infolist()
                if (
                    len(infos) != len(expected)
                    or {i.filename for i in infos} != set(expected)
                    or sum(i.file_size for i in infos) > 1024**3
                ):
                    raise ValueError("invalid frame bundle membership or size")
                files = {}
                for index, info in enumerate(infos):
                    declared_hash, declared_size = expected[info.filename]
                    if (
                        info.is_dir()
                        or info.flag_bits & 1
                        or declared_size is not None
                        and info.file_size != declared_size
                    ):
                        raise ValueError("invalid frame bundle entry")
                    path = Path(directory) / str(index)
                    digest = hashlib.sha256()
                    with archive.open(info) as incoming, path.open("xb") as outgoing:
                        remaining = info.file_size
                        while chunk := incoming.read(min(1024**2, remaining + 1)):
                            remaining -= len(chunk)
                            if remaining < 0:
                                raise ValueError("oversized frame entry")
                            digest.update(chunk)
                            outgoing.write(chunk)
                    if remaining or declared_hash and digest.hexdigest() != declared_hash:
                        raise ValueError("frame bundle hash/size mismatch")
                    files[info.filename] = path
                source = native_xml(files["frame.FCStd"])
                objects = {o.get("name"): o for o in source.findall("./ObjectData/Object")}
                types = {o.get("name"): o.get("type") for o in source.findall("./Objects/Object")}
                metadata = objects.get("ForgePDM_Metadata")
                declared = (
                    metadata.find("./Properties/Property[@name='RevisionId']/String")
                    if metadata is not None
                    else None
                )
                if declared is None or declared.get("value") != revision_id:
                    raise Conflict("native source belongs to another master revision")
                for member in intent["members"]:
                    derived = native_xml(files["members/" + member["member_id"] + ".FCStd"])
                    geometry = derived.findall("./Objects/Object")
                    if (
                        len(geometry) != 1
                        or geometry[0].get("name") != "Member"
                        or geometry[0].get("type") != "Part::Feature"
                    ):
                        raise ValueError(
                            "derived members must contain one standalone Part::Feature named Member"
                        )
                    for prop in derived.findall("./ObjectData/Object/Properties/Property"):
                        if (
                            "Link" in prop.get("type", "")
                            and list(prop)
                            and any(node.get("name") or node.get("file") for node in prop)
                        ):
                            raise ValueError("derived member has a CAD dependency")
                    for occurrence in member["occurrences"]:
                        obj = objects.get(occurrence["object_name"])
                        feature = objects.get(occurrence["feature_name"])
                        proxy = (
                            feature.find("./Properties/Property[@name='Proxy']/Python")
                            if feature is not None
                            else None
                        )
                        version = (
                            feature.find("./Properties/Property[@name='FrameforgeVersion']/String")
                            if feature is not None
                            else None
                        )
                        supported = {
                            ("freecad.frameforge.profile", "Profile"),
                            ("freecad.frameforge.trimmed_profile", "TrimmedProfile"),
                            ("freecad.frameforge.extruded_cutout", "ExtrudedCutout"),
                        }
                        if (
                            types.get(occurrence["feature_name"]) != "Part::FeaturePython"
                            or proxy is None
                            or (proxy.get("module"), proxy.get("class")) not in supported
                            or version is None
                            or version.get("value") != "0.2.1"
                        ):
                            raise ValueError(
                                "source member is not a supported FrameForge final feature"
                            )
                        if occurrence["object_name"] != occurrence["feature_name"]:
                            link = (
                                obj.find("./Properties/Property[@name='LinkedObject']/XLink")
                                if obj is not None
                                else None
                            )
                            if (
                                types.get(occurrence["object_name"]) != "App::Link"
                                or link is None
                                or link.get("name") != occurrence["feature_name"]
                                or link.get("file")
                                or link.get("sub")
                                or link.get("count") not in (None, "0")
                            ):
                                raise ValueError(
                                    "frame occurrence is not a whole-object local member link"
                                )
                        prop = (
                            obj.find("./Properties/Property[@name='PDMFrameIdentity']/String")
                            if obj is not None
                            else None
                        )
                        identity = (
                            json.loads(prop.get("value", "null")) if prop is not None else None
                        )
                        if (
                            identity
                            != {
                                "format": 1,
                                "member_id": member["member_id"],
                                "occurrence_id": occurrence["occurrence_id"],
                            }
                            or occurrence["feature_name"] not in objects
                        ):
                            raise Conflict("frame occurrence differs from frozen source identity")
                return self._commit(user, revision_id, intent, fingerprint, files)
        finally:
            staged.path.unlink(missing_ok=True)

    def _existing(self, c, user, intent, fingerprint):
        old = c.execute(
            "SELECT fingerprint,result_json FROM frame_publications WHERE actor_id=? AND operation_id=?",
            (user.id, intent["operation_id"]),
        ).fetchone()
        if old is not None:
            if old[0] != fingerprint:
                raise Conflict("frame operation already used with different intent")
            value = json.loads(old[1])
            for member in value["manifest"]["members"]:
                self.authorization.require_read_revision(user, member["target_revision_id"], c)
            return value
        return None

    def _commit(self, user, revision_id, intent, fingerprint, files):
        with self.database.transaction() as c:
            self.authorization.require_read_revision(user, revision_id, c)
            old = self._existing(c, user, intent, fingerprint)
            if old:
                return old
            from forgepdm.application.native_baseline import require

            require(c, revision_id, intent.get("expected_baseline"))
            db = EnlistedDatabase(self.database, c)
            auth = AuthorizationService(db)
            revisions = RevisionService(db, auth)
            publisher = CheckInService(db, self.storage, auth, revisions)
            publisher._fence(
                c,
                user,
                revision_id,
                intent["expected_checkout_id"],
                intent["expected_checkout_version"],
            )
            parent = c.execute(
                "SELECT i.number_series FROM items i JOIN item_revisions r ON r.item_id=i.id WHERE r.id=?",
                (revision_id,),
            ).fetchone()
            if parent[0] != "A":
                raise Conflict("frame master must be an A revision")
            project = intent["project_id"]
            if (
                project is not None
                and c.execute(
                    "SELECT 1 FROM project_items pi JOIN item_revisions r ON r.item_id=pi.item_id WHERE r.id=? AND pi.project_id=?",
                    (revision_id, project),
                ).fetchone()
                is None
            ):
                raise Conflict("member project must belong to the master frame")
            if any(member["target_revision_id"] is None for member in intent["members"]):
                if project is None:
                    # Registration already selected the master's project. Prefer
                    # its earliest editable membership when an item is shared.
                    row = c.execute(
                        "SELECT pi.project_id FROM project_items pi "
                        "JOIN item_revisions r ON r.item_id=pi.item_id "
                        "JOIN projects p ON p.id=pi.project_id "
                        "WHERE r.id=? AND p.archived=0 AND p.is_standard_library=0 "
                        "AND (?='admin' OR EXISTS (SELECT 1 FROM project_memberships pm "
                        "WHERE pm.project_id=p.id AND pm.user_id=? AND pm.role IN ('owner','editor'))) "
                        "ORDER BY pi.added_at,pi.project_id LIMIT 1",
                        (revision_id, user.role, user.id),
                    ).fetchone()
                    project = row[0] if row else None
                auth.require_create_item(user, project)
            descriptions = DescriptionService(db, auth, revisions)
            if intent["format"] == 3:
                self._group_history(c, revision_id, intent)
            manifest = {
                "format": 2 if intent["format"] == 3 else 1,
                "adapter": "0.2.1",
                "revision_id": revision_id,
                "members": [],
            }
            held = {}
            prior = None
            if intent.get("previous_operation_id"):
                prior_row = c.execute(
                    "SELECT result_json FROM frame_publications WHERE actor_id=? AND revision_id=? AND operation_id=?",
                    (user.id, revision_id, intent["previous_operation_id"]),
                ).fetchone()
                if prior_row is None:
                    raise Conflict("previous frame publication receipt is missing")
                prior = json.loads(prior_row[0])
                held = {entry["revision_id"]: entry for entry in prior.get("held_checkouts", [])}
            enrolled = {}
            for member in intent["members"]:
                rid = member["target_revision_id"]
                if member["reuse"]:
                    if (
                        not rid
                        or member["next_revision"]
                        or not member["target_dataset_id"]
                        or not member["target_file_id"]
                    ):
                        raise ValueError("reuse requires exact revision/dataset/file pins")
                    auth.require_read_revision(user, rid, c)
                    saved_member = c.execute(
                        "SELECT e.evidence_json FROM frame_member_evidence e JOIN datasets d ON d.id=e.dataset_id JOIN dataset_files df ON df.dataset_id=d.id WHERE d.id=? AND d.revision_id=? AND df.file_id=?",
                        (member["target_dataset_id"], rid, member["target_file_id"]),
                    ).fetchone()
                    if saved_member is None:
                        raise Conflict(
                            "reuse requires an exact previously published FrameForge member"
                        )
                    evidence = json.loads(saved_member[0])
                    keys = (
                        "geometry_hash",
                        "family",
                        "size",
                        "finished_length_mm",
                        "cut_angle_a",
                        "cut_angle_b",
                        "has_cutout",
                    )
                    if (
                        (
                            intent["format"] == 3
                            and member["physical_material"] != evidence.get("physical_material")
                        )
                        or not member["fabrication"].get("geometry_hash")
                        or any(
                            member["fabrication"].get(k) != evidence["fabrication"].get(k)
                            for k in keys
                        )
                        or member["volume_mm3"] != evidence["volume_mm3"]
                        or member["material_revision_id"] != evidence["material_revision_id"]
                    ):
                        raise Conflict(
                            "frame geometry/material differs from the selected published member"
                        )
                    manifest["members"].append(
                        {
                            **evidence,
                            "member_id": member["member_id"],
                            "occurrences": member["occurrences"],
                            "fabrication": member["fabrication"],
                            **({"grouping": member["grouping"]} if intent["format"] == 3 else {}),
                        }
                    )
                    continue
                if rid is None:
                    item = ItemService(db).create_item(
                        kind=ItemKind.PART,
                        name=member["description"][:200],
                        description=member["description"],
                        created_by=user.id,
                        project_id=project,
                    )
                    rid = item.current_revision_id
                    checkout = revisions.require_checkout_owner(user, rid, c)
                else:
                    auth.require_read_revision(user, rid, c)
                    row = c.execute(
                        "SELECT r.item_id,i.number_series FROM item_revisions r JOIN items i ON i.id=r.item_id WHERE r.id=?",
                        (rid,),
                    ).fetchone()
                    if row[1] != "P":
                        raise Conflict("frame members require P revisions")
                    if intent["format"] >= 2 and member["next_revision"]:
                        if native_dataset(c, rid) != member["expected_native_dataset_id"]:
                            raise Conflict("member snapshot changed after review")
                        if (
                            descriptions.read_in(c, rid)["token"]
                            != member["expected_description_token"]
                        ):
                            raise Conflict("member description changed after review")
                    if member["next_revision"]:
                        current = c.execute(
                            "SELECT current_revision_id FROM items WHERE id=?", (row[0],)
                        ).fetchone()[0]
                        if current != rid:
                            raise Conflict("selected member revision is no longer current")
                        new_revision, checkout = revisions.create_next_revision(
                            user, row[0], "FrameForge member change"
                        )
                        rid = new_revision.id
                    else:
                        if intent["format"] >= 2:
                            if native_dataset(c, rid) != member["expected_native_dataset_id"]:
                                raise Conflict("member snapshot changed after review")
                            if member["acquire_checkout"]:
                                active = c.execute(
                                    "SELECT 1 FROM checkouts WHERE revision_id=? AND released_at IS NULL AND expires_at>?",
                                    (rid, datetime.now(UTC).isoformat()),
                                ).fetchone()
                                if active:
                                    raise Conflict("member checkout changed after review")
                                checkout = revisions.acquire_checkout(user, rid)
                                member = {
                                    **member,
                                    "expected_checkout_id": checkout.id,
                                    "expected_checkout_version": checkout.version,
                                }
                        checkout = publisher._fence(
                            c,
                            user,
                            rid,
                            member["expected_checkout_id"],
                            member["expected_checkout_version"],
                        )
                        if (
                            descriptions.read_in(c, rid)["token"]
                            != member["expected_description_token"]
                        ):
                            raise Conflict("member description changed after review")
                current = descriptions.read_in(c, rid)
                material = member["material_revision_id"]
                if material:
                    auth.require_read_revision(user, material, c)
                    if descriptions.read_in(c, material)["token"] != member["material_token"]:
                        raise Conflict("material changed after review")
                # Derived snapshots carry geometry, while their assignment/evidence
                # is committed here. Remove the previous assignment only inside
                # this transaction; failure restores every prior row.
                c.execute("DELETE FROM part_physical_assignments WHERE revision_id=?", (rid,))
                source = files["members/" + member["member_id"] + ".FCStd"]
                with source.open("rb") as incoming:
                    result = publisher.check_in(
                        user=user,
                        revision_id=rid,
                        operation_id=str(uuid5(UUID(intent["operation_id"]), member["member_id"])),
                        expected_checkout_id=checkout.id,
                        expected_checkout_version=checkout.version,
                        content_hash=member["content_hash"],
                        byte_size=member["byte_size"],
                        filename="member.FCStd",
                        media_type="application/octet-stream",
                        source=incoming,
                        keep_checkout=True,
                    )
                preserve_material = member["keep_material_snapshot"]
                if preserve_material and (
                    member["target_revision_id"] is None
                    or material != current["material_revision_id"]
                ):
                    raise Conflict(
                        "keeping a material snapshot requires the mapped member's existing assignment"
                    )
                if preserve_material and current.get("physical_material") is not None:
                    c.execute(
                        "INSERT OR REPLACE INTO part_physical_assignments VALUES (?,?)",
                        (rid, json.dumps(current["physical_material"], sort_keys=True)),
                    )
                description = (
                    current["description"]
                    if preserve_material
                    else descriptions.read_in(c, material)["description"]
                    if material
                    else member["description"]
                )
                saved = descriptions.save(
                    user,
                    rid,
                    description,
                    material,
                    descriptions.read_in(c, rid)["token"],
                    connection=c,
                    source_snapshot=preserve_material,
                    native_physical=current.get("physical_material") if preserve_material else None,
                )
                physical = saved.get("physical_material")
                if intent["format"] == 3 and physical != member["physical_material"]:
                    raise Conflict("physical material snapshot changed after grouping")
                mass = (
                    str(
                        Decimal(str(member["volume_mm3"]))
                        * Decimal(physical["density_kg_m3"])
                        / Decimal(10**9)
                    )
                    if physical
                    else None
                )
                identity = c.execute(
                    "SELECT i.id,i.number,r.label FROM item_revisions r JOIN items i ON i.id=r.item_id WHERE r.id=?",
                    (rid,),
                ).fetchone()
                entry = {
                    **member,
                    "item_id": identity[0],
                    "item_number": identity[1],
                    "revision_label": identity[2],
                    "target_revision_id": rid,
                    "target_dataset_id": result["dataset"]["id"],
                    "target_file_id": result["dataset"]["files"][0]["id"],
                    "physical_material": physical,
                    "mass_kg": mass,
                    "basis": "frame_source_volume_density" if mass else "unassigned_material",
                    "description": saved["description"],
                }
                c.execute(
                    "INSERT INTO frame_member_evidence(dataset_id,evidence_json) VALUES (?,?)",
                    (entry["target_dataset_id"], json.dumps(entry, allow_nan=False)),
                )
                manifest["members"].append(entry)
                enrolled[rid] = dict(revision_id=rid, id=checkout.id, version=checkout.version)
                if not intent["keep_checkout"]:
                    c.execute(
                        "UPDATE checkouts SET released_at=?,release_reason='checked in',version=version+1 WHERE id=?",
                        (datetime.now(UTC).isoformat(), checkout.id),
                    )
            # Receipts prove which retained leases belong to this frame operation.
            # Validate every token before releasing any reused/removed member lease.
            for rid, lease in held.items():
                if rid in enrolled:
                    continue
                publisher._fence(c, user, rid, lease["id"], lease["version"])
                if intent["keep_checkout"]:
                    enrolled[rid] = lease
                else:
                    revisions.release_checkout(user, rid, "Frame check-in")
            with files["frame.FCStd"].open("rb") as incoming:
                if intent["drawing_pages"] is not None:
                    with files["drawings.zip"].open("rb") as drawings:
                        frame = publisher.check_in(
                            user=user,
                            revision_id=revision_id,
                            operation_id=str(uuid5(UUID(intent["operation_id"]), "master")),
                            expected_checkout_id=intent["expected_checkout_id"],
                            expected_checkout_version=intent["expected_checkout_version"],
                            content_hash=intent["content_hash"],
                            byte_size=intent["byte_size"],
                            filename="frame.FCStd",
                            media_type="application/octet-stream",
                            source=incoming,
                            references=intent["references"],
                            keep_checkout=intent["keep_checkout"],
                            drawing_pages=intent["drawing_pages"],
                            drawing_source=drawings,
                            bom_candidate=intent.get("automatic_bom"),
                            frame_bom_members=manifest["members"],
                        )
                else:
                    frame = publisher.check_in(
                        user=user,
                        revision_id=revision_id,
                        operation_id=str(uuid5(UUID(intent["operation_id"]), "master")),
                        expected_checkout_id=intent["expected_checkout_id"],
                        expected_checkout_version=intent["expected_checkout_version"],
                        content_hash=intent["content_hash"],
                        byte_size=intent["byte_size"],
                        filename="frame.FCStd",
                        media_type="application/octet-stream",
                        source=incoming,
                        references=intent["references"],
                        keep_checkout=intent["keep_checkout"],
                        bom_candidate=intent.get("automatic_bom"),
                        frame_bom_members=manifest["members"],
                    )
            manifest.update(
                source_dataset_id=frame["dataset"]["id"],
                source_file_id=frame["dataset"]["files"][0]["id"],
                source_content_hash=intent["content_hash"],
            )
            for entry in manifest["members"]:
                c.execute(
                    "INSERT INTO frame_member_derivations VALUES (?,?,?,?)",
                    (
                        manifest["source_dataset_id"],
                        entry["target_dataset_id"],
                        entry["member_id"],
                        int(
                            next(
                                m["reuse"]
                                for m in intent["members"]
                                if m["member_id"] == entry["member_id"]
                            )
                        ),
                    ),
                )
                if not next(
                    m["reuse"] for m in intent["members"] if m["member_id"] == entry["member_id"]
                ):
                    entry.update(
                        source_dataset_id=manifest["source_dataset_id"],
                        source_file_id=manifest["source_file_id"],
                        source_content_hash=manifest["source_content_hash"],
                        source_revision_id=revision_id,
                    )
                    c.execute(
                        "UPDATE frame_member_evidence SET evidence_json=? WHERE dataset_id=?",
                        (json.dumps(entry, allow_nan=False), entry["target_dataset_id"]),
                    )
            c.execute(
                "INSERT INTO frame_member_manifests VALUES (?,?,?)",
                (
                    manifest["source_dataset_id"],
                    manifest["source_file_id"],
                    json.dumps(manifest, allow_nan=False),
                ),
            )
            result = {
                "operation_id": intent["operation_id"],
                "status": "completed",
                "frame": frame,
                "manifest": manifest,
            }
            if intent["format"] >= 2:
                result["held_checkouts"] = (
                    list(enrolled.values()) if intent["keep_checkout"] else []
                )
            c.execute(
                "INSERT INTO frame_publications VALUES (?,?,?,?,?,?)",
                (
                    user.id,
                    intent["operation_id"],
                    revision_id,
                    fingerprint,
                    json.dumps(result, allow_nan=False),
                    datetime.now(UTC).isoformat(),
                ),
            )
            return result

    @staticmethod
    def _group_history(c, revision_id, intent):
        """Automatic reuse stays in this frame lineage; existing P-items never merge."""
        rows = c.execute(
            "SELECT m.manifest_json FROM frame_member_manifests m "
            "JOIN datasets d ON d.id=m.source_dataset_id "
            "JOIN item_revisions r ON r.id=d.revision_id "
            "WHERE r.item_id=(SELECT item_id FROM item_revisions WHERE id=?) "
            "ORDER BY d.created_at DESC,d.rowid DESC",
            (revision_id,),
        ).fetchall()
        manifests = [json.loads(row[0]) for row in rows]
        latest = manifests[0] if manifests else {"members": []}
        owners = {
            o["occurrence_id"]: m["item_id"] for m in latest["members"] for o in m["occurrences"]
        }
        pins = {
            (m["target_revision_id"], m["target_dataset_id"], m["target_file_id"])
            for manifest in manifests
            for m in manifest["members"]
        }
        for member in intent["members"]:
            if member["grouping"]["mode"] != "automatic":
                continue
            if (
                len(
                    {
                        owners[o["occurrence_id"]]
                        for o in member["occurrences"]
                        if o["occurrence_id"] in owners
                    }
                )
                > 1
            ):
                raise Conflict("automatic grouping cannot merge existing P-items")
            if (
                member["reuse"]
                and (
                    member["target_revision_id"],
                    member["target_dataset_id"],
                    member["target_file_id"],
                )
                not in pins
            ):
                raise Conflict("automatic reuse must reference this frame's published mappings")
