"""Non-secret Workbench preferences in FreeCAD's parameter store."""


def _parameters():
    import FreeCAD

    return FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/ForgePDM")


def load():
    parameters = _parameters()
    return {
        "url": parameters.GetString("ServerURL", "http://127.0.0.1:8000"),
        "username": parameters.GetString("Username", ""),
        "timeout": max(1, min(300, parameters.GetInt("TimeoutSeconds", 30))),
    }


def save(url, username, timeout):
    parameters = _parameters()
    parameters.SetString("ServerURL", url)
    parameters.SetString("Username", username)
    parameters.SetInt("TimeoutSeconds", int(timeout))


def _workspace_parameters(server_url=None, actor_id=None):
    parameters = _parameters()
    if server_url and actor_id:
        import hashlib

        key = hashlib.sha256((server_url.rstrip("/") + "\n" + actor_id).encode()).hexdigest()
        return parameters.GetGroup("Workspaces").GetGroup(key)
    return parameters


def workspace_root(server_url=None, actor_id=None):
    return _workspace_parameters(server_url, actor_id).GetString("WorkspaceRoot", "")


def save_workspace(root, server_url=None, actor_id=None):
    _workspace_parameters(server_url, actor_id).SetString("WorkspaceRoot", str(root))


def description_language(server, actor):
    value = _workspace_parameters(server, actor).GetString("DescriptionLanguage", "")
    return value if value in ("en", "pt-BR") else None


def save_description_language(server, actor, language):
    if language not in (None, "en", "pt-BR"):
        raise ValueError("Invalid description language")
    _workspace_parameters(server, actor).SetString("DescriptionLanguage", language or "")


def bom_number_format():
    parameters = _parameters()
    return dict(
        version=1,
        decimals=max(0, min(6, parameters.GetInt("BOMDecimalPlaces", 3))),
        trailing_zeros=parameters.GetBool("BOMTrailingZeros", False),
    )


def save_bom_number_format(value):
    from .drawing_bom import number_format

    value = number_format(value)
    parameters = _parameters()
    parameters.SetInt("BOMDecimalPlaces", value["decimals"])
    parameters.SetBool("BOMTrailingZeros", value["trailing_zeros"])


def default_report_view():
    value = _parameters().GetString("DefaultBOMReportView", "indented")
    return value if value in ("direct", "indented", "flattened") else "indented"


def save_report_view(value):
    if value not in ("direct", "indented", "flattened"):
        raise ValueError("Invalid BOM report view")
    _parameters().SetString("DefaultBOMReportView", value)


def automatic_bom_default():
    return _parameters().GetBool("AutomaticBOMDefault", False)


def automatic_pdf_default():
    return _parameters().GetBool("AutomaticDrawingPDFsDefault", True)


def drawing_presets():
    import json
    from .drawing_bom import layout

    raw = json.loads(_parameters().GetString("DrawingBOMLayouts", "{}") or "{}")
    if not isinstance(raw, dict) or len(raw) > 30:
        raise ValueError("Invalid saved layouts")
    return {name: layout(value) for name, value in raw.items()}


def default_drawing_layout():
    from .drawing_bom import default_layout

    name = _parameters().GetString("DefaultDrawingBOMLayout", "")
    if name:
        try:
            return drawing_presets()[name], ""
        except (ValueError, KeyError, TypeError):
            return default_layout(
                bom_number_format()
            ), "Preferred drawing BOM preset is missing or invalid; using the built-in layout."
    return default_layout(bom_number_format()), ""
