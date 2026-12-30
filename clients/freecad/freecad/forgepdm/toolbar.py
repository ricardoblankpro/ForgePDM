"""Decorate only the standard ForgePDM toolbar. Native actions keep their IDs and shortcuts."""

import sys
from html import escape

from .i18n import translate
from .resources import icon_path
from .session import Session
from .ui import QtCore, QtGui, QtWidgets

GROUPS = (
    ("Login",),
    ("Download", "Checkout"),
    ("Upload", "CheckIn"),
    ("UpdateFromServer", "ManageComponent", "ShowBOM", "AssignMaterials"),
)
PRIMARY = {name for group in GROUPS for name in group}
MENUS = {
    "Login": ("ConfigureWorkspace", "Logout"),
    "Checkout": ("CancelCheckout", "CancelCheckoutAll"),
    "Upload": ("UploadAssemblyGraph",),
    "CheckIn": ("CheckInAssemblyGraph",),
    "UpdateFromServer": ("RefreshPDMStatus", "RecomputeAssembly", "UpdateSavedComponents"),
    "ShowBOM": (
        "DrawingBOM",
        "LinkBOMBalloon",
        "CheckBOMBalloonLinks",
        "PublishDrawings",
        "AutomaticDrawingPDFs",
    ),
}


def tr(text):
    return translate("ForgePDM", text)


def layout():
    names = []
    for group in GROUPS:
        if names:
            names.append("Separator")
        names.extend("ForgePDM_" + name for name in group)
    return names


def status(document, metadata):
    # Do not initialize the tree, load files or contact the server from IsActive.
    tree = sys.modules.get(__package__ + ".tree_status")
    if tree is None or metadata is None:
        return False, None
    return tree.document_status(document, metadata)


def connected():
    client = Session.client
    return bool(client and getattr(client, "token", None) and not client.is_expired())


def install(window):
    bar = window.findChild(QtWidgets.QToolBar, "ForgePDM")
    if bar is None:
        return
    if not hasattr(bar, "_forge_controls"):
        bar._forge_controls = Controls(window, bar)
    bar._forge_controls.refresh()


class Controls:
    def __init__(self, window, bar):
        self.bar = bar
        self.window = window
        self.account_icon = QtGui.QIcon(icon_path("account"))
        # FreeCAD recreates toolbar widgets when switching workbenches.
        self.timer = QtCore.QTimer(bar)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self.visible_refresh)
        self.timer.start()

    def visible_refresh(self):
        if self.bar.isVisible():
            self.refresh()

    def menu(self, name, button):
        menu = button.findChild(QtWidgets.QMenu, "ForgePDM_" + name + "_menu")
        if menu is None:
            menu = QtWidgets.QMenu(button)
            menu.setObjectName("ForgePDM_" + name + "_menu")
            action_type = getattr(QtGui, "QAction", None) or QtWidgets.QAction
            if name == "Login":
                menu.addAction("").setEnabled(False)
                menu.addSeparator()
            for command in MENUS[name]:
                action = self.window.findChild(action_type, "ForgePDM_" + command)
                if action is not None:
                    menu.addAction(action)
        return menu

    def refresh(self):
        import FreeCAD

        doc = FreeCAD.ActiveDocument
        metadata = doc.getObject("ForgePDM_Metadata") if doc else None
        series = getattr(metadata, "ItemNumber", "")[:1]
        signed = connected()
        frozen, resume = status(doc, metadata) if signed else (False, None)
        for action in self.bar.actions():
            name = action.objectName().removeprefix("ForgePDM_")
            if not action.objectName().startswith("ForgePDM_") or name not in PRIMARY:
                continue
            button = self.bar.widgetForAction(action)
            if not isinstance(button, QtWidgets.QToolButton):
                continue
            label, tip = action.text(), action.toolTip()
            popup = QtWidgets.QToolButton.DelayedPopup
            icon = action.icon()
            menu = None
            assembly_only = name in ("Upload", "CheckIn")
            if name in MENUS and signed and (not assembly_only or series == "A"):
                menu = self.menu(name, button)
                popup = QtWidgets.QToolButton.MenuButtonPopup
            if name == "Login" and signed:
                popup = QtWidgets.QToolButton.InstantPopup
                label = tr("Account")
                user = Session.user or {}
                tip = tr("Signed in as {user} on {server}").format(
                    user=user.get("username") or user.get("display_name", ""),
                    server=Session.client.base_url,
                )
                menu.actions()[0].setText(tip.replace("&", "&&"))
                icon = self.account_icon
            elif name == "Upload" and doc:
                if getattr(metadata, "ItemId", ""):
                    label = tr("Upload")
                else:
                    label = tr("Register…")
                    tip = tr("Create a new ForgePDM item and keep its working copy checked out.")
            elif name == "AssignMaterials":
                if series == "P":
                    label = tr("Assign Material…")
                    tip = tr("Choose a material for the active part.")
                elif series in ("A", "S"):
                    label = tr("Set Description…")
                    tip = tr("Edit the description of this assembly or purchased item.")
            if name in ("Upload", "CheckIn", "Checkout", "ManageComponent", "AssignMaterials"):
                if frozen:
                    tip = tr("This revision is read-only. Create a new revision to edit it.")
                if resume:
                    tip = tr("Resume {command} before continuing.").format(command=tr(resume))
            if name in MENUS and button.menu() != menu:
                if button.menu() and name == "Login":
                    button.menu().actions()[0].setText("")
                button.setMenu(menu)
                # Reserve the native FreeCAD split-arrow width in both themes.
                if menu:
                    button.setProperty("previousForgeStyle", button.styleSheet())
                    button.setStyleSheet(
                        button.styleSheet() + "\nQToolButton { padding-right: 18px; }"
                    )
                else:
                    button.setStyleSheet(button.property("previousForgeStyle") or "")
            if name in MENUS and button.popupMode() != popup:
                button.setPopupMode(popup)
            if button.icon().cacheKey() != icon.cacheKey():
                button.setIcon(icon)
            if button.text() != label:
                button.setText(label)
            if button.accessibleName() != label:
                button.setAccessibleName(label)
            tooltip = f"<b>{escape(label)}</b><br>{escape(tip)}" if not tip.startswith("<") else tip
            if button.toolTip() != tooltip:
                button.setToolTip(tooltip)
            if button.statusTip() != tip:
                button.setStatusTip(tip)
