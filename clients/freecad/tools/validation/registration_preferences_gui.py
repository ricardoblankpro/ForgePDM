"""Read-only native registration dialogs; no CAD, preferences or HTTP writes."""


def run(App, Gui, directory):
    import json
    from pathlib import Path
    from types import SimpleNamespace
    from freecad.forgepdm import commands, physical_materials, preferences_ui
    from freecad.forgepdm.session import Session
    from freecad.forgepdm import ui, __version__

    assert not Session.busy
    assert ui.QtWidgets.QApplication.activeModalWidget() is None
    checks = []
    actual_choices = physical_materials.material_choices()
    assert actual_choices
    original_execute = ui.execute_dialog
    original_choices = physical_materials.material_choices
    original_ask = commands.ask_choice
    actual = actual_choices[0]
    frozen = {**actual, "density_kg_m3": str(float(actual["density_kg_m3"]) + 1)}

    def exercise(callback):
        def execute(dialog):
            errors = []

            def interact():
                try:
                    callback(dialog)
                except Exception as error:
                    errors.append(error)
                    dialog.reject()

            ui.QtCore.QTimer.singleShot(0, interact)
            result = original_execute(dialog)
            if errors:
                raise errors[0]
            return result

        ui.execute_dialog = execute

    try:
        physical_materials.material_choices = lambda: [dict(actual)]

        def no_prompt(*args):
            raise AssertionError("Unexpected language prompt")

        commands.ask_choice = no_prompt
        client = SimpleNamespace()
        for language, expected in (("pt-BR", "pt-BR"), ("en", "en"), (None, "en")):
            client.description_language = language
            commands._set_creation_language(client)
            assert client.creation_language == expected
        checks.append("Language preference and original-only fallback without a dialog")

        def edit(dialog):
            text = dialog.findChildren(ui.QtWidgets.QLineEdit)[0]
            choices = dialog.findChild(ui.QtWidgets.QComboBox)
            assert text.text() == "Reference tube" and not text.isReadOnly()
            assert choices.currentData() == frozen
            assert "reference snapshot" in choices.currentText()
            text.setText("New tube size")
            dialog.findChild(ui.QtWidgets.QDialogButtonBox).accepted.emit()

        exercise(edit)
        initial = dict(
            description="Reference tube", physical_material=frozen, reference="M-VALIDATION"
        )
        assert physical_materials.registration_dialog(initial=initial, allow_reference=True) == (
            "New tube size",
            frozen,
        )
        assert initial["description"] == "Reference tube"
        checks.append("Editable template and exact density despite a different local card")

        def request_reference(dialog):
            dialog.findChildren(ui.QtWidgets.QLineEdit)[0].setText("Unsaved draft")
            next(
                button
                for button in dialog.findChildren(ui.QtWidgets.QPushButton)
                if "reference" in button.text()
            ).click()

        exercise(request_reference)
        assert physical_materials.registration_dialog(allow_reference=True) == dict(
            description="Unsaved draft", physical_material=actual
        )
        checks.append("Reference button returns unsaved description and physical selection")

        def select_physical(dialog):
            choices = dialog.findChild(ui.QtWidgets.QComboBox)
            assert choices.currentIndex() == -1
            choices.setCurrentIndex(0)
            dialog.findChild(ui.QtWidgets.QDialogButtonBox).accepted.emit()

        exercise(select_physical)
        assert physical_materials.registration_dialog(
            initial=dict(description="Unassigned reference", physical_material=None),
            allow_reference=True,
        ) == ("Unassigned reference", actual)
        checks.append("Unassigned reference starts without an inferred physical material")

        def cancel_link(dialog):
            assert dialog.windowTitle() == "Link Physical Material"
            assert dialog.findChildren(ui.QtWidgets.QLineEdit)[0].isReadOnly()
            dialog.reject()

        exercise(cancel_link)
        assert physical_materials.registration_dialog("Existing description") is None
        checks.append("Existing link workflow retains read-only description and cancellation")

        page = preferences_ui.ConnectionPreferencesPage()
        if Session.client and Session.user:
            assert page.language.currentData() == getattr(
                Session.client, "description_language", None
            )
        assert "new items" in page.language.toolTip()
        page.form.deleteLater()
        checks.append("Native preferences show the live account language and creation policy")
    finally:
        commands.ask_choice = original_ask
        ui.execute_dialog = original_execute
        physical_materials.material_choices = original_choices

    result = dict(
        addon=__version__,
        freecad=App.Version()[:3],
        qt=ui.QtCore.qVersion(),
        checks=checks,
        scope="Native GUI and material enumeration only; no CAD, session, preference or server writes.",
    )
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    (output / "native-registration.json").write_text(json.dumps(result, indent=2) + "\n")
    return result
