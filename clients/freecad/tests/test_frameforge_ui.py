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
