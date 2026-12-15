"""Lazy native FreeCAD preference page; registration performs no network work."""

from . import settings
from .ui import QtCore, QtWidgets


class BOMPreferencesPage:
    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setObjectName("ForgePDMBOMPreferences")
        self.form.setWindowTitle("BOM formatting")
        layout = QtWidgets.QVBoxLayout(self.form)
        explanation = QtWidgets.QLabel(
            "Default number formatting for BOM lengths, quantities, mass and numeric angles. "
            "Drawing tables keep their saved format when reopened or shared. "
            "To apply these preferences to an existing table, choose Use Workbench formatting in Drawing BOM."
        )
        explanation.setWordWrap(True)
        explanation.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(explanation)
        fields = QtWidgets.QFormLayout()
        self.decimals = QtWidgets.QSpinBox()
        self.decimals.setObjectName("BOMDecimalPlaces")
        self.decimals.setRange(0, 6)
        fields.addRow("Decimal places", self.decimals)
        self.trailing_zeros = QtWidgets.QCheckBox("Show trailing zeros")
        self.trailing_zeros.setObjectName("BOMTrailingZeros")
        fields.addRow(self.trailing_zeros)
        self.report_view = QtWidgets.QComboBox()
        for label, key in (
            ("Direct", "direct"),
            ("Indented", "indented"),
            ("Flattened", "flattened"),
        ):
            self.report_view.addItem(label, key)
        fields.addRow("Default report view", self.report_view)
        self.preset = QtWidgets.QComboBox()
        self.preset.addItem("Built-in Direct layout", "")
        try:
            for name in settings.drawing_presets():
                self.preset.addItem(name, name)
        except (ValueError, TypeError, KeyError):
            fields.addRow(QtWidgets.QLabel("Saved presets are invalid; they have been preserved."))
        fields.addRow("Default drawing preset", self.preset)
        layout.addLayout(fields)
        self.example = QtWidgets.QLabel()
        self.example.setObjectName("BOMNumberExample")
        self.example.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(self.example)
        layout.addStretch()
        self.decimals.valueChanged.connect(self.preview)
        self.trailing_zeros.toggled.connect(self.preview)
        self.loadSettings()

    def loadSettings(self):
        value = settings.bom_number_format()
        self.decimals.setValue(value["decimals"])
        self.trailing_zeros.setChecked(value["trailing_zeros"])
        self.report_view.setCurrentIndex(self.report_view.findData(settings.default_report_view()))
        name = settings._parameters().GetString("DefaultDrawingBOMLayout", "")
        if name and self.preset.findData(name) < 0:
            self.preset.addItem(name + " (unavailable)", name)
        self.preset.setCurrentIndex(max(0, self.preset.findData(name)))
        self.preview()

    def saveSettings(self):
        settings.save_report_view(self.report_view.currentData())
        settings._parameters().SetString("DefaultDrawingBOMLayout", self.preset.currentData())
        settings.save_bom_number_format(
            dict(
                version=1,
                decimals=self.decimals.value(),
                trailing_zeros=self.trailing_zeros.isChecked(),
            )
        )

    def preview(self, *_):
        from .drawing_bom import format_number

        values = [
            format_number(value, self.decimals.value(), self.trailing_zeros.isChecked())
            for value in ("1081.7", "1500.0000000000005", "1121.2000000000005")
        ]
        self.example.setText("Example: " + " · ".join(values))


class PreviewPreferencesPage:
    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle("3D previews")
        layout = QtWidgets.QVBoxLayout(self.form)
        self.enabled = QtWidgets.QCheckBox("Generate 3D previews on Upload / Check In")
        layout.addWidget(self.enabled)
        description = QtWidgets.QLabel(
            "Create interactive web previews for new saved parts and assemblies. Existing snapshots remain unchanged. Preview failures do not prevent CAD publication."
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addStretch()
        self.loadSettings()

    def loadSettings(self):
        self.enabled.setChecked(settings._parameters().GetBool("Generate3DPreviews", True))

    def saveSettings(self):
        settings._parameters().SetBool("Generate3DPreviews", self.enabled.isChecked())


class PublicationPreferencesPage:
    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle("Publication")
        layout = QtWidgets.QVBoxLayout(self.form)
        self.enabled = QtWidgets.QCheckBox(
            "Publish drawing PDFs by default for newly registered documents"
        )
        layout.addWidget(self.enabled)
        text = QtWidgets.QLabel(
            "Applies on Upload / Check In after new-item registration. Existing documents and revision copies keep their saved choice. Use Automatic Drawing PDFs to override an individual document. Checkout does not generate PDFs."
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        self.automatic_bom = QtWidgets.QCheckBox("Automatically update BOMs for new assemblies")
        layout.addWidget(self.automatic_bom)
        layout.addStretch()
        self.loadSettings()

    def loadSettings(self):
        self.enabled.setChecked(settings.automatic_pdf_default())
        self.automatic_bom.setChecked(settings.automatic_bom_default())

    def saveSettings(self):
        settings._parameters().SetBool("AutomaticDrawingPDFsDefault", self.enabled.isChecked())
        settings._parameters().SetBool("AutomaticBOMDefault", self.automatic_bom.isChecked())


class ConnectionPreferencesPage:
    def __init__(self, parent=None):
        self.form = QtWidgets.QWidget(parent)
        self.form.setWindowTitle("Connection & account")
        layout = QtWidgets.QFormLayout(self.form)
        self.url = QtWidgets.QLineEdit()
        self.username = QtWidgets.QLineEdit()
        self.timeout = QtWidgets.QSpinBox()
        self.timeout.setRange(1, 300)
        layout.addRow("Default server URL", self.url)
        layout.addRow("Remembered username", self.username)
        layout.addRow("Timeout (seconds)", self.timeout)
        text = QtWidgets.QLabel(
            "Connection changes apply at the next login. Passwords and tokens are never saved here."
        )
        text.setWordWrap(True)
        layout.addRow(text)
        self.account = QtWidgets.QLabel()
        self.account.setTextFormat(QtCore.Qt.PlainText)
        self.account.setWordWrap(True)
        layout.addRow(self.account)
        self.language = QtWidgets.QComboBox()
        for label, value in (
            ("Original descriptions", None),
            ("English", "en"),
            ("Português (Brasil)", "pt-BR"),
        ):
            self.language.addItem(label, value)
        layout.addRow("Description language", self.language)
        self.language.setToolTip(
            "Also sets the original language for new items. "
            "Original descriptions uses English for new items."
        )
        self.workspace = QtWidgets.QLineEdit()
        self.browse = QtWidgets.QPushButton("Browse…")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.workspace)
        row.addWidget(self.browse)
        self.browse.clicked.connect(self.choose_workspace)
        layout.addRow("Workspace folder", row)
        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        layout.addRow(self.message)
        self.loadSettings()

    def choose_workspace(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(
            self.form, "Workspace folder", self.workspace.text()
        )
        if path:
            self.workspace.setText(path)

    def loadSettings(self):
        from .session import Session

        value = settings.load()
        self.url.setText(value["url"])
        self.username.setText(value["username"])
        self.timeout.setValue(value["timeout"])
        self.client = Session.client
        self.actor = (Session.user or {}).get("id")
        self.scope = (self.client.base_url, self.actor) if self.client and self.actor else None
        self.account.setText(
            "Account: {} — {}".format(
                (Session.user or {}).get("username", self.actor), self.client.base_url
            )
            if self.scope
            else "Sign in to configure account language and workspace."
        )
        for widget in (self.workspace, self.browse, self.language):
            widget.setEnabled(bool(self.scope))
        if self.scope:
            self.workspace.setText(settings.workspace_root(*self.scope))
            self.language.setCurrentIndex(
                max(0, self.language.findData(settings.description_language(*self.scope)))
            )
        self.message.setText(
            "Workspace changes affect future choices; existing files and working-copy bindings stay in place."
        )

    def saveSettings(self):
        from .session import Session
        from urllib.parse import urlsplit
        from pathlib import Path

        current = (
            (Session.client.base_url, (Session.user or {}).get("id")) if Session.client else None
        )
        if current != self.scope or Session.client is not self.client:
            self.message.setText("Account changed. Reopen Preferences before saving this page.")
            return
        url = self.url.text().strip().rstrip("/")
        try:
            parsed = urlsplit(url)
            valid = (
                parsed.scheme in ("http", "https")
                and parsed.hostname
                and not (parsed.username or parsed.password or parsed.query or parsed.fragment)
            )
            parsed.port  # Reject malformed/out-of-range ports before persisting.
        except ValueError:
            valid = False
        if not valid:
            self.message.setText(
                "Enter an HTTP(S) server URL without credentials, query or fragment."
            )
            return
        root = self.workspace.text().strip()
        if root:
            root = str(Path(root).expanduser().absolute())
        settings.save(url, self.username.text().strip(), self.timeout.value())
        if self.scope:
            settings.save_workspace(root, *self.scope)
            language = self.language.currentData()
            settings.save_description_language(*self.scope, language)
            self.client.description_language = language
        self.message.setText("Saved. Connection changes take effect at the next login.")


def register(gui):
    if not getattr(gui, "_ForgePDMBOMPreferencesRegistered", False):
        gui.addPreferencePage(BOMPreferencesPage, "ForgePDM")
        gui._ForgePDMBOMPreferencesRegistered = True
    if not getattr(gui, "_ForgePDMPreviewPreferencesRegistered", False):
        gui.addPreferencePage(PreviewPreferencesPage, "ForgePDM")
        gui._ForgePDMPreviewPreferencesRegistered = True

    for page in (ConnectionPreferencesPage, PublicationPreferencesPage):
        key = "_ForgePDM" + page.__name__ + "Registered"
        if not getattr(gui, key, False):
            gui.addPreferencePage(page, "ForgePDM")
            setattr(gui, key, True)
