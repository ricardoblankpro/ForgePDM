"""Read-only inspection before managed FrameForge member publication."""

from .ui import QtCore, QtWidgets


class FrameForgeReview(QtWidgets.QDialog):
    def __init__(self, parent, report):
        super().__init__(parent)
        self.setWindowTitle("FrameForge Members — compatibility review")
        layout = QtWidgets.QVBoxLayout(self)
        message = QtWidgets.QLabel(
            "{} finished member occurrence(s). Intermediate modeling features are excluded; hidden finished members are included.\n"
            "This review is read-only. Use Synchronize FrameForge Members on a checked-out managed master to publish parts; review the engineering BOM separately.",
            self,
        )
        message.setText(message.text().format(len(report["members"])))
        message.setTextFormat(QtCore.Qt.PlainText)
        message.setWordWrap(True)
        layout.addWidget(message)
        fields = [
            ("object_name", "Occurrence"),
            ("feature_name", "Final feature"),
            ("pid", "FrameForge PID"),
            ("family", "Section"),
            ("size", "Size"),
            ("material_text", "Material text"),
            ("nominal_length_mm", "Nominal mm"),
            ("finished_length_mm", "Finished mm"),
            ("cut_angle_a", "Cut A"),
            ("cut_angle_b", "Cut B"),
            ("has_cutout", "Cutout"),
            ("estimated_mass_kg", "Estimated kg"),
            ("visible", "Visible"),
        ]
        grid = QtWidgets.QTableWidget(len(report["members"]), len(fields), self)
        grid.setHorizontalHeaderLabels([heading for _, heading in fields])
        grid.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        for i, row in enumerate(report["members"]):
            for j, (field, _) in enumerate(fields):
                value = row[field]
                grid.setItem(
                    i, j, QtWidgets.QTableWidgetItem("Unknown" if value is None else str(value))
                )
        grid.resizeColumnsToContents()
        layout.addWidget(grid)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close, self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(1100, 460)


class FrameForgeMapping(QtWidgets.QDialog):
    """One reviewed row per fabricated part, with explicit mapping/material choices."""

    def __init__(self, parent, members, previous):
        super().__init__(parent)
        self.setWindowTitle("Synchronize FrameForge Members")
        layout = QtWidgets.QVBoxLayout(self)
        explanation = QtWidgets.QLabel(
            "Review each fabricated member. Editing stays in the frame master. New P-items and changed snapshots publish together.\nMaterial descriptions follow the existing P-item material rule; FrameForge's material text never selects a grade automatically."
        )
        explanation.setWordWrap(True)
        explanation.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(explanation)
        grid = QtWidgets.QTableWidget(len(members), 5)
        grid.setHorizontalHeaderLabels(
            [
                "Member / quantity",
                "Description (unassigned parts)",
                "Managed part",
                "Material",
                "Fabrication",
            ]
        )
        self.rows = []
        for i, member in enumerate(members):
            old = previous.get(member["member_id"])
            grid.setItem(
                i,
                0,
                QtWidgets.QTableWidgetItem(
                    member["row"]["label"] + " × " + str(len(member["occurrences"]))
                ),
            )
            description = QtWidgets.QLineEdit(
                old["description"]
                if old
                else "{} {} · {} mm".format(
                    member["row"]["family"],
                    member["row"]["size"],
                    member["row"]["finished_length_mm"],
                )
            )
            grid.setCellWidget(i, 1, description)
            target = QtWidgets.QComboBox()
            if old:
                target.addItem("Update mapped Working revision", "mapped")
                target.addItem("Create next revision of mapped part", "next")
                target.addItem("Reuse exact mapped published member", "reuse")
            target.addItem("Create new P-item", "new")
            target.addItem("Select an existing P revision…", "select")
            for previous_member in members[:i]:
                target.addItem(
                    "Share part and material with " + previous_member["row"]["label"],
                    "group:" + previous_member["member_id"],
                )
            grid.setCellWidget(i, 2, target)
            material = QtWidgets.QComboBox()
            if old and old.get("material_revision_id"):
                material.addItem("Keep mapped material", "keep")
            material.addItem("Leave unassigned", "none")
            material.addItem("Select catalog material…", "select")
            grid.setCellWidget(i, 3, material)
            row = member["row"]
            grid.setItem(
                i,
                4,
                QtWidgets.QTableWidgetItem(
                    "{} mm; cuts {} / {}; {}".format(
                        row["finished_length_mm"],
                        row["cut_angle_a"] or "Unknown",
                        row["cut_angle_b"] or "Unknown",
                        row["material_text"],
                    )
                ),
            )

            def update_fields(*_args, target=target, material=material, description=description):
                mode = target.currentData()
                inherited = mode == "reuse" or mode.startswith("group:")
                material.setEnabled(not inherited)
                description.setEnabled(not inherited and material.currentData() == "none")

            target.currentIndexChanged.connect(update_fields)
            material.currentIndexChanged.connect(update_fields)
            update_fields()
            self.rows.append((member, description, target, material, old))
        layout.addWidget(grid)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        grid.resizeColumnsToContents()
        self.resize(1150, 500)

    def choices(self):
        return [
            dict(
                member=m,
                description=d.text().strip(),
                target=t.currentData(),
                material=a.currentData(),
                previous=p,
            )
            for m, d, t, a, p in self.rows
        ]
