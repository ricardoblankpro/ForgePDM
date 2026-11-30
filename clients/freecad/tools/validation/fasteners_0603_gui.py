"""Native Fasteners 0.6.03 compatibility using disposable CAD/HTTP fixtures.

Call run(App, Gui, CASE_DIR) in an empty isolated process whose FREECAD_USER_HOME
is inside /tmp/forgepdm-fasteners-qa*. connection.json supplies loopback url (not
port 8000), editor credentials and project_id. Add the packaged addon and installed
Fasteners directory to their import paths before calling. No production access.
"""


def run(App, Gui, directory):
    import json
    import os
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from urllib.parse import urlparse

    import FastenersCmd
    from freecad.forgepdm import api, bom, cad, commands, fasteners, workspace
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-fasteners-qa")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    config = json.loads((case / "connection.json").read_text())
    url = urlparse(config["url"])
    assert url.hostname in ("127.0.0.1", "localhost") and url.port not in (None, 8000)
    assert fasteners.generator_version() == "0.6.03"
    client = api.ForgePDMClient(config["url"])
    executor = ThreadPoolExecutor(max_workers=1)

    def worker(function, *args, **kwargs):
        return executor.submit(function, *args, **kwargs).result(timeout=30)

    user = worker(client.login, config["username"], config["password"])
    Session.set_client(client, user)
    capability = worker(client.standard_capabilities)
    assert set(fasteners.EXTENDED_PARAMETERS).issubset(capability["geometry_parameters"])
    item = worker(
        client.create_item, "assembly", "Fasteners compatibility fixture", config["project_id"]
    )
    doc = App.newDocument("FastenersCompatibility")
    commands._set_metadata(
        doc,
        ItemId=item["id"],
        RevisionId=item["current_revision_id"],
        ItemNumber=item["number"],
        RevisionLabel="A",
        ServerUrl=client.base_url,
    )
    path = worker(client.prepare_working, str(case / "workspace"))
    doc.saveAs(path)
    objects, variants = [], {}
    for index, standard in enumerate(
        (
            "ISO4017",
            "ISO4032",
            "ISO7089",
            "ISO4762",
            "ISO4379C",
            "DIN103",
            "ISO2338",
            "ISO2339",
            "ISO4017",
        )
    ):
        obj = doc.addObject("Part::FeaturePython", "Fastener")
        FastenersCmd.FSScrewObject(obj, standard, None)
        obj.Placement.Base = App.Vector(index * 50, 0, 0)
        objects.append(obj)
    doc.recompute()
    for obj in objects:
        assert not obj.Shape.isNull() and obj.Shape.isValid(), obj.Name
        value = fasteners.extract(obj)
        fasteners.require_backend_parameters(capability, value)
        key = json.dumps(value, sort_keys=True)
        if key not in variants:
            spec = dict(geometry=value, material=None, grade=None, finish=None)
            variants[key] = worker(
                client.create_item,
                "part",
                fasteners.describe(value)[:200],
                None,
                number_series="S",
                standard_specification=spec,
            )
        fasteners.associate(obj, variants[key]["current_revision_id"])
    assert len(variants) == 8
    assert all(fasteners.association(obj) for obj in objects)
    fields = {field for obj in objects for field in fasteners.extract(obj)}
    assert fasteners.EXTENDED_PARAMETERS.issubset(fields), fields
    baseline = objects[0].PDMStandardAssociation
    objects[0].Thread = not objects[0].Thread
    assert fasteners.association(objects[0]) and objects[0].PDMStandardAssociation == baseline
    objects[0].Thread = not objects[0].Thread
    rod = next(obj for obj in objects if str(obj.Type) == "DIN103")
    old_starts = rod.NumStarts
    rod.NumStarts = 2 if old_starts == 1 else 1
    assert fasteners.association(rod) is None
    rod.NumStarts = old_starts
    assert fasteners.association(rod)
    doc.recompute()
    Gui.getDocument(doc.Name).save()
    capture = fasteners.capture(doc)
    assert len(capture) == 9
    uploaded = worker(client.upload_native, path, item["current_revision_id"], item["id"], [])
    references = cad.capture_bom(doc)
    prepared = worker(client.prepare_cad_bom, path, item["current_revision_id"], references)
    proposals = bom.propose_lines(
        dict(profile="freecad-app-link-v1", references=prepared["references"]),
        [(row["object_name"], row["property_name"]) for row in prepared["references"]],
    )
    assert sorted(row.quantity for row in proposals) == [1, 1, 1, 1, 1, 1, 1, 2]
    config = worker(
        client.retrieve_configuration,
        str(case / "retrieval"),
        item["current_revision_id"],
        uploaded["id"],
        uploaded["files"][0]["id"],
    )
    opened = cad.open_configuration(config, commands._set_metadata)
    restored = fasteners.capture(opened["root"])
    assert restored == capture
    worker(workspace.finish, client, config)
    report = dict(
        addon_version=__import__("freecad.forgepdm", fromlist=["__version__"]).__version__,
        fasteners_version=fasteners.generator_version(),
        checks=[
            "Eight native Fasteners families generate valid solids under 0.6.03",
            "Common bolts, nuts and washers are not blocked by global parameter additions",
            "All five extended geometry fields are captured and backend capability checked",
            "Repeated unchanged bolts share one catalog specification with distinct occurrences",
            "Thread display does not change purchasing identity or association",
            "Rod start-count changes invalidate association and restoration recovers it",
            "Nine saved native occurrences pass backend XML/evidence validation",
            "BOM proposals preserve eight exact revisions and repeated quantity two",
            "Historical native retrieval preserves all extended parameters and associations",
        ],
        occurrences=len(capture),
        catalog_variants=len(variants),
        source_dataset_id=uploaded["id"] if "id" in uploaded else None,
    )
    (case / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (case / "failure.txt").unlink(missing_ok=True)
    for restored_doc in reversed(opened["owned"]):
        App.closeDocument(restored_doc.Name)
    App.closeDocument(doc.Name)
    Session.clear()
    executor.shutdown()
