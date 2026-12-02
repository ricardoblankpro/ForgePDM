"""Actual Qt review/mapping behavior, without FreeCAD or HTTP."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from freecad.forgepdm.frameforge_ui import FrameForgeMapping, FrameForgeReview  # noqa: E402
from freecad.forgepdm.ui import QtWidgets  # noqa: E402


@pytest.fixture
def case():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    row = dict(
        label="Beam <script>",
        family="Square",
        size="40x40",
        finished_length_mm=500,
        cut_angle_a=None,
        cut_angle_b="45@",
        material_text="Steel",
    )
    members = [dict(member_id=mid, row=row, occurrences=[{}]) for mid in ("one", "two")]
    dialog = FrameForgeMapping(None, members, {})
    yield dialog, members
    dialog.deleteLater()
    app.processEvents()


def test_mapping_defaults_to_new_parts_without_inferred_material(case):
    dialog, _ = case
    choices = dialog.choices()
    assert all(c["target"] == "new" and c["material"] == "none" for c in choices)
    assert all(c["description"] for c in choices)


def test_explicit_grouping_only_targets_previous_rows_and_disables_overridden_fields(case):
    dialog, _ = case
    first = dialog.rows[0][2]
    second = dialog.rows[1][2]
    assert first.findData("group:two") == -1
    second.setCurrentIndex(second.findData("group:one"))
    assert not dialog.rows[1][1].isEnabled() and not dialog.rows[1][3].isEnabled()
    assert dialog.choices()[1]["target"] == "group:one"


def test_material_selection_disables_manual_description_to_preserve_existing_rule(case):
    dialog, _ = case
    description, material = dialog.rows[0][1], dialog.rows[0][3]
    assert description.isEnabled()
    material.setCurrentIndex(material.findData("select"))
    assert not description.isEnabled()


def test_review_is_read_only_and_explains_separate_publication(case):
    _, members = case
    row = members[0]["row"]
    report = dict(
        members=[
            dict(
                row,
                object_name="Beam",
                feature_name="Beam",
                pid="1",
                nominal_length_mm=500,
                has_cutout=False,
                estimated_mass_kg=1,
                visible=False,
            )
        ]
    )
    dialog = FrameForgeReview(None, report)
    table = dialog.findChild(QtWidgets.QTableWidget)
    assert table.editTriggers() == QtWidgets.QAbstractItemView.NoEditTriggers
    assert any("read-only" in label.text() for label in dialog.findChildren(QtWidgets.QLabel))
    dialog.deleteLater()


def test_planned_review_hides_unchanged_and_blocks_invalid_reuse(case):
    from freecad.forgepdm.frame_plan import plan

    dialog, members = case
    previous = {
        m["member_id"]: dict(
            member_id=m["member_id"],
            description="Tube",
            fabrication=dict(m["row"], geometry_hash="shape"),
            occurrences=m["occurrences"],
            target_revision_id=m["member_id"],
            target_dataset_id="d",
        )
        for m in members
    }
    for m in members:
        m["row"]["geometry_hash"] = "shape"
        m["occurrences"][0]["occurrence_id"] = m["member_id"]
    states = {
        m["member_id"]: dict(native_dataset_id="d", lifecycle_state="working", checkout=None)
        for m in members
    }
    planned = plan(members, previous, states, "u")
    review = FrameForgeMapping(None, members, previous, planned=planned, action="Check In")
    assert review.grid.isRowHidden(0)
    assert review.rows[0][2].currentData() == "reuse"
    assert (
        review.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).text()
        == "Check In"
    )
    review.deleteLater()


def test_planned_review_disables_update_of_another_users_checkout(case):
    dialog, members = case
    previous = {"one": dict(description="Tube", material_revision_id=None, target_revision_id="r")}
    planned = [
        dict(
            target="mapped",
            status="Blocked — checked out by another user",
            previous=dict(fabrication={}),
            changes=["finished_length_mm"],
            state=dict(
                lifecycle_state="working", checkout=dict(user_id="other", expires_at="tomorrow")
            ),
        )
    ]
    review = FrameForgeMapping(None, members[:1], previous, planned=planned, action="Upload")
    button = review.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    assert not button.isEnabled()
    review.rows[0][2].setCurrentIndex(review.rows[0][2].findData("new"))
    assert button.isEnabled()
    review.deleteLater()


def test_grouped_review_shows_quantity_occurrences_and_keep_separate(case):
    _, members = case
    member = dict(
        members[0],
        grouping=dict(reason="Verified rigid finished solids"),
        occurrences=[dict(object_name="BeamA"), dict(object_name="BeamB")],
    )
    dialog = FrameForgeMapping(None, [member], {})
    assert "× 2" in dialog.grid.item(0, 0).text()
    assert "BeamA\nBeamB" in dialog.grid.item(0, 0).toolTip()
    dialog.grid.selectRow(0)
    next(
        b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == "Keep separate"
    ).click()
    assert dialog.result() == 2 and dialog.separate_members == [member]
    dialog.deleteLater()


def test_multiple_existing_matches_require_explicit_choice(case):
    _, members = case
    member = dict(
        members[0],
        grouping=dict(reason="Verified solid"),
        occurrences=[dict(object_name="Beam")],
        matching_targets=[
            dict(item_number="P1", member_id="one"),
            dict(item_number="P2", member_id="two"),
        ],
    )
    planned = [dict(target="new", status="New", previous=None, changes=[], state={})]
    dialog = FrameForgeMapping(None, [member], {}, planned=planned)
    target = dialog.rows[0][2]
    button = dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    assert target.currentData() == "choose_match" and not button.isEnabled()
    target.setCurrentIndex(target.findData("join:two"))
    assert button.isEnabled() and not dialog.rows[0][3].isEnabled()
    dialog.deleteLater()
