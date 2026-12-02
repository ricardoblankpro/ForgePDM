"""Preference defaults, isolation and new-item-only publication policy."""

import json
from types import SimpleNamespace as NS
import pytest
from freecad.forgepdm import settings, automatic_drawings, session


class Parameters:
    def __init__(self):
        self.values = {}
        self.groups = {}

    def GetString(self, k, d=""):
        return self.values.get(k, d)

    def SetString(self, k, v):
        self.values[k] = v

    def GetInt(self, k, d=0):
        return self.values.get(k, d)

    def SetInt(self, k, v):
        self.values[k] = v

    def GetBool(self, k, d=False):
        return self.values.get(k, d)

    def SetBool(self, k, v):
        self.values[k] = v

    def GetGroup(self, k):
        return self.groups.setdefault(k, Parameters())


@pytest.fixture
def parameters(monkeypatch):
    p = Parameters()
    monkeypatch.setattr(settings, "_parameters", lambda: p)
    return p


def test_defaults_and_invalid_values(parameters):
    assert settings.automatic_pdf_default() is True
    assert settings.default_report_view() == "indented"
    parameters.SetString("DefaultBOMReportView", "future")
    assert settings.default_report_view() == "indented"
    with pytest.raises(ValueError):
        settings.save_report_view("future")
    with pytest.raises(ValueError):
        settings.save_description_language("s", "a", "future")


def test_account_settings_and_login_before_status_notification(parameters, monkeypatch):
    settings.save_description_language("http://one", "a", "pt-BR")
    settings.save_workspace("/one", "http://one", "a")
    assert settings.description_language("http://one", "b") is None
    assert settings.description_language("http://two", "a") is None
    assert settings.workspace_root("http://one", "b") == ""
    client = NS(base_url="http://one")
    seen = []
    monkeypatch.setattr(session, "_notify_status", lambda: seen.append(client.description_language))
    monkeypatch.setattr(session.Session, "client", None)
    monkeypatch.setattr(session.Session, "user", None)
    session.Session.set_client(client, {"id": "a"})
    assert seen == ["pt-BR"]


def test_preset_fallback_preserves_bad_data(parameters):
    parameters.SetString("DefaultDrawingBOMLayout", "missing")
    parameters.SetString("DrawingBOMLayouts", "broken")
    layout, warning = settings.default_drawing_layout()
    assert warning and layout["view"] == "direct"
    assert parameters.GetString("DrawingBOMLayouts") == "broken"
    from freecad.forgepdm.drawing_bom import default_layout

    layout = default_layout()
    layout["sort_order"] = "descending"
    parameters.SetString("DrawingBOMLayouts", json.dumps({"custom": layout}))
    parameters.SetString("DefaultDrawingBOMLayout", "custom")
    from freecad.forgepdm.drawing_bom import layout as validate_layout

    assert settings.default_drawing_layout() == (validate_layout(layout), "")


@pytest.mark.parametrize("default", [True, False])
def test_pdf_initialization_is_explicit_and_preserves_document_choice(parameters, default):
    parameters.SetBool("AutomaticDrawingPDFsDefault", default)
    meta = NS(addProperty=lambda *a: None, setEditorMode=lambda *a: None)
    doc = NS(getObject=lambda _: meta)
    assert not automatic_drawings.enabled(doc)  # Legacy absence never inherits.
    automatic_drawings.initialize_new(doc)
    assert automatic_drawings.enabled(doc) == default
    parameters.SetBool("AutomaticDrawingPDFsDefault", not default)
    automatic_drawings.initialize_new(doc)
    assert automatic_drawings.enabled(doc) == default
