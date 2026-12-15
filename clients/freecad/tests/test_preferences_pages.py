"""Real Qt preference-page persistence and account-switch protection."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest

pytest.importorskip("PySide6")
from freecad.forgepdm.ui import QtWidgets
from freecad.forgepdm import preferences_ui as ui, settings
from freecad.forgepdm.session import Session
from types import SimpleNamespace as NS
from test_workbench_preferences import Parameters


@pytest.fixture
def context(monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    p = Parameters()
    monkeypatch.setattr(settings, "_parameters", lambda: p)
    client = NS(base_url="http://one", description_language=None)
    monkeypatch.setattr(Session, "client", client)
    monkeypatch.setattr(Session, "user", {"id": "a", "username": "Alice"})
    return app, p, client


def test_connection_account_save_and_switch_guard(context, monkeypatch, tmp_path):
    app, p, client = context
    page = ui.ConnectionPreferencesPage()
    page.url.setText("http://next")
    page.language.setCurrentIndex(page.language.findData("pt-BR"))
    folder = tmp_path / "not-created"
    page.workspace.setText(str(folder))
    page.saveSettings()
    assert settings.load()["url"] == "http://next" and client.base_url == "http://one"
    assert settings.description_language("http://one", "a") == "pt-BR"
    assert not folder.exists()
    page.url.setText("http://wrong")
    monkeypatch.setattr(Session, "user", {"id": "b"})
    page.saveSettings()
    assert settings.load()["url"] == "http://next"
    assert "Account changed" in page.message.text()


def test_signed_out_and_publication_and_report_defaults(context, monkeypatch):
    monkeypatch.setattr(Session, "client", None)
    monkeypatch.setattr(Session, "user", None)
    page = ui.ConnectionPreferencesPage()
    assert not page.workspace.isEnabled() and not page.language.isEnabled()
    publication = ui.PublicationPreferencesPage()
    assert publication.enabled.isChecked()
    assert not publication.automatic_bom.isChecked()
    publication.automatic_bom.setChecked(True)
    publication.enabled.setChecked(False)
    publication.saveSettings()
    assert not settings.automatic_pdf_default()
    assert settings.automatic_bom_default()
    bom = ui.BOMPreferencesPage()
    bom.report_view.setCurrentIndex(bom.report_view.findData("flattened"))
    bom.saveSettings()
    assert settings.default_report_view() == "flattened"
