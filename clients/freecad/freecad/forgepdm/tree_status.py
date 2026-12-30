"""Ephemeral native-tree status column. All CAD/Qt access stays on the GUI thread."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from time import monotonic
from uuid import UUID

import FreeCAD as App
import FreeCADGui as Gui

from . import cad, pdm_status, descriptions, fasteners, frameforge, tree_labels
from .api import ForgePDMError
from .jobs import Context, Request
from .session import Session
from .ui import QtCore, QtGui, QtWidgets

COLUMN = 3
DESCRIPTION_COLUMN = 4
MARKER = "ForgePDM-status-v1"
FRAME_LABEL_ROLE = 0x100 + 736
DOCUMENT_ROLE = 0x100 + 737
_controller = None


def linked_object(obj):
    seen = set()
    while obj is not None and obj.TypeId in ("App::Link", "Assembly::AssemblyLink"):
        key = (obj.Document.Name, obj.Name)
        if key in seen or getattr(obj, "ElementCount", 0):
            return None
        seen.add(key)
        obj = obj.LinkedObject
        if isinstance(obj, tuple):
            return None
    return obj


def collect(client):
    """Capture identities only; workers must never receive FreeCAD objects."""
    targets, rows = {}, {}

    def target(document):
        metadata = document.getObject("ForgePDM_Metadata")
        if metadata is None:
            return None
        try:
            item_id, revision_id = str(UUID(metadata.ItemId)), str(UUID(metadata.RevisionId))
        except (ValueError, AttributeError, TypeError):
            return None
        key = (document.Name, id(document), document.FileName, item_id, revision_id)
        if key not in targets:
            description = descriptions.local(document)
            targets[key] = dict(
                description=description["description"] if description else None,
                description_token=description.get("expected_token") if description else None,
                key=key,
                path=document.FileName,
                item_id=item_id,
                revision_id=revision_id,
                item_number=getattr(metadata, "ItemNumber", ""),
                revision_label=getattr(metadata, "RevisionLabel", ""),
                dirty=cad.document_modified(document),
                foreign=getattr(metadata, "ServerUrl", client.base_url).rstrip("/")
                != client.base_url,
                fasteners={},
                frames={},
                frame_labels={},
            )
            frame = frameforge.manifest(document)
            if frame:
                members = frameforge.mapped_occurrences(document, frame)
                targets[key]["frames"] = members
                targets[key]["frame_labels"] = tree_labels.frame_labels(document, members)
            for obj in fasteners.objects(document):
                try:
                    association = fasteners.association(obj)
                    fallback = fasteners.describe(fasteners.extract(obj))
                except fasteners.WorkspaceError:
                    association, fallback = None, obj.Label
                targets[key]["fasteners"][obj.Name] = dict(
                    revision_id=association["revision_id"] if association else None,
                    description=fallback,
                )
        return key

    containers = {"PartDesign::Body", "App::Part", "Assembly::AssemblyObject"}
    for document in App.listDocuments().values():
        root = target(document)
        if root:
            rows[(document.Name, "")] = root
        for obj in document.Objects:
            if cad.is_varset_link(obj):
                continue
            if obj.TypeId in ("App::Link", "Assembly::AssemblyLink"):
                source = linked_object(obj)
                key = target(source.Document) if source is not None else None
            elif root and (
                obj.Name in targets[root]["frames"]
                or obj.Name in targets[root]["fasteners"]
                or obj.TypeId in containers
                or (
                    obj.isDerivedFrom("Part::Feature")
                    and not any(parent.TypeId in containers for parent in obj.InList)
                )
            ):
                key = root
            else:
                key = None
            if key:
                rows[(document.Name, obj.Name)] = key
    return targets, rows


def document_for_item(item, documents):
    """Never guess between identical open copies with the same display label."""
    names = [item.child(i).text(2) for i in range(item.childCount()) if item.child(i).text(2)]
    candidates = [
        doc
        for doc in documents
        if doc.Label == item.text(0) and all(doc.getObject(name) is not None for name in names)
    ]
    return candidates[0] if len(candidates) == 1 else None


def documents_for_items(items, documents, active):
    """Cache native row identities, anchored by FreeCAD's active-document font.

    FreeCAD 1.1 document rows expose no internal name through Qt. Its native
    slotActiveDocument marks exactly that document's row bold (Tree.cpp).
    Never infer identity from row order, revision labels or shared object names.
    """
    resolved, used = {}, set()

    def assign(item, document):
        resolved[id(item)] = document
        used.add(document.Name)
        item.setData(0, DOCUMENT_ROLE, [document.Name, id(document)])

    for item in items:
        saved = item.data(0, DOCUMENT_ROLE)
        matches = [doc for doc in documents if saved == [doc.Name, id(doc)]]
        if len(matches) == 1 and matches[0].Label == item.text(0):
            assign(item, matches[0])
        else:
            item.setData(0, DOCUMENT_ROLE, None)
    bold = [item for item in items if item.font(0).bold()]
    if len(bold) == 1 and active is not None and active.Label == bold[0].text(0):
        # Invalidate a contradictory cache rather than attaching another
        # document's status to a row during a native tree rebuild.
        previous = resolved.get(id(bold[0]))
        if previous is not None and previous is not active:
            return {}
        if active.Name not in used or previous is active:
            assign(bold[0], active)
    pending = [item for item in items if id(item) not in resolved]
    while pending:
        progress = False
        for item in list(pending):
            remaining = [doc for doc in documents if doc.Name not in used]
            document = document_for_item(item, remaining)
            # Resolve only a one-to-one match, including when tree updates lag.
            matching_rows = [other for other in pending if other.text(0) == item.text(0)]
            if document is not None and len(matching_rows) == 1:
                assign(item, document)
                pending.remove(item)
                progress = True
        if not progress:
            break
    return resolved


def object_for_item(item, document, parent):
    name = item.text(2)
    if parent is not None and parent.TypeId in ("App::Link", "Assembly::AssemblyLink"):
        generated = [obj for obj in getattr(parent, "Group", ()) if obj.Name == name]
        if len(generated) == 1:
            return generated[0]
        source = linked_object(parent)
        return source.Document.getObject(name) if source is not None else None
    return document.getObject(name)


def project_frame_label(item, label=None):
    """Tree-only presentation: never write Label or dirty frozen native sources."""
    saved = item.data(0, FRAME_LABEL_ROLE)
    if saved is not None and (not isinstance(saved, dict) or saved.get("marker") != MARKER):
        return
    if label:
        original = (
            saved["original"] if saved and item.text(0) == saved["projected"] else item.text(0)
        )
        item.setData(0, FRAME_LABEL_ROLE, dict(marker=MARKER, original=original, projected=label))
        item.setText(0, label)
    elif saved:
        if item.text(0) == saved["projected"]:
            item.setText(0, saved["original"])
        item.setData(0, FRAME_LABEL_ROLE, None)


def clear_frame_labels(tree):
    pending = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while pending:
        item = pending.pop()
        project_frame_label(item)
        pending.extend(item.child(i) for i in range(item.childCount()))


class StatusDelegate(QtWidgets.QStyledItemDelegate):
    def createEditor(self, *args):
        return None

    def paint(self, painter, option, index):
        badges = index.data(QtCore.Qt.UserRole) or []
        if not badges:
            return super().paint(painter, option, index)
        styled = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        styled.text, styled.icon = "", QtGui.QIcon()
        style = styled.widget.style() if styled.widget else QtWidgets.QApplication.style()
        style.drawControl(QtWidgets.QStyle.CE_ItemViewItem, styled, painter, styled.widget)
        painter.save()
        painter.setClipRect(option.rect)
        x, y = option.rect.x() + 4, option.rect.center().y()
        metrics = option.fontMetrics
        text_color = option.palette.color(
            QtGui.QPalette.HighlightedText
            if option.state & QtWidgets.QStyle.State_Selected
            else QtGui.QPalette.Text
        )
        for badge in badges:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(badge["color"]))
            painter.drawEllipse(x, y - 4, 8, 8)
            x += 12
        painter.setPen(text_color)
        text = metrics.elidedText(
            index.data(QtCore.Qt.DisplayRole) or "",
            QtCore.Qt.ElideRight,
            max(0, option.rect.right() - x - 3),
        )
        painter.drawText(x, y + (metrics.ascent() - metrics.descent()) // 2, text)
        painter.restore()


class Column:
    def __init__(self):
        self.trees = {}
        self.icons = {}

    def icon(self, badges):
        colors = tuple(b["color"] for b in badges)
        if colors not in self.icons:
            pixmap = QtGui.QPixmap(12 * len(colors), 14)
            pixmap.fill(QtCore.Qt.transparent)
            painter = QtGui.QPainter(pixmap)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            painter.setPen(QtCore.Qt.NoPen)
            for index, color in enumerate(colors):
                painter.setBrush(QtGui.QColor(color))
                painter.drawEllipse(index * 12 + 1, 3, 9, 9)
            painter.end()
            self.icons[colors] = QtGui.QIcon(pixmap)
        return self.icons[colors]

    def attach(self, tree):
        if tree in self.trees:
            return True
        if tree.columnCount() != 3:
            return False  # Another extension owns additional columns.
        stretch = tree.header().stretchLastSection()
        original_width = tree.columnWidth(0)
        original_mode = tree.header().sectionResizeMode(0)
        original_description_hidden = tree.isColumnHidden(1)
        blocker, header_blocker = QtCore.QSignalBlocker(tree), QtCore.QSignalBlocker(tree.header())
        tree.setColumnCount(5)
        tree.setColumnHidden(
            1, True
        )  # Keep one visible Description column; preserve native Label2 data.
        tree.headerItem().setText(DESCRIPTION_COLUMN, "Description")
        tree.headerItem().setData(DESCRIPTION_COLUMN, QtCore.Qt.UserRole, MARKER)
        tree.setItemDelegateForColumn(DESCRIPTION_COLUMN, StatusDelegate(tree))
        tree.setColumnHidden(DESCRIPTION_COLUMN, False)
        tree.setColumnWidth(DESCRIPTION_COLUMN, 220)
        tree.headerItem().setText(COLUMN, "PDM status")
        tree.headerItem().setData(COLUMN, QtCore.Qt.UserRole, MARKER)
        tree.headerItem().setToolTip(
            COLUMN,
            "Blue: your checkout · Orange: other user · Green: released · Purple: newer revision · Teal: newer snapshot · Gray: unknown/stale",
        )
        delegate = StatusDelegate(tree)
        tree.setItemDelegateForColumn(COLUMN, delegate)
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.Interactive)
        tree.header().moveSection(tree.header().visualIndex(COLUMN), 1)
        tree.header().moveSection(tree.header().visualIndex(DESCRIPTION_COLUMN), 1)
        label_width = min(original_width, max(160, tree.viewport().width() // 2))
        tree.setColumnWidth(0, label_width)
        tree.setColumnWidth(COLUMN, max(170, tree.viewport().width() - label_width - 4))
        tree.setColumnHidden(COLUMN, False)
        self.trees[tree] = (
            stretch,
            delegate,
            original_width,
            original_mode,
            original_description_hidden,
        )
        del blocker, header_blocker
        return True

    def clear(self):
        for tree, (
            stretch,
            delegate,
            original_width,
            original_mode,
            original_description_hidden,
        ) in list(self.trees.items()):
            try:
                if (
                    tree.columnCount() >= 4
                    and tree.headerItem().data(COLUMN, QtCore.Qt.UserRole) == MARKER
                ):
                    blocker, header_blocker = (
                        QtCore.QSignalBlocker(tree),
                        QtCore.QSignalBlocker(tree.header()),
                    )
                    clear_frame_labels(tree)
                    owns_description = (
                        tree.columnCount() > DESCRIPTION_COLUMN
                        and tree.headerItem().data(DESCRIPTION_COLUMN, QtCore.Qt.UserRole) == MARKER
                    )
                    description_delegate = (
                        tree.itemDelegateForColumn(DESCRIPTION_COLUMN) if owns_description else None
                    )
                    tree.setItemDelegateForColumn(COLUMN, None)
                    iterator = QtWidgets.QTreeWidgetItemIterator(tree)
                    while iterator.value():
                        item = iterator.value()
                        item.setData(0, DOCUMENT_ROLE, None)
                        if tree.headerItem().data(DESCRIPTION_COLUMN, QtCore.Qt.UserRole) == MARKER:
                            item.setText(DESCRIPTION_COLUMN, "")
                            item.setToolTip(DESCRIPTION_COLUMN, "")
                        for role in (
                            QtCore.Qt.DisplayRole,
                            QtCore.Qt.DecorationRole,
                            QtCore.Qt.ToolTipRole,
                            QtCore.Qt.UserRole,
                        ):
                            item.setData(COLUMN, role, None)
                        iterator += 1
                    if (
                        tree.columnCount() == 5
                        and tree.headerItem().data(DESCRIPTION_COLUMN, QtCore.Qt.UserRole) == MARKER
                    ):
                        tree.setItemDelegateForColumn(DESCRIPTION_COLUMN, None)
                        tree.setColumnCount(3)
                    else:
                        tree.setColumnHidden(COLUMN, True)
                        if owns_description:
                            tree.setItemDelegateForColumn(DESCRIPTION_COLUMN, None)
                            tree.setColumnHidden(DESCRIPTION_COLUMN, True)
                    tree.setColumnHidden(1, original_description_hidden)
                    tree.setColumnWidth(0, original_width)
                    tree.header().setSectionResizeMode(0, original_mode)
                    tree.header().setStretchLastSection(stretch)
                    delegate.deleteLater()
                    if description_delegate is not None:
                        description_delegate.deleteLater()
                    del blocker, header_blocker
            except RuntimeError:
                pass  # Tree was destroyed by a workspace/layout change.
        self.trees.clear()
        self.icons.clear()

    def render(self, client, snapshot, stale=None):
        targets, rows = collect(client)
        documents = list(App.listDocuments().values())
        count, ambiguous = 0, 0
        window = Gui.getMainWindow()
        for tree in window.findChildren(QtWidgets.QTreeWidget):
            if tree.metaObject().className() != "Gui::TreeWidget" or not self.attach(tree):
                continue
            blocker = QtCore.QSignalBlocker(tree)

            def draw(item, key, reason=None, obj=None, component=False, document_root=False):
                nonlocal count
                project_frame_label(item)
                item.setText(DESCRIPTION_COLUMN, "")
                item.setToolTip(DESCRIPTION_COLUMN, "")
                if key is None and reason is None:
                    item.setData(COLUMN, QtCore.Qt.DisplayRole, None)
                    item.setData(COLUMN, QtCore.Qt.DecorationRole, None)
                    item.setToolTip(COLUMN, "")
                    item.setData(COLUMN, QtCore.Qt.UserRole, None)
                    return
                target = targets.get(key, {})
                remote = (snapshot or {}).get("remote", {}).get(target.get("revision_id"))
                if (
                    remote
                    and remote.get("available")
                    and remote.get("item_id") != target.get("item_id")
                ):
                    remote, reason = None, "Local item/revision identity differs from the server."
                if target.get("foreign"):
                    remote, reason = None, "Document belongs to another server."
                source = linked_object(obj) if obj is not None else None
                occurrence = target.get("fasteners", {}).get(source.Name) if source else None
                description = pdm_status.description_text(
                    target, snapshot, getattr(client, "description_language", None), occurrence
                )
                if not reason and not target.get("foreign"):
                    item.setText(DESCRIPTION_COLUMN, description or "")
                    item.setToolTip(
                        DESCRIPTION_COLUMN,
                        "<qt>" + escape(description).replace("\n", "<br>") + "</qt>"
                        if description
                        else "",
                    )
                local = dict((snapshot or {}).get("local", {}).get(key, {}))
                local["unsaved"] = target.get("dirty", False)
                if local.get("stamp"):
                    try:
                        same_file = pdm_status.file_stamp(Path(target["path"])) == local["stamp"]
                    except OSError:
                        same_file = False
                    if not same_file:
                        local["saved_changes"] = None
                        local["pin"] = None
                        local["problem"] = "Saved bytes changed since status capture"
                local["dirty"] = bool(local["unsaved"] or local.get("saved_changes"))
                frame_name = None
                if obj is not None:
                    frame_name = (
                        obj.Name
                        if obj.Document.Name == target.get("key", (None,))[0]
                        else source.Name
                        if source is not None
                        else None
                    )
                frame_member = target.get("frames", {}).get(frame_name)
                if frame_member and not reason:
                    project_frame_label(item, target.get("frame_labels", {}).get(frame_name))
                    remote = (
                        (snapshot or {}).get("remote", {}).get(frame_member["target_revision_id"])
                    )
                    if (
                        remote
                        and remote.get("available")
                        and remote.get("item_id") != frame_member.get("item_id")
                    ):
                        remote = None
                    description = pdm_status.description_text(
                        dict(
                            revision_id=frame_member["target_revision_id"],
                            description=frame_member["description"],
                            dirty=True,
                        ),
                        snapshot,
                        getattr(client, "description_language", None),
                    )
                    item.setText(DESCRIPTION_COLUMN, description)
                    item.setToolTip(
                        DESCRIPTION_COLUMN,
                        "<qt>" + escape(description).replace("\n", "<br>") + "</qt>",
                    )
                    local["pin"] = (
                        frame_member["target_dataset_id"],
                        frame_member["target_file_id"],
                    )
                presentation = pdm_status.describe(
                    remote,
                    local,
                    (snapshot or {}).get("checked_at"),
                    stale=None if reason else stale,
                    context=dict(
                        item_number=(frame_member or target).get("item_number"),
                        revision_label=(frame_member or target).get("revision_label"),
                        description=description if not reason else "",
                        component=component,
                        contained_fastener=occurrence is not None,
                        frame_member=frame_member is not None,
                    ),
                )
                if reason:
                    label = (
                        "Ambiguous copy"
                        if key is None
                        else "Other server"
                        if target.get("foreign")
                        else "Identity mismatch"
                    )
                    presentation["text"] = label
                    presentation["badges"] = [
                        dict(kind="unknown", text=label, color=pdm_status.COLORS["unknown"])
                    ]
                    presentation["tooltip"] = presentation["tooltip"].replace(
                        "</qt>", "<br>" + escape(reason) + "</qt>"
                    )
                elif document_root and "working_copy" in local:
                    presentation["text"] = (
                        (
                            "As saved"
                            if local.get("historical")
                            else "Working copy"
                            if local["working_copy"]
                            else "Snapshot"
                        )
                        + " · "
                        + presentation["text"]
                    )
                item.setText(COLUMN, presentation["text"])
                item.setIcon(COLUMN, self.icon(presentation["badges"]))
                item.setToolTip(COLUMN, presentation["tooltip"])
                item.setData(COLUMN, QtCore.Qt.UserRole, presentation["badges"])
                count += 1

            def walk(item, document, parent=None, component=False):
                obj = object_for_item(item, document, parent) if document is not None else None
                component = component or (
                    obj is not None and obj.TypeId in ("App::Link", "Assembly::AssemblyLink")
                )
                draw(
                    item,
                    rows.get((obj.Document.Name, obj.Name)) if obj is not None else None,
                    obj=obj,
                    component=component,
                )
                for index in range(item.childCount()):
                    child = item.child(index)
                    walk(child, obj.Document if obj is not None else document, obj, component)

            roots = [
                tree.topLevelItem(index)
                for index in range(tree.topLevelItemCount())
                if tree.topLevelItem(index).type() == 1000
            ]
            identities = documents_for_items(roots, documents, App.ActiveDocument)
            for root in roots:
                document = identities.get(id(root))
                if document is None:
                    ambiguous += 1
                    draw(
                        root,
                        None,
                        "Document identity is ambiguous in the native tree; status is not guessed.",
                    )
                else:
                    draw(root, rows.get((document.Name, "")), document_root=True)
                for child in range(root.childCount()):
                    walk(root.child(child), document)
            del blocker
        return count, ambiguous


def session_key():
    client = Session.client
    if client is None or not client.token or client.is_expired():
        return None
    return id(client), client.token, (Session.user or {}).get("id")


def status_details():
    """Explicit Python-console diagnostics; never include credentials or mutate CAD."""
    controller = _controller
    if controller is None or session_key() is None or session_key() != controller.key:
        return None
    targets, rows = collect(Session.client)
    snapshot = controller.snapshot or {}
    return {
        "checked_at": snapshot.get("checked_at"),
        "stale": controller.stale,
        "rows": [
            {
                "document": document,
                "object": name,
                "revision_id": targets[key]["revision_id"],
                "local": snapshot.get("local", {}).get(key),
                "remote": snapshot.get("remote", {}).get(targets[key]["revision_id"]),
            }
            for (document, name), key in rows.items()
            if not targets[key]["foreign"]
        ],
    }


class Controller:
    def __init__(self):
        self.column = Column()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ForgePDM-status")
        self.future, self.context = None, None
        self.key, self.generation = None, 0
        self.language = None
        self.snapshot, self.hash_cache = None, {}
        self.pending, self.next_refresh, self.next_paint = False, 0, 0
        self.stale = None
        self.timer = QtCore.QTimer(Gui.getMainWindow())
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.close)

    def reset(self):
        self.generation += 1
        if self.context:
            self.context.cancelled.set()
        self.key = session_key()
        self.language = getattr(Session.client, "description_language", None)
        self.snapshot, self.hash_cache = None, {}
        self.stale = None
        self.column.clear()
        self.pending = self.key is not None
        self.next_refresh = self.next_paint = 0

    def request(self):
        self.generation += 1
        if self.context:
            self.context.cancelled.set()
        self.pending = True
        self.next_paint = 0
        self.stale = "Refreshing server status."

    def tick(self):
        try:
            self._tick()
        except Exception as error:
            # Presentation failure must never interrupt a CAD operation.
            self.stale = "Status display could not be refreshed."
            self.snapshot = None
            self.next_paint = monotonic() + 5
            App.Console.PrintWarning("ForgePDM status: {}\n".format(error))
            self.next_refresh = monotonic() + 60

    def _tick(self):
        current_key = session_key()
        if current_key != self.key:
            self.reset()
        language = getattr(Session.client, "description_language", None)
        if language != self.language:
            self.language = language
            self.snapshot = None
            self.request()
        if self.future is not None and self.future.done():
            future, request_key, generation = self.future, self.request_key, self.request_generation
            self.future, self.context = None, None
            if request_key == self.key and generation == self.generation:
                try:
                    self.snapshot = future.result()
                    self.stale = None
                except Exception as error:
                    self.stale = str(error)
                    if isinstance(error, ForgePDMError) and error.status == 401:
                        Session.invalidate()
                        self.reset()
                self.next_paint = 0
        if (
            self.key is None
            or Session.busy
            or QtWidgets.QApplication.activeModalWidget() is not None
        ):
            return
        now = monotonic()
        if now >= self.next_paint:
            stale = self.stale
            if self.snapshot and self.snapshot.get("checked_at"):
                checked = datetime.fromisoformat(self.snapshot["checked_at"])
                if (datetime.now(timezone.utc) - checked).total_seconds() > 90:
                    stale = stale or "Last successful check is more than 90 seconds old."
            self.column.render(Session.client, self.snapshot, stale)
            self.next_paint = now + 2
        if self.future is None and (self.pending or now >= self.next_refresh):
            targets, _ = collect(Session.client)
            captures = [value for value in targets.values() if not value["foreign"]]
            self.pending, self.next_refresh = False, now + 60
            if not captures:
                return
            self.context = Context()
            self.request_key, self.request_generation = self.key, self.generation
            request = Request(
                "Refreshing PDM status…",
                Session.client.fetch_tree_status,
                (captures, self.hash_cache),
            )
            self.future = self.executor.submit(request.execute, self.context)

    def close(self):
        self.timer.stop()
        if self.context:
            self.context.cancelled.set()
        self.column.clear()
        self.executor.shutdown(wait=False, cancel_futures=True)


def enable():
    global _controller
    if _controller is None:
        _controller = Controller()
    return _controller


def session_changed():
    if _controller is not None:
        _controller.reset()


def request_if_enabled():
    if _controller is not None:
        _controller.request()


def document_status(document, metadata):
    """Read the last matching status without probing the workspace or the network."""
    controller = _controller
    if (
        not controller
        or not controller.snapshot
        or controller.key != session_key()
        or not controller.key
    ):
        return False, None
    if (
        getattr(metadata, "ServerUrl", Session.client.base_url).rstrip("/")
        != Session.client.base_url
    ):
        return False, None
    snapshot = controller.snapshot
    rid = getattr(metadata, "RevisionId", "")
    item = getattr(metadata, "ItemId", "")
    key = (document.Name, id(document), document.FileName, item, rid)
    hint = snapshot["local"].get(key, {}).get("resume_command")
    remote = snapshot["remote"].get(rid, {})
    checked = snapshot.get("checked_at")
    fresh = (
        checked
        and (datetime.now(timezone.utc) - datetime.fromisoformat(checked)).total_seconds() <= 90
    )
    locked = (
        fresh
        and not controller.stale
        and remote.get("available")
        and remote.get("item_id") == item
        and remote.get("lifecycle_state") in ("released", "obsolete")
    )
    return bool(locked), hint


def active_tree_context():
    """Never dispatch an active-document command from a different document's row."""
    active = App.ActiveDocument
    if not active:
        return None
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget" or not tree.isVisible():
            continue
        row = tree.itemAt(tree.viewport().mapFromGlobal(QtGui.QCursor.pos()))
        if row is None and tree.hasFocus():
            row = tree.currentItem()
        if row is None:
            continue
        root = row
        while root.parent() is not None:
            root = root.parent()
        if root.data(0, DOCUMENT_ROLE) != [active.Name, id(active)]:
            continue
        if row is root:
            return "document"
        obj = active.getObject(row.text(2))
        if obj and obj.TypeId in ("App::Link", "Assembly::AssemblyLink"):
            source = linked_object(obj)
            if source and source.Document.getObject("ForgePDM_Metadata"):
                return "component"
    return None
