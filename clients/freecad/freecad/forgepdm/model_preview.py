"""Original bounded triangle GLB export and immutable transfer sidecars."""

import hashlib
import json
import struct
from pathlib import Path

MAX_BYTES = 50 * 1024 * 1024


def encode(occurrences):
    binary = bytearray()
    views = []
    accessors = []
    meshes = []
    materials = []
    nodes = []
    manifest = []
    triangles = 0
    cache = {}

    def array(values, kind, width):
        offset = len(binary)
        binary.extend(struct.pack("<" + ("f" if kind == 5126 else "I") * len(values), *values))
        views.append(dict(buffer=0, byteOffset=offset, byteLength=len(binary) - offset))
        accessors.append(
            dict(
                bufferView=len(views) - 1,
                componentType=kind,
                count=len(values) // width,
                type="VEC3" if width == 3 else "SCALAR",
                min=[min(values[i::width]) for i in range(width)],
                max=[max(values[i::width]) for i in range(width)],
            )
        )
        return len(accessors) - 1

    for occurrence, vertices, faces, color in occurrences:
        triangles += len(faces)
        if triangles > 2000000 or len(nodes) >= 10000:
            raise ValueError("3D preview exceeds geometry limits")
        coords = [v for x, y, z in vertices for v in (x / 1000, z / 1000, -y / 1000)]
        if not coords or not faces:
            raise ValueError("Empty preview member")
        indices = [v for f in faces for v in f]
        translation = coords[:3]
        coords = [v - translation[i % 3] for i, v in enumerate(coords)]
        cache_key = hashlib.sha256(
            struct.pack("<" + "f" * len(coords), *coords)
            + struct.pack("<" + "I" * len(indices), *indices)
            + repr(color).encode()
        ).digest()
        if cache_key in cache:
            nodes.append(
                dict(name=occurrence["label"], mesh=cache[cache_key], translation=translation)
            )
            manifest.append(occurrence)
            continue
        cache[cache_key] = len(meshes)
        pos = array(coords, 5126, 3)
        idx = array(indices, 5125, 1)
        material = dict(
            pbrMetallicRoughness=dict(
                baseColorFactor=[*color[:3], 1], metallicFactor=0, roughnessFactor=0.7
            ),
            doubleSided=True,
        )
        materials.append(material)
        meshes.append(
            dict(
                primitives=[
                    dict(
                        attributes=dict(POSITION=pos),
                        indices=idx,
                        mode=4,
                        material=len(materials) - 1,
                    )
                ]
            )
        )
        nodes.append(dict(name=occurrence["label"], mesh=len(meshes) - 1, translation=translation))
        manifest.append(occurrence)
        if len(binary) > MAX_BYTES:
            raise ValueError("3D preview exceeds byte limit")
    if not nodes:
        raise ValueError("No physical geometry found")
    data = dict(
        asset=dict(version="2.0", generator="ForgePDM triangles-v1"),
        scene=0,
        scenes=[dict(nodes=list(range(len(nodes))))],
        nodes=nodes,
        meshes=meshes,
        materials=materials,
        buffers=[dict(byteLength=len(binary))],
        bufferViews=views,
        accessors=accessors,
    )
    raw = json.dumps(data, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 4)
    result = (
        struct.pack("<4sII", b"glTF", 2, 28 + len(raw) + len(binary))
        + struct.pack("<II", len(raw), 0x4E4F534A)
        + raw
        + struct.pack("<II", len(binary), 0x004E4942)
        + binary
    )
    if len(result) > MAX_BYTES:
        raise ValueError("3D preview exceeds byte limit")
    return result, manifest


def capture(document, only_names=None):
    from . import cad, frameforge, balloon_geometry, insertion
    from .workspace import digest
    from .settings import _parameters
    import FreeCAD as App

    if not _parameters().GetBool("Generate3DPreviews", True):
        return None
    identities = {}
    for doc in cad.dependency_documents(document):
        if cad.document_modified(doc):
            raise ValueError("Save all preview dependencies first")
        identities[doc.Name] = (doc, digest(doc.FileName))
    if len(identities) > 1000 or any(
        Path(doc.FileName).stat().st_size > 256 * 1024 * 1024 for doc, _ in identities.values()
    ):
        raise ValueError("Preview source limits exceeded")
    identities[document.Name] = (document, digest(document.FileName))
    if cad.document_modified(document):
        raise ValueError("Save preview source first")
    exclusions = {}
    for name, (doc, _) in identities.items():
        inspection = frameforge.inspect(doc)
        exclusions[name] = set(inspection["authoring"]) - {
            m["feature_name"] for m in inspection["members"]
        }
    rows = []
    triangle_count = 0

    def placement(obj):
        if hasattr(obj, "getGlobalPlacement"):
            return obj.getGlobalPlacement()
        parent = obj.getParentGeoFeatureGroup()
        return placement(parent).multiply(obj.Placement) if parent else obj.Placement

    def walk(obj, transform, path, stack, inherited=None):
        nonlocal triangle_count
        key = (obj.Document.Name, obj.Name)
        if key in stack:
            raise ValueError("Cyclic model geometry")
        if obj.Name in exclusions.get(obj.Document.Name, set()) or cad.is_varset_link(obj):
            return
        stack = stack | {key}
        rid = balloon_geometry.revision(obj) or inherited
        if obj.TypeId in ("App::Link", "Assembly::AssemblyLink"):
            if getattr(obj, "ElementCount", 0):
                raise ValueError("Link arrays require expanded occurrences")
            target = obj.getLinkedObject(True)
            if target is None:
                raise ValueError("Missing preview component")
            correction = transform.multiply(placement(obj)).multiply(placement(target).inverse())
            walk(target, correction, path, stack, rid)
            return
        if getattr(obj, "Group", None) and obj.TypeId != "PartDesign::Body":
            for child in obj.Group:
                walk(child, transform, path + "/" + child.Name, stack, rid)
            return
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull() or not shape.Solids:
            return
        if only_names is not None and obj.Name not in only_names:
            return
        shape = shape.copy()
        shape.Placement = (
            transform.multiply(placement(obj))
            .multiply(obj.Placement.inverse())
            .multiply(shape.Placement)
        )
        vertices, faces = shape.tessellate(0.1)
        triangle_count += len(faces)
        if triangle_count > 2000000 or len(rows) >= 10000:
            raise ValueError("Preview geometry limits exceeded")
        rows.append(
            (
                dict(path=path, label=obj.Label, revision_id=rid),
                [tuple(v) for v in vertices],
                faces,
                tuple(obj.ViewObject.ShapeColor),
            )
        )

    meta = document.getObject("ForgePDM_Metadata")
    rid = getattr(meta, "RevisionId", None)
    internal = insertion.internal_names(document)
    contained = {child.Name for obj in document.Objects for child in getattr(obj, "Group", [])}
    consumed = {
        child.Name
        for obj in document.Objects
        if hasattr(obj, "Shape") and obj.TypeId not in ("App::Link", "Assembly::AssemblyLink")
        for child in obj.OutList
        if child.Document is document
    }
    roots = [
        obj
        for obj in document.Objects
        if obj.Name not in contained | consumed | internal and obj.Name != "ForgePDM_Metadata"
    ]
    for obj in roots:
        walk(obj, App.Placement(), obj.Name, set(), rid)
    result = encode(rows)
    for doc, identity in identities.values():
        if cad.document_modified(doc) or digest(doc.FileName) != identity:
            raise ValueError("Preview source changed")
    return result


def prepare(saved, preview):
    model = (preview or {}).get("model_preview")
    if not model or preview.get("source_content_hash") != saved["content_hash"]:
        return
    raw, nodes = model
    path = Path(saved["directory"]) / "model-preview.glb"
    path.write_bytes(raw)
    path.chmod(0o400)
    return dict(content_hash=hashlib.sha256(raw).hexdigest(), nodes=nodes)


def send(client, record, snapshot, metadata):
    if not metadata:
        return None
    try:
        capabilities = client._json_request("GET", "/api/v1/capabilities/model-previews")
        if capabilities.get("profile") != "triangles-v1":
            return "Server does not support 3D previews."
        path = Path(snapshot).parent / "model-preview.glb"
        if path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Invalid sidecar")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != metadata["content_hash"]:
            raise ValueError("Changed preview sidecar")
        import uuid

        boundary = "ForgePDM" + uuid.uuid4().hex
        body = bytearray()
        for name, value in [
            ("source_content_hash", record["content_hash"]),
            ("manifest", json.dumps(metadata["nodes"])),
        ]:
            body.extend(
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
                ).encode()
            )
        body.extend(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="glb"; filename="preview.glb"\r\nContent-Type: model/gltf-binary\r\n\r\n'
            ).encode()
        )
        body.extend(raw)
        body.extend(f"\r\n--{boundary}--\r\n".encode())
        import urllib.request

        request = urllib.request.Request(
            client.base_url + "/api/v1/files/" + record["id"] + "/model-preview",
            data=bytes(body),
            headers={
                "Authorization": "Bearer " + client.token,
                "Content-Type": "multipart/form-data; boundary=" + boundary,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=client.timeout) as response:
            response.read()
    except Exception:
        return "3D preview unavailable; CAD publication succeeded. Retry the pending publication to recover its preview."
