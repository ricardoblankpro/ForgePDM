"""Real Qt toolbar actions, isolated from the user's CAD session."""

import os
import sys
from types import SimpleNamespace as NS

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from freecad.forgepdm import toolbar  # noqa: E402
from freecad.forgepdm.session import Session  # noqa: E402
from freecad.forgepdm.ui import QtGui, QtWidgets  # noqa: E402


@pytest.fixture
def controls(monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = QtWidgets.QMainWindow()
    bar = window.addToolBar("ForgePDM")
    bar.setObjectName("ForgePDM")
    app_model = NS(ActiveDocument=None)
    monkeypatch.setitem(sys.modules, "FreeCAD", app_model)
    monkeypatch.setattr(Session, "client", None)
    monkeypatch.setattr(Session, "user", {"username": "Ada"})
    monkeypatch.setattr(toolbar, "status", lambda *_: (False, None))
    events = []
    actions = {}
    for name in set(toolbar.layout()) | {
        "ForgePDM_" + name for names in toolbar.MENUS.values() for name in names
    }:
        if name == "Separator":
            continue
        action = QtGui.QAction(name, window)
        action.setObjectName(name)
        action.triggered.connect(lambda checked=False, n=name: events.append(n))
        actions[name] = action
    for name in toolbar.layout():
        if name == "Separator":
            bar.addSeparator()
        else:
            bar.addAction(actions[name])
    toolbar.install(window)
    yield NS(
        bar=bar,
        events=events,
        window=window,
        model=app_model,
        button=lambda name: bar.widgetForAction(actions["ForgePDM_" + name]),
        update=bar._forge_controls.refresh,
    )
    bar._forge_controls.timer.stop()
    window.deleteLater()
    app.processEvents()


def sign_in():
    Session.client = NS(token="memory-only", base_url="http://example", is_expired=lambda: False)


def test_account_menu_and_expiration(controls):
    login = controls.button("Login")
    assert not login.menu()
    sign_in()
    controls.update()
    assert login.popupMode() == QtWidgets.QToolButton.InstantPopup
    assert "Signed in as Ada on http://example" in login.toolTip()
    assert [a.objectName() for a in login.menu().actions()[2:]] == [
        "ForgePDM_ConfigureWorkspace",
        "ForgePDM_Logout",
    ]
    Session.client.is_expired = lambda: True
    controls.update()
    assert not login.menu() and "Ada" not in login.toolTip()
    login.click()
    assert controls.events == ["ForgePDM_Login"]


def test_fixed_actions_and_document_changes(controls, monkeypatch):
    sign_in()
    doc = NS(getObject=lambda _: None)
    controls.model.ActiveDocument = doc
    controls.update()
    upload = controls.button("Upload")
    assert upload.text() == "Register…" and not upload.menu()
    metadata = NS(ItemId="item", ItemNumber="P000001")
    doc.getObject = lambda _: metadata
    controls.update()
    assert controls.button("AssignMaterials").text() == "Assign Material…"
    assert upload.text() == "Upload" and not upload.menu()
    metadata.ItemNumber = "A000001"
    toolbar.install(controls.window)
    controls.update()
    assert controls.button("AssignMaterials").text() == "Set Description…"
    for name, entries in toolbar.MENUS.items():
        if name == "Login":
            continue
        button = controls.button(name)
        assert button.popupMode() == QtWidgets.QToolButton.MenuButtonPopup
        assert [a.objectName() for a in button.menu().actions()] == [
            "ForgePDM_" + n for n in entries
        ]
        button.menu().actions()[0].trigger()
        button.click()
        assert controls.events[-2:] == ["ForgePDM_" + entries[0], "ForgePDM_" + name]
    monkeypatch.setattr(toolbar, "status", lambda *_: (False, "Upload All…"))
    controls.update()
    assert "Resume Upload All…" in controls.button("CheckIn").toolTip()
    metadata.ItemNumber = "P000001"
    controls.update()
    assert not upload.menu()
