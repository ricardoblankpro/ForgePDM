"""Read the persisted drawing option without FreeCAD or backend storage coupling."""

from xml.etree import ElementTree as ET
from zipfile import ZipFile, is_zipfile


def require_automatic_pages(path, supplied_pages=None):
    """Prevent older CAD-only clients from omitting a document's required PDFs."""
    if not is_zipfile(path):
        return  # Preserve legacy non-FCStd native datasets.
    with ZipFile(path) as archive:
        if "Document.xml" not in archive.namelist():
            return
        if archive.namelist().count("Document.xml") != 1:
            raise ValueError("duplicate native XML")
        info = archive.getinfo("Document.xml")
        if info.file_size > 16 * 1024**2:
            raise ValueError("native XML too large")
        data = archive.read(info)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("invalid native XML")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        raise ValueError("invalid native XML") from error
    options = root.findall(
        "./ObjectData/Object[@name='ForgePDM_Metadata']/Properties/Property[@name='AutomaticDrawingPDFs']"
    )
    if not options:
        return
    if len(options) != 1 or options[0].get("type") != "App::PropertyBool":
        raise ValueError("invalid automatic drawing publication option")
    node = options[0].find("Bool")
    if node is None or node.get("value") not in ("true", "false"):
        raise ValueError("invalid automatic drawing publication option")
    if node.get("value") == "false":
        return
    expected = {
        obj.get("name")
        for obj in root.findall("./Objects/Object")
        if obj.get("type", "").startswith("TechDraw::DrawPage")
    }
    if expected and expected != {page["page_name"] for page in (supplied_pages or [])}:
        raise ValueError(
            "Automatic drawing PDFs are enabled: publish all native pages with the combined CAD/PDF API using a supported addon"
        )
