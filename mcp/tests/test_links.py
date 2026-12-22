"""Links in tool results: the EBD in the web app and the AHB of a Prüfidentifikator."""

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP

from ebd_mcp import tools
from ebd_mcp.links import DEFAULT_APP_ORIGIN, ahb_link, app_origin, ebd_link
from ebd_mcp.responses import GetEbdResponse, Links, PidResponse, ResultCodeResponse, ToolError
from ebd_mcp.server import build_mcp
from ebd_mcp.settings import McpSettings
from ebd_mcp.store import EbdStore

TODAY = date(2026, 12, 1)
APP = "https://ebd.hochfrequenz.app/ebd/?formatversion=FV2610&ebd=E_0622"


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def test_url_forms() -> None:
    assert ebd_link("https://x.test", "FV2610", "E_0622") == "https://x.test/ebd/?formatversion=FV2610&ebd=E_0622"
    assert ahb_link("FV2610", "55003") == "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55003"


def test_origin_local_run_without_resource() -> None:
    settings = McpSettings(_env_file=None, mcp_auth_disabled=True)  # type: ignore[call-arg]
    assert app_origin(settings) == DEFAULT_APP_ORIGIN == "https://ebd.hochfrequenz.app"


def test_origin_follows_the_resource_uri() -> None:
    settings = McpSettings(
        _env_file=None,  # type: ignore[call-arg]
        mcp_auth_disabled=True,
        mcp_resource="https://ebd-stage.hochfrequenz.app/mcp",
    )
    assert app_origin(settings) == "https://ebd-stage.hochfrequenz.app"


def test_origin_with_auth_enabled() -> None:
    settings = McpSettings(
        _env_file=None,  # type: ignore[call-arg]
        mcp_auth0_issuer_base_url="https://auth.example.test/",
        mcp_auth0_audience="https://ebd-stage.hochfrequenz.app/mcp",
    )
    assert app_origin(settings) == "https://ebd-stage.hochfrequenz.app"


def test_get_ebd_non_canonical_input_links_the_canonical_key(store: EbdStore) -> None:
    for view in ("summary", "questions", "full"):
        resp = tools.get_ebd(store, TODAY, "E0622", view=view)
        assert isinstance(resp, GetEbdResponse)
        assert resp.links.app == APP
    resp = tools.get_ebd(store, TODAY, "e 622", "current", view="step", step_number="50")
    assert isinstance(resp, GetEbdResponse)
    assert resp.links.app == APP  # resolved FV, not "current"
    assert resp.links.ahb == {}


def test_get_ebd_uses_the_given_origin(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", app_origin="https://ebd-stage.hochfrequenz.app")
    assert isinstance(resp, GetEbdResponse)
    assert resp.links.app == "https://ebd-stage.hochfrequenz.app/ebd/?formatversion=FV2610&ebd=E_0622"


def test_get_ebd_summary_links_every_pid(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", "FV2610")
    assert isinstance(resp, GetEbdResponse)
    assert resp.links.ahb == {
        "55003": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55003",
        "55080": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55080",
    }


def test_get_ebd_summary_without_pids_has_empty_ahb(store: EbdStore) -> None:
    for code, fv in (("E_2000", "FV2610"), ("E_0305", "FV2304")):  # [] and null
        resp = tools.get_ebd(store, TODAY, code, fv)
        assert isinstance(resp, GetEbdResponse)
        assert resp.links.ahb == {}
        assert resp.links.app is not None


def test_get_ebd_other_views_carry_no_ahb(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", "FV2610", view="questions")
    assert isinstance(resp, GetEbdResponse)
    assert resp.links.ahb == {}


def test_pid_lookup_links_the_ahb(store: EbdStore) -> None:
    resp = tools.find_ebds_by_pruefidentifikator(store, TODAY, " 55003 ")
    assert isinstance(resp, PidResponse)
    assert resp.links == Links(ahb={"55003": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55003"})
    assert resp.links.app is None


def test_result_code_and_explain_link_the_ebd(store: EbdStore) -> None:
    resp = tools.get_result_code(store, TODAY, "E0622", "A04")
    assert isinstance(resp, ResultCodeResponse)
    assert resp.links.app == APP
    assert resp.links.ahb == {}
    explained = tools.explain_ebd_outcomes(store, TODAY, "E0622", ["A04"], {"10": False})
    assert not isinstance(explained, ToolError)
    assert explained.links.app == APP


def test_errors_and_lists_carry_no_links(store: EbdStore) -> None:
    assert isinstance(tools.get_ebd(store, TODAY, "E_9999"), ToolError)
    assert not hasattr(tools.list_ebds(store, TODAY), "links")
    assert not hasattr(tools.search_ebds(store, TODAY, "Anmeldung"), "links")
    assert not hasattr(tools.list_format_versions(store, TODAY), "links")


async def _structured(mcp: FastMCP, tool: str, arguments: dict[str, object]) -> dict[str, object]:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments)
    assert result.structured_content is not None
    return dict(json.loads(json.dumps(result.structured_content)))


def test_links_reach_the_client_with_the_servers_origin(
    fixture_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(McpSettings.model_config, "env_file", None)
    for name in ("MCP_AUTH0_ISSUER_BASE_URL", "MCP_AUTH0_AUDIENCE", "MCP_ENTRA_TENANT_ID", "MCP_ENTRA_AUDIENCE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd-stage.hochfrequenz.app/mcp")
    mcp = build_mcp(EbdStore.load(fixture_data_dir), McpSettings())
    got = asyncio.run(_structured(mcp, "get_ebd", {"ebd_code": "E0622", "format_version": "FV2610"}))
    assert got["links"] == {
        "app": "https://ebd-stage.hochfrequenz.app/ebd/?formatversion=FV2610&ebd=E_0622",
        "ahb": {
            "55003": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55003",
            "55080": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55080",
        },
    }
    pid = asyncio.run(_structured(mcp, "find_ebds_by_pruefidentifikator", {"pruefidentifikator": "55003"}))
    assert pid["links"] == {"app": None, "ahb": {"55003": "https://ahb-tabellen.hochfrequenz.app/ahb/FV2610/55003"}}
    code = asyncio.run(_structured(mcp, "get_result_code", {"ebd_code": "E0622", "result_code": "A04"}))
    assert code["links"] == {
        "app": "https://ebd-stage.hochfrequenz.app/ebd/?formatversion=FV2610&ebd=E_0622",
        "ahb": {},
    }
    explained = asyncio.run(_structured(mcp, "explain_ebd_outcomes", {"ebd_code": "E0622", "result_codes": ["A04"]}))
    assert explained["links"] == code["links"]
