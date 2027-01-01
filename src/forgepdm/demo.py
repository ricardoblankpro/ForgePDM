"""One-use bootstrap for an independent synthetic engineering project."""

import hashlib
import json
import os
import secrets
import shlex
import socket
import sys
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from forgepdm.api.v1.agents import Proposal
from forgepdm.api.v1.changes import Create, Details
from forgepdm.application import (
    automatic_bom,
    bom_reports,
    comparison,
    delegation,
    erp_preview,
    evidence,
    preflight,
    requirements,
)
from forgepdm.application.auth import hash_password
from forgepdm.application.changes import Changes
from forgepdm.application.standard_library import enroll_reader
from forgepdm.demo_preview import attach_preview
from forgepdm.domain.entities import ItemKind, LifecycleState

FIXTURES = Path(__file__).with_name("demo_assets")


def _bootstrap(database, password):
    uid, project = str(uuid4()), str(uuid4())
    now = datetime.now(UTC).isoformat()
    with database.transaction() as c:
        c.execute(
            """INSERT INTO users(id,username,display_name,enabled,created_at,password_hash,role)
               VALUES (?,'demo','Demo engineer',1,?,?,'user')""",
            (uid, now, hash_password(password)),
        )
        enroll_reader(c, uid)
        c.execute(
            """INSERT INTO projects(id,project_number,name,archived,created_at)
               VALUES (?,'DEMO','Modular equipment frame',0,?)""",
            (project, now),
        )
        c.execute(
            """INSERT INTO project_memberships(project_id,user_id,role,granted_at)
               VALUES (?,?,'owner',?)""",
            (project, uid, now),
        )
    return project


def _archive(files):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def _master(letter, item_id, rid):
    # Only the two identity placeholders differ from the reopened reference model.
    with ZipFile(FIXTURES / f"{letter}.FCStd") as z:
        files = {name: z.read(name) for name in z.namelist()}
    xml = files["Document.xml"]
    for key, value in [(b"DEMO_ITEM_ID", item_id), (b"DEMO_REVISION_ID", rid)]:
        if xml.count(key) != 1:
            raise ValueError("Unexpected demo identity metadata")
        xml = xml.replace(key, value.encode())
    files["Document.xml"] = xml
    return _archive(files)


def _digest(data):
    return dict(content_hash=hashlib.sha256(data).hexdigest(), byte_size=len(data))


def _publish(state, user, item, rid, letter, model, prior):
    publisher = state.frame_publication_service
    checkout = state.revision_service.require_checkout_owner(user, rid)
    if not prior:
        automatic_bom.configure(
            state.bom_service, user, rid, enabled=True, version=0, exclusions=[], initialize=True
        )
    native = _master(letter, item.id, rid)
    pdf = (FIXTURES / f"{letter}.pdf").read_bytes()
    files = {"frame.FCStd": native, "drawings.zip": _archive({"page_0001.pdf": pdf})}
    occurrences = []
    for i, member in enumerate(model["members"], 1):
        mid = member["member_id"]
        if prior:
            previous = prior[mid]
            target = previous["target_revision_id"]
            member["target_revision_id"] = target
            if i == 1:
                version = publisher.preflight(user, rid, [target])[target]
                member.update(
                    next_revision=True,
                    expected_native_dataset_id=version["native_dataset_id"],
                    expected_description_token=version["description"]["token"],
                )
            else:
                member.update(
                    reuse=True,
                    target_dataset_id=previous["target_dataset_id"],
                    target_file_id=previous["target_file_id"],
                )
        part_label = letter if i == 1 else "A"
        part = (FIXTURES / f"P{i:06}-{part_label}.FCStd").read_bytes()
        member.update(_digest(part))
        files[f"members/{mid}.FCStd"] = part
        for row in member["occurrences"]:
            oid = row["occurrence_id"]
            occurrences.append(
                dict(
                    key="PDMFrameIdentity:" + oid,
                    object_name=row["object_name"],
                    kind="frame",
                    occurrence_id=oid,
                )
            )
    intent = dict(
        format=3,
        operation_id=str(uuid4()),
        keep_checkout=True,
        expected_checkout_id=checkout.id,
        expected_checkout_version=checkout.version,
        members=model["members"],
        automatic_bom=dict(policy_version=1, occurrences=occurrences),
        drawing_pages=[
            dict(
                page_name="GA",
                page_label="Frame layout " + letter,
                filename=f"{item.number}-{letter}.pdf",
                **_digest(pdf),
            )
        ],
        **_digest(native),
    )
    return publisher.publish(user, rid, intent, BytesIO(_archive(files)))["manifest"]


def _verify(state, user, rid, manifest, model, letter):
    with state.database.transaction() as c:
        state.authorization_service.require_edit_revision(user, rid, c)
        state.revision_service.require_checkout_owner(user, rid, c)
        for code, target, value in zip(
            ("LENGTH", "WIDTH", "HEIGHT"),
            (2500 if letter == "A" else 3000, 1200, 900),
            model["envelope"],
            strict=True,
        ):
            spec = requirements.define(
                c,
                user,
                rid,
                code,
                dict(
                    expected_version=0,
                    kind="length",
                    unit="mm",
                    nominal=str(target),
                    minimum=str(target - 1),
                    maximum=str(target + 1),
                    source="Demo frame " + letter,
                    rationale="Verify overall envelope within 1 mm",
                    method="measurement",
                ),
            )
            result = requirements.verify(
                c,
                user,
                rid,
                code,
                dict(
                    requirement_id=spec["id"],
                    expected_sequence=0,
                    dataset_id=manifest["source_dataset_id"],
                    file_id=manifest["source_file_id"],
                    observed=str(value),
                    unit="mm",
                    evidence="Reopened FreeCAD template bounds before inserting demo IDs",
                ),
            )
            if result["result"] != "pass":
                raise ValueError("Frame dimension outside the demo limits")


def _release(state, user, rid, require_pdf=False):
    state.revision_service.check_in(user, rid)
    report = preflight.evaluate(state.manifest_service, user, rid, require_pdf)
    if not report["passed"]:
        raise ValueError(f"Demo preflight failed: {report['findings']}")
    state.revision_service.transition_lifecycle(user, rid, LifecycleState.RELEASED)
    return report


def _draft(state, user, session, project, observation):
    rid = observation["revision"]["revision_id"]
    intent = Proposal(
        operation_id=uuid4(),
        project_id=project,
        revision_id=rid,
        kind="ECR",
        evidence_token=observation["evidence_token"],
        require_pdf=True,
        title="Extend frame by 500 mm",
        description="The test equipment requires 3000 mm of frame length. Keep width and height.",
        solution="Change the four long rails from 2420 to 2920 mm.",
    )
    payload = Create(
        operation_id=intent.operation_id,
        project_id=project,
        revision_ids=[rid],
        title=intent.title,
        details=Details(description=intent.description, solution=intent.solution),
    )
    with state.database.transaction() as c:
        grant = delegation.issue(c, user, session, "Demo frame reviewer", "draft", 5)
        actor, agent = delegation.authenticate(c, grant["token"])
        result = delegation.propose(
            Changes(state, c, actor),
            state.manifest_service,
            agent,
            intent.model_dump(mode="json"),
            payload.model_dump(mode="json"),
        )
        delegation.revoke(c, user, grant["id"])
        return result


def _preview(state, user, rid):
    args = state.database, state.authorization_service, user, rid
    report = bom_reports.bom_report(*args)
    rows = report["views"]["direct"]
    mappings = [
        dict(
            revision_id=row.get("component_revision_id", rid),
            item_code=f"TEST-{row['item_number']}-{row['revision_label']}",
            source_uom="ea",
            uom="Nos",
            conversion_factor="1",
        )
        for row in [report, *rows]
    ]
    preview = erp_preview.preview(*args, report["token"], mappings)
    if not preview["ready_for_review"] or len(preview["rows"]) != 3:
        raise ValueError("Incomplete demo BOM or offline mapping")
    return preview


def _seed(state, project, session, user, folder):
    def save(name, record):
        (folder / f"{name}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    item = state.item_service.create_item(
        kind=ItemKind.ASSEMBLY,
        name="Modular equipment frame",
        description="Demo frame in SHS 40 x 40 x 2 mm",
        created_by=user.id,
        project_id=project,
    )
    prior = {}
    rid = item.current_revision_id
    for letter in "AB":
        if letter == "B":
            rev, _ = state.revision_service.create_next_revision(
                user, item.id, "Extend the frame by 500 mm"
            )
            rid = rev.id
        model = json.loads((FIXTURES / f"{letter}.json").read_text(encoding="utf-8"))
        manifest = _publish(state, user, item, rid, letter, model, prior)
        save(f"{letter}-manifest", manifest)
        attach_preview(
            state, user, rid, manifest["source_file_id"], letter, FIXTURES, manifest["members"]
        )
        _verify(state, user, rid, manifest, model, letter)
        for m in manifest["members"]:
            if prior.get(m["member_id"], {}).get("target_revision_id") != m["target_revision_id"]:
                _release(state, user, m["target_revision_id"])
        prior = {m["member_id"]: m for m in manifest["members"]}
        save(f"{letter}-preflight", _release(state, user, rid, True))
        with state.database.connection() as c:
            c.execute("BEGIN")
            observation = evidence.observe(c, state.manifest_service, user, rid, True)
        save(f"{letter}-evidence", observation)
        save(f"{letter}-erp-preview", _preview(state, user, rid))
        if letter == "A":
            save("draft", _draft(state, user, session, project, observation))
    save(
        "comparison",
        comparison.compare_revisions(
            state.database, state.authorization_service, user, item.current_revision_id, rid
        ),
    )
    return item.id, rid


def install_demo(directory, serve, port):
    """CLI entry point. Bind the process to new paths before creating the ASGI app."""
    if serve:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
            _install(directory, port, listener)
    else:
        _install(directory, port, None)


def _install(directory, port, listener):
    if "forgepdm.main" in sys.modules:
        raise RuntimeError("Run the demo in a separate CLI process")
    directory = directory.absolute()
    directory.mkdir(mode=0o700, exist_ok=False)
    db = directory / "demo.sqlite3"
    files = directory / "files"
    os.environ.update(
        FORGEPDM_DATABASE=str(db), FORGEPDM_FILE_ROOT=str(files), FORGEPDM_SUPPLIER_LOOKUP="0"
    )
    from forgepdm.main import app

    state = app.state
    password = secrets.token_urlsafe(18)
    project = _bootstrap(state.database, password)
    session, user, _ = state.auth_service.login("demo", password)
    try:
        item, rid = _seed(state, project, session, user, directory)
    finally:
        state.auth_service.logout(session, user.id)
    print(f"Demo created in {directory}\nLogin demo\nPassword {password}")
    print(f"Open http://127.0.0.1:{port}/app/#item={item}&revision={rid}", flush=True)
    if listener is not None:
        import uvicorn

        uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port)).run(sockets=[listener])
    else:
        print("Start on Linux or macOS with")
        print(
            f"FORGEPDM_DATABASE={shlex.quote(str(db))} FORGEPDM_FILE_ROOT={shlex.quote(str(files))} FORGEPDM_SUPPLIER_LOOKUP=0 python -m uvicorn forgepdm.main:app --host 127.0.0.1 --port {port}"
        )
