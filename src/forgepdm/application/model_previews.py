"""Bounded, self-contained triangle previews of immutable CAD snapshots."""

import hashlib
import json
import math
import struct
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from forgepdm.domain.entities import Conflict, NotFound
from forgepdm.infrastructure.storage import FileStorage

from .descriptions import DescriptionService
from .thumbnails import ThumbnailService

MAX_BYTES = 50 * 1024 * 1024
PROFILE = "triangles-v1"


def validate_glb(raw):
    if not 20 <= len(raw) <= MAX_BYTES or struct.unpack_from("<4sII", raw) != (
        b"glTF",
        2,
        len(raw),
    ):
        raise ValueError("Invalid GLB header or size")
    size, kind = struct.unpack_from("<II", raw, 12)
    if kind != 0x4E4F534A or size > 8 * 1024 * 1024 or size % 4:
        raise ValueError("Invalid GLB JSON")
    try:
        data = json.loads(raw[20 : 20 + size])
    except (ValueError, UnicodeError) as error:
        raise ValueError("Invalid GLB JSON") from error
    offset = 20 + size
    if offset + 8 > len(raw):
        raise ValueError("Missing GLB binary chunk")
    length, kind = struct.unpack_from("<II", raw, offset)
    binary = raw[offset + 8 :]
    if kind != 0x004E4942 or length != len(binary) or length % 4:
        raise ValueError("Invalid GLB binary chunk")
    allowed = {
        "asset",
        "scene",
        "scenes",
        "nodes",
        "meshes",
        "materials",
        "buffers",
        "bufferViews",
        "accessors",
    }
    if set(data) != allowed or data.get("asset") != {
        "version": "2.0",
        "generator": "ForgePDM triangles-v1",
    }:
        raise ValueError("Unsupported GLB profile")
    if data.get("buffers") != [{"byteLength": length}]:
        raise ValueError("External resources are forbidden")
    nodes = data.get("nodes", [])
    if (
        not 1 <= len(nodes) <= 10000
        or data.get("scene") != 0
        or data.get("scenes") != [{"nodes": list(range(len(nodes)))}]
    ):
        raise ValueError("Invalid occurrence scene")
    accessors = data.get("accessors", [])
    views = data.get("bufferViews", [])
    arrays = []
    for accessor in accessors:
        if set(accessor) != {"bufferView", "componentType", "count", "type", "min", "max"}:
            raise ValueError("Unsupported accessor")
        if type(accessor["bufferView"]) is not int or not 0 <= accessor["bufferView"] < len(views):
            raise ValueError("Invalid buffer view reference")
        view = views[accessor["bufferView"]]
        if set(view) != {"buffer", "byteOffset", "byteLength"} or view["buffer"] != 0:
            raise ValueError("Unsupported buffer view")
        start, count, end = (
            view["byteOffset"],
            accessor["count"],
            view["byteOffset"] + view["byteLength"],
        )
        floats = accessor["componentType"] == 5126 and accessor["type"] == "VEC3"
        indices = accessor["componentType"] == 5125 and accessor["type"] == "SCALAR"
        width = 3 if floats else 1
        if (
            not (floats or indices)
            or type(count) is not int
            or not 1 <= count <= 6000000
            or start < 0
            or start % 4
            or end > length
            or end - start != count * width * 4
        ):
            raise ValueError("Invalid accessor bounds")
        values = struct.unpack_from("<" + ("f" if floats else "I") * (count * width), binary, start)
        if floats and not all(math.isfinite(v) and abs(v) < 1e9 for v in values):
            raise ValueError("Invalid coordinates")
        for bound in ("min", "max"):
            if (
                not isinstance(accessor[bound], list)
                or len(accessor[bound]) != width
                or not all(type(v) in (int, float) and math.isfinite(v) for v in accessor[bound])
            ):
                raise ValueError("Invalid accessor extrema")
        arrays.append((count, values))
    triangles = 0
    mesh_triangles = []
    for mesh in data["meshes"]:
        if set(mesh) != {"primitives"} or len(mesh["primitives"]) != 1:
            raise ValueError("Unsupported mesh")
        p = mesh["primitives"][0]
        if (
            set(p) != {"attributes", "indices", "mode", "material"}
            or p["mode"] != 4
            or set(p["attributes"]) != {"POSITION"}
        ):
            raise ValueError("Unsupported primitive")
        if any(
            type(index) is not int or not 0 <= index < len(accessors)
            for index in (p["attributes"]["POSITION"], p["indices"])
        ):
            raise ValueError("Invalid accessor reference")
        position = accessors[p["attributes"]["POSITION"]]
        indices = accessors[p["indices"]]
        if (
            position["componentType"] != 5126
            or position["type"] != "VEC3"
            or indices["componentType"] != 5125
            or indices["type"] != "SCALAR"
            or type(p["material"]) is not int
            or not 0 <= p["material"] < len(data["materials"])
        ):
            raise ValueError("Invalid primitive accessor or material")
        vertices = arrays[p["attributes"]["POSITION"]][0]
        count, values = arrays[p["indices"]]
        if count % 3 or max(values) >= vertices:
            raise ValueError("Invalid triangles")
        triangles += count // 3
        mesh_triangles.append(count // 3)
    if triangles > 2000000:
        raise ValueError("Preview exceeds triangle limit")
    for material in data["materials"]:
        if (
            set(material) != {"pbrMetallicRoughness", "doubleSided"}
            or material["doubleSided"] is not True
        ):
            raise ValueError("Unsupported material")
        p = material["pbrMetallicRoughness"]
        if (
            set(p) != {"baseColorFactor", "metallicFactor", "roughnessFactor"}
            or not all(
                type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1
                for v in p["baseColorFactor"]
            )
            or len(p["baseColorFactor"]) != 4
            or p["metallicFactor"] != 0
            or p["roughnessFactor"] != 0.7
        ):
            raise ValueError("Invalid material")
    for node in nodes:
        if (
            set(node) != {"name", "mesh", "translation"}
            or not isinstance(node["name"], str)
            or len(node["name"]) > 500
            or type(node["mesh"]) is not int
            or not 0 <= node["mesh"] < len(data["meshes"])
        ):
            raise ValueError("Invalid occurrence node")
        if (
            not isinstance(node["translation"], list)
            or len(node["translation"]) != 3
            or not all(
                type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e9
                for v in node["translation"]
            )
        ):
            raise ValueError("Invalid occurrence translation")
    if sum(mesh_triangles[node["mesh"]] for node in nodes) > 2000000:
        raise ValueError("Instanced triangle limit exceeded")
    return len(nodes)


class ModelPreviewService(ThumbnailService):
    def _closure(self, c, user, source):
        pending = [source["dataset_id"]]
        seen = set()
        revisions = {source["revision_id"]}
        while pending:
            ds = pending.pop()
            if ds in seen:
                continue
            seen.add(ds)
            if len(seen) > 10000:
                raise ValueError("Dependency limit exceeded")
            for row in c.execute(
                "SELECT target_dataset_id,target_revision_id FROM dataset_references WHERE dataset_id=?",
                (ds,),
            ):
                pending.append(row[0])
                revisions.add(row[1])
            for row in c.execute(
                "SELECT revision_id FROM dataset_standard_occurrences WHERE dataset_id=?", (ds,)
            ):
                revisions.add(row[0])
            row = c.execute(
                "SELECT manifest_json FROM frame_member_manifests WHERE source_dataset_id=?", (ds,)
            ).fetchone()
            if row:
                revisions.update(m["target_revision_id"] for m in json.loads(row[0])["members"])
        for rid in revisions:
            self.authorization.require_read_revision(user, rid, c)
        return revisions

    def _source(self, c, user, file_id, *, write=False):
        source = super()._source(c, user, file_id, write=write)
        ds = c.execute(
            "SELECT d.id FROM datasets d JOIN dataset_files df ON df.dataset_id=d.id WHERE df.file_id=? AND d.dataset_type='native_cad'",
            (file_id,),
        ).fetchone()
        return dict(source, dataset_id=ds[0])

    def get(self, user, file_id):
        with self.database.connection() as c:
            source = self._source(c, user, file_id)
            self._closure(c, user, source)
            row = c.execute(
                "SELECT p.*,f.content_hash,f.byte_size,f.storage_key FROM file_model_previews p JOIN files f ON f.id=p.preview_file_id WHERE source_file_id=?",
                (file_id,),
            ).fetchone()
            if not row:
                raise NotFound("No 3D preview available")
            if row["source_content_hash"] != source["content_hash"]:
                raise Conflict("Preview source identity mismatch")
            metadata = dict(row)
            metadata.pop("storage_key")
            nodes = json.loads(metadata.pop("manifest_json"))
            for node in nodes:
                rid = node.get("revision_id")
                if rid:
                    self.authorization.require_read_revision(user, rid, c)
                    item = c.execute(
                        "SELECT i.number,r.label,i.description FROM item_revisions r JOIN items i ON i.id=r.item_id WHERE r.id=?",
                        (rid,),
                    ).fetchone()
                    node.update(
                        item_number=item[0],
                        revision_label=item[1],
                        description=DescriptionService.read_in(c, rid)["description"] or item[2],
                    )
            metadata["nodes"] = nodes
        return self.storage.verify(
            row["storage_key"], row["content_hash"], row["byte_size"]
        ), metadata

    def attach(self, user, file_id, source_hash, raw, nodes):
        try:
            count = validate_glb(raw)
        except (KeyError, IndexError, TypeError, struct.error, OverflowError) as error:
            raise ValueError("Invalid GLB structure") from error
        if not isinstance(nodes, list) or len(nodes) != count:
            raise ValueError("Occurrence manifest mismatch")
        for n in nodes:
            if (
                not isinstance(n, dict)
                or set(n) != {"path", "label", "revision_id"}
                or not all(isinstance(n[k], str) and len(n[k]) <= 500 for k in ("path", "label"))
                or (n["revision_id"] is not None and not isinstance(n["revision_id"], str))
            ):
                raise ValueError("Invalid occurrence manifest")
        if len({n["path"] for n in nodes}) != len(nodes):
            raise ValueError("Duplicate occurrence path")
        manifest = json.dumps(nodes, sort_keys=True)
        digest = hashlib.sha256(raw).hexdigest()

        def check(c):
            source = self._source(c, user, file_id, write=True)
            if source["content_hash"] != source_hash:
                raise Conflict("Preview source hash mismatch")
            allowed = self._closure(c, user, source)
            if any(n["revision_id"] and n["revision_id"] not in allowed for n in nodes):
                raise ValueError("Occurrence outside source dependency closure")
            row = c.execute(
                "SELECT f.content_hash,p.manifest_json FROM file_model_previews p JOIN files f ON f.id=p.preview_file_id WHERE p.source_file_id=?",
                (file_id,),
            ).fetchone()
            if row and (row[0], row[1]) != (digest, manifest):
                raise Conflict("Immutable preview already exists")
            return row

        with self.database.connection() as c:
            existing = check(c)
        if existing:
            return self.get(user, file_id)[1]
        staged = FileStorage(self.storage.root, MAX_BYTES).stage(BytesIO(raw))
        key = self.storage.promote(staged)
        with self.database.transaction() as c:
            if not check(c):
                fid = str(uuid4())
                now = datetime.now(timezone.utc).isoformat()
                c.execute(
                    "INSERT INTO files VALUES (?,?,?,?,?,?,?,?)",
                    (fid, digest, len(raw), "model/gltf-binary", "preview.glb", key, user.id, now),
                )
                c.execute(
                    "INSERT INTO file_model_previews VALUES (?,?,?,?,?,?)",
                    (file_id, source_hash, fid, manifest, PROFILE, now),
                )
                c.execute(
                    "INSERT INTO audit_events VALUES (?,?, 'file.model_preview_attached','File',?,?, '{}')",
                    (str(uuid4()), user.id, file_id, now),
                )
        return self.get(user, file_id)[1]
