"""Pure, conservative publication decisions for frame-derived managed parts."""

FIELDS = (
    "geometry_hash",
    "family",
    "size",
    "material_text",
    "nominal_length_mm",
    "finished_length_mm",
    "cut_angle_a",
    "cut_angle_b",
    "has_cutout",
    "finished_volume_mm3",
)


def plan(members, previous, states, actor):
    result = []
    for member in members:
        old = previous.get(member["member_id"])
        changes = []
        status, target = "New", "new"
        state = states.get(old["target_revision_id"], {}) if old else {}
        if old:
            changes = [
                key for key in FIELDS if member["row"].get(key) != old["fabrication"].get(key)
            ]
            if member.get("published_equivalent"):
                changes = []
            if member.get("material_changed"):
                changes.append("material snapshot")
            if not member["row"].get("geometry_hash"):
                changes.append("geometry evidence unavailable")
            membership = {o["occurrence_id"] for o in member["occurrences"]} != {
                o["occurrence_id"] for o in old["occurrences"]
            }
            status = (
                "Modified" if changes else "Quantity / occurrences" if membership else "Unchanged"
            )
            target = "mapped" if changes else "reuse"
            if changes and state.get("lifecycle_state") == "released":
                target = "next"
            description = state.get("description", {})
            server_changed = description and (
                description.get("description") != old.get("description")
                or description.get("material_revision_id") != old.get("material_revision_id")
                or description.get("physical_material") != old.get("physical_material")
            )
            if state.get("native_dataset_id") != old["target_dataset_id"] or server_changed:
                status = "Server changed — review mapping"
                target = "reuse" if not changes else "select"
            lease = state.get("checkout")
            if changes and lease and lease["user_id"] != actor:
                status = "Blocked — checked out by another user"
        result.append(
            dict(
                member=member,
                previous=old,
                target=target,
                status=status,
                changes=changes,
                state=state,
            )
        )
    return result


def choices(planned):
    return [
        dict(
            member=p["member"],
            previous=p["previous"],
            target=p["target"],
            description=p["previous"]["description"]
            if p["previous"]
            else "{} {} · {} mm".format(
                p["member"]["row"]["family"],
                p["member"]["row"]["size"],
                p["member"]["row"]["finished_length_mm"],
            ),
            material="keep"
            if p["previous"] and p["previous"].get("material_revision_id")
            else "none",
        )
        for p in planned
    ]
