"""Real Qt registration fields, reference drafts and frozen physical choices."""

import os
from copy import deepcopy

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PySide6")
from freecad.forgepdm import physical_materials, ui


@pytest.fixture
def context(monkeypatch):
    app = ui.QtWidgets.QApplication.instance() or ui.QtWidgets.QApplication([])
    physical = dict(
        version=1, source_uuid="card", name="Steel", density_kg_m3="7850", author="", license=""
    )
    monkeypatch.setattr(physical_materials, "material_choices", lambda: [dict(physical)])
    monkeypatch.setattr(ui, "parent_window", lambda: None)
    return app, physical


def test_reference_fields_are_editable_and_preserve_frozen_density(context, monkeypatch):
    app, physical = context
    frozen = {**physical, "density_kg_m3": "7800"}
    initial = dict(description="TUBE DIN 20", physical_material=frozen, reference="M000010")
    original = deepcopy(initial)

    def execute(dialog):
        text = dialog.findChildren(ui.QtWidgets.QLineEdit)[0]
        choices = dialog.findChild(ui.QtWidgets.QComboBox)
        assert dialog.windowTitle() == "Register Raw Material"
        assert not text.isReadOnly() and text.text() == "TUBE DIN 20"
        assert choices.currentData() == frozen and choices.count() == 2
        assert any(
            label.text() == "7800 kg/m³" for label in dialog.findChildren(ui.QtWidgets.QLabel)
        )
        text.setText("TUBE DIN 25")
        dialog.findChild(ui.QtWidgets.QDialogButtonBox).accepted.emit()
        return dialog.result()

    monkeypatch.setattr(ui, "execute_dialog", execute)
    assert physical_materials.registration_dialog(initial=initial, allow_reference=True) == (
        "TUBE DIN 25",
        frozen,
    )
    assert initial == original


def test_reference_button_returns_unsaved_draft(context, monkeypatch):
    app, physical = context

    def execute(dialog):
        dialog.findChildren(ui.QtWidgets.QLineEdit)[0].setText("My unsaved draft")
        button = next(
            b for b in dialog.findChildren(ui.QtWidgets.QPushButton) if "reference" in b.text()
        )
        button.click()
        return dialog.result()

    monkeypatch.setattr(ui, "execute_dialog", execute)
    assert physical_materials.registration_dialog(allow_reference=True) == {
        "description": "My unsaved draft",
        "physical_material": physical,
    }


def test_unassigned_reference_requires_physical_choice(context, monkeypatch):
    app, physical = context
    notices = []
    monkeypatch.setattr(ui.QtWidgets.QMessageBox, "warning", lambda *args: notices.append(args))

    def execute(dialog):
        choices = dialog.findChild(ui.QtWidgets.QComboBox)
        assert choices.currentIndex() == -1
        dialog.findChild(ui.QtWidgets.QDialogButtonBox).accepted.emit()
        assert notices and dialog.result() == 0
        choices.setCurrentIndex(0)
        dialog.findChild(ui.QtWidgets.QDialogButtonBox).accepted.emit()
        return dialog.result()

    monkeypatch.setattr(ui, "execute_dialog", execute)
    assert physical_materials.registration_dialog(
        initial={"description": "Unassigned", "physical_material": None}, allow_reference=True
    ) == ("Unassigned", physical)


def test_link_dialog_remains_read_only_without_reference_action(context, monkeypatch):
    def execute(dialog):
        assert dialog.windowTitle() == "Link Physical Material"
        assert dialog.findChildren(ui.QtWidgets.QLineEdit)[0].isReadOnly()
        assert not any(
            "reference" in b.text() for b in dialog.findChildren(ui.QtWidgets.QPushButton)
        )
        return 0

    monkeypatch.setattr(ui, "execute_dialog", execute)
    assert physical_materials.registration_dialog("Existing material") is None
