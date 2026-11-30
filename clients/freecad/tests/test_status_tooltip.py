"""Approved hover examples and combinations that must not recommend unsafe actions."""

from datetime import datetime, timedelta, timezone
from html import unescape

import pytest

from freecad.forgepdm import status_tooltip

NOW = datetime(2026, 11, 30, 18, 7, tzinfo=timezone.utc)
ZONE = timezone(timedelta(hours=-3))
CHECKED = NOW.isoformat()


def state(*, unsaved=False, saved=False, mine=None, component=False, update=False, **extra):
    row = dict(
        available=True,
        can_edit=True,
        item_number="A000003",
        revision_label="A",
        lifecycle_state="working",
        checkout=None,
        newer_revision=None,
        latest_snapshot=dict(dataset_id="dataset-private", file_id="file-private"),
    )
    if mine is not None:
        row["checkout"] = dict(
            is_mine=mine,
            display_name="Ana Silva",
            username="ana",
            expires_at="2026-11-30T20:30:00+00:00",
        )
    row.update(extra)
    local = dict(
        unsaved=unsaved,
        saved_changes=saved,
        dirty=unsaved or saved,
        pin=("old-dataset" if update else "dataset-private", "file-private"),
    )
    context = dict(component=component, description="GRAMPO FIXADOR GUARDA-CORPO")
    return row, local, context


def render(case, **kwargs):
    row, local, context = case
    return unescape(
        status_tooltip.render(
            row, local, CHECKED, context=context, now=NOW, zone=ZONE, **kwargs
        ).replace("<br>", "\n")
    )


@pytest.mark.parametrize(
    "case,expected",
    [
        (
            dict(saved=True),
            [
                "Changes: Saved locally, not uploaded",
                "Next: Check Out / Renew, then Upload or Check In.",
            ],
        ),
        (
            dict(unsaved=True, mine=True),
            [
                "Checkout: Yours · expires today at 17:30",
                "Changes: Unsaved edits",
                "Next: Save your changes.",
            ],
        ),
        (
            dict(saved=True, mine=True),
            [
                "Changes: Saved locally, not uploaded",
                "Next: Upload to share your changes,",
                "or Check In to finish editing.",
            ],
        ),
        (
            dict(mine=False),
            [
                "Checkout: Ana Silva · expires today at 17:30",
                "Your copy: Matches the latest upload",
                "Editing requires the checkout to become available.",
            ],
        ),
        (
            dict(component=True, update=True),
            [
                "Newer upload of revision A available",
                "Next: Review Update Selected Components from Server.",
                "Your assembly keeps its current version until you update it.",
            ],
        ),
        (
            dict(component=True, lifecycle_state="released", newer_revision={"label": "B"}),
            [
                "Lifecycle: Released",
                "Your assembly uses: Revision A",
                "Latest revision: B",
                "Next: Use Manage Component to review revision B.",
            ],
        ),
        (
            dict(),
            [
                "Your copy: Matches the latest upload",
                "Changes: None",
                "Next: Open for Editing to make changes.",
            ],
        ),
    ],
)
def test_approved_online_examples(case, expected):
    text = render(state(**case))
    assert "A000003 · Revision A\nGRAMPO FIXADOR GUARDA-CORPO" in text
    assert all(line in text for line in expected)
    assert "Last checked: Today, 15:07" in text
    assert "dataset-private" not in text and "file-private" not in text
    assert "2026-11-30T" not in text


def test_approved_unavailable_example_uses_last_success_and_no_remote_claims():
    text = render(state(mine=True, update=True), stale="Network traceback with private endpoint")
    assert "Server status could not be refreshed." in text
    assert "Checkout and update availability are unconfirmed." in text
    assert "Next: Refresh PDM Status when connected." in text
    assert "Last successful check: Today, 15:07" in text
    assert all(
        value not in text
        for value in (
            "Checkout: Yours",
            "Newer upload",
            "Matches",
            "private endpoint",
            "Lifecycle:",
        )
    )


@pytest.mark.parametrize("unsaved,saved", [(True, False), (False, True), (True, True)])
def test_stale_status_preserves_independently_known_local_edits(unsaved, saved):
    text = render(state(unsaved=unsaved, saved=saved, mine=True), stale="Offline")
    assert ("Unsaved edits" in text) is unsaved
    assert ("saved locally, not uploaded" in text.lower()) is saved
    assert "Check Out / Renew" not in text and "Next: Upload" not in text


def test_simultaneous_unsaved_and_saved_changes_do_not_hide_the_server_update():
    text = render(state(unsaved=True, saved=True, mine=True, update=True, component=True))
    assert "Changes: Unsaved edits; saved locally, not uploaded" in text
    assert "Newer upload of revision A available" in text
    assert "Preserve your local changes before reviewing the server update" in text
    assert "Next: Save your changes" in text


@pytest.mark.parametrize("component", [False, True])
def test_same_revision_update_actions_distinguish_document_and_occurrence(component):
    text = render(state(component=component, update=True))
    assert ("Update Selected Components from Server" in text) is component
    assert ("Update from Server" in text) is not component
    assert "Manage Component" not in text


@pytest.mark.parametrize("component", [False, True])
def test_newer_revision_does_not_offer_same_revision_update(component):
    text = render(
        state(component=component, lifecycle_state="released", newer_revision={"label": "B"})
    )
    assert ("Manage Component" in text) is component
    assert ("Open revision B from ForgePDM" in text) is not component
    assert "Update from Server" not in text and "Update Selected" not in text


def test_expired_own_checkout_with_local_edits_requires_renewal():
    case = state(unsaved=True, mine=True)
    case[0]["checkout"]["expires_at"] = "2026-11-30T17:00:00+00:00"
    text = render(case)
    assert "Checkout: Yours · expired today at 14:00" in text
    assert "Next: Check Out / Renew" in text
    assert "Next: Save your changes" not in text


@pytest.mark.parametrize("component", [False, True])
def test_read_only_access_never_recommends_publication_or_checkout(component):
    text = render(state(component=component, saved=True, can_edit=False))
    assert "Access: Read-only" in text
    assert "Editing requires editor access" in text
    assert "Next: Upload" not in text and "Check Out / Renew" not in text


def test_older_server_without_access_field_does_not_guess_editing_access():
    case = state()
    del case[0]["can_edit"]
    assert "Editing access is unconfirmed" in render(case)


def test_released_without_successor_requires_new_revision_and_preserves_local_edits():
    text = render(state(lifecycle_state="released", saved=True))
    assert "Next: Create Next Revision" in text
    assert "Preserve local changes separately" in text
    assert "Next: Upload" not in text


def test_saved_local_generation_recommends_graph_publication():
    case = state(saved=True, component=True, mine=True)
    case[1]["local_generation"] = "private-generation-id"
    text = render(case)
    assert "Saved local component generation · not uploaded" in text
    assert "Upload Assembly Graph" in text and "Check In Assembly Graph" in text
    assert "private-generation-id" not in text


@pytest.mark.parametrize(
    "latest", [None, dict(dataset_id="dataset-private", file_id="file-private")]
)
def test_unknown_local_snapshot_never_claims_current(latest):
    case = state(latest_snapshot=latest)
    case[1].update(pin=None, saved_changes=None)
    text = render(case)
    assert "Matches the latest upload" not in text and "Changes: None" not in text
    if latest is None:
        assert "No CAD snapshot uploaded" in text
    else:
        assert "verify your local snapshot" in text


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2026-12-01T01:42:00+00:00", "Today, 22:42"),
        ("2026-11-30T01:42:00+00:00", "Yesterday, 22:42"),
        ("2026-11-27T01:42:00+00:00", "2026-11-26, 22:42"),
        ("invalid", "Unknown"),
        ("2026-11-30T01:42:00", "Unknown"),
    ],
)
def test_local_dates_and_invalid_timestamps(value, expected):
    assert status_tooltip.local_time(value, NOW, zone=ZONE) == expected


def test_timezone_conversion_observes_daylight_saving():
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("America/New_York")
    assert (
        status_tooltip.local_time("2026-07-01T18:00:00+00:00", NOW, zone=zone)
        == "2026-07-01, 14:00"
    )
    assert (
        status_tooltip.local_time("2026-12-01T18:00:00+00:00", NOW, zone=zone)
        == "2026-12-01, 13:00"
    )


def test_rich_text_escapes_full_multiline_description_and_display_name():
    case = state(mine=False)
    case[0]["checkout"]["display_name"] = 'Ana <img src="secret"> & Bob'
    case[2]["description"] = (
        "<script>do not render</script> & " + "long description " * 70 + "\nEND"
    )
    html = status_tooltip.render(case[0], case[1], CHECKED, context=case[2], now=NOW, zone=ZONE)
    assert "<img" not in html and "<script>" not in html
    assert "&lt;script&gt;" in html and "&amp;" in html and "<br>END" in html
    assert "long description " * 70 in html


def test_owned_checkout_of_read_only_configuration_requires_separate_working_copy():
    case = state(unsaved=True, mine=True)
    case[1]["working_copy"] = False
    text = render(case)
    assert "Preserve your local edits" in text and "Open for Editing" in text
    assert "Next: Save your changes" not in text


def test_component_edit_commands_explain_which_document_to_activate():
    text = render(state(component=True))
    assert "Activate the component document" in text
