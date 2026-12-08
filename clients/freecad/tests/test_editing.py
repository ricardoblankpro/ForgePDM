"""Managed editing decisions must never silently discard or reuse stale content."""

from types import SimpleNamespace as NS

import pytest

from freecad.forgepdm import editing


def run(generator):
    value = None
    while True:
        try:
            request = generator.send(value)
        except StopIteration as result:
            return result.value
        value = request.function(*request.args, **request.kwargs)


@pytest.fixture
def case(tmp_path, monkeypatch):
    path = tmp_path / "snapshot.FCStd"
    path.write_bytes(b"uploaded")
    meta = NS(RevisionId="revision", ItemNumber="A1", RevisionLabel="A")
    doc = NS(Name="source", FileName=str(path), getObject=lambda _: meta)
    recovered, activated, authorized, choices = [], [], [], []
    doc.saveCopy = lambda dest: (
        recovered.append(dest),
        __import__("pathlib").Path(dest).write_bytes(b"local edits"),
    )
    current = {"dataset_id": "data", "file_id": "file"}
    state = NS(working=False, dirty=False, latest=dict(current), answer="Cancel")
    value = {
        "root": tmp_path,
        "directory": tmp_path,
        "entry": dict(current, working_hash=editing.ws.digest(path)[0]),
    }
    monkeypatch.setattr(editing.ws, "binding", lambda *args: value)
    monkeypatch.setattr(editing.ws, "working_path", lambda *args: value if state.working else None)
    monkeypatch.setattr(editing.cad, "document_modified", lambda _: state.dirty)
    monkeypatch.setattr(editing.ws, "rebase_recovery", lambda *args: None)
    lease = {"id": "lease"}
    client = NS(
        base_url="http://test",
        acquire_checkout=lambda _: lease,
        revision_status=lambda _: {
            "items": [{"revision_id": "revision", "latest_snapshot": state.latest}]
        },
    )

    def editable(*args):
        yield from ()

    def choose(*args):
        choices.append(args)
        return state.answer

    c = NS(
        _open_editing_document=lambda *args: doc,
        _require_metadata=lambda _: meta,
        _editable=editable,
        _guard_document=lambda *args: doc,
        ask_choice=choose,
        Session=NS(user={"id": "actor"}),
        FreeCADGui=NS(),
        tree_observer=NS(allow_edit=lambda *args: authorized.append(args)),
        FreeCAD=NS(Console=NS(PrintMessage=lambda _: None), setActiveDocument=activated.append),
    )
    return NS(
        doc=doc,
        c=c,
        client=client,
        state=state,
        choices=choices,
        recovered=recovered,
        activated=activated,
        authorized=authorized,
        path=path,
    )


def test_current_working_copy_is_renewed_without_saving_or_prompting(case):
    case.state.working = case.state.dirty = True
    assert run(editing.prepare(case.c, case.client, case.doc)) is case.doc
    assert case.authorized and not case.choices and not case.recovered
    assert case.path.read_bytes() == b"uploaded"


@pytest.mark.parametrize("working", [False, True])
@pytest.mark.parametrize("dirty", [False, True])
def test_stale_copy_offers_only_server_or_cancel_and_cancel_preserves_edits(case, working, dirty):
    case.state.working, case.state.dirty = working, dirty
    case.state.latest = {"dataset_id": "new-data", "file_id": "new-file"}
    assert run(editing.prepare(case.c, case.client, case.doc)) is None
    assert case.choices[0][2:] == (["Use Latest Server Snapshot", "Cancel"], "Cancel")
    assert not case.recovered and not case.authorized and not case.activated
    assert case.path.read_bytes() == b"uploaded"


def test_modified_current_snapshot_requires_explicit_source_choice(case):
    case.state.dirty = True
    assert run(editing.prepare(case.c, case.client, case.doc)) is None
    assert case.choices[0][2] == [
        "Carry Changes into Working Copy",
        "Start from Uploaded Snapshot",
        "Cancel",
    ]
    assert not case.recovered and not case.authorized


def test_carry_current_edits_opens_distinct_working_copy_and_preserves_source(case, monkeypatch):
    case.state.dirty = True
    case.state.answer = "Carry Changes into Working Copy"
    clone = NS(Name="working", Label="")
    dest = str(case.path.parent / "working.FCStd")
    captured = []
    monkeypatch.setattr(editing.cad, "capture", lambda _: [])
    monkeypatch.setattr(editing.ws, "fork_current", lambda *args: captured.append(args) or dest)
    case.c.FreeCAD.openDocument = lambda path: clone
    assert run(editing.prepare(case.c, case.client, case.doc)) is clone
    assert captured[0][1] == case.doc.FileName
    assert case.recovered and case.activated == ["working"]
    assert case.authorized[0][0] is clone and clone.Label == "A1-A"
    assert case.path.read_bytes() == b"uploaded"


def test_baseline_uses_published_origin_of_local_generation():
    assert editing.baseline(
        {"local_generation_id": "gen", "published_source": {"dataset_id": "d", "file_id": "f"}}
    ) == {"dataset_id": "d", "file_id": "f"}
