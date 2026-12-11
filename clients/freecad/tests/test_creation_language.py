"""Registration uses the live account language without a language dialog."""

from types import SimpleNamespace as NS

import pytest
from test_document_save import commands as commands_fixture

commands = commands_fixture


def drive(workflow):
    value = None
    while True:
        try:
            request = workflow.send(value)
        except StopIteration as done:
            return done.value
        value = request.function(*request.args, **request.kwargs)


@pytest.mark.parametrize("language,expected", [("en", "en"), ("pt-BR", "pt-BR"), (None, "en")])
@pytest.mark.parametrize("workflow", ["cad", "frame", "standard", "fastener", "material"])
def test_registration_uses_preference(commands, monkeypatch, language, expected, workflow):
    from freecad.forgepdm import frame_workflow, physical_materials, ui
    from freecad.forgepdm.api import ForgePDMClient

    payloads, proposals, prompts = [], [], []
    client = ForgePDMClient("http://fixture")
    client.token = "fixture"
    client.description_language = language
    client.creation_language = "pt-BR" if expected == "en" else "en"

    def request(method, path, payload):
        payloads.append(payload)
        return {"id": "item", "number": "M000001"}

    monkeypatch.setattr(client, "_json_request", request)
    monkeypatch.setattr(
        client, "standard_capabilities", lambda: {"shared_library": True, "can_register": True}
    )
    monkeypatch.setattr(client, "physical_capabilities", lambda: {"physical_material_version": 1})
    monkeypatch.setattr(
        client,
        "description_proposal",
        lambda spec, locale: proposals.append(locale) or {"text": "Fixture description"},
    )
    monkeypatch.setattr(commands.Session, "client", client)
    monkeypatch.setattr(commands, "information", lambda *a: None)

    def choose(title, *args):
        prompts.append(title)
        assert title in ("New ForgePDM Item", "Review purchasing description")
        return "Register" if title == "Review purchasing description" else None

    monkeypatch.setattr(commands, "ask_choice", choose)
    if workflow in ("cad", "frame"):
        monkeypatch.setattr(commands, "_require_document", lambda: NS(Name="Fixture"))
        monkeypatch.setattr(commands, "_metadata", lambda doc: None)
        monkeypatch.setattr(frame_workflow, "is_frame", lambda doc: workflow == "frame")

        def cancel_project(*args, **kwargs):
            if False:
                yield
            return None

        monkeypatch.setattr(commands, "_select_record", cancel_project)
        drive(commands.UploadCommand().action())
        assert prompts == (["New ForgePDM Item"] if workflow == "cad" else [])
        assert not payloads
    elif workflow == "material":
        monkeypatch.setattr(
            physical_materials,
            "registration_dialog",
            lambda **kw: ("Fixture material", {"fixture": 1}),
        )
        drive(commands.RegisterRawMaterialCommand().action())
        assert payloads[0]["source_language"] == expected
    else:
        monkeypatch.setattr(commands, "ask_text", lambda *a: "Fixture description")
        spec = None
        if workflow == "fastener":
            from freecad.forgepdm import fasteners

            spec = {"geometry": {"Type": "ISO4017"}}
            monkeypatch.setattr(fasteners, "require_backend_parameters", lambda *a: None)
            monkeypatch.setattr(
                ui,
                "standard_specification_dialog",
                lambda geometry: dict(specification=spec, name="Fixture", description="Fixture"),
            )
        drive(commands._register_standard(client, spec))
        assert payloads[0]["source_language"] == expected
        assert proposals == ([expected] if workflow == "fastener" else [])
    assert client.creation_language == expected


def test_subsequent_registration_follows_changed_preference(commands, monkeypatch):
    client = NS(description_language="pt-BR")
    monkeypatch.setattr(commands, "ask_choice", lambda *a: pytest.fail("Unexpected dialog"))
    for language, expected in (("pt-BR", "pt-BR"), ("en", "en"), (None, "en")):
        client.description_language = language
        commands._set_creation_language(client)
        assert client.creation_language == expected
