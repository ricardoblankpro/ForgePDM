"""Working cache identity, freshness, graph scope and fencing regressions."""

import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from freecad.forgepdm import assembly_operations as operations
from freecad.forgepdm import working_cache as cache, workspace as ws
from test_workspace import Client, native, reference


class CacheClient(Client):
    def __init__(self):
        super().__init__()
        self.leases = {}

    def get_checkout(self, revision):
        return self.leases.get(revision)

    def revision_status(self, revisions):
        items = []
        for rid in revisions:
            dataset = self.datasets[rid][-1]
            items.append(
                dict(
                    revision_id=rid,
                    item_id=self.revisions[rid]["item_id"],
                    can_edit=True,
                    available=True,
                    lifecycle_state="working",
                    checkout=self.leases.get(rid),
                    latest_snapshot=dict(
                        dataset_id=dataset["id"], file_id=dataset["files"][0]["id"]
                    ),
                )
            )
        return dict(items=items)


def materialize(client, root, rid):
    rows = cache.inspect_graph(client, root, rid, "actor")
    for row in rows.values():
        if row["change"]:
            cache.replace(root, client.base_url, row)
            (Path(row["path"]).parent / "cache-restore.json").unlink()
    return rows


def test_shared_child_once_and_current_open_never_downloads(tmp_path):
    client = CacheClient()
    child = client.add(native())
    refs = [reference(child, key) for key in ("Left", "Right")]
    parent = client.add(
        native([(r["object_name"], "old.FCStd", "Box") for r in refs]), "assembly", refs
    )
    rows = materialize(client, tmp_path, parent[0])
    assert list(rows) == [child[0], parent[0]]
    path = cache.path_for(tmp_path, child[0])
    _, actual = ws.inspect(rows[parent[0]]["path"])
    assert {(Path(rows[parent[0]]["path"]).parent / r["file"]).resolve() for r in actual} == {path}
    old = ws.digest(path)
    rows = materialize(client, tmp_path, parent[0])
    assert not any(r["change"] for r in rows.values())
    assert len(client.downloads) == 2 and ws.digest(path) == old


def test_owned_missing_requires_explicit_recovery(tmp_path):
    client = CacheClient()
    rid, _, _ = client.add(native())
    client.leases[rid] = dict(is_mine=True, user_id="actor")
    with pytest.raises(cache.MissingCheckoutFile):
        cache.inspect_graph(client, tmp_path, rid, "actor")
    assert not client.downloads
    assert cache.inspect_graph(client, tmp_path, rid, "actor", recovery=True)[rid]["change"]


def test_saved_edits_and_rollback(tmp_path):
    client = CacheClient()
    rid, _, _ = client.add(native())
    materialize(client, tmp_path, rid)
    path = cache.path_for(tmp_path, rid)
    path.write_bytes(native(extra="<Local/>"))
    prior = ws.digest(path)
    # Introduce another native upload on the same engineering revision.
    newer = client.add(native(extra="<Server/>"))
    client.datasets[rid].extend(client.datasets[newer[0]])
    with pytest.raises(ws.WorkspaceError, match="Saved local edits"):
        cache.inspect_graph(client, tmp_path, rid, "actor")
    client.leases[rid] = dict(is_mine=True, user_id="actor")
    assert not cache.inspect_graph(client, tmp_path, rid, "actor")[rid]["change"]
    row = cache.inspect_graph(
        client, tmp_path, rid, "actor", restore={"dataset_id": newer[1], "file_id": newer[2]}
    )[rid]
    cache.replace(tmp_path, client.base_url, row)
    assert ws.digest(path) != prior
    cache.rollback(path)
    assert ws.digest(path) == prior
    assert ws.binding(path, client.base_url)["entry"]["dataset_id"] != newer[1]


def test_account_and_process_ownership(tmp_path):
    cache.claim(tmp_path, "http://server", "actor")
    with pytest.raises(ws.WorkspaceError, match="account"):
        cache.claim(tmp_path, "http://server", "second")
    code = """
import sys
from freecad.forgepdm.working_cache import claim
from freecad.forgepdm.workspace import WorkspaceError
try:
    claim(sys.argv[1], 'http://server', 'actor')
except WorkspaceError as error:
    assert 'other FreeCAD process' in str(error)
else:
    raise AssertionError('shared cache acquired twice')
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True)


def test_legacy_root_requires_fresh_cache(tmp_path):
    server = "http://server"
    ws.prepare_working(server, tmp_path)
    with pytest.raises(ws.WorkspaceError, match="fresh workspace"):
        cache.claim(tmp_path, server, "actor")


def test_fenced_release_preserves_replacement_lease():
    client = CacheClient()
    rid = str(uuid4())
    old = {"id": "old", "version": 1}
    client.leases[rid] = {"id": "new", "version": 1}
    operations.release_unchanged(client, rid, old)
    assert client.leases[rid]["id"] == "new"
    client.leases[rid] = dict(old, version=2)
    with pytest.raises(ws.WorkspaceError, match="renewed"):
        operations.release_unchanged(client, rid, old)


def test_other_owner_blocks_changed_node_before_publication(tmp_path):
    client = CacheClient()
    rid, _, _ = client.add(native())
    materialize(client, tmp_path, rid)
    path = str(cache.path_for(tmp_path, rid))
    client.leases[rid] = dict(id="lease", version=1, user_id="other")
    node = {"identity": {"item_number": "P000001", "revision_id": rid}, "references": []}
    with pytest.raises(ws.WorkspaceError, match="Cannot publish P000001"):
        operations.review(client, {path: node}, path, [path], "actor", True)
    assert not client.uploads and not (Path(path).parent / "graph-publication.json").exists()


def test_pending_publication_protects_cache(tmp_path):
    client = CacheClient()
    rid, dataset, file_id = client.add(native())
    materialize(client, tmp_path, rid)
    path = cache.path_for(tmp_path, rid)
    (path.parent / "part-checkin.json").write_text(json.dumps({"state": "prepared"}))
    with pytest.raises(ws.WorkspaceError, match="Recover the pending operation"):
        cache.inspect_graph(
            client, tmp_path, rid, "actor", restore=dict(dataset_id=dataset, file_id=file_id)
        )
