"""Managed drawing copies render frozen embedded symbols, never newer originals."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from freecad.forgepdm import cad, techdraw
from freecad.forgepdm.workspace import WorkspaceError


SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0,0 L10,0 L0,10 Z"/></svg>'


def tile(path, original):
    return NS(
        TypeId="TechDraw::DrawTileWeld",
        Name="TileWeld",
        SymbolIncluded=str(path),
        SymbolFile=str(original),
    )


def test_rendering_uses_embedded_snapshot_even_when_newer_original_exists(tmp_path):
    embedded, original = tmp_path / "embedded.svg", tmp_path / "source.svg"
    embedded.write_bytes(SVG)
    original.write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>')
    obj = tile(embedded, original)
    document = NS(Objects=[obj], FileName=str(tmp_path / "model.FCStd"))
    assert cad.restore_weld_symbols(document) == 1
    assert obj.SymbolFile not in (str(embedded), str(original))
    assert Path(obj.SymbolFile).suffix == ".svg"
    assert Path(obj.SymbolFile).read_bytes() == SVG
    assert embedded.read_bytes() == SVG
    assert cad.restore_weld_symbols(document) == 0


@pytest.mark.parametrize("fault", ["missing", "invalid", "external", "oversize"])
def test_invalid_embedded_rendering_resource_stops_before_changing_tiles(
    tmp_path, monkeypatch, fault
):
    good, bad = tmp_path / "good.svg", tmp_path / "bad.svg"
    good.write_bytes(SVG)
    if fault != "missing":
        bad.write_bytes(
            {
                "invalid": b"<html/>",
                "external": b'<svg><image href="file:///tmp/logo.png"/></svg>',
                "oversize": SVG * 2,
            }[fault]
        )
    if fault == "oversize":
        monkeypatch.setattr(techdraw, "MAX_TEMPLATE_BYTES", len(SVG))
    first, second = tile(good, "/original/first.svg"), tile(bad, "/original/second.svg")
    with pytest.raises(WorkspaceError, match="TechDraw welding symbol"):
        cad.restore_weld_symbols(NS(Objects=[first, second]))
    assert first.SymbolFile == "/original/first.svg"
    assert second.SymbolFile == "/original/second.svg"


def test_other_objects_are_not_repointed(tmp_path):
    obj = tile(tmp_path / "missing.svg", "/original.svg")
    obj.TypeId = "Part::Feature"
    assert cad.restore_weld_symbols(NS(Objects=[obj])) == 0
    assert obj.SymbolFile == "/original.svg"


def test_changed_rendering_cache_is_rejected_instead_of_becoming_drawing_content(tmp_path):
    embedded = tmp_path / "embedded.svg"
    embedded.write_bytes(SVG)
    obj = tile(embedded, "/original.svg")
    document = NS(Objects=[obj], FileName=str(tmp_path / "model.FCStd"))
    cad.restore_weld_symbols(document)
    Path(obj.SymbolFile).write_bytes(b"changed drawing")
    with pytest.raises(WorkspaceError, match="cache differs"):
        cad.restore_weld_symbols(document)


def test_rendering_cache_does_not_write_through_directory_symlink(tmp_path):
    embedded = tmp_path / "embedded.svg"
    embedded.write_bytes(SVG)
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "model.FCStd.weld-symbols").symlink_to(outside, target_is_directory=True)
    obj = tile(embedded, "/original.svg")
    document = NS(Objects=[obj], FileName=str(tmp_path / "model.FCStd"))
    with pytest.raises(WorkspaceError, match="symbolic link"):
        cad.restore_weld_symbols(document)
    assert not list(outside.iterdir())
