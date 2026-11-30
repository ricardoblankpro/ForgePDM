"""Authorized arrow-based linking and refresh after drawing/component edits."""

import json

from . import balloon_geometry as geometry, drawing_balloons as links, drawing_bom
from .session import Session

_observer = None


def can_refresh(document):
    """Cached eligibility only; the workflow still verifies current server rights."""
    from . import tree_observer, workspace

    if (
        Session.client is None
        or getattr(document, "Restoring", False)
        or not tree_observer.can_edit(document)
    ):
        return False
    try:
        working = workspace.working_path(document.FileName, Session.client.base_url)
    except (workspace.WorkspaceError, OSError, ValueError):
        return False
    return bool(working and not working["entry"].get("publication_staging"))


def _mutate(function, *args, **kwargs):
    """Do not let our own recomputes schedule another automatic refresh."""
    previous = _observer.suspended if _observer is not None else None
    try:
        if _observer is not None:
            _observer.suspended = True
        return function(*args, **kwargs)
    finally:
        if _observer is not None:
            _observer.suspended = previous


def workflow(balloon, *, interactive=True, allow_staging=False, convert_frameforge=False):
    if hasattr(balloon, "TargetName") and not convert_frameforge:
        return
    from . import commands, workspace
    from .jobs import Request
    from .ui import ask_choice
    from datetime import datetime, timezone

    if hasattr(balloon, "TargetName"):
        if not convert_frameforge:
            return
        if (
            ask_choice(
                "Convert FrameForge balloon",
                "Replace FrameForge PID ownership with a ForgePDM EBOM Position?",
                ["Use ForgePDM BOM Position", "Keep FrameForge PID"],
                "Keep FrameForge PID",
            )
            != "Use ForgePDM BOM Position"
        ):
            return
    document = balloon.Document
    metadata = commands._require_metadata(document)
    client = Session.require_client()
    actor = (Session.user or {}).get("id")
    path, name, rid = document.FileName, document.Name, metadata.RevisionId
    workspace.binding(path, client.base_url, require_uploaded=False)
    working = workspace.working_path(path, client.base_url)
    if working is None:
        raise ValueError("Prepare a managed Working copy before automatic balloon linking")
    if (
        isinstance(working, dict)
        and working["entry"].get("publication_staging")
        and not allow_staging
    ):
        raise ValueError("Activate the original editable working document to refresh balloons")
    staging = isinstance(working, dict) and bool(working["entry"].get("publication_staging"))
    before = geometry.signature(balloon), links.review_state(balloon)
    yield from commands._editable(client, metadata)
    yield Request("Checking balloon edit permission…", client.bom_snapshot, (rid,))
    lease = yield Request("Checking balloon checkout…", client.get_checkout, (rid,))
    if (
        not lease
        or lease["user_id"] != actor
        or datetime.fromisoformat(lease["expires_at"]) <= datetime.now(timezone.utc)
    ):
        raise ValueError("Acquire your own live checkout before automatic balloon linking")
    commands._guard_document(name, rid)
    if (
        Session.client is not client
        or (Session.user or {}).get("id") != actor
        or document.FileName != path
        or before != (geometry.signature(balloon), links.review_state(balloon))
    ):
        raise ValueError("Document, geometry or session changed; retry Link BOM Balloon")
    page = next(
        (p for p in document.Objects if p.TypeId == "TechDraw::DrawPage" and balloon in p.Views),
        None,
    )
    if page is None:
        raise ValueError("The balloon must belong to a TechDraw page")
    tables = []
    for obj in page.Views:
        if hasattr(obj, "PDMTableData"):
            data = drawing_bom.read_table(obj)
            if (
                data["report"].get("revision_id") == rid
                and data["report"].get("view", "direct") == "direct"
            ):
                tables.append(obj)
    cancelled = False
    table = getattr(balloon, "PDMBOMTable", None)
    if table not in tables:
        if not tables:
            _mutate(
                links.unresolved,
                balloon,
                "Insert a Direct Drawing BOM table for this assembly first",
            )
            raise ValueError("Insert a Direct Drawing BOM table for this assembly first")
        if not interactive and len(tables) != 1:
            _mutate(
                links.unresolved,
                balloon,
                "Choose the target Direct BOM table with Link BOM Balloon",
            )
            raise ValueError("Choose the target Direct BOM table with Link BOM Balloon")
        index = (
            0
            if len(tables) == 1
            else choose("Choose the target BOM table", [t.Label for t in tables], ask_choice)
        )
        if index is None:
            cancelled = True
            index = 0
        table = tables[index]
    table_before = table.PDMTableData
    failure = "Target table selection cancelled" if cancelled else None
    try:
        if failure:
            raise ValueError(failure)
        data = drawing_bom.read_table(table)
        options = geometry.candidates(balloon, data)
        if not options:
            raise ValueError(
                "The touched component is absent from the frozen BOM; update Drawing BOM"
            )
        if not interactive and len(options) != 1:
            raise ValueError(
                "Overlapping geometry or split BOM entries; choose with Link BOM Balloon"
            )
        index = (
            0
            if len(options) == 1
            else choose(
                "Overlapping geometry or split BOM entries: choose the intended component",
                [
                    f"{line['item_number']} Rev {line['revision_label']} — Position {line['position']}"
                    f" — {line.get('description') or line.get('item_name') or 'No description'}"
                    for _, line in options
                ],
                ask_choice,
                options,
            )
        )
        if index is None:
            raise ValueError("Component selection cancelled")
        obj, line = options[index]
        attachment = dict(geometry=geometry.evidence(balloon), component=obj.Name)
    except ValueError as error:
        failure = str(error)

    yield from commands._editable(client, metadata)
    yield Request("Revalidating balloon permission…", client.bom_snapshot, (rid,))
    current = yield Request("Revalidating balloon checkout…", client.get_checkout, (rid,))
    commands._guard_document(name, rid)
    import FreeCADGui as Gui

    current_working = workspace.working_path(path, client.base_url)
    if (
        Session.client is not client
        or (Session.user or {}).get("id") != actor
        or document.FileName != path
        or before != (geometry.signature(balloon), links.review_state(balloon))
        or table.PDMTableData != table_before
        or table not in page.Views
        or balloon not in page.Views
        or Gui.getDocument(name).getInEdit()
        or current_working is None
        or (
            isinstance(current_working, dict)
            and bool(current_working["entry"].get("publication_staging"))
        )
        != staging
        or not current
        or current["user_id"] != actor
        or (current["id"], current["version"]) != (lease["id"], lease["version"])
        or datetime.fromisoformat(current["expires_at"]) <= datetime.now(timezone.utc)
    ):
        raise ValueError("Drawing, session or checkout changed; retry Link BOM Balloon")
    if failure:
        _mutate(links.unresolved, balloon, failure)
        raise ValueError(failure)
    if hasattr(balloon, "TargetName"):
        _mutate(
            links.bind,
            document,
            page,
            balloon,
            table,
            drawing_bom.row_key(line),
            attachment,
            convert_frameforge=True,
        )
    else:
        _mutate(links.bind, document, page, balloon, table, drawing_bom.row_key(line), attachment)


def refresh_document(document, *, allow_staging=False):
    """Retry invalid automatic links without choices; leave manual links unchanged.

    Called for editable drawing changes or before saving a new publication source,
    never by inspection, snapshot restoration or replay of a frozen publication.
    """
    from .geometry_fingerprint import PROFILE

    result = {"updated": [], "unresolved": []}
    for page in list(getattr(document, "Objects", ())):
        if getattr(page, "TypeId", "") != "TechDraw::DrawPage":
            continue
        for problem in links.diagnostics(page):
            balloon = problem["balloon"]
            try:
                binding = json.loads(balloon.PDMBOMBinding)
                if binding.get("format") not in (2, 3):
                    continue
                if (
                    binding["format"] == 3
                    and binding.get("attachment", {}).get("geometry", {}).get("fingerprint")
                    != PROFILE
                ):
                    continue
                if links.text_expression(balloon) != links.EXPRESSION:
                    continue
            except (ValueError, TypeError, AttributeError):
                continue
            try:
                yield from workflow(balloon, interactive=False, allow_staging=allow_staging)
            except (ValueError, TypeError, KeyError, AttributeError) as error:
                result["unresolved"].append({"balloon": balloon.Name, "reason": str(error)})
            else:
                result["updated"].append(balloon.Name)
    return result


def choose(prompt, labels, ask, options=None):
    import FreeCADGui as Gui

    previous = [(s.Object, list(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
    try:
        if options:
            Gui.Selection.clearSelection()
            for obj, _ in options:
                Gui.Selection.addSelection(obj)
        choices = [f"{i + 1}. {label}" for i, label in enumerate(labels)]
        selected = ask("Automatic BOM Balloon", prompt, choices)
        return None if selected is None else choices.index(selected)
    finally:
        Gui.Selection.clearSelection()
        for obj, subs in previous:
            for sub in subs or [""]:
                Gui.Selection.addSelection(obj, sub)


class Observer:
    def __init__(self):
        from .ui import QtCore

        self.pending = set()
        self.suspended = False
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.flush)

    def queue(self, obj):
        if (
            self.suspended
            or getattr(obj.Document, "Restoring", False)
            or obj.TypeId != "TechDraw::DrawViewBalloon"
        ):
            return
        if obj.Document.getObject("ForgePDM_Metadata") is not None:
            self.pending.add((obj.Document.Name, obj.Name))
            self.timer.start()

    def slotCreatedObject(self, obj):
        self.queue(obj)

    def slotChangedObject(self, obj, prop):
        if (
            prop in ("OriginX", "OriginY", "SourceView")
            and obj.TypeId == "TechDraw::DrawViewBalloon"
        ):
            self.queue(obj)
        elif prop in (
            "Shape",
            "Placement",
            "LinkedObject",
            "Group",
            "Source",
            "XSource",
            "Scale",
            "Direction",
            "XDirection",
            "Rotation",
            "Perspective",
            "PDMTableData",
        ):
            if self.suspended or getattr(obj.Document, "Restoring", False):
                return
            import FreeCAD as App

            for document in App.listDocuments().values():
                self.queue_document(document)

    def queue_document(self, document):
        if self.suspended or not can_refresh(document):
            return
        if any(getattr(obj, "PDMBOMBinding", "") for obj in document.Objects):
            self.pending.add((document.Name, None))
            self.timer.start()

    def slotUndoDocument(self, document):
        self.pending = {key for key in self.pending if key[0] != document.Name}

    slotRedoDocument = slotUndoDocument
    slotAbortTransaction = slotUndoDocument

    def slotDeletedDocument(self, document):
        self.slotUndoDocument(document)

    def flush(self):
        import FreeCAD as App
        import FreeCADGui as Gui
        from .ui import QtCore, QtWidgets
        from .tasks import run

        if (
            Session.busy
            or QtCore.QThreadPool.globalInstance().activeThreadCount()
            or QtWidgets.QApplication.activeModalWidget()
            or QtWidgets.QApplication.mouseButtons()
        ):
            self.timer.start()
            return
        for key in list(self.pending):
            doc = App.listDocuments().get(key[0])
            if doc is None or key[1] is not None and doc.getObject(key[1]) is None:
                self.pending.discard(key)
                continue
            if doc.HasPendingTransaction or Gui.getDocument(doc.Name).getInEdit():
                self.timer.start()
                return
            self.pending.discard(key)
            if Session.client is None:
                App.Console.PrintWarning(
                    "ForgePDM: log in and use Link BOM Balloon to resolve the moved arrow.\n"
                )
                continue
            run(refresh_document(doc) if key[1] is None else workflow(doc.getObject(key[1])))
            if self.pending:
                self.timer.start()
            return


def install():
    global _observer
    if _observer is None:
        import FreeCAD as App

        _observer = Observer()
        App.addDocumentObserver(_observer)
