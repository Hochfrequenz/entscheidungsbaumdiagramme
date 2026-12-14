"""
Ready-made URLs in tool results: the EBD in the web app and the AHB of a Prüfidentifikator in AHB-Tabellen.

The URLs are built from data already in memory (no lookup). ``{fv}`` is always the resolved format version of the
answer and the EBD key is the canonical key from the data, never the user's input.
"""

from urllib.parse import quote

from ebd_mcp.family import AHB_TABELLEN_ORIGIN
from ebd_mcp.settings import McpSettings

DEFAULT_APP_ORIGIN = "https://ebd.hochfrequenz.app"
"""Origin of the own web app when the server knows no resource URI (local run with MCP_AUTH_DISABLED=true)."""


def app_origin(settings: McpSettings) -> str:
    """Scheme and host of the environment this server runs in (stage shows stage)."""
    if settings.mcp_resource or settings.auth_enabled:
        return settings.base_url
    return DEFAULT_APP_ORIGIN


def ebd_link(origin: str, format_version: str, ebd_key: str) -> str:
    """The EBD in the web app; ``ebd_key`` is the canonical key of the data, e.g. ``E_0622``."""
    return f"{origin}/ebd/?formatversion={quote(format_version, safe='')}&ebd={quote(ebd_key, safe='')}"


def ahb_link(format_version: str, pruefidentifikator: str) -> str:
    """The AHB of a Prüfidentifikator in AHB-Tabellen (always the production host)."""
    return f"{AHB_TABELLEN_ORIGIN}/ahb/{quote(format_version, safe='')}/{quote(pruefidentifikator, safe='')}"
