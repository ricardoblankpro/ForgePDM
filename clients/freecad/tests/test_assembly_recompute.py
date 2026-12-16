"""Document-sensitive recompute on managed native dependency graphs."""

from types import SimpleNamespace as NS
import sys

import pytest

from freecad.forgepdm import cad


@pytest.fixture
def graph(monkeypatch):
    events = []
    app = NS(ActiveDocument=None)
    profile_type = type("Profile", (), {"__module__": "freecad.frameforge.profile"})

    def make_document(name, sources=(), frame=False):
        doc = NS(Name=name, Label=name, FileName=f"/{name}.FCStd", Objects=[])
        doc.Objects.extend(
            NS(TypeId="App::Link", LinkedObject=NS(Document=source)) for source in sources
        )
        if frame:
            doc.Objects.append(
                NS(
                    TypeId="Part::FeaturePython",
                    Name="Profile",
                    Label="Profile",
                    Proxy=profile_type(),
                    touch=lambda: events.append(("touch", app.ActiveDocument.Name)),
                )
            )

        def recompute():
            assert app.ActiveDocument is doc
            assert cad.recompute_context_active()
            events.append(("recompute", name))

        doc.recompute = recompute
        return doc

    plate = make_document("Plate")
    tube = make_document("Tube", [plate])
    assembly = make_document("Assembly", [plate, tube], frame=True)
    documents = {doc.Name: doc for doc in (plate, tube, assembly)}
    app.ActiveDocument = plate
    app.setActiveDocument = lambda name: setattr(app, "ActiveDocument", documents.get(name))
    app.listDocuments = lambda: documents
    monkeypatch.setitem(sys.modules, "FreeCAD", app)
    return app, plate, assembly, events


@pytest.mark.parametrize("mode", ["manual", "changed input", "unchanged"])
def test_recompute_follows_document_context_and_only_forces_affected_frame(graph, mode):
    app, plate, assembly, events = graph
    changed_paths = {plate.FileName} if mode == "changed input" else set()
    if mode == "manual":
        cad.recompute_assembly_graph(assembly)
    else:
        cad.recompute_assembly_graph(assembly, changed_paths=changed_paths)

    assert [name for event, name in events if event == "recompute"] == ["Plate", "Tube", "Assembly"]
    assert [name for event, name in events if event == "touch"] == (
        [] if mode == "unchanged" else ["Assembly"]
    )
    assert app.ActiveDocument is plate
    assert not cad.recompute_context_active()


def test_recompute_error_restores_active_document(graph):
    app, plate, assembly, _ = graph
    assembly.Objects[-1].State = ["Invalid"]
    with pytest.raises(cad.WorkspaceError, match="Assembly.*Profile"):
        cad.recompute_assembly_graph(assembly)
    assert app.ActiveDocument is plate
    assert not cad.recompute_context_active()
