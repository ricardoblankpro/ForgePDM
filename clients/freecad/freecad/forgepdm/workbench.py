"""Lazy Workbench initialization; startup performs no API requests."""

import FreeCADGui as Gui

from .resources import icon_path


class ForgePDMWorkbench(Gui.Workbench):
    MenuText = "ForgePDM"
    ToolTip = "Manage FreeCAD documents with a ForgePDM server"
    Icon = icon_path()

    def Initialize(self):
        if getattr(self, "_initialized", False):
            return

        from . import commands
        from .preferences_ui import register
        from .i18n import install_translations, translate

        install_translations(Gui)
        register(Gui)
        entries = (
            ("ForgePDM_Login", commands.LoginCommand),
            ("ForgePDM_Logout", commands.LogoutCommand),
            ("ForgePDM_ConfigureWorkspace", commands.ConfigureWorkspaceCommand),
            ("ForgePDM_RegisterStandardPart", commands.RegisterStandardPartCommand),
            (
                "ForgePDM_ChangeStandardPartAssociation",
                commands.ChangeStandardPartAssociationCommand,
            ),
            ("ForgePDM_Upload", commands.UploadCommand),
            ("ForgePDM_Checkout", commands.CheckoutCommand),
            ("ForgePDM_OpenForEditing", commands.OpenForEditingCommand),
            ("ForgePDM_CancelCheckoutAll", commands.CancelCheckoutAllCommand),
            ("ForgePDM_CancelCheckout", commands.CancelCheckoutCommand),
            ("ForgePDM_RecomputeAssembly", commands.RecomputeAssemblyCommand),
            ("ForgePDM_UpdateSavedComponents", commands.UpdateSavedComponentsCommand),
            ("ForgePDM_ReconcileRepresentation", commands.ReconcileRepresentationCommand),
            ("ForgePDM_CheckIn", commands.CheckInCommand),
            ("ForgePDM_UploadAssemblyGraph", commands.UploadAssemblyGraphCommand),
            ("ForgePDM_CheckInAssemblyGraph", commands.CheckInAssemblyGraphCommand),
            ("ForgePDM_Release", commands.ReleaseCommand),
            ("ForgePDM_NewRevision", commands.NewRevisionCommand),
            ("ForgePDM_Download", commands.DownloadCommand),
            ("ForgePDM_UpdateFromServer", commands.UpdateFromServerCommand),
            ("ForgePDM_UpdateSelectedComponents", commands.UpdateSelectedComponentsCommand),
            ("ForgePDM_PublishDrawings", commands.PublishDrawingsCommand),
            ("ForgePDM_AutomaticDrawingPDFs", commands.AutomaticDrawingPDFsCommand),
            ("ForgePDM_RefreshPDMStatus", commands.RefreshPDMStatusCommand),
            ("ForgePDM_ReviewFrameForge", commands.ReviewFrameForgeCommand),
            ("ForgePDM_SynchronizeFrameForge", commands.SynchronizeFrameForgeCommand),
            ("ForgePDM_ShowBOM", commands.ShowBOMCommand),
            ("ForgePDM_DrawingBOM", commands.DrawingBOMCommand),
            ("ForgePDM_LinkBOMBalloon", commands.LinkBOMBalloonCommand),
            ("ForgePDM_CheckBOMBalloonLinks", commands.CheckBOMBalloonLinksCommand),
            ("ForgePDM_AssignMaterials", commands.AssignMaterialsCommand),
            ("ForgePDM_RegisterRawMaterial", commands.RegisterRawMaterialCommand),
            ("ForgePDM_LinkPhysicalMaterial", commands.LinkPhysicalMaterialCommand),
            ("ForgePDM_RefreshTreeLabels", commands.RefreshTreeLabelsCommand),
            ("ForgePDM_ReplaceRevision", commands.ReplaceRevisionCommand),
            ("ForgePDM_ReplaceComponent", commands.ReplaceComponentCommand),
            ("ForgePDM_ManageComponent", commands.ManageComponentCommand),
            ("ForgePDM_CreateChangeRequest", commands.CreateChangeRequestCommand),
            ("ForgePDM_CreateChangeOrder", commands.CreateChangeOrderCommand),
            ("ForgePDM_MyChangeOrders", commands.MyChangeOrdersCommand),
            ("ForgePDM_AssociateChange", commands.AssociateChangeCommand),
            ("ForgePDM_ViewChangeOrder", commands.ViewChangeOrderCommand),
            ("ForgePDM_SubmitChange", commands.SubmitChangeCommand),
        )
        for name, command in entries:
            Gui.addCommand(name, command())
        from . import toolbar

        self.appendToolbar(translate("ForgePDM", "ForgePDM"), toolbar.layout())
        groups = {
            "Session": ["Login", "Logout", "ConfigureWorkspace"],
            "Documents": [
                "Download",
                "Checkout",
                "CancelCheckout",
                "CancelCheckoutAll",
                "UploadAssemblyGraph",
                "CheckInAssemblyGraph",
                "Upload",
                "CheckIn",
                "UpdateFromServer",
            ],
            "Components": [
                "ManageComponent",
                "RecomputeAssembly",
                "UpdateSavedComponents",
                "ReconcileRepresentation",
                "ChangeStandardPartAssociation",
            ],
            "Engineering Changes": [
                "CreateChangeRequest",
                "CreateChangeOrder",
                "MyChangeOrders",
                "AssociateChange",
                "ViewChangeOrder",
                "SubmitChange",
            ],
            "Lifecycle": ["Release", "NewRevision"],
            "BOM and publishing": [
                "ShowBOM",
                "DrawingBOM",
                "LinkBOMBalloon",
                "CheckBOMBalloonLinks",
                "PublishDrawings",
                "AutomaticDrawingPDFs",
            ],
            "Catalog and materials": [
                "AssignMaterials",
                "RegisterStandardPart",
                "RegisterRawMaterial",
                "LinkPhysicalMaterial",
            ],
            "Maintenance": [
                "RefreshPDMStatus",
                "ReviewFrameForge",
                "SynchronizeFrameForge",
                "RefreshTreeLabels",
            ],
        }
        for title, names in groups.items():
            self.appendMenu(
                [translate("ForgePDM", "ForgePDM"), translate("ForgePDM", title)],
                ["ForgePDM_" + name for name in names],
            )
        from . import tree_observer

        tree_observer.install()
        from . import balloon_auto

        balloon_auto.install()
        self._initialized = True

    def ContextMenu(self, recipient):
        from . import commands

        if recipient != "Tree":
            return
        from . import tree_status

        names = []
        if commands.ChangeStandardPartAssociationCommand().IsActive():
            names.append("ChangeStandardPartAssociation")
        if commands.RefreshPDMStatusCommand().IsActive():
            context = tree_status.active_tree_context()
            if context == "document":
                names += ["Checkout", "Upload", "CheckIn"]
                if commands.ShowBOMCommand().IsActive():
                    names += ["UploadAssemblyGraph", "CheckInAssemblyGraph", "ShowBOM"]
                names.append("RefreshPDMStatus")
            elif context == "component":
                names += ["ManageComponent", "RefreshPDMStatus"]
        if names:
            self.appendContextMenu("ForgePDM", ["ForgePDM_" + name for name in names])

    def Activated(self):
        from . import tree_status, toolbar
        from .ui import QtCore

        tree_status.enable()
        QtCore.QTimer.singleShot(0, lambda: toolbar.install(Gui.getMainWindow()))

    def GetClassName(self):
        return "Gui::PythonWorkbench"
