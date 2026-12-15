"""
FastMCP server exposing the read-only EBD tools over streamable HTTP at ``/mcp``.

Run with ``uvicorn ebd_mcp.server:create_app --factory``.

Design:
  * read-only -- every tool is a thin wrapper around a plain function in :mod:`ebd_mcp.tools` and carries
    ``readOnlyHint=True``; there are no writing tools.
  * the plain tool functions return the pydantic response model *or* a :class:`~ebd_mcp.responses.ToolError`
    (returned, not raised). The wrappers are annotated with the response model only, so FastMCP derives the
    output schema from it and ``structuredContent`` is the model itself (no envelope). A ToolError is raised
    by :func:`_unwrap` as :class:`ExpectedToolError` and turned into an MCP error result (``isError: true``)
    by :class:`ToolErrorMiddleware`: text and structured content are the ToolError, so the agent still sees
    the hints/candidates.
  * ``today`` is evaluated per call (:func:`~ebd_mcp.format_versions.today_berlin`), so the default
    ``current`` format version switches at midnight Europe/Berlin without a restart.
  * auth -- OAuth 2.1 *resource server* accepting Auth0 (customers) and/or Microsoft Entra ID (colleagues) tokens
    (see :mod:`ebd_mcp.auth`, :mod:`ebd_mcp.settings`); mandatory unless explicitly switched off with
    ``MCP_AUTH_DISABLED=true``.
"""

import importlib.metadata
import logging
import os
from typing import TYPE_CHECKING, Annotated, Literal
from urllib.parse import urlsplit

from efoli import EdifactFormatVersion
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError as FastMcpToolError
from fastmcp.server.http import HostOriginGuardMiddleware
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from mcp.types import CallToolRequestParams, Icon, TextContent, ToolAnnotations
from pydantic import BaseModel, Field, StrictBool
from starlette.applications import Starlette
from starlette.middleware import Middleware as AsgiMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Route

from ebd_mcp import links, tools
from ebd_mcp.auth import build_auth
from ebd_mcp.family import not_here, reference, web_url
from ebd_mcp.format_versions import today_berlin
from ebd_mcp.responses import (
    PRUEFIDENTIFIKATOR_INPUT,
    EbdListResponse,
    ExplainResponse,
    FormatVersionsResponse,
    GetEbdResponse,
    PidResponse,
    ResultCodeResponse,
    SearchResponse,
    ToolError,
)
from ebd_mcp.settings import McpSettings
from ebd_mcp.store import EbdStore

if TYPE_CHECKING:
    from pathlib import Path

    from starlette.requests import Request

_logger = logging.getLogger(__name__)

MCP_PATH = "/mcp"

TOOL_NAMES: frozenset[str] = frozenset(
    {
        "list_format_versions",
        "list_ebds",
        "find_ebds_by_pruefidentifikator",
        "search_ebds",
        "get_result_code",
        "get_ebd",
        "explain_ebd_outcomes",
    }
)

# readOnlyHint/idempotentHint/openWorldHint; the spec default for openWorldHint is true, which does not fit a
# closed data set
_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)

_AHB_REF = reference("ahb-tabellen")
_WEB_URL = web_url("ebd")  # always the prod URL, also on stage
_ICON = Icon(src=f"{_WEB_URL}/favicon/android-chrome-192x192.png", mime_type="image/png", sizes=["192x192"])

_INSTRUCTIONS = (
    "Entscheidungsbaumdiagramme (EBD) des BDEW, maschinenlesbar, nur lesend. "
    "Einstieg: Prüfidentifikator bekannt → find_ebds_by_pruefidentifikator; sonst search_ebds oder list_ebds. "
    "Rollen: get_ebd = der Baum (view=summary Überblick, view=questions Prüffragen als Einstieg für Annahmen, "
    "mit assume gefiltert); explain_ebd_outcomes = gezielte Was-wäre-wenn-Frage zu bestimmten Ergebnis-Codes "
    "(result_codes Pflicht); get_result_code = alle Wege zu einem Code (z.B. A04). "
    "Annahmen (assume) nur für feststehende Rahmenbedingungen, nie für nachrichtenabhängige Prüfungen. "
    + not_here((("content of a Prüfidentifikator (segments, codes)", "ahb-tabellen"),))
    + " Ohne format_version gilt die heute (Europe/Berlin) gültige FV ('current'), nicht die neueste; "
    "jede Antwort nennt die verwendete FV und die Quelle."
)

# shared description snippets (German, concise)
_FV_RULE = (
    " Ohne format_version gilt 'current' = die heute (Europe/Berlin) gültige FV, nicht die neueste;"
    " die Antwort nennt die verwendete FV."
)
_CERTAIN_STEPS_HINT = (
    "certain_steps: Schritte auf jedem Weg zum Code; answers = Antworten, die dort zum Code führen können "
    "(eine = steht fest, beide = beide möglich, [] = Schritt ohne Ja/Nein-Entscheidung)."
)
# input limits; they end up in the JSON schema, so FastMCP rejects bad values before a tool runs
_MAX_CODE_LENGTH = 10  # EBD code, result code, step number, format version (an ISO date has 10 characters)
_MAX_FILTER_LENGTH = 100  # chapter, role
_MAX_QUERY_LENGTH = 500
_MAX_LIMIT = 100
_MAX_ROUTES = 20
_MAX_RESULT_CODE_ITEMS = 50  # a hard cap; more than 10 distinct codes get too_many_result_codes with a hint
_MAX_ASSUMPTIONS = 100

# the assume rule, word for word the same in every assume parameter (get_ebd, explain_ebd_outcomes)
_ASSUME_DESCRIPTION = (
    "Angenommene Antworten je Entscheidungsschritt: Schrittnummer → true (Ja) / false (Nein). Nur feststehende "
    "Rahmenbedingungen aus dem fachlichen Kontext annehmen (Art der Marktlokation, Rolle, Anlagentyp), nie "
    "nachrichtenabhängige Prüfungen (Fristen, Datum, Vollständigkeit); Unklares beim Nutzer erfragen. "
    'Beispiel E_0622, Einspeiser: {"10": false} (Schritt 10 "verbrauchende oder ruhende Marktlokation?" = Nein) '
    "→ Schritte 15-70 entfallen. Gleiche Prüffrage an mehreren Schritten (Hinweis in view=questions): wenn du dafür "
    "eine Antwort annimmst, dann für alle diese Schritte."
)
# StrictBool: FastMCP validates in lax mode, which would turn "yes", "true" or 1 into True
AssumeParam = Annotated[
    dict[Annotated[str, Field(max_length=_MAX_CODE_LENGTH)], StrictBool] | None,
    Field(description=_ASSUME_DESCRIPTION, max_length=_MAX_ASSUMPTIONS),
]

FormatVersionParam = Annotated[
    str | None,
    Field(
        description=(
            "Formatversion: 'FVxxxx' (z.B. FV2610), 'current', 'latest' (neueste bekannte, ggf. noch nicht in Kraft) "
            "oder ISO-Datum 'YYYY-MM-DD' (FV, die an dem Tag gilt). Default: current (heute gültige FV, nicht latest)."
        ),
        max_length=_MAX_CODE_LENGTH,
    ),
]
EbdCodeParam = Annotated[
    str, Field(description="EBD-Kennung, z.B. 'E_0622' (auch 'E0622', 'e 622').", max_length=_MAX_CODE_LENGTH)
]
ChapterParam = Annotated[
    str | None,
    Field(
        description="Filter Kapitel (Teilstring, ohne Groß-/Kleinschreibung), z.B. 'GPKE'.",
        max_length=_MAX_FILTER_LENGTH,
    ),
]
RoleParam = Annotated[
    str | None,
    Field(description="Filter Rolle (exakt, ohne Groß-/Kleinschreibung), z.B. 'NB'.", max_length=_MAX_FILTER_LENGTH),
]
LimitParam = Annotated[int, Field(description="Maximale Anzahl Treffer (Default 20, max. 100).", ge=0, le=_MAX_LIMIT)]


def _server_version() -> str:
    """``EBD_MCP_VERSION`` (set by the Docker build), else the installed package version, else ``0.0.0``."""
    env_version = os.environ.get("EBD_MCP_VERSION")
    if env_version:
        return env_version
    try:
        return importlib.metadata.version("ebd-mcp")
    except importlib.metadata.PackageNotFoundError:
        return "0.0.0"


class ExpectedToolError(FastMcpToolError):
    """
    An expected error of a tool (unknown EBD, unknown format version, ...), carrying the ToolError model.

    A subclass of FastMCP's ToolError: its message (the JSON of the model) always reaches the client, also if
    ToolErrorMiddleware is not installed. Logged at INFO, not ERROR: an unknown EBD code is normal traffic.
    """

    def __init__(self, error: ToolError) -> None:
        super().__init__(error.model_dump_json(), log_level=logging.INFO)
        self.error = error


def _unwrap[T: BaseModel](result: T | ToolError) -> T:
    """The response model of a tool function; a returned ToolError is raised as ExpectedToolError."""
    if isinstance(result, ToolError):
        raise ExpectedToolError(result)
    return result


class ToolErrorMiddleware(Middleware):
    """Turns an ExpectedToolError into an MCP error result (``isError: true``) with the ToolError as content."""

    async def on_call_tool(
        self,
        context: MiddlewareContext[CallToolRequestParams],
        call_next: CallNext[CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        try:
            return await call_next(context)
        except ExpectedToolError as exc:
            # returned, not re-raised: a raised ToolError reaches the client as text only, and the agent should also
            # get the ToolError as structured content
            return ToolResult(
                content=[TextContent(type="text", text=exc.error.model_dump_json())],
                structured_content=exc.error.model_dump(mode="json"),
                is_error=True,
            )


def _health_response(store: EbdStore) -> JSONResponse:
    return JSONResponse(
        {"status": "ok", "data_commit": store.data_info.commit, "data_date": store.data_info.date},
    )


def build_mcp(store: EbdStore, settings: McpSettings) -> FastMCP:
    """The FastMCP server with all read-only EBD tools, auth (if configured) and ``GET /healthz``."""
    mcp = FastMCP(
        name="ebd",
        website_url=_WEB_URL,
        icons=[_ICON],
        instructions=_INSTRUCTIONS,
        version=_server_version(),
        auth=build_auth(settings),
        middleware=[ToolErrorMiddleware()],
        # an unexpected exception must not send its message to the client; ExpectedToolError still arrives
        mask_error_details=True,
    )

    app_origin = links.app_origin(settings)

    @mcp.tool(
        name="list_format_versions",
        annotations=_READ_ONLY,
        description=(
            "Alle bekannten Formatversionen (FV) mit valid_from; markiert 'current' (heute gültig, Europe/Berlin, "
            "Default aller anderen Tools) und 'latest' (neueste bekannte)."
        ),
    )
    def list_format_versions() -> FormatVersionsResponse:
        return tools.list_format_versions(store, today_berlin())

    @mcp.tool(
        name="list_ebds",
        annotations=_READ_ONLY,
        description=(
            "EBDs einer FV kompakt auflisten (Kennung, Name, Kapitel, Abschnitt, Rolle, Schrittanzahl), "
            "filterbar nach Kapitel und Rolle, paginiert (truncated/total)." + _FV_RULE
        ),
    )
    def list_ebds(
        format_version: FormatVersionParam = None,
        chapter: ChapterParam = None,
        role: RoleParam = None,
        limit: LimitParam = 20,
        offset: Annotated[int, Field(description="Anzahl zu überspringender Einträge (Paginierung).", ge=0)] = 0,
    ) -> EbdListResponse:
        return _unwrap(tools.list_ebds(store, today_berlin(), format_version, chapter, role, limit, offset))

    @mcp.tool(
        name="find_ebds_by_pruefidentifikator",
        annotations=_READ_ONLY,
        description=(
            "Alle EBDs zu einem Prüfidentifikator (PID, z.B. 55003) mit Kurz-Metadaten. Ohne PID-Zuordnung "
            "→ search_ebds. Welche PID ein Prozess hat bzw. was eine PID enthält → " + _AHB_REF + "." + _FV_RULE
        ),
    )
    def find_ebds_by_pruefidentifikator(
        pruefidentifikator: Annotated[
            str, Field(description="Prüfidentifikator, 5-stellig, z.B. '55003'.", pattern=PRUEFIDENTIFIKATOR_INPUT)
        ],
        format_version: FormatVersionParam = None,
    ) -> PidResponse:
        return _unwrap(tools.find_ebds_by_pruefidentifikator(store, today_berlin(), pruefidentifikator, format_version))

    @mcp.tool(
        name="search_ebds",
        annotations=_READ_ONLY,
        description=(
            "Volltextsuche über Name, Kapitel, Abschnitt, Bemerkung, Prüffragen, Ergebnis-Codes, Hinweise und "
            "Mehrschritt-Anweisungen; alle Wörter müssen in einem EBD vorkommen. Groß-/Kleinschreibung und Umlaute "
            "egal; ein Wort ab 4 Zeichen trifft auch als Wortanfang ('Anmeld' → 'Anmeldung'), eine Endung "
            "-en/-n/-e/-s wird für die Grundform abgeschnitten, wenn mind. 5 Zeichen bleiben ('Kündigungen' → "
            "'Kündigung', 'Kunden' → 'Kunde'), Umlaut-Plurale ('Verträge') nicht. Liefert Treffer-Snippets, keine "
            "Volldokumente. Fallback, wenn keine PID bekannt ist." + _FV_RULE
        ),
    )
    def search_ebds(
        query: Annotated[
            str,
            Field(
                description="Suchwörter, z.B. 'Anmeldung ablehnbar' (max. 500 Zeichen, 20 Wörter).",
                max_length=_MAX_QUERY_LENGTH,
            ),
        ],
        format_version: FormatVersionParam = None,
        chapter: ChapterParam = None,
        role: RoleParam = None,
        limit: LimitParam = 20,
    ) -> SearchResponse:
        return _unwrap(tools.search_ebds(store, today_berlin(), query, format_version, chapter, role, limit))

    @mcp.tool(
        name="get_result_code",
        annotations=_READ_ONLY,
        description=(
            "Gezielter Lookup 'Code X in EBD Y': alle Vorkommen eines Ergebnis-Codes (z.B. A04) mit Prüffrage, "
            "Ja/Nein, Hinweis und Pfad(en) vom Start bis dorthin (begrenzt, Kürzung wird genannt); die Prüffragen "
            "der Pfad-Schritte stehen einmal in questions (Schrittnummer → Frage). " + _CERTAIN_STEPS_HINT + _FV_RULE
        ),
    )
    def get_result_code(
        ebd_code: EbdCodeParam,
        result_code: Annotated[str, Field(description="Ergebnis-Code, z.B. 'A04'.", max_length=_MAX_CODE_LENGTH)],
        format_version: FormatVersionParam = None,
        max_routes: Annotated[
            int, Field(description="Maximale Anzahl Pfade je Ergebnis-Code (Default 5, max. 20).", ge=0, le=_MAX_ROUTES)
        ] = 5,
    ) -> ResultCodeResponse:
        return _unwrap(
            tools.get_result_code(
                store, today_berlin(), ebd_code, result_code, format_version, max_routes, app_origin=app_origin
            )
        )

    @mcp.tool(
        name="get_ebd",
        annotations=_READ_ONLY,
        description=(
            "Der EBD-Baum, optional gefiltert durch angenommene Antworten (assume). view=summary (Default): "
            "Metadaten, PIDs (null: FV ohne PID-Zuordnung; []: keine PID), Bemerkung, Schrittanzahl, "
            "alle Ergebnis-Codes, Mehrschritt-Anweisungen; "
            "view=questions: alle Prüffragen (Schrittnummer, Frage, is_decision) ohne Zweige und Codes - empfohlener "
            "Einstieg, um Annahmen zu finden; view=step: ein Schritt per step_number; view=full nur auf "
            "ausdrücklichen Wunsch - groß. Mit assume zeigt jede view nur, was unter den Annahmen erreichbar bleibt; "
            "summary nennt dann removed_result_codes/remaining_result_codes. Beispiel Einspeiser: get_ebd(ebd_code="
            '"E_0622", assume={"10": false}). Gezielte Frage zu bestimmten Codes → explain_ebd_outcomes; alle Wege '
            "zu einem Code → get_result_code." + _FV_RULE
        ),
    )
    def get_ebd(
        ebd_code: EbdCodeParam,
        format_version: FormatVersionParam = None,
        view: Annotated[
            Literal["summary", "questions", "step", "full"],
            Field(
                description="summary (Default), questions (Prüffragen, Einstieg für assume), step (braucht "
                "step_number) oder full (nur auf Wunsch, groß)."
            ),
        ] = "summary",
        step_number: Annotated[
            Annotated[str, Field(max_length=_MAX_CODE_LENGTH)] | int | None,
            Field(description="Schrittnummer für view=step, z.B. '50'."),
        ] = None,
        assume: AssumeParam = None,
    ) -> GetEbdResponse:
        return _unwrap(
            tools.get_ebd(
                store, today_berlin(), ebd_code, format_version, view, step_number, assume, app_origin=app_origin
            )
        )

    @mcp.tool(
        name="explain_ebd_outcomes",
        annotations=_READ_ONLY,
        description=(
            "Gezielte Was-wäre-wenn-Frage zu bestimmten Ergebnis-Codes (result_codes Pflicht, 1-10): bleiben sie "
            "erreichbar, wenn die Antworten einzelner Entscheidungsschritte feststehen (assume)? Beispiel "
            'Einspeiser: explain_ebd_outcomes(ebd_code="E_0622", result_codes=["A04"], assume={"10": false}) → A04 '
            "unerreichbar. Antwort je Code: reachable, route_count (0 = unerreichbar), certain_steps; dazu "
            "assumed_answers, unreachable_steps (nur Nummern), Prüffragen einmal in questions (Schrittnummer → "
            "Frage). "
            + _CERTAIN_STEPS_HINT
            + " Den ganzen gefilterten Baum liefert get_ebd mit assume, vollständige Pfade get_result_code."
            + _FV_RULE
        ),
    )
    def explain_ebd_outcomes(
        ebd_code: EbdCodeParam,
        result_codes: Annotated[
            # None only so that a missing value reaches the ToolError hints
            list[Annotated[str, Field(max_length=_MAX_CODE_LENGTH)]] | None,
            Field(
                description="Pflicht: 1 bis 10 Ergebnis-Codes, z.B. ['A04']. Alle Codes eines EBD: get_ebd "
                "(view=summary).",
                max_length=_MAX_RESULT_CODE_ITEMS,
            ),
        ] = None,
        assume: AssumeParam = None,
        format_version: FormatVersionParam = None,
    ) -> ExplainResponse:
        return _unwrap(
            tools.explain_ebd_outcomes(
                store, today_berlin(), ebd_code, result_codes, assume, format_version, app_origin=app_origin
            )
        )

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_request: "Request") -> JSONResponse:
        return _health_response(store)

    return mcp


def _load_store(data_dir: "Path") -> EbdStore:
    """Load the EBD data once at startup; fail fast with a clear message if the data dir is wrong."""
    if not any((data_dir / fv.value).is_dir() for fv in EdifactFormatVersion):
        raise RuntimeError(
            f"No format version directory (FVxxxx) in EBD data directory {str(data_dir)!r}. "
            "Set EBD_DATA_DIR to a checkout of machine-readable_entscheidungsbaumdiagramme."
        )
    return EbdStore.load(data_dir)


def create_app() -> Starlette:
    """ASGI app factory (``uvicorn ebd_mcp.server:create_app --factory``)."""
    settings = McpSettings()
    store = _load_store(settings.ebd_data_dir)
    if not settings.mcp_enable:
        _logger.info("MCP server disabled via MCP_ENABLE=false; serving only /healthz")

        async def healthz(_request: "Request") -> JSONResponse:
            return _health_response(store)

        return Starlette(routes=[Route("/healthz", healthz, methods=["GET"])])

    mcp = build_mcp(store, settings)
    # stateless: no session lives in the memory of one process, so restarts and replicas do not break clients
    # (the server uses no sampling, elicitation or notifications). CORS app-wide like the sibling servers, so that
    # browser-based MCP clients pass the preflight for /mcp and the RFC 9728 metadata.
    cors = AsgiMiddleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "WWW-Authenticate"],
    )
    app = mcp.http_app(path=MCP_PATH, stateless_http=True, middleware=[cors])
    if settings.auth_enabled:
        # Host/Origin guard around ONLY the /mcp route (defense-in-depth against DNS rebinding): allow the
        # canonical MCP host, but allowed_origins=["*"] -- the bearer token, not the Origin header, is the
        # security boundary, and a strict Origin allow-list would 403 legitimate cross-origin MCP clients.
        # Not app-wide (http_app(allowed_hosts=...)) so that /healthz and the RFC 9728 metadata stay
        # reachable for probes that use a pod IP / internal hostname as Host.
        guarded = 0
        for route in app.routes:
            if isinstance(route, Route) and route.path == MCP_PATH:
                route.app = HostOriginGuardMiddleware(
                    route.app,
                    allowed_hosts=[urlsplit(settings.resource_uri).netloc],
                    allowed_origins=["*"],
                )
                guarded += 1
        if guarded == 0:  # fastmcp changed its route layout -> fail closed instead of silently losing the guard
            raise RuntimeError(f"Host/Origin guard did not wrap any {MCP_PATH} route; refusing to start without it.")
    _logger.info("MCP server available at %s (auth=%s)", MCP_PATH, "on" if settings.auth_enabled else "OFF")
    return app
