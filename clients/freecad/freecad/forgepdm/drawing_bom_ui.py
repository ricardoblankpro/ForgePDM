"""Column layouts, page placement and custom row text in one drawing BOM editor."""

import copy
import json
from uuid import uuid4

from . import drawing_balloons, drawing_bom as model, settings
from .ui import QtCore, QtWidgets


class DrawingBOMDialog(QtWidgets.QDialog):
    def __init__(self, parent, report, pages, preferred=None):
        super().__init__(parent)
        self.source_report, self.pages = report, pages
        self.report = model.report_for_view(report, "direct")
        self.notes = {}
        self.keys = []
        self.preview_bindings = []
        self.setWindowTitle("Insert / Update Drawing BOM")
        self.resize(1000, 760)
        box = QtWidgets.QVBoxLayout(self)
        label = QtWidgets.QLabel(
            "Stored engineering BOM. Quantities and extended masses are per root assembly. "
            "Indented parent/child masses must not be added together. Unsaved CAD changes are excluded."
        )
        label.setWordWrap(True)
        box.addWidget(label)
        form = QtWidgets.QFormLayout()
        self.page = QtWidgets.QComboBox()
        for page in pages:
            self.page.addItem(page.Label, page)
        self.target = QtWidgets.QComboBox()
        form.addRow("Page", self.page)
        form.addRow("Table", self.target)
        self.view = QtWidgets.QComboBox()
        for key, label in [
            ("direct", "Direct"),
            ("indented", "Indented"),
            ("flattened", "Flattened"),
        ]:
            if "views" in report or key == report.get("view", "direct"):
                self.view.addItem(label, key)
        form.addRow("BOM view", self.view)
        self.sort_by = QtWidgets.QComboBox()
        for field, label in model.SORT_FIELDS.items():
            self.sort_by.addItem(label, field)
        self.sort_by.setToolTip(
            "Indented BOMs sort siblings while keeping children with their parent."
        )
        self.sort_order = QtWidgets.QComboBox()
        self.sort_order.addItem("Ascending", "ascending")
        self.sort_order.addItem("Descending", "descending")
        sorting = QtWidgets.QHBoxLayout()
        sorting.addWidget(self.sort_by)
        sorting.addWidget(self.sort_order)
        form.addRow("Sort by", sorting)
        self.title = QtWidgets.QLineEdit()
        self.title.setMaxLength(300)
        self.title.setToolTip(
            "Enter the full title, or leave blank to hide it. "
            "Optional {item_number} and {revision_label} follow the report being updated."
        )
        form.addRow("Title", self.title)
        self.presets = QtWidgets.QComboBox()
        self.presets.addItem("Default", model.default_layout(settings.bom_number_format()))
        self.preset_error = ""
        try:
            saved = json.loads(
                (settings._parameters().GetString("DrawingBOMLayouts", "{}") or "{}")
            )
            if not isinstance(saved, dict) or len(saved) > 30:
                raise ValueError("Invalid saved layouts")
            for name, value in saved.items():
                self.presets.addItem(name, model.layout(value))
        except (ValueError, TypeError, KeyError) as error:
            self.preset_error = "Saved layouts need inspection: " + str(error)
        preferred, warning = settings.default_drawing_layout()
        self.default_layout = preferred
        if warning:
            self.preset_error = warning
        name = settings._parameters().GetString("DefaultDrawingBOMLayout", "")
        index = self.presets.findText(name)
        if index >= 0 and not warning:
            self.presets.setCurrentIndex(index)
        preset_row = QtWidgets.QHBoxLayout()
        preset_row.addWidget(self.presets, 1)
        load = QtWidgets.QPushButton("Load layout")
        save = QtWidgets.QPushButton("Save layout as…")
        preset_row.addWidget(load)
        preset_row.addWidget(save)
        form.addRow("Layout", preset_row)
        box.addLayout(form)
        self.columns = QtWidgets.QTableWidget(0, 5)
        self.columns.setHorizontalHeaderLabels(
            ["Field", "Heading", "Width (mm)", "Alignment", "Mass unit"]
        )
        box.addWidget(self.columns)
        actions = QtWidgets.QHBoxLayout()
        for title, callback in [
            ("Add column", self.add_column),
            ("Remove", self.remove_column),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
        ]:
            button = QtWidgets.QPushButton(title)
            button.clicked.connect(callback)
            actions.addWidget(button)
        box.addLayout(actions)
        sizing = QtWidgets.QHBoxLayout()
        self.font = QtWidgets.QDoubleSpinBox()
        self.font.setRange(1.5, 10)
        self.font.setValue(3)
        self.font.setSuffix(" mm text")
        self.precision = QtWidgets.QSpinBox()
        self.precision.setRange(0, 6)
        self.precision.setValue(3)
        self.precision.setSuffix(" decimals")
        self.precision.setToolTip(
            "Decimal places for numeric BOM values, including length, quantity and mass."
        )
        self.trailing_zeros = QtWidgets.QCheckBox("Show trailing zeros")
        use_defaults = QtWidgets.QPushButton("Use Workbench formatting")
        use_defaults.setToolTip("Use Edit → Preferences → ForgePDM → BOM formatting.")
        use_defaults.clicked.connect(self.use_workbench_formatting)
        self.x = QtWidgets.QDoubleSpinBox()
        self.x.setRange(0, 2000)
        self.x.setSuffix(" mm X")
        self.y = QtWidgets.QDoubleSpinBox()
        self.y.setRange(0, 2000)
        self.y.setSuffix(" mm Y")
        for widget in [self.font, self.x, self.y]:
            sizing.addWidget(widget)
        formatting_row = QtWidgets.QHBoxLayout()
        formatting_row.addWidget(QtWidgets.QLabel("Numbers"))
        formatting_row.addWidget(self.precision)
        formatting_row.addWidget(self.trailing_zeros)
        formatting_row.addWidget(use_defaults)
        formatting_row.addStretch()
        box.addLayout(formatting_row)
        refresh = QtWidgets.QPushButton("Preview / edit custom text")
        refresh.clicked.connect(self.preview)
        sizing.addWidget(refresh)
        box.addLayout(sizing)
        self.grid = QtWidgets.QTableWidget()
        box.addWidget(self.grid, 1)
        self.status = QtWidgets.QLabel()
        self.status.setTextFormat(QtCore.Qt.PlainText)
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.page.currentIndexChanged.connect(self.page_changed)
        self.target.currentIndexChanged.connect(self.target_changed)
        self.view.currentIndexChanged.connect(self.view_changed)
        self.sort_by.currentIndexChanged.connect(self.sort_changed)
        self.sort_order.currentIndexChanged.connect(self.sort_changed)
        load.clicked.connect(self.load_preset)
        save.clicked.connect(self.save_layout)
        if preferred:
            for i, page in enumerate(pages):
                if preferred in page.Views:
                    self.page.setCurrentIndex(i)
        self.page_changed()
        if preferred:
            for i in range(self.target.count()):
                if self.target.itemData(i) is preferred:
                    self.target.setCurrentIndex(i)

    def load_preset(self):
        self.default_layout = self.presets.currentData()
        self.load_layout(self.default_layout)

    def page_changed(self, *_):
        self.target.blockSignals(True)
        self.target.clear()
        self.target.addItem("New table", None)
        for obj in self.page.currentData().Views:
            if hasattr(obj, "PDMTableData"):
                self.target.addItem(obj.Label, obj)
        self.target.blockSignals(False)
        self.target_changed()

    def target_changed(self, *_):
        obj = self.target.currentData()
        self.target_valid = False
        self.preview_bindings = []
        try:
            data = model.read_table(obj) if obj else None
            self.notes = copy.deepcopy(data["notes"]) if data else {}
            self.load_layout(data["layout"] if data else self.default_layout)
            self.x.setValue(
                float(obj.X) if obj else float(self.page.currentData().Template.Width) / 2
            )
            self.y.setValue(float(obj.Y) if obj else 40)
            self.target_valid = True
        except (ValueError, TypeError, KeyError) as error:
            self.status.setText(str(error))

    def stash(self):
        for row, column, key, field in self.preview_bindings:
            item = self.grid.item(row, column)
            if item:
                self.notes.setdefault(key, {})[field] = item.text()

    def view_changed(self, *_):
        self.stash()
        self.report = model.report_for_view(self.source_report, self.view.currentData())
        self.preview()

    def sort_changed(self, *_):
        self.sort_order.setEnabled(self.sort_by.currentData() != "bom_order")
        self.preview()

    def load_layout(self, value):
        self.stash()
        value = model.layout(value)
        self.view.blockSignals(True)
        self.view.setCurrentIndex(self.view.findData(value["view"]))
        self.view.blockSignals(False)
        if self.view.currentIndex() < 0:
            raise ValueError("The report does not contain the saved BOM view")
        self.report = model.report_for_view(self.source_report, value["view"])
        for combo, key in [(self.sort_by, "sort_by"), (self.sort_order, "sort_order")]:
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(value[key]))
            combo.blockSignals(False)
        self.sort_order.setEnabled(value["sort_by"] != "bom_order")
        self.title.setText(value["title"])
        self.font.setValue(value["font"])
        formatting = value.get(
            "number_format", dict(version=1, decimals=value["precision"], trailing_zeros=False)
        )
        self.precision.setValue(formatting["decimals"])
        self.trailing_zeros.setChecked(formatting["trailing_zeros"])
        self.columns.setRowCount(0)
        self.keys = []
        for column in value["columns"]:
            self.append(column)
        self.preview()

    def append(self, column):
        index = self.columns.rowCount()
        self.columns.insertRow(index)
        self.keys.append(column.get("key", str(uuid4())))
        for cell, values, current in [
            (0, list(model.FIELDS), column["field"]),
            (3, ["left", "center", "right"], column["align"]),
            (4, ["kg", "g"], column.get("unit", "kg")),
        ]:
            combo = QtWidgets.QComboBox()
            combo.addItems(values)
            combo.setCurrentText(current)
            self.columns.setCellWidget(index, cell, combo)
        self.columns.setItem(index, 1, QtWidgets.QTableWidgetItem(column["heading"]))
        self.columns.setItem(index, 2, QtWidgets.QTableWidgetItem(str(column["width"])))

    def definition(self):
        return model.layout(
            {
                "view": self.view.currentData(),
                "sort_by": self.sort_by.currentData(),
                "sort_order": self.sort_order.currentData(),
                "title": self.title.text(),
                "font": self.font.value(),
                "precision": self.precision.value(),
                "number_format": dict(
                    version=1,
                    decimals=self.precision.value(),
                    trailing_zeros=self.trailing_zeros.isChecked(),
                ),
                "columns": [
                    {
                        "field": self.columns.cellWidget(i, 0).currentText(),
                        "heading": self.columns.item(i, 1).text(),
                        "width": float(self.columns.item(i, 2).text()),
                        "align": self.columns.cellWidget(i, 3).currentText(),
                        "unit": self.columns.cellWidget(i, 4).currentText(),
                        "key": self.keys[i],
                    }
                    for i in range(self.columns.rowCount())
                ],
            }
        )

    def use_workbench_formatting(self):
        value = settings.bom_number_format()
        self.precision.setValue(value["decimals"])
        self.trailing_zeros.setChecked(value["trailing_zeros"])
        self.preview()

    def add_column(self):
        self.stash()
        self.append({"field": "custom", "heading": "Notes", "width": 30, "align": "left"})
        self.preview()

    def remove_column(self):
        self.stash()
        index = self.columns.currentRow()
        if index >= 0:
            self.columns.removeRow(index)
            self.keys.pop(index)
        self.preview()

    def move(self, direction):
        try:
            self.stash()
            definition = self.definition()
            index = self.columns.currentRow()
            other = index + direction
            if index < 0 or not 0 <= other < len(self.keys):
                return
            definition["columns"][index], definition["columns"][other] = (
                definition["columns"][other],
                definition["columns"][index],
            )
            self.load_layout(definition)
            self.columns.setCurrentCell(other, 1)
        except (ValueError, AttributeError) as error:
            self.status.setText(str(error))

    def preview(self):
        try:
            self.stash()
            definition = self.definition()
            _, width, height = model.render(
                self.report, definition, self.notes, model.measure_text(definition["font"])
            )
            self.preview_bindings = []
            self.grid.setColumnCount(len(definition["columns"]))
            self.grid.setRowCount(len(self.report["lines"]))
            self.grid.setHorizontalHeaderLabels(
                [column["heading"] for column in definition["columns"]]
            )
            for row, line in enumerate(model.ordered_lines(self.report, definition)):
                for i, column in enumerate(definition["columns"]):
                    item = QtWidgets.QTableWidgetItem(
                        model.cell(
                            line,
                            column,
                            self.notes,
                            definition["precision"],
                            definition.get("number_format"),
                        )
                    )
                    if column["field"] != "custom":
                        item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                    else:
                        self.preview_bindings.append((row, i, model.row_key(line), column["key"]))
                    self.grid.setItem(row, i, item)
            self.status.setText(
                f"Table size: {width:.1f} × {height:.1f} mm. X/Y are the table centre. "
                + self.preset_error
            )
            problems = drawing_balloons.update_issues(
                self.target.currentData(), self.report, definition
            )
            if problems:
                self.status.setText(
                    self.status.text()
                    + " Balloons will show ? and require relinking: "
                    + "; ".join(problems)
                )
            return True
        except (ValueError, KeyError, AttributeError) as error:
            self.status.setText(str(error))
            return False

    def save_layout(self):
        try:
            value = self.definition()
            name, ok = QtWidgets.QInputDialog.getText(self, "Save BOM layout", "Layout name")
            if not ok or not name.strip():
                return
            if len(name) > 80:
                raise ValueError("Layout name is too long")
            saved = json.loads(
                (settings._parameters().GetString("DrawingBOMLayouts", "{}") or "{}")
            )
            if name not in saved and len(saved) >= 30:
                raise ValueError("At most 30 layouts are supported")
            saved[name] = value
            settings._parameters().SetString("DrawingBOMLayouts", json.dumps(saved))
            index = self.presets.findText(name)
            if index >= 0:
                self.presets.setItemData(index, value)
            else:
                self.presets.addItem(name, value)
        except (ValueError, TypeError) as error:
            self.status.setText(str(error))

    def accept(self):
        if not self.target_valid:
            self.status.setText("The saved table cannot be read safely; select another target")
            return
        if self.preview():
            try:
                model.placement(
                    self.page.currentData(),
                    self.target.currentData(),
                    self.report,
                    self.definition(),
                    self.notes,
                    self.x.value(),
                    self.y.value(),
                )
            except (ValueError, AttributeError) as error:
                self.status.setText(str(error))
                return
            super().accept()
