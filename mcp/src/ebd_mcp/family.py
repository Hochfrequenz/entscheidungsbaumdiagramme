"""The family of Hochfrequenz MCP servers: the only place in ``mcp/src`` that holds their URLs."""

from typing import NamedTuple


class FamilyMember(NamedTuple):
    """One MCP server of the family."""

    slug: str
    display_name: str
    mcp_url: str
    signature_tool: str


# in family-table order
FAMILY: tuple[FamilyMember, ...] = (
    FamilyMember("ahb-tabellen", "AHB-Tabellen", "https://ahb-tabellen.hochfrequenz.app/mcp", "get_ahb"),
    FamilyMember(
        "fristenkalender",
        "Fristenkalender",
        "https://fristenkalender-api.happyfield-64ecc075.westeurope.azurecontainerapps.io/mcp",
        "add_working_days",
    ),
    FamilyMember("bedingungsbaum", "Bedingungsbaum", "https://ahbicht.hochfrequenz.app/mcp", "parse_expression"),
    FamilyMember("ebd", "Entscheidungsbaumdiagramme", "https://ebd.hochfrequenz.app/mcp", "get_ebd"),
    FamilyMember("mako-prozesse", "MaKo-Prozesse", "https://mako-prozesse.hochfrequenz.app/mcp", "search_processes"),
)

_BY_SLUG = {member.slug: member for member in FAMILY}


def reference(slug: str) -> str:
    """``<Display name> (<signature tool>, <MCP URL>)``, e.g. for a hint that points to a neighbour."""
    member = _BY_SLUG[slug]
    return f"{member.display_name} ({member.signature_tool}, {member.mcp_url})"


def not_here(clauses: tuple[tuple[str, str], ...]) -> str:
    """
    The ``Not here:`` paragraph: ``Not here: <topic> → <reference>; ...``.

    ``clauses`` are ``(topic, slug)`` pairs in family-table order, none for the own server.
    """
    return "Not here: " + "; ".join(f"{topic} → {reference(slug)}" for topic, slug in clauses) + "."


def web_url(slug: str) -> str:
    """The web app URL of a member (its MCP URL without ``/mcp``)."""
    return _BY_SLUG[slug].mcp_url.removesuffix("/mcp")
