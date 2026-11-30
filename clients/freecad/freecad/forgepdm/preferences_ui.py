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
        self.preview()

    def saveSettings(self):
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


def register(gui):
    if not getattr(gui, "_ForgePDMBOMPreferencesRegistered", False):
        gui.addPreferencePage(BOMPreferencesPage, "ForgePDM")
        gui._ForgePDMBOMPreferencesRegistered = True
