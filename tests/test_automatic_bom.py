"""Automatic BOM outcomes share native publication and replay transactions."""

import io

from conftest import create_item
from test_atomic_checkin import DATA, intent, service

from forgepdm.application import automatic_bom


def configure_new(backend, assembly):
    return automatic_bom.configure(
        backend.bom,
        backend.users["editor"],
        assembly.current_revision_id,
        enabled=True,
        version=0,
        exclusions=[],
        initialize=True,
    )


def test_automatic_upload_counts_the_array_and_source_then_replays(backend):
    user = backend.users["editor"]
    part = create_item(backend)
    assembly = create_item(backend, kind="assembly")
    revision = assembly.current_revision_id
    assert configure_new(backend, assembly)["enabled"]

    dataset = service(backend).check_in(**intent(backend, part))["dataset"]
    pin = [part.current_revision_id, dataset["id"], dataset["files"][0]["id"], "Body"]
    references = [
        dict(
            object_name="Source", property_name="LinkedObject", **dict(zip(automatic_bom.PIN, pin))
        )
    ]
    candidates = [
        dict(key=f"occurrence:{i}", object_name="Source", kind="array" if i else "link", pin=pin)
        for i in range(6)
    ]
    args = intent(
        backend,
        assembly,
        references=references,
        keep_checkout=True,
        bom_candidate={"policy_version": 1, "occurrences": candidates},
    )
    uploaded = service(backend).check_in(**args)
    assert uploaded["automatic_bom"]["status"] == "updated"
    initial = backend.bom.get_bom(user, revision)
    assert initial[0]["quantity"] == "6"
    assert backend.revisions.current_checkout(user, revision) is not None
    assert service(backend).check_in(**dict(args, source=io.BytesIO(DATA))) == uploaded

    current = service(backend).check_in(
        **intent(
            backend,
            assembly,
            references=references,
            keep_checkout=True,
            bom_candidate=args["bom_candidate"],
        )
    )
    assert current["automatic_bom"]["status"] == "current"
    assert backend.bom.get_bom(user, revision) == initial
    snapshot = backend.bom.synchronization_snapshot(user, revision)
    manual = dict(component_revision_id=part.current_revision_id, quantity=5, position=1)
    policy = automatic_bom.configure(
        backend.bom,
        user,
        revision,
        enabled=True,
        version=1,
        exclusions=["occurrence:0"],
        source_dataset_id=current["dataset"]["id"],
        lines=[manual],
        snapshot={
            "expected_checkout_id": snapshot["checkout_id"],
            "expected_token": snapshot["token"],
        },
    )
    assert policy["exclusions"] == ["occurrence:0"]
    final = service(backend).check_in(
        **intent(
            backend,
            assembly,
            references=references,
            bom_candidate={"policy_version": 2, "occurrences": candidates[:-1]},
        )
    )
    assert final["automatic_bom"]["status"] == "updated"
    assert backend.bom.get_bom(user, revision)[0]["quantity"] == "4"
    assert backend.revisions.current_checkout(user, revision) is None


def test_failed_automatic_bom_keeps_manual_lines_but_checks_in_cad(backend):
    user = backend.users["editor"]
    assembly = create_item(backend, kind="assembly")
    part = create_item(backend)
    revision = assembly.current_revision_id
    configure_new(backend, assembly)
    manual = backend.bom.replace_bom(
        user,
        revision,
        [dict(component_revision_id=part.current_revision_id, quantity=3, position=1)],
    )
    args = intent(backend, assembly, bom_candidate={"policy_version": 1, "occurrences": []})
    result = service(backend).check_in(**args)
    assert result["automatic_bom"]["status"] == "needs_review"
    assert "outside automatic publication" in result["automatic_bom"]["reason"]
    assert backend.bom.get_bom(user, revision) == manual
    assert backend.revisions.current_checkout(user, revision) is None
    with backend.database.connection() as connection:
        assert automatic_bom.read(connection, revision)["result"] == result["automatic_bom"]
    assert service(backend).check_in(**dict(args, source=io.BytesIO(DATA))) == result


def test_bom_savepoint_rolls_back_partial_replacement_on_cycle(backend):
    user = backend.users["editor"]
    assembly = create_item(backend, kind="assembly")
    revision = assembly.current_revision_id
    configure_new(backend, assembly)
    initial = service(backend).check_in(
        **intent(
            backend,
            assembly,
            keep_checkout=True,
            bom_candidate={"policy_version": 1, "occurrences": []},
        )
    )["dataset"]
    pin = [revision, initial["id"], initial["files"][0]["id"], "Body"]
    reference = dict(
        object_name="Self", property_name="LinkedObject", **dict(zip(automatic_bom.PIN, pin))
    )
    candidate = {
        "policy_version": 1,
        "occurrences": [
            dict(key="self", object_name="Self", kind="link", pin=pin),
        ],
    }
    result = service(backend).check_in(
        **intent(
            backend,
            assembly,
            references=[reference],
            bom_candidate=candidate,
        )
    )
    assert result["automatic_bom"]["status"] == "needs_review"
    assert "cycle" in result["automatic_bom"]["reason"]
    assert backend.bom.get_bom(user, revision) == []
    assert backend.revisions.current_checkout(user, revision) is None


def test_next_revision_inherits_exclusions_and_pauses_for_missing_occurrence(backend):
    from forgepdm.domain.entities import LifecycleState

    user = backend.users["editor"]
    assembly = create_item(backend, kind="assembly")
    revision_a = assembly.current_revision_id
    first = service(backend).check_in(**intent(backend, assembly, keep_checkout=True))
    snapshot = backend.bom.synchronization_snapshot(user, revision_a)
    automatic_bom.configure(
        backend.bom,
        user,
        revision_a,
        enabled=True,
        version=0,
        exclusions=["array:reviewed"],
        source_dataset_id=first["dataset"]["id"],
        lines=[],
        snapshot={
            "expected_checkout_id": snapshot["checkout_id"],
            "expected_token": snapshot["token"],
        },
    )
    backend.revisions.check_in(user, revision_a, "Finished")
    backend.revisions.transition_lifecycle(user, revision_a, LifecycleState.RELEASED)
    next_revision, _ = backend.revisions.create_next_revision(user, assembly.id, "Revise pattern")
    with backend.database.connection() as connection:
        policy = automatic_bom.read(connection, next_revision.id)
    assert policy["enabled"] and policy["exclusions"] == ["array:reviewed"]
    item = backend.items.get_item(assembly.id)[0]
    result = service(backend).check_in(
        **intent(
            backend,
            item,
            bom_candidate={"policy_version": policy["version"], "occurrences": []},
        )
    )
    assert result["automatic_bom"]["status"] == "needs_review"
    assert "exclusion changed" in result["automatic_bom"]["reason"]
    assert backend.bom.get_bom(user, next_revision.id) == []
