"""GUI-thread FreeCAD adapter for whole-object external App::Link references."""

import os
from contextlib import contextmanager
from pathlib import Path

from . import fasteners, tree_labels
from .workspace import WorkspaceError, _safe_path

LINEAR_LINK_ARRAY = "Part::LinkArrayLinear"
_recompute_context_depth = 0


def is_varset_link(obj):
    """Recognize whole native links to parameter data by the target's type."""
    return (
        obj.TypeId == "App::Link"
        and getattr(obj, "Proxy", None) is None
        and not getattr(obj, "ElementCount", 0)
        and getattr(getattr(obj, "LinkedObject", None), "TypeId", None) == "App::VarSet"
    )


def document_modified(document):
    """Recompute clears touched flags; GUI Modified tracks unsaved edits as well."""
    import FreeCADGui

    return document.isTouched() or FreeCADGui.getDocument(document.Name).Modified


def recompute_context_active():
    return _recompute_context_depth > 0


@contextmanager
def active_recompute_document(document):
    """Give workbench proxies their owning document and restore the user's tab."""
    import FreeCAD as App

    global _recompute_context_depth
    previous = App.ActiveDocument
    previous_name = previous.Name if previous is not None else ""
    _recompute_context_depth += 1
    try:
        if previous is not document:
            App.setActiveDocument(document.Name)
        yield
    finally:
        try:
            if App.ActiveDocument is not previous and (
                not previous_name or App.listDocuments().get(previous_name) is previous
            ):
                App.setActiveDocument(previous_name)
        finally:
            _recompute_context_depth -= 1


def settle_techdraw(document, timeout=30):
    """Let queued native HLR/face results settle before saving an owned snapshot."""
    if not any(
        getattr(obj, "TypeId", "").startswith("TechDraw::")
        for obj in getattr(document, "Objects", ())
    ):
        return
    from time import monotonic

    import FreeCAD as App

    from .ui import QtCore

    name = document.Name
    loop, timer = QtCore.QEventLoop(), QtCore.QTimer()
    deadline, quiet, failure = monotonic() + timeout, [0], []

    def poll():
        try:
            current = App.getDocument(name)
        except NameError:
            current = None
        if current is not document:
            failure.append("The document was closed while waiting for TechDraw")
        elif monotonic() >= deadline:
            failure.append("TechDraw is still computing. Let drawing updates finish and retry.")
        else:
            quiet[0] = (
                quiet[0] + 1 if QtCore.QThreadPool.globalInstance().activeThreadCount() == 0 else 0
            )
        if failure or quiet[0] >= 3:
            loop.quit()

    timer.timeout.connect(poll)
    timer.start(20)
    execute = getattr(loop, "exec", None) or loop.exec_
    execute()
    timer.stop()
    if failure:
        raise WorkspaceError(failure[0])


def recompute_for_save(document, timeout=30, max_passes=5):
    """Consume dimension touches queued by native HLR before freezing saved bytes."""
    from time import monotonic

    has_drawing = any(
        getattr(obj, "TypeId", "").startswith("TechDraw::")
        for obj in getattr(document, "Objects", ())
    )
    deadline = monotonic() + timeout
    for _ in range(max_passes):
        document.recompute()
        settle_techdraw(document, timeout=max(0.001, deadline - monotonic()))
        if not has_drawing or not document.isTouched():
            return
        if monotonic() >= deadline:
            break
    raise WorkspaceError(
        "TechDraw calculations did not settle. Resolve pending drawing changes before saving/uploading."
    )


def rebase_links(document, names=None):
    """Refresh FreeCAD's cached relative paths after changing FileName."""
    for name in [obj.Name for obj in document.Objects]:
        if names is not None and name not in names:
            continue
        obj = document.getObject(name)
        if obj is None or obj.TypeId not in ("App::Link", "Assembly::AssemblyLink"):
            continue
        target = obj.LinkedObject
        if target is None or isinstance(target, tuple) or target.Document is document:
            continue
        placement = obj.Placement
        if obj.TypeId == "Assembly::AssemblyLink":
            # Native AssemblyLink has no usable Python setLink binding. Clearing
            # the XLink property also invalidates its cached relative file path.
            obj.LinkedObject = None
            obj.LinkedObject = target
        else:
            obj.setLink(None)
            obj.setLink(target)
        obj.Placement = placement
    for obj in fasteners.objects(document):
        if names is not None and obj.Name not in names:
            continue
        attached = fasteners.attachment(obj)
        if attached and attached[0].Document is not document:
            target, subelement = attached
            obj.BaseObject = None
            obj.BaseObject = (target, [subelement])
    document.recompute()


def repair_saved_link_paths(document):
    """Refresh stale path caches only; transfer validation remains authoritative."""
    from . import fcstd

    try:
        _tree, references = fcstd.inspect(document.FileName)
    except fcstd.CADIntegrityError:
        # Unsupported archives still fail transfer validation. A local save is
        # not a certification, and must not attempt repairs we cannot inspect.
        return False
    stale = set()
    for ref in references:
        obj = document.getObject(ref["object_name"])
        if obj is None:
            continue
        if ref["property_name"] == "LinkedObject":
            target = obj.LinkedObject
        else:
            attached = fasteners.attachment(obj)
            target = attached[0] if attached else None
        if (
            target is None
            or isinstance(target, tuple)
            or target.Document is document
            or target.Name != ref["target_object_name"]
        ):
            continue
        saved = (Path(document.FileName).parent / ref["file"]).resolve()
        if saved != Path(target.Document.FileName).resolve():
            stale.add(obj.Name)
    if not stale:
        return False
    rebase_links(document, names=stale)
    return True


def capture(document, *, allow_modified=False):
    from . import insertion

    insertion.internal_names(document)
    references = []
    for obj in document.Objects:
        if obj.TypeId not in ("App::Link", "Assembly::AssemblyLink"):
            continue
        target = obj.LinkedObject
        if target is None:
            continue  # The serialized archive check detects unresolved external links.
        if isinstance(target, tuple):
            raise WorkspaceError("Subelement links require a dedicated reference adapter")
        target_document = target.Document
        if target_document is document:
            continue
        if not allow_modified:
            if is_varset_link(obj) and document_modified(target_document):
                raise WorkspaceError(
                    f"The linked VarSet owner '{target_document.Label}' has unsaved changes. "
                    "Save/upload it before publishing its dependents."
                )
            if target_document.isTouched():
                raise WorkspaceError(
                    "Linked component '{}' has unsaved changes. Save/upload it first.".format(
                        target_document.Label
                    )
                )
        metadata = target_document.getObject("ForgePDM_Metadata")
        if (
            metadata is None
            or not getattr(metadata, "ItemId", "")
            or not getattr(metadata, "RevisionId", "")
        ):
            raise WorkspaceError(
                "Upload linked component '{}' to a managed workspace first.".format(
                    target_document.Label
                )
            )
        references.append(
            {
                "object_name": obj.Name,
                "property_name": "LinkedObject",
                "target_path": os.path.abspath(target_document.FileName),
                "target_object_name": target.Name,
                "target_item_id": metadata.ItemId,
                "target_revision_id": metadata.RevisionId,
            }
        )
    for obj in fasteners.objects(document):
        attached = fasteners.attachment(obj)
        if not attached:
            continue
        target, subelement = attached
        if target.Document is document:
            continue
        target_document = target.Document
        metadata = target_document.getObject("ForgePDM_Metadata")
        if (
            metadata is None
            or not getattr(metadata, "ItemId", "")
            or not getattr(metadata, "RevisionId", "")
        ):
            raise WorkspaceError(
                "Upload the fastener attachment target as a managed component first"
            )
        if not allow_modified and document_modified(target_document):
            raise WorkspaceError("Fastener attachment target has unsaved changes")
        references.append(
            dict(
                object_name=obj.Name,
                property_name="BaseObject",
                target_path=os.path.abspath(target_document.FileName),
                target_object_name=target.Name,
                target_item_id=metadata.ItemId,
                target_revision_id=metadata.RevisionId,
                target_subelement=subelement,
            )
        )
    return references


def _subassembly_generated_members(document, link):
    """Exclude native projected children; the linked assembly owns their BOM."""
    target = link.LinkedObject
    if (
        target is None
        or isinstance(target, tuple)
        or target.Document is document
        or target.TypeId != "Assembly::AssemblyObject"
        or getattr(link, "ElementCount", 0)
    ):
        raise WorkspaceError("Native subassembly must link a whole external Assembly object")
    generated, pending = set(), list(link.Group)
    while pending:
        child = pending.pop()
        if child.Document is not document or child.Name in generated:
            continue
        if child.Name == link.Name:
            raise WorkspaceError("Native subassembly contains a generated member cycle")
        generated.add(child.Name)
        pending.extend(getattr(child, "Group", []))
    return generated


def _linear_array_members(array, document, components):
    """Return the direct source link and the active native pattern instances."""
    source = array.LinkedObject
    if (
        getattr(array, "Proxy", None) is not None
        or source is None
        or isinstance(source, tuple)
        or source.Document is not document
        or source.TypeId != "App::Link"
        or source.Name not in components
        or getattr(source, "Proxy", None) is not None
        or getattr(source, "ElementCount", 0)
    ):
        raise WorkspaceError(
            f"Linear link array '{array.Name}' must use a direct managed component link"
        )
    target = source.LinkedObject
    if target is None or isinstance(target, tuple) or target.Document is document:
        raise WorkspaceError(
            f"Linear link array '{array.Name}' requires a whole-object external component link"
        )
    count = array.ElementCount
    elements = list(array.ElementList)
    if (
        count < 1
        or count != array.Occurrences * array.Occurrences2
        or any(state in ("Invalid", "Error") for state in array.State)
        or (array.ShowElement and len(elements) != count)
        or (not array.ShowElement and (elements or len(array.PlacementList) != count))
        or any(
            element.TypeId != "App::LinkElement"
            or element.Document is not document
            or element.LinkedObject is not source
            for element in elements
        )
    ):
        raise WorkspaceError(f"Recompute linear link array '{array.Name}' before updating its BOM")
    unit_scale = (1.0, 1.0, 1.0)
    for obj in (array, source, *elements):
        if (
            getattr(obj, "Scale", 1.0) != 1.0
            or tuple(getattr(obj, "ScaleVector", unit_scale)) != unit_scale
            or any(tuple(scale) != unit_scale for scale in getattr(obj, "ScaleList", ()))
            or getattr(obj, "LinkCopyOnChange", "Disabled") != "Disabled"
        ):
            raise WorkspaceError(
                f"Scaled or independently modified links in array '{array.Name}' require a BOM adapter"
            )
    # Native getSubObjects omits suppressed instances and retains hidden ones.
    active = set(array.getSubObjects())
    occurrences = [f"{array.Name}[{index + 1}]" for index in range(count) if f"{index}." in active]
    if len(active) != len(occurrences):
        raise WorkspaceError(f"Linear link array '{array.Name}' has unsupported instance paths")
    return source.Name, occurrences, {element.Name for element in elements}


def _builtin_bom_context(
    document, allow_incomplete=False, *, adapted_names=(), include_linear_arrays=False
):
    assemblies = [obj for obj in document.Objects if obj.TypeId == "Assembly::AssemblyObject"]
    if not assemblies:
        return set(), None, {}
    if len(assemblies) != 1:
        raise WorkspaceError(
            "BOM extraction supports one built-in Assembly container per document. "
            "Use linked external subassemblies for nested product structure."
        )
    assembly = assemblies[0]
    if getattr(assembly, "Proxy", None) is not None:
        raise WorkspaceError(
            "Custom native Assembly container proxies require a dedicated BOM adapter"
        )
    ignored = {assembly.Name, *adapted_names}
    members = list(assembly.Group)
    ignored.update(obj.Name for obj in members if obj.TypeId.startswith("TechDraw::"))
    # Native sketches describe construction geometry, regardless of whether a
    # supported modeling adapter consumes them or they are currently visible.
    ignored.update(
        obj.Name
        for obj in members
        if obj.TypeId == "Sketcher::SketchObject" and getattr(obj, "Proxy", None) is None
    )
    for group in members:
        if group.TypeId != "Assembly::JointGroup":
            continue
        if getattr(group, "Proxy", None) is not None:
            raise WorkspaceError(
                "Custom Assembly joint-group proxies require a dedicated BOM adapter"
            )
        ignored.add(group.Name)
        for joint in group.Group:
            proxy_type = type(getattr(joint, "Proxy", None))
            if (
                joint.TypeId != "App::FeaturePython"
                or proxy_type.__module__ != "JointObject"
                or proxy_type.__name__ not in ("Joint", "GroundedJoint", "RigidGroupJoint")
            ):
                raise WorkspaceError(
                    "Unsupported built-in Assembly joint '{}': {}.{}".format(
                        joint.Name, proxy_type.__module__, proxy_type.__name__
                    )
                )
            # Several links can share a rigid constraint. Count them through
            # Assembly.Group, just as we do for links referenced by other joints.
            ignored.add(joint.Name)
    components = {
        obj.Name for obj in members if obj.TypeId in ("App::Link", "Assembly::AssemblyLink")
    }
    generated = set()
    for member in members:
        if member.TypeId == "Assembly::AssemblyLink":
            generated.update(_subassembly_generated_members(document, member))
    if generated & (components | ignored):
        raise WorkspaceError("Generated subassembly members overlap direct assembly members")
    from . import insertion

    ignored.update(insertion.internal_names(document, validate=not allow_incomplete))
    ignored.update(generated)
    array_occurrences = {}
    if include_linear_arrays:
        direct_names = {obj.Name for obj in members}
        for array in members:
            if array.TypeId != LINEAR_LINK_ARRAY:
                continue
            source, occurrences, elements = _linear_array_members(
                array, document, components - ignored
            )
            if elements & (direct_names | ignored):
                raise WorkspaceError("Generated array elements overlap other assembly members")
            ignored.update({array.Name, *elements})
            array_occurrences.setdefault(source, []).extend(occurrences)
    for member in members:
        if (
            member.Name not in ignored
            and not fasteners.recognized(member)
            and member.TypeId
            not in (
                "App::Link",
                "Assembly::AssemblyLink",
            )
        ):
            raise WorkspaceError(
                "Unsupported Assembly member '{}' ({}). "
                "This BOM adapter counts direct whole-object component links.".format(
                    member.Name, member.TypeId
                )
            )
    return ignored, components, array_occurrences


def validate_fastener_membership(document, obj):
    """A toolbar-created root fastener belongs to the sole assembly's direct BOM."""
    for parent in document.Objects:
        if obj in getattr(parent, "Group", ()) and parent.TypeId != "Assembly::AssemblyObject":
            raise WorkspaceError("Fasteners in nested local groups require a dedicated BOM adapter")


def capture_bom(
    document,
    allow_incomplete=False,
    *,
    allow_modified_components=False,
    include_linear_arrays=False,
    publication_frame=None,
):
    """Capture candidate direct occurrences; internal links resolve to external pins.

    Plain groups/parts organize occurrences in this document. Linked external
    assemblies are single components; their documents are never flattened.
    Selection of engineering components happens in the review dialog.
    Snapshot replacement may capture identities while preserving modified source
    documents. This does not authorize their geometry for BOM synchronization.
    BOM review can include read-only occurrences from native linear patterns.
    """
    from . import insertion

    from . import frameforge

    if publication_frame is None:
        frame_references, frame_ignored = frameforge.capture_bom(
            document, allow_incomplete=allow_incomplete
        )
    else:
        authoring = frameforge.inspect(document)
        frame_references = [
            dict(
                object_name=row["object_name"],
                property_name="PDMFrameIdentity",
                occurrence_id=row["occurrence_id"],
            )
            for member in publication_frame
            for row in member["occurrences"]
        ]
        frame_ignored = set(authoring["authoring"]) | {
            row["object_name"] for row in authoring["members"]
        }
    internal = insertion.internal_names(document, validate=not allow_incomplete)
    varset_links = {obj.Name for obj in document.Objects if is_varset_link(obj)}
    noncomponents = frame_ignored | varset_links
    ignored, assembly_components, array_occurrences = _builtin_bom_context(
        document,
        allow_incomplete=allow_incomplete,
        adapted_names=noncomponents,
        include_linear_arrays=include_linear_arrays,
    )
    ignored.update(internal | noncomponents)
    result = list(frame_references)
    for obj in document.Objects:
        if (
            obj.Name == "ForgePDM_Metadata"
            or obj.Name in ignored
            or obj.TypeId.startswith("TechDraw::")
        ):
            continue
        if fasteners.recognized(obj):
            validate_fastener_membership(document, obj)
            continue
        if getattr(obj, "Proxy", None) is not None:
            raise WorkspaceError(
                "Unsupported BOM proxy on '{}' ({}). A dedicated adapter is required.".format(
                    obj.Name, type(obj.Proxy).__name__
                )
            )
        if (
            (obj.TypeId.startswith("Assembly::") and obj.TypeId != "Assembly::AssemblyLink")
            or (obj.TypeId.startswith("App::Link") and obj.TypeId != "App::Link")
            or (include_linear_arrays and obj.TypeId.startswith("Part::LinkArray"))
        ):
            raise WorkspaceError(
                "Unsupported BOM object '{}' ({}). A dedicated adapter is required.".format(
                    obj.Name, obj.TypeId
                )
            )
        if obj.TypeId not in ("App::Link", "Assembly::AssemblyLink"):
            continue
        if assembly_components is not None and obj.Name not in assembly_components:
            raise WorkspaceError(
                "Component link '{}' is outside the built-in Assembly's direct members. "
                "Nested local groups require a dedicated BOM adapter.".format(obj.Name)
            )
        current, visited = (
            (insertion.identity_source(obj) if allow_incomplete else insertion.source(obj)) or obj,
            set(),
        )
        while current.Document is document and current.TypeId in (
            "App::Link",
            "Assembly::AssemblyLink",
        ):
            if current.Name in visited:
                raise WorkspaceError("Internal CAD link cycle")
            visited.add(current.Name)
            if getattr(current, "ElementCount", 0):
                raise WorkspaceError("Link arrays/subelements require a dedicated BOM adapter")
            target = current.LinkedObject
            if target is None or isinstance(target, tuple):
                raise WorkspaceError("Unresolved/subelement CAD link cannot enter a BOM")
            current = target
        if current.Document is document:
            raise WorkspaceError(
                "Internal links to local geometry have no pinned component identity"
            )
        if current.TypeId in ("App::Link", "Assembly::AssemblyLink"):
            raise WorkspaceError("External link-to-link targets require a dedicated BOM adapter")
        target_document = current.Document
        metadata = target_document.getObject("ForgePDM_Metadata")
        if metadata is None:
            raise WorkspaceError(
                "Linked component '{}' has no ForgePDM identity. Upload it before synchronizing the BOM.".format(
                    getattr(target_document, "Label", target_document.FileName)
                )
            )
        if document_modified(target_document) and not (
            allow_incomplete or allow_modified_components
        ):
            component = getattr(metadata, "ItemNumber", "") or target_document.FileName
            revision = getattr(metadata, "RevisionLabel", "")
            raise WorkspaceError(
                "Component {} Rev {} has unsaved changes in FreeCAD. "
                "Save it and upload changed content before synchronizing the BOM.".format(
                    component, revision
                )
            )
        result.append(
            {
                "object_name": obj.Name,
                "property_name": "LinkedObject",
                "target_path": os.path.abspath(target_document.FileName),
                "target_object_name": current.Name,
                "target_item_id": getattr(metadata, "ItemId", ""),
                "target_revision_id": getattr(metadata, "RevisionId", ""),
                **(
                    {"array_occurrences": array_occurrences[obj.Name]}
                    if array_occurrences.get(obj.Name)
                    else {}
                ),
                "component_label": "{} / {} — {}".format(
                    getattr(metadata, "ItemNumber", ""),
                    getattr(metadata, "RevisionLabel", ""),
                    getattr(current, "Label", current.Name),
                ),
            }
        )
    for entry in fasteners.capture(document):
        if entry["object_name"] not in ignored:
            result.append(
                dict(
                    object_name=entry["object_name"],
                    property_name="PDMStandardAssociation",
                    target_revision_id=entry["revision_id"],
                    occurrence_id=entry["occurrence_id"],
                    geometry=entry["geometry"],
                    component_label=entry["object_name"],
                )
            )
    return result


def restore_weld_symbols(document):
    """Render owned configuration copies from their validated embedded SVGs.

    FreeCAD 1.1.4 embeds SymbolIncluded but renders SymbolFile directly. Always
    prefer the frozen embedded bytes, even if an unrelated original path exists.
    """
    import hashlib

    from .techdraw import MAX_TEMPLATE_BYTES, validate_svg

    pending = []
    for obj in getattr(document, "Objects", ()):
        if obj.TypeId != "TechDraw::DrawTileWeld":
            continue

        def fail(message):
            raise WorkspaceError("TechDraw welding symbol '{}': {}".format(obj.Name, message))

        path = Path(obj.SymbolIncluded)
        try:
            if not path.is_file() or path.stat().st_size > MAX_TEMPLATE_BYTES:
                fail("Embedded SVG is missing or too large")
            data = path.read_bytes()
            validate_svg(data, fail)
        except OSError as error:
            raise WorkspaceError(
                "TechDraw welding symbol '{}': Embedded SVG could not be read".format(obj.Name)
            ) from error
        pending.append((obj, data))
    if not pending:
        return 0
    # Pointing SymbolFile at SymbolIncluded itself makes FreeCAD try to copy a
    # file onto itself. Keep derived, hash-named rendering copies beside the
    # owned configuration; the authoritative bytes stay embedded in FCStd.
    assets = Path(document.FileName + ".weld-symbols")
    if assets.is_symlink():
        raise WorkspaceError("Welding symbol cache must not be a symbolic link")
    assets.mkdir(exist_ok=True)
    changed = 0
    for obj, data in pending:
        path = assets / (hashlib.sha256(data).hexdigest() + ".svg")
        if path.is_symlink():
            raise WorkspaceError("Welding symbol cache member must not be a symbolic link")
        if path.exists():
            if path.read_bytes() != data:
                raise WorkspaceError("Welding symbol rendering cache differs from its embedded SVG")
        else:
            with path.open("xb") as stream:
                stream.write(data)
        if obj.SymbolFile != str(path):
            obj.SymbolFile = str(path)
            changed += 1
    return changed


def restore_metadata(document, entry, server_url, set_metadata):
    from . import physical_materials

    set_metadata(
        document,
        ItemId=entry["item_id"],
        RevisionId=entry["revision_id"],
        ItemNumber=entry["item_number"],
        RevisionLabel=entry["revision_label"],
        ServerUrl=server_url,
    )
    if entry.get("frame_members"):
        from . import frameforge

        frameforge.restore_manifest(document, entry["frame_members"])
    if entry.get("description_record") is not None and entry["item_number"].startswith(("P", "A")):
        import json

        record = entry["description_record"]
        set_metadata(
            document,
            PDMDescription=record["description"],
            PDMDescriptionData=json.dumps(
                {
                    "version": 2,
                    "revision_id": entry["revision_id"],
                    "description": record["description"],
                    "material_revision_id": record["material_revision_id"],
                    "physical_material": record.get("physical_material"),
                    "expected_token": record["token"],
                },
                sort_keys=True,
            ),
        )
        if entry["item_number"].startswith("P"):
            physical_materials.apply(
                document,
                document.getObject("ForgePDM_Metadata"),
                record.get("physical_material"),
            )


def open_configuration(configuration, set_metadata):
    import FreeCAD as App
    import FreeCADGui as Gui

    directory = Path(configuration["directory"])
    ledger = configuration["ledger"]
    entries = {entry["file_id"]: entry for entry in ledger["documents"]}
    paths = {key: _safe_path(directory, entry["path"]) for key, entry in entries.items()}
    existing = {
        Path(document.FileName).resolve()
        for document in App.listDocuments().values()
        if document.FileName
    }
    if any(path.resolve() in existing for path in paths.values()):
        raise WorkspaceError(
            "A document in this configuration is already open; it was not replaced"
        )
    owned = []
    try:
        documents = {}
        for key in ledger["order"]:
            from . import physical_materials

            physical_materials.preload(paths[key])
            document = App.openDocument(str(paths[key]))
            owned.append(document)
            restore_weld_symbols(document)
            documents[key] = document
            entry = entries[key]
            restore_metadata(document, entry, ledger["server_url"], set_metadata)
        for key in ledger["order"]:
            document = documents[key]
            # Some native workbench proxies (including SheetMetal unfolds)
            # resolve subobject names through App.ActiveDocument on recompute.
            App.setActiveDocument(document.Name)
            for reference in entries[key]["references"]:
                link = document.getObject(reference["object_name"])
                target_document = documents[reference["target_file_id"]]
                target = target_document.getObject(reference["target_object_name"])
                if reference["property_name"] == "BaseObject":
                    if (
                        link is None
                        or not fasteners.recognized(link)
                        or target is None
                        or not fasteners.subelement_exists(target, reference["target_subelement"])
                    ):
                        raise WorkspaceError("Pinned fastener attachment cannot be reconstructed")
                    link.BaseObject = (target, [reference["target_subelement"]])
                    continue
                if (
                    link is None
                    or link.TypeId not in ("App::Link", "Assembly::AssemblyLink")
                    or target is None
                ):
                    raise WorkspaceError(
                        "A recorded CAD object is missing from its pinned native file"
                    )
                if link.LinkedObject is not target:
                    placement = link.Placement
                    if link.TypeId == "Assembly::AssemblyLink":
                        link.LinkedObject = target
                    else:
                        link.setLink(target)
                    link.Placement = placement
            recompute_for_save(document)
            metadata = document.getObject("ForgePDM_Metadata")
            if metadata is not None and getattr(metadata, "ItemNumber", "").startswith("P"):
                physical_materials.refresh(document, metadata)
                recompute_for_save(document)
            settle_techdraw(document)
            if document.HasPendingTransaction:
                document.commitTransaction()
            presentation = tree_labels.refresh(document)
            if presentation["changed"]:
                # Legacy snapshots get new metadata properties during label
                # projection. Saving clears GUI Modified, but not feature Touched.
                recompute_for_save(document)
            # App.Document.save() can leave Gui.Document.Modified set after our
            # metadata/relink edits. The GUI save clears it only on success.
            if configuration.get("historical"):
                document.Label = (
                    entries[key]["item_number"]
                    + "-"
                    + entries[key]["revision_label"]
                    + " (as saved)"
                )
            Gui.getDocument(document.Name).save()
            if document_modified(document):
                raise WorkspaceError(
                    "Retrieved component '{}' could not be saved cleanly; "
                    "the configuration was not completed.".format(document.Label)
                )
        verify(configuration, documents)
        if any(document_modified(document) for document in documents.values()):
            raise WorkspaceError(
                "A reconstructed component changed after saving; the configuration was not completed."
            )
        root = documents[ledger["root_file_id"]]
        App.setActiveDocument(root.Name)
        return {"root": root, "documents": documents, "owned": owned}
    except BaseException:
        close_owned(owned)
        raise


def verify(configuration, documents):
    for entry in configuration["ledger"]["documents"]:
        document = documents[entry["file_id"]]
        expected_occurrences = entry.get("standard_occurrences", [])
        if expected_occurrences or fasteners.objects(document):
            actual_occurrences = fasteners.capture(document)
            if actual_occurrences != sorted(
                expected_occurrences, key=lambda row: row["object_name"]
            ):
                raise WorkspaceError(
                    "Retrieved standard associations differ from the uploaded evidence"
                )
        for reference in entry["references"]:
            obj = document.getObject(reference["object_name"])
            if reference["property_name"] == "BaseObject":
                attached = fasteners.attachment(obj) if obj is not None else None
                if not attached or attached[1] != reference["target_subelement"]:
                    raise WorkspaceError("Pinned fastener subelement did not resolve")
                target = attached[0]
            else:
                target = obj.LinkedObject if obj is not None else None
            expected = documents[reference["target_file_id"]]
            if (
                target is None
                or target.Name != reference["target_object_name"]
                or target.Document is not expected
            ):
                raise WorkspaceError(
                    "External CAD reference did not resolve to its pinned document/object"
                )


def close_owned(documents):
    import FreeCAD as App

    retained = []
    for document in reversed(documents):
        try:
            current = App.getDocument(document.Name)
            if current is not document:
                continue
            if document_modified(document):
                retained.append(document.Name)
            else:
                App.closeDocument(document.Name)
        except (NameError, ReferenceError):
            continue
    return retained


def capture_graph(document, *, allow_modified=False):
    """Capture saved documents on the GUI thread; workers receive plain records."""
    nodes = {}

    def visit(doc):
        path = os.path.abspath(doc.FileName)
        if path in nodes:
            return
        if not allow_modified and document_modified(doc):
            raise WorkspaceError(
                "Save '{}' locally before synchronizing its configuration".format(doc.Label)
            )
        metadata = doc.getObject("ForgePDM_Metadata")
        if metadata is None:
            raise WorkspaceError("All dependencies must have managed identity")
        refs = capture(doc, allow_modified=allow_modified) if allow_modified else capture(doc)
        nodes[path] = dict(
            identity=dict(
                item_id=metadata.ItemId,
                revision_id=metadata.RevisionId,
                item_number=metadata.ItemNumber,
                revision_label=metadata.RevisionLabel,
            ),
            references=refs,
            standard_occurrences=fasteners.capture(doc),
        )
        for obj in doc.Objects:
            target = getattr(obj, "LinkedObject", None)
            if target is not None and not isinstance(target, tuple) and target.Document is not doc:
                visit(target.Document)
        for obj in fasteners.objects(doc):
            attached = fasteners.attachment(obj)
            if attached and attached[0].Document is not doc:
                visit(attached[0].Document)

    visit(document)
    return nodes


def _dependency_targets(document):
    for obj in document.Objects:
        if obj.TypeId in ("App::Link", "Assembly::AssemblyLink"):
            target = obj.LinkedObject
            if (
                target is not None
                and not isinstance(target, tuple)
                and target.Document is not document
            ):
                yield target.Document
    for obj in fasteners.objects(document):
        attached = fasteners.attachment(obj)
        if attached and attached[0].Document is not document:
            yield attached[0].Document


def dependency_documents(document):
    """Return live documents child-first without saving or resolving new versions."""
    ordered, active, done = [], set(), set()

    def visit(doc):
        if doc.Name in active:
            raise WorkspaceError("CAD dependency cycle")
        if doc.Name in done:
            return
        active.add(doc.Name)
        for target in _dependency_targets(doc):
            visit(target)
        active.remove(doc.Name)
        done.add(doc.Name)
        ordered.append(doc)

    visit(document)
    return ordered


def recompute_assembly_graph(document, *, changed_paths=None):
    """Recompute live dependencies child-first, repairing stale FrameForge features."""
    from . import frameforge

    affected = set()
    for doc in dependency_documents(document):
        refresh_frame = (
            changed_paths is None
            or doc.FileName in changed_paths
            or any(target.Name in affected for target in _dependency_targets(doc))
        )
        with active_recompute_document(doc):
            if refresh_frame:
                affected.add(doc.Name)
                # An earlier native recompute can leave a wrongly built frame clean.
                for obj in doc.Objects:
                    if frameforge.kind(obj) in ("profile", "trim", "cutout"):
                        obj.touch()
            doc.recompute()
            for obj in doc.Objects:
                if set(getattr(obj, "State", ())).intersection(("Invalid", "Error")):
                    raise WorkspaceError(f"Recompute failed for '{doc.Label}' / '{obj.Label}'.")
