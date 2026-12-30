"""Mocked installed-loading tests; these do not execute FreeCAD."""

import subprocess
import sys
from zipfile import ZipFile

import pytest


SCRIPT = r"""
import importlib
from pathlib import Path
import socket
import sys
from types import ModuleType, SimpleNamespace

sys.path.insert(0, sys.argv[1])
binding = sys.argv[2]
class ForbiddenSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        raise AssertionError("startup network request")
socket.socket = ForbiddenSocket
gui = ModuleType("FreeCADGui")
registered = {}
command_calls = []
workbenches = {}
language_paths = []
preference_pages = []
class Workbench:
    def appendToolbar(self, title, names): self.toolbar = list(names)
    def appendMenu(self, title, names):
        if not hasattr(self, "menus"): self.menus = {}
        self.menus[title[-1]] = list(names)
def add_command(name, command):
    command_calls.append(name)
    registered[name] = command
gui.Workbench = Workbench
gui.addWorkbench = lambda obj: workbenches.update({type(obj).__name__: obj})
gui.listWorkbenches = lambda: workbenches
gui.addCommand = add_command
gui.addLanguagePath = language_paths.append
gui.updateLocale = lambda: None
gui.addPreferencePage = lambda page, group: preference_pages.append((page, group))
sys.modules["FreeCADGui"] = gui
app = ModuleType("FreeCAD")
app.ActiveDocument = None
observers = []
app.addDocumentObserver = observers.append
sys.modules["FreeCAD"] = app

import freecad.forgepdm.init_gui as entry
assert 'freecad.forgepdm.commands' not in sys.modules
assert not {'PySide', 'PySide2', 'PySide6'} & set(sys.modules)
assert 'forgepdm' not in sys.modules
importlib.reload(entry)
assert list(workbenches) == ['ForgePDMWorkbench']
wb = workbenches['ForgePDMWorkbench']
assert Path(wb.Icon).is_file()

qt = ModuleType(binding)
class Timer:
    timeout = SimpleNamespace(connect=lambda callback: None)
    def setSingleShot(self, value): pass
    def setInterval(self, value): pass
qt.QtCore = SimpleNamespace(QCoreApplication=SimpleNamespace(translate=lambda context, text: text), QTimer=Timer)
qt.QtGui = SimpleNamespace()
qt.QtWidgets = SimpleNamespace()
sys.modules[binding] = qt
wb.Initialize()
wb.Initialize()
expected = [
    'ForgePDM_Login', 'ForgePDM_Logout', 'ForgePDM_ConfigureWorkspace', 'ForgePDM_RegisterStandardPart', 'ForgePDM_ChangeStandardPartAssociation', 'ForgePDM_Upload', 'ForgePDM_Checkout',
    'ForgePDM_OpenForEditing', 'ForgePDM_CancelCheckoutAll', 'ForgePDM_CancelCheckout', 'ForgePDM_RecomputeAssembly', 'ForgePDM_UpdateSavedComponents', 'ForgePDM_ReconcileRepresentation', 'ForgePDM_CheckIn', 'ForgePDM_UploadAssemblyGraph', 'ForgePDM_CheckInAssemblyGraph', 'ForgePDM_Release', 'ForgePDM_NewRevision',
    'ForgePDM_Download', 'ForgePDM_UpdateFromServer', 'ForgePDM_UpdateSelectedComponents', 'ForgePDM_PublishDrawings', 'ForgePDM_AutomaticDrawingPDFs', 'ForgePDM_RefreshPDMStatus', 'ForgePDM_ReviewFrameForge', 'ForgePDM_SynchronizeFrameForge', 'ForgePDM_ShowBOM', 'ForgePDM_DrawingBOM', 'ForgePDM_LinkBOMBalloon', 'ForgePDM_CheckBOMBalloonLinks', 'ForgePDM_AssignMaterials', 'ForgePDM_RegisterRawMaterial', 'ForgePDM_LinkPhysicalMaterial',
    'ForgePDM_RefreshTreeLabels', 'ForgePDM_ReplaceRevision', 'ForgePDM_ReplaceComponent', 'ForgePDM_ManageComponent',
    'ForgePDM_CreateChangeRequest', 'ForgePDM_CreateChangeOrder', 'ForgePDM_MyChangeOrders', 'ForgePDM_AssociateChange', 'ForgePDM_ViewChangeOrder', 'ForgePDM_SubmitChange',
]
assert command_calls == expected
assert wb.toolbar == [name if name == 'Separator' else 'ForgePDM_' + name for name in [
    'Login', 'Separator', 'Download', 'Checkout', 'Separator', 'Upload', 'CheckIn', 'Separator', 'UpdateFromServer',
    'ManageComponent', 'ShowBOM', 'AssignMaterials']]
assert set(wb.menus) == {'Session', 'Documents', 'Components', 'Lifecycle','Engineering Changes',
                         'BOM and publishing', 'Catalog and materials', 'Maintenance'}
visible = [name for group in wb.menus.values() for name in group]
assert len(visible) == len(set(visible)) == 39
assert set(visible) == set(expected) - {'ForgePDM_ReplaceRevision',
    'ForgePDM_ReplaceComponent', 'ForgePDM_UpdateSelectedComponents', 'ForgePDM_OpenForEditing'}
assert wb.GetClassName() == 'Gui::PythonWorkbench'
assert len(language_paths) == 1 and Path(language_paths[0]).is_dir()
assert len(preference_pages) == 4 and all(group == 'ForgePDM' for _, group in preference_pages)
assert all("ForgePDM_OpenForEditing" not in names for names in wb.menus.values())
assert "ForgePDM_RecomputeAssembly" in wb.menus["Components"]
assert registered["ForgePDM_Checkout"].GetResources()["MenuText"] == "Check Out"
assert len(observers) == 2
icons = []
for command in registered.values():
    resources = command.GetResources()
    assert resources['MenuText'] and resources['ToolTip']
    path = Path(resources['Pixmap'])
    assert path.is_file()
    icons.append(path)
assert len(set(icons)) == len(registered)
assert len({path.read_bytes() for path in icons}) == len(registered)
assert registered['ForgePDM_Login'].IsActive()
assert not registered['ForgePDM_CheckIn'].IsActive()

from freecad.forgepdm import commands
# Dispatcher cancellation and all three explicit modes preserve existing workflows.
original_choice = commands.ask_choice
calls = []
original_actions = {}
for cls in (commands.UpdateSelectedComponentsCommand, commands.ReplaceRevisionCommand,
            commands.ReplaceComponentCommand):
    original_actions[cls] = cls.action
    def action(self):
        calls.append(type(self).__name__)
        yield "dispatched"
    cls.action = action
options = ["Update snapshot of the same revision", "Adopt a newer revision of the same item",
           "Replace with a different item"]
for option in options:
    commands.ask_choice = lambda *args, value=option: value
    assert list(commands.ManageComponentCommand().action()) == ["dispatched"]
assert calls == ["UpdateSelectedComponentsCommand", "ReplaceRevisionCommand", "ReplaceComponentCommand"]
commands.ask_choice = lambda *args: None
assert list(commands.ManageComponentCommand().action()) == []
for cls, action in original_actions.items(): cls.action = action
commands.ask_choice = original_choice
class Metadata:
    def __init__(self): self.ViewObject = SimpleNamespace(Visibility=True)
    def addProperty(self, kind, name, group): setattr(self, name, '')
class Document:
    obj = None
    def getObject(self, name):
        assert name == 'ForgePDM_Metadata'
        return self.obj
    def addObject(self, kind, name):
        assert kind == 'App::FeaturePython' and name == 'ForgePDM_Metadata'
        self.obj = Metadata()
        return self.obj
document = Document()
obj = commands._set_metadata(document, ItemId='item', RevisionId='revision',
                             ItemNumber='P000001', RevisionLabel='A')
assert not obj.ViewObject.Visibility
assert commands._require_metadata(document) is obj
assert (obj.ItemId, obj.RevisionId, obj.ItemNumber, obj.RevisionLabel) == (
    'item', 'revision', 'P000001', 'A')
assert not {'forgepdm', 'sqlite3', 'fastapi'} & set(sys.modules)
"""


@pytest.mark.parametrize("binding", ["PySide", "PySide2", "PySide6"])
def test_loading_registration_and_metadata_from_archive(addon_tools, tmp_path, binding):
    archive = addon_tools.build(tmp_path / "addon.zip")
    installed = tmp_path / "Mod" / "ForgePDM"
    with ZipFile(archive) as zipped:
        zipped.extractall(installed)
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", SCRIPT, str(installed), binding],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr
