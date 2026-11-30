"""Frozen drawing reports, safe column layouts and self-contained SVG tables."""

import copy
import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from xml.sax.saxutils import escape

FIELDS = {
    "position": "Pos.",
    "item_number": "Item number",
    "item_name": "Name / designation",
    "revision_label": "Revision",
    "quantity": "Qty / root",
    "quantity_per_parent": "Qty / parent",
    "description": "Description / Material",
    "material": "Material",
    "lifecycle_state": "Lifecycle",
    "item_kind": "Type",
    "unit_mass": "Unit mass",
    "total_mass": "Mass / root",
    "custom": "Custom text",
    "frame_section": "Frame section",
    "frame_size": "Frame size",
    "frame_length_mm": "Finished length (mm)",
    "frame_cut_a": "Cut angle A",
    "frame_cut_b": "Cut angle B",
    "frame_cutout": "Frame cutout",
}
SORT_FIELDS = {
    "item_number": "Item number",
    "position": "BOM position",
    "description": "Description / Material",
    "quantity": "Quantity / root",
    "unit_mass": "Unit mass",
    "total_mass": "Mass / root",
    "bom_order": "Stored BOM order",
}
DEFAULT = {
    "view": "direct",
    "sort_by": "item_number",
    "sort_order": "ascending",
    "title": "ENGINEERING BOM — {item_number} Rev {revision_label}",
    "columns": [
        {"field": field, "heading": FIELDS[field], "width": width, "align": "left", "unit": "kg"}
        for field, width in [
            ("position", 12),
            ("item_number", 28),
            ("revision_label", 16),
            ("quantity", 14),
            ("description", 105),
        ]
    ],
    "font": 3.0,
    "precision": 3,
}
NUMBER_FORMAT = {"version": 1, "decimals": 3, "trailing_zeros": False}
NUMERIC_FIELDS = {
    "quantity",
    "quantity_per_parent",
    "unit_mass",
    "total_mass",
    "frame_length_mm",
    "frame_cut_a",
    "frame_cut_b",
}


def number_format(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"version", "decimals", "trailing_zeros"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(value["decimals"]) is not int
        or not 0 <= value["decimals"] <= 6
        or type(value["trailing_zeros"]) is not bool
    ):
        raise ValueError("BOM number format requires 0–6 decimal places and a trailing-zero choice")
    return copy.deepcopy(value)


def default_layout(formatting=None):
    definition = copy.deepcopy(DEFAULT)
    definition["number_format"] = number_format(NUMBER_FORMAT if formatting is None else formatting)
    definition["precision"] = definition["number_format"]["decimals"]
    return definition


def layout(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid table layout")
    value = copy.deepcopy(value)
    value.setdefault("view", "direct")
    if value["view"] not in ("direct", "indented", "flattened"):
        raise ValueError("Unsupported BOM view")
    # Older layouts preserve the original report order until explicitly changed.
    value.setdefault("sort_by", "bom_order")
    value.setdefault("sort_order", "ascending")
    if (
        not isinstance(value["sort_by"], str)
        or value["sort_by"] not in SORT_FIELDS
        or value["sort_order"] not in ("ascending", "descending")
    ):
        raise ValueError("Unsupported BOM sort field or order")
    value.setdefault("title", DEFAULT["title"])
    if not isinstance(value["title"], str) or len(value["title"]) > 300:
        raise ValueError("Table title must contain at most 300 characters")
    columns = value.get("columns")
    if not isinstance(columns, list) or not 1 <= len(columns) <= 12:
        raise ValueError("Choose 1 to 12 table columns")
    for index, column in enumerate(columns):
        if not isinstance(column, dict):
            raise ValueError("Invalid column definition")
        if column.get("field") not in FIELDS or column.get("align") not in (
            "left",
            "center",
            "right",
        ):
            raise ValueError("Unsupported column field or alignment")
        if not isinstance(column.get("heading"), str) or len(column["heading"]) > 100:
            raise ValueError("Column headings must contain at most 100 characters")
        width = float(column["width"])
        if not math.isfinite(width) or not 5 <= width <= 250:
            raise ValueError("Column widths must be between 5 and 250 mm")
        column["width"] = width
        if column.get("unit", "kg") not in ("kg", "g"):
            raise ValueError("Mass units must be kg or g")
        column.setdefault("unit", "kg")
        column.setdefault("key", "column-" + str(index))
        if not isinstance(column["key"], str) or len(column["key"]) > 100:
            raise ValueError("Invalid saved column identity")
    if len({column["key"] for column in columns}) != len(columns):
        raise ValueError("Column identities must be unique")
    font = float(value["font"])
    if not math.isfinite(font) or not 1.5 <= font <= 10 or not 0 <= int(value["precision"]) <= 6:
        raise ValueError("Font must be 1.5–10 mm and precision 0–6")
    value["font"], value["precision"] = font, int(value["precision"])
    if "number_format" in value:
        value["number_format"] = number_format(value["number_format"])
    return value


def row_key(line):
    return line.get("row_key") or line["component_revision_id"] + ":" + str(line["position"])


def report_for_view(report, view):
    if "views" not in report:
        if report.get("view", "direct") != view:
            raise ValueError("The report does not contain the selected BOM view")
        return report
    return {
        **{key: value for key, value in report.items() if key != "views"},
        "view": view,
        "lines": report["views"][view],
    }


def ordered_lines(report, definition):
    """Sort presentation rows, keeping identities, report evidence and subtrees intact."""
    lines = report["lines"]
    field = definition.get("sort_by", "bom_order")
    if field == "bom_order":
        return list(lines)

    def natural(value):
        text = "".join(
            char
            for char in unicodedata.normalize("NFKD", str(value).casefold())
            if not unicodedata.combining(char)
        )
        return tuple(
            (0, int(part)) if part.isdecimal() else (1, part)
            for part in re.split(r"(\d+)", text)
            if part
        )

    def value(line):
        text = line.get(field)
        if field == "description" and not text and line.get("item_number", "").startswith("S"):
            text = line.get("item_name")
        if text is None or not str(text).strip():
            return None
        if field in ("quantity", "unit_mass", "total_mass"):
            try:
                number = Decimal(str(text))
            except ArithmeticError:
                return None
            return number if number.is_finite() else None
        return natural(text)

    def siblings(nodes):
        # Stable ties use the original BOM order; missing values stay last either way.
        known = [node for node in nodes if value(node[0]) is not None]
        unknown = [node for node in nodes if value(node[0]) is None]
        known.sort(
            key=lambda node: value(node[0]), reverse=definition.get("sort_order") == "descending"
        )
        return known + unknown

    roots, stack = [], []
    for line in lines:
        level = line.get("level", 1) if definition.get("view") == "indented" else 1
        while stack and stack[-1][0] >= level:
            stack.pop()
        children = stack[-1][1] if stack else roots
        node = (line, [])
        children.append(node)
        stack.append((level, node[1]))

    result = []

    def visit(nodes):
        for line, children in siblings(nodes):
            result.append(line)
            visit(children)

    visit(roots)
    return result


def format_number(value, decimals, trailing_zeros=False, *, mass=False):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Invalid numeric BOM value") from error
    if not amount.is_finite() or abs(amount.adjusted()) > 100:
        raise ValueError("Invalid or excessive numeric BOM value")
    with localcontext() as context:
        context.prec = max(
            28, len(amount.as_tuple().digits) + abs(amount.adjusted()) + decimals + 4
        )
        quantum = Decimal(1).scaleb(-decimals)
        if mass and 0 < amount < quantum:
            return "<" + format(quantum, "f")
        rounded = amount.quantize(quantum, rounding=ROUND_HALF_UP)
        if rounded == 0:
            rounded = abs(rounded)
        text = format(rounded, f".{decimals}f")
        return text if trailing_zeros or not decimals else text.rstrip("0").rstrip(".")


def cell(line, column, notes, precision, formatting=None):
    if column["field"] == "custom":
        return str(notes.get(row_key(line), {}).get(column["key"], ""))
    value = line.get(column["field"])
    if (
        column["field"] == "description"
        and not value
        and line.get("item_number", "").startswith("S")
    ):
        value = line.get("item_name", "")
    if column["field"] in ("unit_mass", "total_mass"):
        if value is None:
            return "—"
        with localcontext() as context:
            context.prec = 4096
            amount = Decimal(value) * (1000 if column["unit"] == "g" else 1)
            if formatting:
                text = format_number(
                    amount, formatting["decimals"], formatting["trailing_zeros"], mass=True
                )
            else:
                threshold = Decimal(1).scaleb(-precision)
                text = (
                    "<" + format(threshold, "f")
                    if 0 < amount < threshold
                    else format(amount, f".{precision}f").rstrip("0").rstrip(".")
                    if precision
                    else format(amount, ".0f")
                )
        source = line.get("mass_source", {})
        return ("~" if source.get("status") == "cad_estimate" else "") + text
    if formatting and column["field"] in NUMERIC_FIELDS and value is not None:
        if column["field"] in ("frame_cut_a", "frame_cut_b"):
            try:
                Decimal(str(value))
            except InvalidOperation:
                return str(value)  # Preserve FrameForge cutting notation, e.g. @ 45.0.
        return format_number(value, formatting["decimals"], formatting["trailing_zeros"])
    return "" if value is None else str(value)


def measure_text(font):
    from .ui import QtGui

    face = QtGui.QFont("DejaVu Sans")
    face.setPixelSize(1000)
    metrics = QtGui.QFontMetricsF(face)
    return lambda text: metrics.horizontalAdvance(text) * font / 1000


def render(report, definition, notes, measure=None):
    definition = layout(definition)
    if definition["view"] != report.get("view", "direct"):
        raise ValueError("Table layout and report BOM views do not match")
    if len(report["lines"]) > 500:
        raise ValueError("Drawing BOM exceeds the 500-row limit")
    if definition["view"] == "flattened" and not report.get("structure_complete", True):
        raise ValueError(
            "Flattened structure is incomplete: supply stored BOM lines for empty subassemblies first"
        )
    if not isinstance(notes, dict) or any(
        not isinstance(values, dict)
        or any(not isinstance(text, str) or len(text) > 1000 for text in values.values())
        for values in notes.values()
    ):
        raise ValueError("Custom text must contain at most 1000 characters per cell")
    font = definition["font"]
    columns = definition["columns"]
    lines = ordered_lines(report, definition)
    measure = measure or (lambda text: len(text) * font * 0.65)

    def wrap(text, width):
        result = []
        for paragraph in str(text).split("\n"):
            line = ""
            for word in paragraph.split():
                if line and measure(line + " " + word) > width - 2:
                    result.append(line)
                    line = ""
                if measure(word) > width - 2:
                    for char in word:
                        if line and measure(line + char) > width - 2:
                            result.append(line)
                            line = ""
                        line += char
                else:
                    line += (" " if line else "") + word
            result.append(line)
        return result

    rows = [
        [
            column["heading"]
            + (
                " (" + column["unit"] + ")"
                if column["field"] in ("unit_mass", "total_mass")
                else ""
            )
            for column in columns
        ]
    ]
    rows += [
        [
            cell(line, column, notes, definition["precision"], definition.get("number_format"))
            for column in columns
        ]
        for line in lines
    ]
    indents = [[0] * len(columns)]
    for line in lines:
        indents.append(
            [
                (line.get("level", 1) - 1) * font * 1.5
                if definition["view"] == "indented"
                and column["field"] == "item_number"
                and column["align"] == "left"
                else 0
                for column in columns
            ]
        )
    if any(column["width"] - indent < 5 for row in indents for column, indent in zip(columns, row)):
        raise ValueError(
            "Indented item column is too narrow; increase its width or reduce font size"
        )
    wrapped = [
        [
            wrap(text, column["width"] - indent)
            for text, column, indent in zip(row, columns, padding)
        ]
        for row, padding in zip(rows, indents)
    ]
    heights = [max(len(value) for value in row) * font * 1.25 + 2 for row in wrapped]
    width = sum(column["width"] for column in columns)
    title = definition["title"].replace("{item_number}", report["item_number"])
    title = title.replace("{revision_label}", report["revision_label"])
    title_lines = wrap(title, width) if title.strip() else []
    title_height = len(title_lines) * font * 1.25 + 2 if title_lines else 0
    height = sum(heights) + title_height
    if width > 1000 or height > 2000:
        raise ValueError("Table is too large; reduce columns/font or use fewer direct lines")
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" viewBox="0 0 {width} {height}">',
        '<g font-family="DejaVu Sans" fill="black" stroke="none">',
    ]
    for i, text in enumerate(title_lines):
        svg.append(
            f'<text x="1" y="{font + 1 + i * font * 1.25}" font-size="{font}">{escape(text)}</text>'
        )
    y = title_height
    for values, row_height, padding in zip(wrapped, heights, indents):
        x = 0
        for lines, column, indent in zip(values, columns, padding):
            w = column["width"]
            svg.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{row_height}" fill="none" stroke="black" stroke-width="0.25"/>'
            )
            anchor = {"left": "start", "center": "middle", "right": "end"}[column["align"]]
            tx = x + 1 if anchor == "start" else x + w - 1 if anchor == "end" else x + w / 2
            tx += indent
            for i, text in enumerate(lines):
                svg.append(
                    f'<text x="{tx}" y="{y + 1 + font + i * font * 1.25}" font-size="{font}" text-anchor="{anchor}">{escape(text)}</text>'
                )
            x += w
        y += row_height
    svg.append("</g></svg>")
    result = "".join(svg)
    from .techdraw import validate_svg

    def invalid(message):
        raise ValueError("Table text/layout cannot be rendered: " + message)

    validate_svg(result.encode("utf-8"), invalid)
    return result, width, height


def read_table(obj):
    if not hasattr(obj, "PDMTableData"):
        return None
    data = json.loads(obj.PDMTableData)
    if data.get("format") not in (1, 2, 3, 4, 5, 6, 7, 8):
        raise ValueError("Unsupported saved drawing BOM format")
    definition = layout(data["layout"])
    if (data["format"] == 8) != ("number_format" in definition):
        raise ValueError("Saved BOM number formatting requires table format 8")
    if data["format"] == 4 and not {"sort_by", "sort_order"} <= data["layout"].keys():
        raise ValueError("Invalid saved table sorting; original contents preserved")
    if not isinstance(data.get("report"), dict) or not isinstance(data.get("notes"), dict):
        raise ValueError("Invalid saved table data; original contents preserved")
    if definition["view"] != data["report"].get("view", "direct") or (
        data["format"] == 1 and definition["view"] != "direct"
    ):
        raise ValueError("Invalid saved table view; original contents preserved")
    for values in data["notes"].values():
        if not isinstance(values, dict) or any(
            not isinstance(text, str) or len(text) > 1000 for text in values.values()
        ):
            raise ValueError("Invalid custom text in saved table")
    return data


def placement(page, target, report, definition, notes, x, y):
    svg, width, height = render(report, definition, notes, measure_text(float(definition["font"])))
    if target is not None and target not in page.Views:
        raise ValueError("The selected table no longer belongs to this page")
    scale = float(target.Scale) if target else 1.0
    angle = math.radians(float(target.Rotation)) if target else 0.0
    w = scale * (abs(math.cos(angle)) * width + abs(math.sin(angle)) * height)
    h = scale * (abs(math.sin(angle)) * width + abs(math.cos(angle)) * height)
    pw, ph = float(page.Template.Width), float(page.Template.Height)
    if (
        not all(math.isfinite(v) for v in (x, y, scale, angle))
        or scale <= 0
        or x - w / 2 < 0
        or x + w / 2 > pw
        or y - h / 2 < 0
        or y + h / 2 > ph
    ):
        raise ValueError(
            f"Table ({w:.1f} × {h:.1f} mm) does not fit the page at this position; adjust widths, font or X/Y"
        )
    return svg


def apply(document, page, target, report, definition, notes, x, y):
    from . import drawing_balloons

    svg = placement(page, target, report, definition, notes, x, y)
    definition = layout(definition)
    data = {
        "format": 8
        if "number_format" in definition
        else 4
        if definition["sort_by"] != "bom_order"
        else 3
        if report.get("language")
        else 1
        if definition["view"] == "direct"
        else 2,
        "report": report,
        "layout": definition,
        "notes": notes,
    }
    if target is not None and (
        read_table(target)["format"] in (5, 6, 7, 8) or drawing_balloons.linked(document, target)
    ):
        data["format"] = max(data["format"], 5, read_table(target)["format"])
    if data["format"] == 8 and "number_format" not in definition:
        raise ValueError("Keep the saved number format when updating this table")
    document.openTransaction("ForgePDM Drawing BOM")
    try:
        if target is None:
            target = document.addObject("TechDraw::DrawViewSymbol", "ForgePDMBOM")
            target.Label = "Engineering BOM"
            target.addProperty("App::PropertyString", "PDMTableData", "ForgePDM")
            page.addView(target)
        target.Symbol = svg
        target.PDMTableData = json.dumps(data, sort_keys=True)
        target.setEditorMode("PDMTableData", 1)
        target.X, target.Y = x, y
        drawing_balloons.refresh(document, target, data)
        document.recompute()
        document.commitTransaction()
    except BaseException:
        document.abortTransaction()
        raise
    return target
