"""Material templates are read-only inputs; cancellation retains the draft."""

from copy import deepcopy
from types import SimpleNamespace as NS

import pytest
from test_document_save import commands as commands_fixture
from test_creation_language import drive

commands = commands_fixture


@pytest.mark.parametrize("physical", [None, {"name": "Steel", "density_kg_m3": "7850"}])
def test_reference_prefills_exact_snapshot_and_creates_independent_item(
    commands, monkeypatch, physical
):
    from freecad.forgepdm import physical_materials

    source = {"description": "TUBE DIN 20", "physical_material": physical}
    original = deepcopy(source)
    states, reads, creates = [], [], []
    reference = {"number": "M000010", "name": "Old item name", "current_revision_id": "exact-rev"}

    def search(**kwargs):
        assert kwargs == {"query": "DIN", "number_series": "M", "offset": 0}
        return {"items": [reference], "has_more": False, "limit": 50}

    def read(revision):
        reads.append(revision)
        return source

    def create(*args, **kwargs):
        creates.append((args, kwargs))
        return {"number": "M000011"}

    client = NS(
        token="fixture",
        description_language="pt-BR",
        standard_capabilities=lambda: {"shared_library": True, "can_register": True},
        physical_capabilities=lambda: {"physical_material_version": 1},
        search_items=search,
        get_description=read,
        create_item=create,
    )
    monkeypatch.setattr(commands.Session, "client", client)
    monkeypatch.setattr(commands, "information", lambda *args: None)
    monkeypatch.setattr(commands, "ask_text", lambda *args: "DIN")
    monkeypatch.setattr(commands, "ask_choice", lambda title, prompt, choices: choices[0])
    edited_physical = {"name": "Stainless", "density_kg_m3": "8000"}

    def dialog(*, initial, allow_reference):
        assert allow_reference
        states.append(deepcopy(initial))
        if initial is None:
            return {"description": "my draft", "physical_material": None}
        assert initial == {**source, "reference": "M000010"}
        assert not creates
        return "TUBO DIN 25", edited_physical

    monkeypatch.setattr(physical_materials, "registration_dialog", dialog)
    drive(commands.RegisterRawMaterialCommand().action())
    assert reads == ["exact-rev"]
    assert states[0] is None
    assert creates == [
        (
            ("part", "TUBO DIN 25"),
            {
                "description": "TUBO DIN 25",
                "number_series": "M",
                "physical_material": edited_physical,
            },
        )
    ]
    assert source == original
    assert client.creation_language == "pt-BR"


@pytest.mark.parametrize("cancel_at", ["search", "picker", "empty", "form"])
def test_cancel_reference_preserves_draft_and_never_creates(commands, monkeypatch, cancel_at):
    from freecad.forgepdm import physical_materials

    draft = {"description": "typed text", "physical_material": {"name": "Steel"}}
    states, notices = [], []

    def dialog(*, initial, allow_reference):
        states.append(initial)
        if len(states) == 1:
            return None if cancel_at == "form" else draft
        assert initial == draft
        return None

    def search(**kwargs):
        assert kwargs["number_series"] == "M"
        return {
            "items": []
            if cancel_at == "empty"
            else [{"name": "Steel", "number": "M000001", "current_revision_id": "rev"}],
            "limit": 50,
            "has_more": False,
        }

    client = NS(search_items=search)
    monkeypatch.setattr(physical_materials, "registration_dialog", dialog)
    monkeypatch.setattr(commands, "ask_text", lambda *args: None if cancel_at == "search" else "")
    monkeypatch.setattr(commands, "ask_choice", lambda *args: None)
    monkeypatch.setattr(commands, "information", lambda *args: notices.append(args))
    assert drive(commands._raw_material_registration(client)) is None
    assert len(states) == (1 if cancel_at == "form" else 2)
    assert bool(notices) == (cancel_at == "empty")
