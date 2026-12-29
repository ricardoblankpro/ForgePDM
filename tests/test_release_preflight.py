"""Release checks read the published evidence without changing release policy."""

from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient
from test_atomic_checkin import intent, service
from test_automatic_bom import configure_new
from test_native_drawings import call

from forgepdm.application.manifests import ManifestService
from forgepdm.application.preflight import evaluate
from forgepdm.domain.entities import ItemKind, LifecycleState


def report(backend, item, *, require_pdf=False):
    manifests = ManifestService(backend.database, backend.authorization, backend.revisions)
    return evaluate(manifests, backend.users["viewer"], item.current_revision_id, require_pdf)


def codes(result):
    return [finding["code"] for finding in result["findings"]]


def assembly_case(backend):
    user = backend.users["editor"]
    part = create_item(backend)
    target = service(backend).check_in(**intent(backend, part))["dataset"]
    backend.revisions.transition_lifecycle(user, part.current_revision_id, LifecycleState.RELEASED)
    assembly = create_item(backend, kind="assembly")
    backend.bom.replace_bom(
        user,
        assembly.current_revision_id,
        [dict(position=1, component_revision_id=part.current_revision_id, quantity=1)],
    )
    reference = dict(
        object_name="Link",
        property_name="LinkedObject",
        target_revision_id=part.current_revision_id,
        target_dataset_id=target["id"],
        target_file_id=target["files"][0]["id"],
        target_object_name="Body",
    )
    return assembly, reference


def test_published_assembly_checks_repeat_and_pdf_matches_exact_upload(backend):
    backend.storage.max_upload_bytes = 16 * 1024**2
    assembly, ref = assembly_case(backend)
    args = intent(backend, assembly, references=[ref])
    result = call(backend, args)
    observed = report(backend, assembly, require_pdf=True)
    assert observed["passed"] and observed["findings"] == []
    assert observed == report(backend, assembly, require_pdf=True)
    assert observed["source"] == {
        "dataset_id": result["dataset"]["id"],
        "file_id": result["dataset"]["files"][0]["id"],
    }
    assert backend.items.get_item(assembly.id)[1].lifecycle_state == LifecycleState.WORKING
    backend.revisions.acquire_checkout(backend.users["editor"], assembly.current_revision_id)
    # Even identical native bytes published again have a different file identity.
    service(backend).check_in(**intent(backend, assembly, references=[ref]))
    assert codes(report(backend, assembly, require_pdf=True)) == ["stale_pdf"]
    assert report(backend, assembly)["passed"]


def test_missing_component_pin_is_advisory_and_does_not_block_release(backend):
    assembly, _ = assembly_case(backend)
    service(backend).check_in(**intent(backend, assembly))
    assert codes(report(backend, assembly, require_pdf=True)) == ["missing_pin", "missing_pdf"]
    backend.revisions.transition_lifecycle(
        backend.users["editor"], assembly.current_revision_id, LifecycleState.RELEASED
    )
    assert codes(report(backend, assembly)) == ["not_working", "missing_pin"]


def test_unreleased_bom_component_remains_visible_to_reviewer(backend):
    assembly, ref = assembly_case(backend)
    service(backend).check_in(**intent(backend, assembly, references=[ref]))
    backend.revisions.transition_lifecycle(
        backend.users["editor"], ref["target_revision_id"], LifecycleState.OBSOLETE
    )
    assert codes(report(backend, assembly)) == ["unreleased_component"]


def test_invalid_pin_cannot_use_a_file_from_another_dataset(backend):
    assembly, ref = assembly_case(backend)
    dataset = service(backend).check_in(**intent(backend, assembly, references=[ref]))["dataset"]
    with backend.database.transaction() as connection:
        connection.execute(
            "UPDATE dataset_references SET target_file_id=? WHERE dataset_id=?",
            (dataset["files"][0]["id"], dataset["id"]),
        )
    assert codes(report(backend, assembly)) == ["invalid_pin"]


def test_automatic_bom_review_and_lease_remain_open(backend):
    assembly = create_item(backend, kind="assembly")
    configure_new(backend, assembly)
    service(backend).check_in(**intent(backend, assembly, keep_checkout=True))
    editor = backend.users["editor"]
    lease = backend.revisions.current_checkout(editor, assembly.current_revision_id)
    assert codes(report(backend, assembly)) == ["active_checkout", "bom_needs_review"]
    assert backend.revisions.current_checkout(editor, assembly.current_revision_id) == lease


def test_legacy_missing_manifest_is_distinct_from_missing_native_upload(backend):
    item = create_item(backend)
    assert codes(report(backend, item)) == ["active_checkout", "missing_cad"]
    dataset = service(backend).check_in(**intent(backend, item))["dataset"]
    with backend.database.transaction() as connection:
        connection.execute("DELETE FROM dataset_manifests WHERE dataset_id=?", (dataset["id"],))
    assert codes(report(backend, item)) == ["missing_manifest"]


def test_material_needs_a_description_and_no_native_cad(backend):
    item = backend.items.create_item(
        kind=ItemKind.PART,
        number_series="M",
        name="Stock",
        description="",
        created_by=backend.users["editor"].id,
    )
    backend.revisions.check_in(backend.users["editor"], item.current_revision_id)
    assert report(backend, item)["passed"]
    with backend.database.transaction() as connection:
        connection.execute(
            "DELETE FROM revision_descriptions WHERE revision_id=?", (item.current_revision_id,)
        )
    assert codes(report(backend, item)) == ["missing_description"]


def test_preflight_api_hides_unreadable_component_and_source(backend):
    from forgepdm.main import create_app

    assembly, ref = assembly_case(backend)
    service(backend).check_in(**intent(backend, assembly, references=[ref]))
    with TestClient(create_app(backend.database.path)) as client:
        path = f"/api/v1/revisions/{assembly.current_revision_id}/release-preflight"
        assert client.get(path).status_code == 401
        token = client.post(
            "/api/v1/auth/login",
            json={"username": "viewer", "password": TEST_PASSWORD},
        ).json()["access_token"]
        client.headers.update({"Authorization": "Bearer " + token})
        response = client.get(path)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["passed"]
        assert codes(client.get(path, params={"require_pdf": True}).json()) == ["missing_pdf"]
        with backend.database.transaction() as connection:
            connection.execute(
                "DELETE FROM project_items WHERE item_id=(SELECT item_id FROM item_revisions WHERE id=?)",
                (ref["target_revision_id"],),
            )
        denied = client.get(path)
        assert denied.status_code == 404
        assert ref["target_revision_id"] not in denied.text
        with backend.database.transaction() as connection:
            connection.execute("DELETE FROM project_items WHERE item_id=?", (assembly.id,))
        assert client.get(path).json() == denied.json()
