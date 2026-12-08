"""Frame publication commits source, member identities and recovery as one unit."""

import hashlib
import io
import json
from uuid import uuid4
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from conftest import create_item

from forgepdm.application.frame_publications import FramePublicationService
from forgepdm.domain.entities import Conflict, Forbidden, NotFound


def fixture(backend, count=1):
    b = backend
    b.storage.max_upload_bytes = 1024**2
    item = create_item(b, kind="assembly")
    user = b.users["editor"]
    checkout = b.revisions.require_checkout_owner(user, item.current_revision_id)
    source = ET.Element("Document")
    source_objects = ET.SubElement(source, "Objects")
    data = ET.SubElement(source, "ObjectData")
    meta = ET.SubElement(data, "Object", name="ForgePDM_Metadata")
    properties = ET.SubElement(meta, "Properties")
    prop = ET.SubElement(properties, "Property", name="RevisionId")
    ET.SubElement(prop, "String", value=item.current_revision_id)
    members = []
    files = {}
    for i in range(count):
        mid, oid = str(uuid4()), str(uuid4())
        name = "Beam" + str(i)
        ET.SubElement(source_objects, "Object", name=name, type="Part::FeaturePython")
        obj = ET.SubElement(data, "Object", name=name)
        prop = ET.SubElement(ET.SubElement(obj, "Properties"), "Property", name="PDMFrameIdentity")
        ET.SubElement(
            prop, "String", value=json.dumps(dict(format=1, member_id=mid, occurrence_id=oid))
        )
        properties = obj.find("Properties")
        prop = ET.SubElement(properties, "Property", name="Proxy")
        ET.SubElement(prop, "Python", module="freecad.frameforge.profile", **{"class": "Profile"})
        prop = ET.SubElement(properties, "Property", name="FrameforgeVersion")
        ET.SubElement(prop, "String", value="0.2.1")
        payload = native(
            b'<Document><Objects><Object name="Member" type="Part::Feature"/></Objects><ObjectData/></Document>'
        )
        files["members/" + mid + ".FCStd"] = payload
        members.append(
            dict(
                member_id=mid,
                occurrences=[
                    dict(
                        occurrence_id=oid,
                        object_name=name,
                        feature_name=name,
                        placement=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
                    )
                ],
                description="Square hollow 40x40x2",
                content_hash=hashlib.sha256(payload).hexdigest(),
                byte_size=len(payload),
                volume_mm3=152000,
                fabrication={"material_text": "Steel"},
            )
        )
    payload = native(ET.tostring(source))
    files["frame.FCStd"] = payload
    intent = dict(
        operation_id=str(uuid4()),
        expected_checkout_id=checkout.id,
        expected_checkout_version=checkout.version,
        content_hash=hashlib.sha256(payload).hexdigest(),
        byte_size=len(payload),
        keep_checkout=True,
        members=members,
        project_id=b.project_id,
    )
    svc = FramePublicationService(b.database, b.storage, b.authorization, b.revisions)
    return svc, user, item.current_revision_id, intent, files


def native(xml):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr("Document.xml", xml)
    return buffer.getvalue()


def bundle(files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        for name, payload in files.items():
            z.writestr(name, payload)
    buffer.seek(0)
    return buffer


def test_frame_atomic_new_members_and_replay(backend):
    svc, user, rid, intent, files = fixture(backend, 2)
    result = svc.publish(user, rid, intent, bundle(files))
    assert len(result["manifest"]["members"]) == 2
    assert svc.publish(user, rid, intent, io.BytesIO(b"not needed on replay")) == result
    assert svc.status(user, rid, intent["operation_id"]) == result
    assert svc.manifest(user, result["frame"]["dataset"]["id"]) == result["manifest"]
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 3
        assert c.execute("SELECT count(*) FROM datasets").fetchone()[0] == 3
    assert backend.revisions.require_checkout_owner(user, rid)


def test_new_members_inherit_registered_master_project_without_prompt_payload(backend):
    svc, user, rid, intent, files = fixture(backend, 2)
    intent.pop("project_id")
    result = svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        for member in result["manifest"]["members"]:
            projects = c.execute(
                "SELECT project_id FROM project_items WHERE item_id=?", (member["item_id"],)
            ).fetchall()
            assert [r[0] for r in projects] == [backend.project_id]
    assert svc.publish(user, rid, intent, bundle(files)) == result


def test_existing_member_upload_does_not_require_project_creation_access(backend):
    from forgepdm.application.descriptions import DescriptionService

    svc, user, rid, intent, files = fixture(backend)
    target = svc.publish(user, rid, intent, bundle(files))["manifest"]["members"][0]
    intent.pop("project_id")
    intent["operation_id"] = str(uuid4())
    lease = backend.revisions.require_checkout_owner(user, target["target_revision_id"])
    intent["members"][0].update(
        target_revision_id=target["target_revision_id"],
        expected_checkout_id=lease.id,
        expected_checkout_version=lease.version,
        expected_description_token=DescriptionService(
            backend.database, backend.authorization, backend.revisions
        ).read(user, target["target_revision_id"])["token"],
    )
    result = svc.publish(user, rid, intent, bundle(files))
    assert result["manifest"]["members"][0]["item_id"] == target["item_id"]
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 2


def test_legacy_explicit_project_cannot_assign_members_outside_master(backend):
    svc, user, rid, intent, files = fixture(backend)
    intent["project_id"] = str(uuid4())
    with pytest.raises(Conflict, match="belong to the master"):
        svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 1


def test_frame_failure_rolls_back_items_counters_datasets_and_checkout(backend):
    svc, user, rid, intent, files = fixture(backend, 2)
    intent["keep_checkout"] = False
    intent["members"][1]["material_revision_id"] = str(uuid4())
    with pytest.raises((Forbidden, NotFound)):
        svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM datasets").fetchone()[0] == 0
        assert c.execute("SELECT count(*) FROM frame_publications").fetchone()[0] == 0
        assert (
            c.execute("SELECT next_value FROM series_counters WHERE series='P'").fetchone() is None
        )
    assert backend.revisions.require_checkout_owner(user, rid)


def test_frozen_intent_hash_and_source_occurrence_are_verified(backend):
    svc, user, rid, intent, files = fixture(backend)
    intent["members"][0]["occurrences"][0]["occurrence_id"] = str(uuid4())
    with pytest.raises(Conflict, match="frozen source"):
        svc.publish(user, rid, intent, bundle(files))


def test_changed_replay_and_viewer_cannot_publish(backend):
    svc, user, rid, intent, files = fixture(backend)
    svc.publish(user, rid, intent, bundle(files))
    intent["keep_checkout"] = False
    with pytest.raises(Conflict, match="different intent"):
        svc.publish(user, rid, intent, bundle(files))
    intent["operation_id"] = str(uuid4())
    with pytest.raises(Forbidden):
        svc.publish(backend.users["viewer"], rid, intent, bundle(files))


def test_checkin_releases_parent_and_all_new_member_checkouts(backend):
    svc, user, rid, intent, files = fixture(backend)
    intent["keep_checkout"] = False
    result = svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        for revision in [rid] + [m["target_revision_id"] for m in result["manifest"]["members"]]:
            assert c.execute(
                "SELECT released_at FROM checkouts WHERE revision_id=?", (revision,)
            ).fetchone()[0]


def test_frame_member_mass_uses_assigned_density_and_finished_volume(backend):
    from test_physical_materials import physical

    from forgepdm.application.descriptions import DescriptionService
    from forgepdm.application.physical_materials import PhysicalMaterialService
    from forgepdm.domain.entities import ItemKind

    svc, user, rid, intent, files = fixture(backend)
    material = backend.items.create_item(
        kind=ItemKind.PART,
        number_series="M",
        name="C15 stock",
        description="C15 stock",
        created_by=user.id,
        physical_material=physical(),
    )
    member = intent["members"][0]
    member.update(
        material_revision_id=material.current_revision_id,
        material_token=DescriptionService(
            backend.database, backend.authorization, backend.revisions
        ).read(user, material.current_revision_id)["token"],
    )
    result = svc.publish(user, rid, intent, bundle(files))
    target = result["manifest"]["members"][0]
    assert float(target["mass_kg"]) == pytest.approx(152000 * 7800 / 1e9)
    mass = PhysicalMaterialService(backend.database, backend.authorization, backend.revisions).mass(
        user, target["target_revision_id"]
    )
    assert mass["mass_kg"] == target["mass_kg"] and mass["basis"] == "frame_source_volume_density"
    assert target["description"] == "C15 stock"  # Preserve the existing P/M description rule.


def test_existing_member_update_and_explicit_next_revision_are_atomic(backend):
    from forgepdm.application.descriptions import DescriptionService
    from forgepdm.domain.entities import LifecycleState

    svc, user, rid, intent, files = fixture(backend)
    result = svc.publish(user, rid, intent, bundle(files))
    part = result["manifest"]["members"][0]
    target = part["target_revision_id"]
    intent["operation_id"] = str(uuid4())
    member = intent["members"][0]
    lease = backend.revisions.require_checkout_owner(user, target)
    member.update(
        target_revision_id=target,
        expected_checkout_id=lease.id,
        expected_checkout_version=lease.version,
        expected_description_token=DescriptionService(
            backend.database, backend.authorization, backend.revisions
        ).read(user, target)["token"],
    )
    result = svc.publish(user, rid, intent, bundle(files))
    assert result["manifest"]["members"][0]["target_revision_id"] == target
    backend.revisions.check_in(user, target, "finish member")
    backend.revisions.transition_lifecycle(user, target, LifecycleState.RELEASED)
    intent["operation_id"] = str(uuid4())
    with pytest.raises(Conflict):
        svc.publish(user, rid, intent, bundle(files))
    member["next_revision"] = True
    result = svc.publish(user, rid, intent, bundle(files))
    assert result["manifest"]["members"][0]["revision_label"] == "B"
    assert result["manifest"]["members"][0]["target_revision_id"] != target


def test_corrupt_bundle_and_duplicate_occurrence_leave_no_metadata(backend):
    svc, user, rid, intent, files = fixture(backend)
    files["frame.FCStd"] += b"corrupt declared bytes"
    with pytest.raises(ValueError):
        svc.publish(user, rid, intent, bundle(files))
    intent["members"][0]["occurrences"] *= 2
    with pytest.raises(ValueError, match="duplicate frame occurrence"):
        svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM datasets").fetchone()[0] == 0


def test_reuse_preserves_exact_member_pin_without_checkout_or_new_dataset(backend):
    from forgepdm.domain.entities import LifecycleState

    svc, user, rid, intent, files = fixture(backend)
    intent["members"][0]["fabrication"]["geometry_hash"] = "geometry-proof"
    result = svc.publish(user, rid, intent, bundle(files))
    existing = result["manifest"]["members"][0]
    target = existing["target_revision_id"]
    backend.revisions.check_in(user, target, "finish")
    backend.revisions.transition_lifecycle(user, target, LifecycleState.RELEASED)
    intent["operation_id"] = str(uuid4())
    member = intent["members"][0]
    member.update(
        reuse=True,
        target_revision_id=target,
        target_dataset_id=existing["target_dataset_id"],
        target_file_id=existing["target_file_id"],
    )
    result = svc.publish(user, rid, intent, bundle(files))
    assert result["manifest"]["members"][0]["target_dataset_id"] == existing["target_dataset_id"]
    with backend.database.connection() as c:
        assert (
            c.execute("SELECT count(*) FROM datasets WHERE revision_id=?", (target,)).fetchone()[0]
            == 1
        )
        assert c.execute("SELECT count(*) FROM frame_member_derivations").fetchone()[0] == 2
    member["fabrication"]["geometry_hash"] = "different geometry"
    intent["operation_id"] = str(uuid4())
    with pytest.raises(Conflict, match="differs"):
        svc.publish(user, rid, intent, bundle(files))


def test_mapped_material_snapshot_survives_catalog_edit_until_explicit_refresh(backend):
    from test_physical_materials import physical, services

    from forgepdm.domain.entities import ItemKind

    svc, user, rid, intent, files = fixture(backend)
    descriptions, links = services(backend)
    material = backend.items.create_item(
        kind=ItemKind.PART,
        number_series="M",
        name="C15",
        description="C15",
        created_by=user.id,
        physical_material=physical(),
    )
    mrid = material.current_revision_id
    member = intent["members"][0]
    member.update(material_revision_id=mrid, material_token=descriptions.read(user, mrid)["token"])
    first = svc.publish(user, rid, intent, bundle(files))["manifest"]["members"][0]
    links.save(user, mrid, physical("7900"), links.read(user, mrid)["token"])
    descriptions.save(user, mrid, "C15 updated", None, descriptions.read(user, mrid)["token"])
    target = first["target_revision_id"]
    lease = backend.revisions.require_checkout_owner(user, target)
    member.update(
        target_revision_id=target,
        expected_checkout_id=lease.id,
        expected_checkout_version=lease.version,
        expected_description_token=descriptions.read(user, target)["token"],
        material_token=descriptions.read(user, mrid)["token"],
        keep_material_snapshot=True,
    )
    intent["operation_id"] = str(uuid4())
    kept = svc.publish(user, rid, intent, bundle(files))["manifest"]["members"][0]
    assert kept["physical_material"]["density_kg_m3"] == "7800"
    assert kept["description"] == "C15" and kept["mass_kg"] == first["mass_kg"]
    member.update(
        keep_material_snapshot=False,
        expected_description_token=descriptions.read(user, target)["token"],
    )
    intent["operation_id"] = str(uuid4())
    refreshed = svc.publish(user, rid, intent, bundle(files))["manifest"]["members"][0]
    assert refreshed["description"] == "C15 updated"
    assert refreshed["physical_material"]["density_kg_m3"] == "7900"


def test_http_frame_contract_authorization_receipts_and_invalid_bundle(backend, monkeypatch):
    from fastapi.testclient import TestClient

    from forgepdm.api.v1.routes import current_user
    from forgepdm.main import create_app

    svc, user, rid, intent, files = fixture(backend)
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(backend.storage.root))
    app = create_app(backend.database.path)
    with TestClient(app) as client:
        assert client.get("/api/v1/capabilities/frame-publications").status_code == 401
        app.dependency_overrides[current_user] = lambda: user
        assert client.get("/api/v1/capabilities/frame-publications").json()["atomic_frame_members"]
        endpoint = f"/api/v1/revisions/{rid}/frame-publications"
        bad = client.post(
            endpoint,
            data={"intent_json": json.dumps(intent)},
            files={"file": ("frame.zip", b"bad")},
        )
        assert bad.status_code == 422
        result = client.post(
            endpoint,
            data={"intent_json": json.dumps(intent)},
            files={"file": ("frame.zip", bundle(files).read())},
        )
        assert result.status_code == 200, result.text
        value = result.json()
        target = value["manifest"]["members"][0]["target_revision_id"]
        checked = client.post(
            f"/api/v1/revisions/{rid}/frame-publication-preflight", json={"revision_ids": [target]}
        )
        assert (
            client.post(
                f"/api/v1/revisions/{rid}/frame-publication-preflight",
                json={"revision_ids": [target] * 1001},
            ).status_code
            == 422
        )
        assert checked.status_code == 200, checked.text
        assert checked.json()[target]["checkout"]["user_id"] == user.id
        assert client.get(endpoint + "/" + intent["operation_id"]).json() == value
        dataset = value["manifest"]["source_dataset_id"]
        assert client.get(f"/api/v1/datasets/{dataset}/frame-members").json() == value["manifest"]
        app.dependency_overrides[current_user] = lambda: backend.users["viewer"]
        intent["operation_id"] = str(uuid4())
        denied = client.post(
            endpoint,
            data={"intent_json": json.dumps(intent)},
            files={"file": ("frame.zip", bundle(files).read())},
        )
        assert denied.status_code == 403


def upload_v2(backend, count=1):
    svc, user, rid, intent, files = fixture(backend, count)
    intent["format"] = 2
    for member in intent["members"]:
        member["fabrication"]["geometry_hash"] = "geometry-proof"
    result = svc.publish(user, rid, intent, bundle(files))
    intent["operation_id"] = str(uuid4())
    intent["previous_operation_id"] = result["operation_id"]
    for member, saved in zip(intent["members"], result["manifest"]["members"]):
        member.update(
            target_revision_id=saved["target_revision_id"],
            target_dataset_id=saved["target_dataset_id"],
            target_file_id=saved["target_file_id"],
            reuse=True,
        )
    return svc, user, rid, intent, files, result


def test_v2_unchanged_checkin_releases_retained_leases_without_member_datasets(backend):
    svc, user, rid, intent, files, result = upload_v2(backend)
    target = intent["members"][0]["target_revision_id"]
    intent["keep_checkout"] = False
    checked = svc.publish(user, rid, intent, bundle(files))
    assert (
        checked["manifest"]["members"][0]["target_dataset_id"]
        == result["manifest"]["members"][0]["target_dataset_id"]
    )
    assert checked["held_checkouts"] == []
    with backend.database.connection() as c:
        assert (
            c.execute("SELECT count(*) FROM datasets WHERE revision_id=?", (target,)).fetchone()[0]
            == 1
        )
        assert (
            c.execute(
                "SELECT count(*) FROM checkouts WHERE revision_id=? AND released_at IS NULL",
                (target,),
            ).fetchone()[0]
            == 0
        )
    assert svc.publish(user, rid, intent, bundle(files)) == checked


def test_v2_stale_retained_lease_blocks_release(backend):
    svc, user, rid, intent, files, _ = upload_v2(backend)
    backend.revisions.renew_checkout(user, intent["members"][0]["target_revision_id"])
    intent["keep_checkout"] = False
    with pytest.raises(Conflict, match="checkout changed"):
        svc.publish(user, rid, intent, bundle(files))
    assert backend.revisions.require_checkout_owner(user, rid)


def test_v2_acquisitions_roll_back_on_later_member_conflict(backend):
    svc, user, rid, intent, files, _ = upload_v2(backend, 2)
    intent["previous_operation_id"] = None
    for member in intent["members"]:
        target = member["target_revision_id"]
        backend.revisions.release_checkout(user, target)
        state = svc.preflight(user, rid, [target])[target]
        member.update(
            reuse=False,
            acquire_checkout=True,
            expected_native_dataset_id=state["native_dataset_id"],
            expected_description_token=state["description"]["token"],
        )
    intent["members"][1]["expected_native_dataset_id"] = str(uuid4())
    with pytest.raises(Conflict, match="snapshot changed"):
        svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        for member in intent["members"]:
            assert (
                c.execute(
                    "SELECT count(*) FROM checkouts WHERE revision_id=? AND released_at IS NULL",
                    (member["target_revision_id"],),
                ).fetchone()[0]
                == 0
            )
    intent["members"][1]["expected_native_dataset_id"] = svc.preflight(
        user, rid, [intent["members"][1]["target_revision_id"]]
    )[intent["members"][1]["target_revision_id"]]["native_dataset_id"]
    result = svc.publish(user, rid, intent, bundle(files))
    assert len(result["held_checkouts"]) == 2


def test_v2_preflight_does_not_acquire_checkout(backend):
    svc, user, rid, intent, _, _ = upload_v2(backend)
    target = intent["members"][0]["target_revision_id"]
    backend.revisions.release_checkout(user, target)
    state = svc.preflight(user, rid, [target])[target]
    assert state["checkout"] is None
    assert state["native_dataset_id"] == intent["members"][0]["target_dataset_id"]


def test_v2_does_not_release_unrelated_member_checkout(backend):
    svc, user, rid, intent, files, _ = upload_v2(backend)
    intent["previous_operation_id"] = None
    intent["keep_checkout"] = False
    target = intent["members"][0]["target_revision_id"]
    lease = backend.revisions.require_checkout_owner(user, target)
    svc.publish(user, rid, intent, bundle(files))
    assert backend.revisions.require_checkout_owner(user, target).id == lease.id


def test_v2_checkout_race_is_rejected(backend):
    svc, user, rid, intent, files, _ = upload_v2(backend)
    member = intent["members"][0]
    target = member["target_revision_id"]
    backend.revisions.release_checkout(user, target)
    state = svc.preflight(user, rid, [target])[target]
    member.update(
        reuse=False,
        acquire_checkout=True,
        expected_native_dataset_id=state["native_dataset_id"],
        expected_description_token=state["description"]["token"],
    )
    backend.revisions.acquire_checkout(user, target)
    with pytest.raises(Conflict, match="checkout changed"):
        svc.publish(user, rid, intent, bundle(files))


def v3_fixture(backend, count=1):
    svc, user, rid, intent, files = fixture(backend, count)
    intent["format"] = 3
    for member in intent["members"]:
        row = dict(
            family="Square",
            size="40x40x2",
            geometry_hash="a" * 64,
            finished_length_mm=500.0,
            finished_volume_mm3=member["volume_mm3"],
        )
        member.update(
            fabrication=row,
            physical_material=None,
            grouping=dict(
                mode="automatic",
                representative_occurrence_id=member["occurrences"][0]["occurrence_id"],
                reason="Verified finished solids",
            ),
        )
        for occurrence in member["occurrences"]:
            occurrence.update(
                fabrication=row.copy(),
                alignment=occurrence["placement"][:],
                part_transform=occurrence["placement"][:],
                material_revision_id=None,
                physical_material=None,
                comparison=dict(
                    algorithm="rigid-solid-v1",
                    tolerance_mm=0.000001,
                    reference_hash="a" * 64,
                    candidate_hash="a" * 64,
                    topology=[1, 1, 6, 6, 12, 8],
                    difference_volumes_mm3=[0.0, 0.0],
                    volume_tolerance_mm3=member["volume_mm3"] * 1e-9,
                    boundary_verified=True,
                ),
            )
    return svc, user, rid, intent, files


def test_v3_grouped_manifest_replay_and_immutable_evidence(backend):
    svc, user, rid, intent, files = v3_fixture(backend, 2)
    # Keep two distinct source identities but collect them under one P member.
    leader, other = intent["members"]
    xml = ET.fromstring(ZipFile(io.BytesIO(files["frame.FCStd"])).read("Document.xml"))
    prop = xml.find(
        "./ObjectData/Object[@name='Beam1']/Properties/Property[@name='PDMFrameIdentity']/String"
    )
    value = json.loads(prop.get("value"))
    value["member_id"] = leader["member_id"]
    prop.set("value", json.dumps(value))
    files["frame.FCStd"] = native(ET.tostring(xml))
    intent.update(
        content_hash=hashlib.sha256(files["frame.FCStd"]).hexdigest(),
        byte_size=len(files["frame.FCStd"]),
    )
    leader["occurrences"].extend(other["occurrences"])
    intent["members"] = [leader]
    files.pop("members/" + other["member_id"] + ".FCStd")
    result = svc.publish(user, rid, intent, bundle(files))
    manifest = result["manifest"]
    assert manifest["format"] == 2 and len(manifest["members"]) == 1
    assert manifest["members"][0]["occurrences"] == leader["occurrences"]
    assert svc.publish(user, rid, intent, io.BytesIO(b"lost response replay")) == result
    assert svc.manifest(user, result["frame"]["dataset"]["id"]) == manifest
    assert len(result["held_checkouts"]) == 1


@pytest.mark.parametrize(
    "change,match",
    [
        ("reflection", "reflection"),
        ("scale", "scaling"),
        ("shear", "scaling"),
        ("translation", "part transform"),
        ("bottom", "homogeneous"),
        ("hash", "incompatible"),
        ("length", "incompatible"),
        ("section", "incompatible"),
        ("volume", "incompatible"),
        ("material", "incompatible"),
        ("physical", "incompatible"),
        ("tolerance", "tolerance_mm"),
        ("boundary", "boundary_verified"),
        ("representative", "representative"),
    ],
)
def test_v3_rejects_invalid_group_evidence_before_mutation(backend, change, match):
    svc, user, rid, intent, files = v3_fixture(backend)
    member = intent["members"][0]
    occurrence = member["occurrences"][0]
    if change == "reflection":
        occurrence["alignment"][0] = -1
    if change == "scale":
        occurrence["alignment"][0] = 2
    if change == "shear":
        occurrence["alignment"][1] = 0.1
    if change == "translation":
        occurrence["part_transform"][3] = 1
    if change == "bottom":
        occurrence["alignment"][15] = 2
    if change == "hash":
        occurrence["comparison"]["candidate_hash"] = "b" * 64
    if change == "length":
        occurrence["fabrication"]["finished_length_mm"] += 0.002
    if change == "section":
        occurrence["fabrication"]["size"] = "different"
    if change == "volume":
        occurrence["comparison"]["difference_volumes_mm3"][0] = 10
    if change == "material":
        occurrence["material_revision_id"] = str(uuid4())
    if change == "physical":
        occurrence["physical_material"] = {"density_kg_m3": "7000"}
    if change == "tolerance":
        occurrence["comparison"]["tolerance_mm"] = 0.001
    if change == "boundary":
        occurrence["comparison"]["boundary_verified"] = False
    if change == "representative":
        member["grouping"]["representative_occurrence_id"] = str(uuid4())
    with pytest.raises(ValueError, match=match):
        svc.publish(user, rid, intent, bundle(files))
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM frame_publications").fetchone()[0] == 0
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 1


def test_v3_exact_reuse_preserves_pins_and_physical_snapshot(backend):
    svc, user, rid, intent, files = v3_fixture(backend)
    result = svc.publish(user, rid, intent, bundle(files))
    old = result["manifest"]["members"][0]
    intent.update(
        operation_id=str(uuid4()), previous_operation_id=result["operation_id"], keep_checkout=False
    )
    intent["members"][0].update(
        reuse=True,
        target_revision_id=old["target_revision_id"],
        target_dataset_id=old["target_dataset_id"],
        target_file_id=old["target_file_id"],
    )
    reused = svc.publish(user, rid, intent, bundle(files))
    assert reused["manifest"]["members"][0]["target_file_id"] == old["target_file_id"]
    assert reused["held_checkouts"] == []
    assert svc.manifest(user, result["frame"]["dataset"]["id"]) == result["manifest"]


def test_v3_automatic_reuse_rejects_another_frame(backend):
    svc, user, rid, intent, files = v3_fixture(backend)
    old = svc.publish(user, rid, intent, bundle(files))["manifest"]["members"][0]
    svc, user, rid, intent, files = v3_fixture(backend)
    intent["members"][0].update(
        reuse=True,
        target_revision_id=old["target_revision_id"],
        target_dataset_id=old["target_dataset_id"],
        target_file_id=old["target_file_id"],
    )
    with pytest.raises(Conflict, match="this frame's published mappings"):
        svc.publish(user, rid, intent, bundle(files))


def test_v3_automatic_group_cannot_merge_two_existing_p_numbers(backend):
    svc, user, rid, intent, files = v3_fixture(backend, 2)
    old = svc.publish(user, rid, intent, bundle(files))
    leader, other = intent["members"]
    xml = ET.fromstring(ZipFile(io.BytesIO(files["frame.FCStd"])).read("Document.xml"))
    prop = xml.find(
        "./ObjectData/Object[@name='Beam1']/Properties/Property[@name='PDMFrameIdentity']/String"
    )
    value = json.loads(prop.get("value"))
    value["member_id"] = leader["member_id"]
    prop.set("value", json.dumps(value))
    files["frame.FCStd"] = native(ET.tostring(xml))
    intent.update(
        operation_id=str(uuid4()),
        content_hash=hashlib.sha256(files["frame.FCStd"]).hexdigest(),
        byte_size=len(files["frame.FCStd"]),
    )
    leader["occurrences"].extend(other["occurrences"])
    leader.update(
        reuse=True,
        **{
            k: old["manifest"]["members"][0][k]
            for k in ("target_revision_id", "target_dataset_id", "target_file_id")
        },
    )
    intent["members"] = [leader]
    files.pop("members/" + other["member_id"] + ".FCStd")
    with pytest.raises(Conflict, match="cannot merge existing P-items"):
        svc.publish(user, rid, intent, bundle(files))
    assert len(svc.manifest(user, old["manifest"]["source_dataset_id"])["members"]) == 2


def test_frame_baseline_fence_preserves_replay_and_blocks_stale_master(backend):
    svc, user, rid, payload, files = fixture(backend)
    payload["expected_baseline"] = {"dataset_id": None, "file_id": None}
    first = svc.publish(user, rid, payload, bundle(files))
    assert svc.publish(user, rid, payload, bundle(files)) == first
    stale = dict(payload, operation_id=str(uuid4()))
    with pytest.raises(Conflict, match="newer native snapshot"):
        svc.publish(user, rid, stale, bundle(files))
