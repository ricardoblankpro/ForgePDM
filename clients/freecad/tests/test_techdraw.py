"""Only proven embedded TechDraw resources may bypass external-file rejection."""

import xml.etree.ElementTree as ET
from zipfile import ZipFile

import pytest

from freecad.forgepdm import fcstd, techdraw


SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm"><text>Title</text></svg>'
)


def drawing(
    tmp_path,
    svg=SVG,
    *,
    object_type="TechDraw::DrawSVGTemplate",
    member="sheet.svg",
    included="sheet.svg",
    page_result=True,
    extra="",
    source_property="Template",
    included_property="PageResult",
):
    result = (
        (
            '<Property name="{}" type="App::PropertyFileIncluded">'
            '<FileIncluded file="{}"/></Property>'.format(included_property, included)
        )
        if page_result
        else ""
    )
    xml = (
        '<Document><Objects><Object name="Template" type="{}"/></Objects><ObjectData>'
        '<Object name="Template"><Properties><Property name="{}" type="App::PropertyFile">'
        '<String value="/missing/on/another/machine.svg"/></Property>{}{}'
        "</Properties></Object></ObjectData></Document>"
    ).format(object_type, source_property, result, extra)
    path = tmp_path / "drawing.FCStd"
    with ZipFile(path, "w") as archive:
        archive.writestr("Document.xml", xml)
        if member:
            archive.writestr(member, svg)
        archive.writestr("Shape.brp", b"untouched shape data")
    return path


def weld_drawing(tmp_path, **kwargs):
    return drawing(
        tmp_path,
        **{
            "object_type": "TechDraw::DrawTileWeld",
            "source_property": "SymbolFile",
            "included_property": "SymbolIncluded",
            **kwargs,
        },
    )


def test_embedded_weld_symbol_survives_validation_and_workspace_rewrite(tmp_path):
    source = weld_drawing(tmp_path)
    fcstd.validate(source, [])
    destination = tmp_path / "rewritten.FCStd"
    fcstd.rewrite(source, destination, [], {})
    fcstd.validate(destination, [])
    with ZipFile(source) as before, ZipFile(destination) as after:
        assert before.namelist() == after.namelist()
        assert all(
            before.read(name) == after.read(name)
            for name in before.namelist()
            if name != "Document.xml"
        )
        assert ET.tostring(ET.fromstring(before.read("Document.xml"))) == ET.tostring(
            ET.fromstring(after.read("Document.xml"))
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"page_result": False},
        {"member": None},
        {"included": "../sheet.svg"},
        {"included": "/sheet.svg"},
        {"included": "C:sheet.svg"},
        {"included": "folder\\sheet.svg"},
        {"svg": b""},
        {"svg": b"<html/>"},
        {"svg": b"<svg>"},
        {"svg": b'<!DOCTYPE svg [<!ENTITY x "bad">]><svg>&x;</svg>'},
        {"svg": "<svg/>".encode("utf-16")},
        {"included_property": "OtherIncluded"},
        {
            "extra": '<Property name="SymbolIncluded" type="App::PropertyFileIncluded">'
            '<FileIncluded file="sheet.svg"/></Property>'
        },
        {"extra": '<Property name="SymbolFile" type="App::PropertyFile"/>'},
    ],
)
def test_incomplete_or_unsafe_embedded_weld_symbols_are_rejected(tmp_path, kwargs):
    with pytest.raises(fcstd.CADIntegrityError, match="TechDraw welding symbol"):
        fcstd.inspect(weld_drawing(tmp_path, **kwargs))


@pytest.mark.parametrize(
    "body",
    [
        '<image href="file:///tmp/logo.png"/>',
        '<use href="https://example.test/symbol.svg#fillet"/>',
        '<style>@import "external.css";</style>',
        '<path style="fill:url(external.svg#paint)"/>',
        "<script>bad()</script>",
        '<path onclick="bad()"/>',
    ],
)
def test_external_or_active_weld_svg_content_remains_rejected(tmp_path, body):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">' + body + "</svg>").encode()
    with pytest.raises(fcstd.CADIntegrityError, match="TechDraw welding symbol"):
        fcstd.inspect(weld_drawing(tmp_path, svg=svg))


def test_weld_adapter_does_not_exempt_other_objects_or_file_properties(tmp_path):
    with pytest.raises(fcstd.CADIntegrityError, match="External file assets.*SymbolFile"):
        fcstd.inspect(weld_drawing(tmp_path, object_type="Part::Feature"))
    extra = '<Property name="OtherAsset" type="App::PropertyFile"><String value="/external.svg"/></Property>'
    with pytest.raises(fcstd.CADIntegrityError, match="OtherAsset"):
        fcstd.inspect(weld_drawing(tmp_path, extra=extra))


def test_oversize_weld_symbol_is_rejected_before_read(tmp_path, monkeypatch):
    monkeypatch.setattr(techdraw, "MAX_TEMPLATE_BYTES", 8)
    with pytest.raises(fcstd.CADIntegrityError, match="TechDraw welding symbol.*too large"):
        fcstd.inspect(weld_drawing(tmp_path))


def test_embedded_template_does_not_require_original_path_and_is_preserved_on_rewrite(tmp_path):
    source = drawing(tmp_path)
    fcstd.validate(source, [])
    destination = tmp_path / "rewritten.FCStd"
    fcstd.rewrite(source, destination, [], {})
    fcstd.validate(destination, [])
    with ZipFile(destination) as archive:
        assert archive.read("sheet.svg") == SVG
        assert archive.read("Shape.brp") == b"untouched shape data"
        assert b"/missing/on/another/machine.svg" in archive.read("Document.xml")


@pytest.mark.parametrize(
    "fault",
    [
        "missing_result",
        "missing_member",
        "empty",
        "traversal",
        "absolute",
        "wrong_root",
        "malformed",
        "dtd",
        "utf16",
    ],
)
def test_invalid_embedded_templates_are_rejected(tmp_path, fault):
    kwargs = {}
    if fault == "missing_result":
        kwargs["page_result"] = False
    elif fault == "missing_member":
        kwargs["member"] = None
    elif fault == "traversal":
        kwargs["included"] = "../sheet.svg"
    elif fault == "absolute":
        kwargs["included"] = "/sheet.svg"
    else:
        kwargs["svg"] = {
            "empty": b"",
            "wrong_root": b"<html/>",
            "malformed": b"<svg>",
            "dtd": b'<!DOCTYPE svg [<!ENTITY x "bad">]><svg>&x;</svg>',
            "utf16": "<svg/>".encode("utf-16"),
        }[fault]
    with pytest.raises(fcstd.CADIntegrityError, match="TechDraw template"):
        fcstd.inspect(drawing(tmp_path, **kwargs))


@pytest.mark.parametrize(
    "body",
    [
        '<image href="file:///tmp/company-logo.png"/>',
        '<image xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="https://example.test/logo.png"/>',
        '<use href="other.svg#symbol"/>',
        '<style>@import "external.css";</style>',
        '<rect style="fill:url(https://example.test/color)"/>',
        '<rect style="fill:u\\72l(external.svg)"/>',
        "<script>bad()</script>",
        '<rect onclick="bad()"/>',
        "<foreignObject/>",
        '<image href="data:image/svg+xml;base64,PHN2Zy8+"/>',
        '<image href="data:image/png;base64,invalid!"/>',
    ],
)
def test_templates_with_external_or_active_content_remain_unsupported(tmp_path, body):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">' + body + "</svg>").encode()
    with pytest.raises(fcstd.CADIntegrityError, match="TechDraw template"):
        fcstd.inspect(drawing(tmp_path, svg=svg))


def test_internal_svg_references_and_embedded_raster_data_are_allowed(tmp_path):
    svg = b"""<svg xmlns="http://www.w3.org/2000/svg"><defs><g id="mark"/></defs>
    <use href="#mark"/><rect style="fill:url('#mark')"/>
    <image href="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1ZkAAAAASUVORK5CYII="/>
    </svg>"""
    fcstd.validate(drawing(tmp_path, svg=svg), [])


def test_wrapped_base64_image_data_is_not_mistaken_for_external_resource(tmp_path):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/png;base64,QQ==\n  "/></svg>'
    fcstd.validate(drawing(tmp_path, svg=svg), [])


def test_other_objects_and_extra_external_properties_are_not_exempted(tmp_path):
    with pytest.raises(fcstd.CADIntegrityError, match="External file assets"):
        fcstd.inspect(drawing(tmp_path, object_type="Part::Feature"))
    extra = '<Property name="OtherAsset" type="App::PropertyFile"><String value="/external.png"/></Property>'
    with pytest.raises(fcstd.CADIntegrityError, match="OtherAsset"):
        fcstd.inspect(drawing(tmp_path, extra=extra))


def test_oversize_template_is_rejected_before_read(tmp_path, monkeypatch):
    monkeypatch.setattr(techdraw, "MAX_TEMPLATE_BYTES", 8)
    with pytest.raises(fcstd.CADIntegrityError, match="too large"):
        fcstd.inspect(drawing(tmp_path))
