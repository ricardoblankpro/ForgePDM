"""Contextual, identifier-free hover text. No GUI, network or CAD writes."""

from datetime import datetime, timedelta, timezone
from html import escape


def timestamp(value):
    try:
        result = datetime.fromisoformat(value)
        return result if result.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def local_time(value, now, *, expiry=False, zone=None):
    value = timestamp(value)
    if value is None:
        return "Unknown"
    value, today = value.astimezone(zone), now.astimezone(zone).date()
    date = value.date()
    day = (
        "Today"
        if date == today
        else "Yesterday"
        if date == today - timedelta(days=1)
        else value.strftime("%Y-%m-%d")
    )
    if expiry:
        return "{} at {}".format(
            day.lower() if day in ("Today", "Yesterday") else day, value.strftime("%H:%M")
        )
    return "{}, {}".format(day, value.strftime("%H:%M"))


def render(remote, local, checked_at, *, context=None, now=None, stale=None, zone=None):
    now = now or datetime.now(timezone.utc)
    remote, local, context = remote or {}, local or {}, context or {}
    available = remote.get("available") is True
    fresh = available and not stale
    identity = remote if available else context
    number, revision = identity.get("item_number"), identity.get("revision_label")
    lines = ["{} · Revision {}".format(number, revision)] if number and revision else ["ForgePDM"]
    description = context.get("description", "")
    if description:
        lines.append(description)
    if context.get("frame_member"):
        lines.append("Geometry editing: FrameForge master document")
    if context.get("contained_fastener"):
        lines.append("Editing status: containing managed document")
    lines.append("")
    unsaved = local.get("unsaved")
    saved = local.get("saved_changes")
    changes = []
    if unsaved:
        changes.append("Unsaved edits")
    if saved:
        changes.append(
            "Saved locally, not uploaded" if not changes else "saved locally, not uploaded"
        )
    if not changes and local.get("dirty"):
        changes.append("Not uploaded")
    changed = bool(changes)
    component = context.get("component", False)
    newer, latest, pin = (
        remote.get("newer_revision"),
        remote.get("latest_snapshot"),
        local.get("pin"),
    )
    update = bool(latest and pin and pin != (latest["dataset_id"], latest["file_id"]))
    current = bool(
        latest
        and pin
        and not changed
        and saved is False
        and pin == (latest["dataset_id"], latest["file_id"])
    )
    checkout = remote.get("checkout") or {}
    expires = timestamp(checkout.get("expires_at"))
    active = bool(expires and expires > now)
    mine = checkout.get("is_mine") is True
    lifecycle = remote.get("lifecycle_state")
    if fresh:
        lines.append("Lifecycle: " + (lifecycle or "Unknown").title())
        if checkout and expires:
            owner = (
                "Yours"
                if mine
                else checkout.get("display_name") or checkout.get("username") or "Another user"
            )
            lines.append(
                "Checkout: {} · {} {}".format(
                    owner,
                    "expires" if active else "expired",
                    local_time(checkout["expires_at"], now, expiry=True, zone=zone),
                )
            )
        elif checkout:
            lines.append("Checkout: Unconfirmed")
        else:
            lines.append("Checkout: Not checked out")
        if remote.get("can_edit") is False:
            lines.append("Access: Read-only")
    else:
        lines.extend(
            [
                "Server status could not be refreshed."
                if stale
                else "Server status is unavailable.",
                "Checkout and update availability are unconfirmed.",
            ]
        )
    if changes:
        lines.append("Changes: " + "; ".join(changes))
    elif fresh and current:
        lines.extend(["Your copy: Matches the latest upload", "Changes: None"])
    elif unsaved is False and saved is False:
        lines.append("Your copy: No local changes")
    elif fresh:
        lines.append("Your copy: Local snapshot identity is unconfirmed")
    if local.get("local_generation"):
        lines.append("Saved local component generation" + (" · not uploaded" if saved else ""))
    if fresh:
        if not latest:
            lines.append("Server: No CAD snapshot uploaded for this revision")
        elif update:
            lines.append("Server: Newer upload of revision {} available".format(revision))
        if newer:
            lines.extend(
                [
                    (
                        "Your assembly uses: Revision "
                        if component
                        else "This document uses: Revision "
                    )
                    + str(revision),
                    "Latest revision: " + newer["label"],
                ]
            )
    lines.append("")
    if context.get("frame_member") and fresh:
        lines.append("Next: Edit the FrameForge master and use Synchronize FrameForge Members.")
        lines.append("The member checkout alone does not permit editing the master.")
    elif not fresh:
        lines.append("Next: Refresh PDM Status when connected.")
    elif remote.get("can_edit") is False:
        lines.append("You can view this revision. Editing requires editor access.")
        if newer:
            lines.append(
                "Use Manage Component to review revision {}.".format(newer["label"])
                if component
                else "Open revision {} from ForgePDM to review it.".format(newer["label"])
            )
    elif lifecycle != "working":
        if newer:
            lines.append(
                "Next: Use Manage Component to review revision {}.".format(newer["label"])
                if component
                else "Next: Open revision {} from ForgePDM to review it.".format(newer["label"])
            )
        elif lifecycle == "released" and remote.get("can_edit") is True:
            lines.append("Next: Create Next Revision to make changes.")
        else:
            lines.append("You can view this revision; it is read-only.")
        if changed:
            lines.append("Preserve local changes separately; this revision cannot accept them.")
    elif active and not mine:
        lines.extend(
            ["You can view this revision.", "Editing requires the checkout to become available."]
        )
        if changed:
            lines.append("Preserve your local changes until editing is available.")
    elif checkout and expires is None:
        lines.append("Next: Refresh PDM Status to confirm the checkout.")
    elif remote.get("can_edit") is not True:
        lines.append("Editing access is unconfirmed. Refresh PDM Status with an updated server.")
    elif local.get("pending_operation"):
        lines.append("Resume the pending operation: " + local["pending_operation"])
    elif local.get("historical"):
        lines.append("Historical configuration. Use Open in the browser to work on this revision.")
    elif not active and changed:
        lines.append("Next: Check Out, then Upload or Check In.")
    elif local.get("working_copy") is False and changed and not local.get("local_generation"):
        lines.extend(
            [
                "Next: Preserve your local edits before opening a separate working copy.",
                "Use Check Out to prepare an editable document.",
            ]
        )
    elif unsaved:
        lines.extend(
            ["Next: Save your changes.", "Upload keeps your checkout; Check In finishes editing."]
        )
    elif saved:
        if local.get("local_generation") and component:
            lines.append(
                "Next: Use Upload Assembly Graph to share local component changes, or Check In Assembly Graph to finish editing."
            )
        else:
            lines.extend(["Next: Upload to share your changes,", "or Check In to finish editing."])
    elif update:
        lines.append(
            "Next: Review Update Selected Components from Server."
            if component
            else "Next: Review Update from Server."
        )
    elif newer:
        lines.append(
            "Next: Use Manage Component to review revision {}.".format(newer["label"])
            if component
            else "Next: Open revision {} from ForgePDM to review it.".format(newer["label"])
        )
    elif not latest:
        lines.append(
            "Next: Upload the managed working copy to share this revision."
            if active and mine
            else "Next: Check Out, then Upload to share this revision."
        )
    elif not pin or saved is None:
        lines.append("Next: Refresh PDM Status to verify your local snapshot before updating.")
    elif not active and checkout:
        lines.append("Next: Check Out to confirm editing is available.")
    elif active and mine:
        lines.append(
            "Next: Check Out to prepare an editable document."
            if local.get("working_copy") is False
            else "Next: Continue editing, or Check In to finish editing."
        )
    else:
        lines.append("Next: Check Out to make changes.")
    if (
        fresh
        and component
        and remote.get("can_edit") is True
        and lifecycle == "working"
        and (changed or not (update or newer))
        and (not active or mine)
    ):
        lines.append(
            "Run graph publication from the containing assembly."
            if local.get("local_generation") and saved and active and mine and not unsaved
            else "Activate the component document for editing, checkout or publication."
        )
    if fresh and update:
        if changed:
            lines.append("Preserve your local changes before reviewing the server update.")
        lines.append(
            "Your assembly keeps its current version until you update it."
            if component
            else "Your document keeps its current version until you update it."
        )
    if fresh and newer:
        lines.append(
            "Revision {} remains in your assembly until you replace it.".format(revision)
            if component
            else "This document stays on revision {} until you open another revision.".format(
                revision
            )
        )
    if fresh and remote.get("active_change"):
        lines.append("Change order: " + remote["active_change"])
    lines.extend(
        [
            "",
            ("Last checked: " if fresh else "Last successful check: ")
            + (local_time(checked_at, now, zone=zone) if checked_at else "Not yet checked"),
        ]
    )
    return "<qt>" + "<br>".join(escape(line).replace("\n", "<br>") for line in lines) + "</qt>"
