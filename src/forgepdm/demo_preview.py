"""Attach the synthetic frame render to the demo publication's exact component pins."""

import json
import struct


def attach_preview(state, user, rid, file_id, letter, fixtures, published_members):
    from forgepdm.application import evidence

    with state.database.connection() as connection:
        cad = evidence.observe(connection, state.manifest_service, user, rid, False)["cad"]
    if cad["file_id"] != file_id:
        raise ValueError("The current demo CAD upload changed before preview generation")
    data = (fixtures / f"{letter}.glb").read_bytes()
    # The preview encoder writes the CAD object name on each node. Publication
    # may reorder members, so never infer a revision from the BOM position.
    length = struct.unpack_from("<I", data, 12)[0]
    names = [node["name"] for node in json.loads(data[20 : 20 + length])["nodes"]]
    pins = {
        occ["object_name"]: member["target_revision_id"]
        for member in published_members
        for occ in member["occurrences"]
    }
    if len(names) != 12 or len(pins) != 12 or set(names) != pins.keys():
        raise ValueError("Demo preview does not match the published frame occurrences")
    nodes = [dict(path=name, label=name, revision_id=pins[name]) for name in names]
    state.model_preview_service.attach(user, file_id, cad["content_hash"], data, nodes)
