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

    def __init__(
        self, parent, members, previous, *, planned=None, removed=(), action="Synchronize"
    ):
        super().__init__(parent)
        self.setWindowTitle(action + " FrameForge Members")
        layout = QtWidgets.QVBoxLayout(self)
        explanation = QtWidgets.QLabel(
            "Review each fabricated member. Editing stays in the frame master. New P-items and changed snapshots publish together.\nMaterial descriptions follow the existing P-item material rule; FrameForge's material text never selects a grade automatically."
        )
        explanation.setWordWrap(True)
        explanation.setTextFormat(QtCore.Qt.PlainText)
        layout.addWidget(explanation)
        self.planned = planned
        counts = {}
        for entry in planned or []:
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
        if planned is not None:
            summary = "; ".join("{} {}".format(n, label.lower()) for label, n in counts.items())
            if removed:
                summary += "; {} removed (published parts preserved)".format(len(removed))
            layout.addWidget(QtWidgets.QLabel(summary, self))
            removed_text = "\n".join(m.get("item_number", m["member_id"]) for m in removed)
            if removed:
                notice = QtWidgets.QLabel(
                    "Removed members: " + removed_text.replace("\n", ", "), self
                )
                layout.addWidget(notice)
        grid = QtWidgets.QTableWidget(len(members), 7)
        self.grid = grid
        grid.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        grid.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        grid.setHorizontalHeaderLabels(
            [
                "Member / quantity",
                "Description (unassigned parts)",
                "Managed part",
                "Material",
                "Fabrication",
                "Change",
                "Checkout",
            ]
        )
        self.rows = []
        self.material_groups = {}
        self.separate_members = []
        from .drawing_bom import format_number
        from . import settings

        try:
            formatting = settings.bom_number_format()
        except ImportError:
            formatting = dict(decimals=3, trailing_zeros=False)

        def length(value):
            return format_number(value, formatting["decimals"], formatting["trailing_zeros"])

        for i, member in enumerate(members):
            old = previous.get(member["member_id"])
            grid.setItem(
                i,
                0,
                QtWidgets.QTableWidgetItem(
                    member["row"]["label"] + " × " + str(len(member["occurrences"]))
                ),
            )
            if member.get("grouping"):
                grid.item(i, 0).setToolTip(
                    member["grouping"]["reason"]
                    + "\n"
                    + "\n".join(o["object_name"] for o in member["occurrences"])
                )
            description = QtWidgets.QLineEdit(
                old["description"]
                if old
                else "{} {} · {} mm".format(
                    member["row"]["family"],
                    member["row"]["size"],
                    length(member["row"]["finished_length_mm"]),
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
            for match in member.get("matching_targets", []):
                target.addItem(
                    "Join identical " + match["item_number"], "join:" + match["member_id"]
                )
            if member.get("requires_target_choice") or len(member.get("matching_targets", [])) > 1:
                target.addItem(
                    "Choose an identical published P-item or Keep separate", "choose_match"
                )
                target.setCurrentIndex(target.findData("choose_match"))
            for previous_member in members[:i] if not member.get("grouping") else []:
                target.addItem(
                    "Share part and material with " + previous_member["row"]["label"],
                    "group:" + previous_member["member_id"],
                )
            if planned:
                selected = target.findData(planned[i]["target"])
                if selected >= 0:
                    target.setCurrentIndex(selected)
                entry = planned[i]
                change = QtWidgets.QTableWidgetItem(entry["status"])
                before = entry["previous"]["fabrication"] if entry["previous"] else {}
                change.setToolTip(
                    "\n".join(
                        "{}: {} → {}".format(k, before.get(k), member["row"].get(k))
                        for k in entry["changes"]
                    )
                )
                grid.setItem(i, 5, change)
                lease = entry["state"].get("checkout")
                checkout_text = (
                    "Acquire during publication"
                    if not lease
                    else "Owner {}; expires {}".format(lease["user_id"], lease["expires_at"])
                )
                grid.setItem(i, 6, QtWidgets.QTableWidgetItem(checkout_text))
            if member.get("requires_target_choice") or len(member.get("matching_targets", [])) > 1:
                target.setCurrentIndex(target.findData("choose_match"))
            grid.setCellWidget(i, 2, target)
            material = QtWidgets.QComboBox()
            if old and old.get("material_revision_id"):
                material.addItem("Keep mapped material", "keep")
            material.addItem("Leave unassigned", "none")
            material.addItem("Select catalog material…", "select")
            chosen_material = member.get("resolved_material")
            if chosen_material and chosen_material["material_revision_id"]:
                material.addItem(
                    "Selected material " + chosen_material["material_revision_id"], "resolved"
                )
                material.setCurrentIndex(material.findData("resolved"))
            grid.setCellWidget(i, 3, material)
            row = member["row"]
            grid.setItem(
                i,
                4,
                QtWidgets.QTableWidgetItem(
                    "{} mm; cuts {} / {}; {}".format(
                        length(row["finished_length_mm"]),
                        row["cut_angle_a"] or "Unknown",
                        row["cut_angle_b"] or "Unknown",
                        row["material_text"],
                    )
                ),
            )

            def update_fields(
                *_args,
                target=target,
                material=material,
                description=description,
                checkout_item=grid.item(i, 6),
                state=planned[i]["state"] if planned else {},
            ):
                mode = target.currentData()
                inherited = mode == "reuse" or mode.startswith(("group:", "join:"))
                if checkout_item is not None:
                    lease = state.get("checkout")
                    text = (
                        "Not required — exact snapshot reused"
                        if inherited
                        else "Created during publication"
                        if mode in ("new", "next")
                        else "Review selected revision"
                        if mode == "select"
                        else "Acquire during publication"
                        if not lease
                        else "Owner {}; expires {}".format(lease["user_id"], lease["expires_at"])
                    )
                    checkout_item.setText(text)
                material.setEnabled(not inherited)
                description.setEnabled(not inherited and material.currentData() == "none")

            target.currentIndexChanged.connect(update_fields)
            material.currentIndexChanged.connect(update_fields)
            update_fields()
            self.rows.append((member, description, target, material, old))
        layout.addWidget(grid)
        controls = QtWidgets.QHBoxLayout()
        if any(m.get("grouping") for m in members):
            separate = QtWidgets.QPushButton("Keep separate", self)

            def keep_separate():
                indices = sorted({item.row() for item in grid.selectedIndexes()})
                self.separate_members = [members[i] for i in indices]
                if self.separate_members:
                    self.done(2)  # Recalculate proposals without submitting anything.

            separate.clicked.connect(keep_separate)
            controls.addWidget(separate)
        show = QtWidgets.QCheckBox("Show unchanged", self)
        status_filter = QtWidgets.QComboBox(self)
        status_filter.addItems(
            ["All changes", "Needs attention", "New", "Modified", "Quantity / occurrences"]
        )

        def filter_rows(*_):
            for i, entry in enumerate(planned or []):
                status = entry["status"]
                wanted = status_filter.currentText()
                matches = (
                    wanted == "All changes"
                    or (
                        wanted == "Needs attention"
                        and (status.startswith("Blocked") or status.startswith("Server changed"))
                    )
                    or status == wanted
                )
                grid.setRowHidden(
                    i, (not show.isChecked() and status == "Unchanged") or not matches
                )

        show.toggled.connect(filter_rows)
        controls.addWidget(show)
        status_filter.currentTextChanged.connect(filter_rows)
        controls.addWidget(status_filter)
        filter_rows()
        bulk = QtWidgets.QPushButton("Apply material choice to selected rows", self)

        def apply_material():
            indices = sorted({item.row() for item in grid.selectedIndexes()})
            if not indices:
                return
            mode = self.rows[indices[0]][3].currentData()
            group = str(indices[0])
            for i in indices:
                widget = self.rows[i][3]
                index = widget.findData(mode)
                if widget.isEnabled() and index >= 0:
                    widget.setCurrentIndex(index)
                    self.material_groups[i] = group

        bulk.clicked.connect(apply_material)
        controls.addWidget(bulk)
        bulk_action = QtWidgets.QPushButton("Apply action to selected compatible rows", self)

        def apply_action():
            indices = sorted({item.row() for item in grid.selectedIndexes()})
            if not indices:
                return
            mode = self.rows[indices[0]][2].currentData()
            if mode.startswith("group:"):
                return
            for i in indices:
                widget = self.rows[i][2]
                index = widget.findData(mode)
                compatible = True
                if planned:
                    state = planned[i]["state"]
                    compatible = not (
                        (mode == "next" and state.get("lifecycle_state") != "released")
                        or (mode == "reuse" and planned[i]["changes"])
                        or (
                            mode == "mapped"
                            and (
                                state.get("lifecycle_state") != "working"
                                or planned[i]["status"].startswith("Blocked")
                            )
                        )
                    )
                if index >= 0 and compatible:
                    widget.setCurrentIndex(index)

        bulk_action.clicked.connect(apply_action)
        controls.addWidget(bulk_action)
        layout.addLayout(controls)
        details_toggle = QtWidgets.QCheckBox("Member details", self)
        details = QtWidgets.QPlainTextEdit(self)
        details.setReadOnly(True)
        details.setMaximumHeight(120)
        details.setVisible(False)
        details_toggle.toggled.connect(details.setVisible)

        def update_details():
            import json

            index = grid.currentRow()
            if index >= 0:
                evidence = {"current": members[index]["row"]}
                if planned and planned[index]["previous"]:
                    evidence["published"] = planned[index]["previous"]["fabrication"]
                details.setPlainText(json.dumps(evidence, indent=2, ensure_ascii=False))

        grid.itemSelectionChanged.connect(update_details)
        layout.addWidget(details_toggle)
        layout.addWidget(details)
        layout.addWidget(
            QtWidgets.QLabel(
                "{} authorizes the listed member checkout acquisitions. Upload retains participating checkouts; Check In releases them after success.".format(
                    action
                ),
                self,
            )
        )
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(action)

        def validate(*_):
            valid = True
            for i, (_, description, target, material, _) in enumerate(self.rows):
                mode = target.currentData()
                if mode == "choose_match":
                    valid = False
                if not description.text().strip():
                    valid = False
                if planned:
                    state = planned[i]["state"]
                    if mode == "mapped" and (
                        state.get("lifecycle_state") != "working"
                        or planned[i]["status"].startswith("Blocked")
                    ):
                        valid = False
                    if mode == "next" and state.get("lifecycle_state") != "released":
                        valid = False
                    if mode == "reuse" and planned[i]["changes"]:
                        valid = False
            buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(valid)

        for _, description, target, material, _ in self.rows:
            target.currentIndexChanged.connect(validate)
            material.currentIndexChanged.connect(validate)
            description.textChanged.connect(validate)
        validate()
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
                material_group=self.material_groups.get(i),
            )
            for i, (m, d, t, a, p) in enumerate(self.rows)
        ]
