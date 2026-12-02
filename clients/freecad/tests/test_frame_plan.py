from copy import deepcopy

from freecad.forgepdm.frame_plan import plan


def case():
    row = dict(geometry_hash="shape", family="Tube", size="40", finished_length_mm=500)
    member = dict(member_id="m", row=row, occurrences=[dict(occurrence_id="o", placement=[0])])
    old = dict(
        member_id="m",
        fabrication=deepcopy(row),
        occurrences=deepcopy(member["occurrences"]),
        target_revision_id="r",
        target_dataset_id="d",
    )
    return (
        member,
        {"m": old},
        {"r": dict(native_dataset_id="d", lifecycle_state="working", checkout=None)},
    )


def test_placement_labels_pid_and_visibility_do_not_republish_members():
    member, old, states = case()
    member["occurrences"][0]["placement"] = [99]
    member["row"].update(label="renamed", pid="5", visible=False)
    result = plan([member], old, states, "u")[0]
    assert result["status"] == "Unchanged" and result["target"] == "reuse"


def test_length_change_and_released_successor():
    member, old, states = case()
    member["row"]["finished_length_mm"] = 700
    assert plan([member], old, states, "u")[0]["target"] == "mapped"
    states["r"]["lifecycle_state"] = "released"
    assert plan([member], old, states, "u")[0]["target"] == "next"


def test_membership_change_reuses_exact_part_but_requires_review():
    member, old, states = case()
    member["occurrences"].append(dict(occurrence_id="two"))
    result = plan([member], old, states, "u")[0]
    assert result["status"] == "Quantity / occurrences" and result["target"] == "reuse"


def test_server_change_requires_review_and_conflict_identifies_other_owner():
    member, old, states = case()
    states["r"]["native_dataset_id"] = "new"
    assert plan([member], old, states, "u")[0]["status"].startswith("Server changed")
    member["row"]["geometry_hash"] = "changed"
    states["r"]["checkout"] = dict(user_id="other")
    assert plan([member], old, states, "u")[0]["status"].startswith("Blocked")


def test_physical_snapshot_change_requires_mapping_review():
    member, old, states = case()
    old["m"].update(
        description="Steel", material_revision_id="M", physical_material=dict(density="7800")
    )
    states["r"]["description"] = dict(
        description="Steel", material_revision_id="M", physical_material=dict(density="7900")
    )
    assert plan([member], old, states, "u")[0]["status"].startswith("Server changed")
