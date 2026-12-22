"""Tests for the FastMCP server: tool registration, settings, Auth0/Entra resource-server auth, health route."""

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fastmcp
import fastmcp.exceptions
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastmcp import Client, FastMCP
from fastmcp.client.client import CallToolResult
from fastmcp.server.auth import JWTVerifier
from mcp.types import Implementation, TextContent
from starlette.testclient import TestClient

from ebd_mcp import tools as tool_functions
from ebd_mcp.server import TOOL_NAMES, ToolErrorMiddleware, build_mcp, create_app
from ebd_mcp.settings import McpSettings
from ebd_mcp.store import EbdStore

_ISSUER = "https://auth.example/"
_AUDIENCE = "https://ebd.test/mcp"
_KID = "test-key"
_ENTRA_TENANT = "1a2b3c4d-2222-3333-4444-5555aaaabbbb"  # with letters: Entra writes them in lower case
_ENTRA_TENANT_UPPER = _ENTRA_TENANT.upper()
_ENTRA_ISSUER = f"https://login.microsoftonline.com/{_ENTRA_TENANT}/v2.0"
_ENTRA_AUDIENCE = "9999eeee-8888-7777-6666-555555555555"  # client id of the API app (v2 access tokens)
_MCP_HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
_INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "pytest", "version": "1.0"},
    },
}


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "MCP_AUTH0_ISSUER_BASE_URL",
        "MCP_AUTH0_AUDIENCE",
        "MCP_ENTRA_TENANT_ID",
        "MCP_ENTRA_AUDIENCE",
        "MCP_ENTRA_ISSUER",
        "MCP_RESOURCE",
        "MCP_ENABLE",
        "MCP_AUTH_DISABLED",
        "EBD_DATA_DIR",
    ):
        monkeypatch.delenv(var, raising=False)
    # a local mcp/.env must never leak into the tests
    monkeypatch.setitem(McpSettings.model_config, "env_file", None)


@pytest.fixture
def no_auth_env(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    monkeypatch.setenv("EBD_DATA_DIR", str(fixture_data_dir))


@pytest.fixture
def auth_env(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("EBD_DATA_DIR", str(fixture_data_dir))
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.example")  # normalized to trailing slash
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", _AUDIENCE)


@pytest.fixture
def dual_auth_env(auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    """Auth0 and Entra together, as in the deployment for customers and colleagues"""
    monkeypatch.setenv("MCP_ENTRA_TENANT_ID", _ENTRA_TENANT)
    monkeypatch.setenv("MCP_ENTRA_AUDIENCE", _ENTRA_AUDIENCE)


@pytest.fixture(scope="module")
def private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def entra_key() -> rsa.RSAPrivateKey:
    """Entra's signing key: a different key than Auth0's, so a token is only valid with its own issuer's JWKS"""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _public_jwk(key: rsa.RSAPrivateKey) -> dict[str, Any]:
    public_jwk: dict[str, Any] = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    public_jwk.update({"kid": _KID, "use": "sig", "alg": "RS256"})  # same kid on purpose: only the key differs
    return public_jwk


@pytest.fixture
def jwks(monkeypatch: pytest.MonkeyPatch, private_key: rsa.RSAPrivateKey, entra_key: rsa.RSAPrivateKey) -> list[str]:
    """
    Serve each issuer's JWKS instead of fetching it: ``private_key`` for Auth0, ``entra_key`` for Entra.

    Records the requested URIs.
    """
    fetched: list[str] = []

    async def fake_fetch(self: JWTVerifier) -> dict[str, Any]:
        assert self.jwks_uri is not None
        fetched.append(self.jwks_uri)
        key = entra_key if self.jwks_uri.startswith("https://login.microsoftonline.com/") else private_key
        return {"keys": [_public_jwk(key)]}

    monkeypatch.setattr(JWTVerifier, "_fetch_jwks", fake_fetch)
    return fetched


def _token(private_key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = int(time.time())
    claims = {"iss": _ISSUER, "aud": _AUDIENCE, "sub": "tester", "iat": now, "exp": now + 3600, **overrides}
    claims = {name: value for name, value in claims.items() if value is not None}  # None removes a claim
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": _KID})


@pytest.fixture
def mcp_no_auth(no_auth_env: None, fixture_data_dir: Path) -> FastMCP:  # noqa: ARG001
    return build_mcp(EbdStore.load(fixture_data_dir), McpSettings())


@pytest.fixture
def auth_client(auth_env: None) -> Iterator[TestClient]:  # noqa: ARG001
    with TestClient(create_app(), base_url="https://ebd.test") as client:
        yield client


@pytest.fixture
def dual_auth_client(dual_auth_env: None) -> Iterator[TestClient]:  # noqa: ARG001
    with TestClient(create_app(), base_url="https://ebd.test") as client:
        yield client


def _entra_token(private_key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    claims = {"iss": _ENTRA_ISSUER, "aud": _ENTRA_AUDIENCE, "tid": _ENTRA_TENANT, "scp": "mcp.read", **overrides}
    return _token(private_key, **claims)


# --- tool registration -------------------------------------------------------------------------------------------


def test_tool_names(mcp_no_auth: FastMCP) -> None:
    tools = asyncio.run(mcp_no_auth.list_tools())
    assert {t.name for t in tools} == TOOL_NAMES


def test_all_tools_are_read_only(mcp_no_auth: FastMCP) -> None:
    tools = asyncio.run(mcp_no_auth.list_tools())
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True, tool.name


def test_descriptions_contain_required_hints(mcp_no_auth: FastMCP) -> None:
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools())}
    for name, tool in tools.items():
        assert tool.description, name
        if name != "list_format_versions":
            assert "current" in tool.description, name  # default-FV rule
    assert "view=full" in (tools["get_ebd"].description or "")
    assert "get_ahb" in (tools["find_ebds_by_pruefidentifikator"].description or "")
    assert '"10": false' in (tools["explain_ebd_outcomes"].description or "")
    assert "view=questions" in (tools["get_ebd"].description or "")
    for name in ("explain_ebd_outcomes", "get_result_code"):
        assert "certain_steps" in (tools[name].description or ""), name
        assert "[] = Schritt without a yes/no decision" in (tools[name].description or ""), name


def test_get_ebd_description_says_pids_and_ahb_links_are_summary_only(mcp_no_auth: FastMCP) -> None:
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools())}
    assert (
        "PIDs and links.ahb are filled only in view=summary; in other views null and {} say nothing about the mapping."
        in (tools["get_ebd"].description or "")
    )


def test_search_description_explains_word_matching(mcp_no_auth: FastMCP) -> None:
    """Issue #806: the client learns that word starts and inflected forms match, umlaut plurals do not."""
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools())}
    description = tools["search_ebds"].description or ""
    for fragment in ("'Anmeld'", "'Kündigungen'", "'Kunden' → 'Kunde'", "'Verträge'", "mind. 5 Zeichen"):
        assert fragment in description, fragment


def test_assume_rule_is_in_every_assume_parameter(mcp_no_auth: FastMCP) -> None:
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools())}
    texts = [
        tools[name].parameters["properties"]["assume"]["description"] for name in ("get_ebd", "explain_ebd_outcomes")
    ]
    assert texts[0] == texts[1]
    for fragment in ("fixed framework conditions", "type of Marktlokation", "never", "Fristen", "ask the user"):
        assert fragment in texts[0], fragment
    assert '{"10": false}' in texts[0]  # feeder example E_0622
    assert "if you assume an answer for it, then for all of these Schritte" in texts[0]


def test_result_codes_are_documented_as_required(mcp_no_auth: FastMCP) -> None:
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools()) if t.name == "explain_ebd_outcomes"}
    assert "Required" in tools["explain_ebd_outcomes"].parameters["properties"]["result_codes"]["description"]
    assert "required" in (tools["explain_ebd_outcomes"].description or "")


def test_omitted_result_codes_give_the_hint_not_a_schema_error(mcp_no_auth: FastMCP) -> None:
    arguments = {"ebd_code": "E_0622", "format_version": "FV2610"}
    result = asyncio.run(_call_raw(mcp_no_auth, "explain_ebd_outcomes", arguments))
    assert result.is_error is True
    assert isinstance(result.content[0], TextContent)
    text = json.loads(result.content[0].text)
    assert text["error"] == "missing_result_codes"
    assert any("get_result_code" in h for h in text["hints"])


def test_parameters_have_descriptions(mcp_no_auth: FastMCP) -> None:
    for tool in asyncio.run(mcp_no_auth.list_tools()):
        for param, schema in tool.parameters.get("properties", {}).items():
            assert schema.get("description"), f"{tool.name}.{param}"


# --- in-memory client, auth disabled -------------------------------------------------------------------------------


async def _call(mcp: FastMCP, tool: str, arguments: dict[str, Any]) -> str:
    async with Client(mcp) as client:
        result = await client.call_tool(tool, arguments)
    assert not result.is_error, result
    return json.dumps(result.structured_content, ensure_ascii=False)


def test_get_result_code_via_client(mcp_no_auth: FastMCP) -> None:
    text = asyncio.run(
        _call(
            mcp_no_auth,
            "get_result_code",
            {"ebd_code": "E_0622", "result_code": "A04", "format_version": "FV2610"},
        )
    )
    assert "Falscher Prozess" in text


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        pytest.param("list_format_versions", {}, "FV2610", id="list_format_versions"),
        pytest.param("list_ebds", {"format_version": "FV2610", "role": "NB", "limit": 2}, "E_0", id="list_ebds"),
        pytest.param(
            "find_ebds_by_pruefidentifikator",
            {"pruefidentifikator": "55003", "format_version": "FV2610"},
            "55003",
            id="find_ebds_by_pruefidentifikator",
        ),
        pytest.param("search_ebds", {"query": "Anmeldung", "format_version": "FV2610"}, "E_0622", id="search_ebds"),
        pytest.param(
            "get_result_code",
            {"ebd_code": "E_0622", "result_code": "A04", "format_version": "FV2610"},
            "Falscher Prozess",
            id="get_result_code",
        ),
        pytest.param(
            "get_ebd",
            {"ebd_code": "E_0622", "format_version": "FV2610", "view": "step", "step_number": "50"},
            '"step_number": "50"',
            id="get_ebd",
        ),
        pytest.param(
            "explain_ebd_outcomes",
            {"ebd_code": "E_0622", "format_version": "FV2610", "assume": {"10": False}, "result_codes": ["A04"]},
            "assumed_answers",
            id="explain_ebd_outcomes",
        ),
        pytest.param(
            "get_ebd",
            {"ebd_code": "E_0622", "format_version": "FV2610", "view": "questions", "assume": {"10": False}},
            "Same question at steps",
            id="get_ebd_questions_assume",
        ),
    ],
)
def test_every_tool_is_wired(mcp_no_auth: FastMCP, tool: str, arguments: dict[str, Any], expected: str) -> None:
    assert expected in asyncio.run(_call(mcp_no_auth, tool, arguments))
    # every tool answers with its response model directly, not wrapped in {"result": ...}
    result = asyncio.run(_call_raw(mcp_no_auth, tool, arguments))
    assert result.structured_content is not None
    assert "result" not in result.structured_content
    assert "format_version" in result.structured_content


@pytest.mark.parametrize(
    ("ebd_code", "format_version", "expected"),
    [
        pytest.param("E_0305", "FV2304", None, id="no_mapping_is_null"),
        pytest.param("E_2000", "FV2610", [], id="no_pid_is_empty_list"),
    ],
)
def test_pruefidentifikatoren_null_and_empty_list_reach_the_client(
    mcp_no_auth: FastMCP, ebd_code: str, format_version: str, expected: list[str] | None
) -> None:
    arguments = {"ebd_code": ebd_code, "format_version": format_version}
    result = asyncio.run(_call_raw(mcp_no_auth, "get_ebd", arguments))
    assert result.structured_content is not None
    assert "pruefidentifikatoren" in result.structured_content  # null is sent, not dropped
    assert result.structured_content["pruefidentifikatoren"] == expected


def test_output_schemas_describe_the_response_model_only(mcp_no_auth: FastMCP) -> None:
    """One flat shape for all tools: the schema of the success model, no union with the error model, no envelope."""
    tools = asyncio.run(mcp_no_auth.list_tools())
    assert {t.name for t in tools} == TOOL_NAMES
    for tool in tools:
        schema = tool.output_schema
        assert schema is not None, tool.name
        assert schema.get("type") == "object", tool.name
        assert "x-fastmcp-wrap-result" not in schema, tool.name
        properties = schema.get("properties", {})
        assert "format_version" in properties, tool.name
        assert "source" in properties, tool.name
        assert "result" not in properties, tool.name
        assert "candidates" not in json.dumps(schema), tool.name  # a field of the error model only


async def _call_raw(mcp: FastMCP, tool: str, arguments: dict[str, Any]) -> CallToolResult:
    client = Client(mcp)  # `async with Client(mcp) as client` would make `client` Any (untyped __aenter__)
    async with client:
        return await client.call_tool(tool, arguments, raise_on_error=False)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        pytest.param("list_ebds", {"limit": -5}, id="negative_limit"),
        pytest.param("list_ebds", {"limit": 101}, id="limit_above_max"),
        pytest.param("list_ebds", {"offset": -1}, id="negative_offset"),
        pytest.param("get_ebd", {"ebd_code": "E" * 100_000}, id="long_ebd_code"),
        pytest.param("get_ebd", {"ebd_code": "E_0622", "format_version": "F" * 11}, id="long_format_version"),
        pytest.param("search_ebds", {"query": "x" * 501}, id="long_query"),
        pytest.param("find_ebds_by_pruefidentifikator", {"pruefidentifikator": "5500"}, id="four_digit_pid"),
        pytest.param(
            "get_result_code", {"ebd_code": "E_0622", "result_code": "A04", "max_routes": 21}, id="max_routes"
        ),
        pytest.param(
            "explain_ebd_outcomes",
            {"ebd_code": "E_0622", "result_codes": [f"A{i:02}" for i in range(51)]},
            id="too_many_result_code_items",
        ),
    ],
)
def test_schema_limits_reject_bad_input(mcp_no_auth: FastMCP, tool: str, arguments: dict[str, Any]) -> None:
    """Limits live in the JSON schema: FastMCP rejects the call before the tool runs, and the error stays short."""
    result = asyncio.run(_call_raw(mcp_no_auth, tool, arguments))
    assert result.is_error is True
    assert result.structured_content is None
    assert isinstance(result.content[0], TextContent)
    assert len(result.content[0].text) < 2_000


def test_pid_with_surrounding_whitespace_is_accepted(mcp_no_auth: FastMCP) -> None:
    arguments = {"pruefidentifikator": " 55003 ", "format_version": "FV2610"}
    result = asyncio.run(_call_raw(mcp_no_auth, "find_ebds_by_pruefidentifikator", arguments))
    assert result.is_error is False
    assert result.structured_content is not None
    assert result.structured_content["pruefidentifikator"] == "55003"


@pytest.mark.parametrize("value", ["true", "ja", 1, 2])
def test_assume_accepts_only_real_booleans(mcp_no_auth: FastMCP, value: object) -> None:
    """FastMCP validates in lax mode; StrictBool keeps "true" or 1 from being read as "ja"."""
    arguments = {"ebd_code": "E_0622", "format_version": "FV2610", "result_codes": ["A04"], "assume": {"10": value}}
    result = asyncio.run(_call_raw(mcp_no_auth, "explain_ebd_outcomes", arguments))
    assert result.is_error is True
    assert result.structured_content is None  # rejected by the schema validation, before the tool runs


def test_tool_error_is_an_mcp_error_result_with_hints(mcp_no_auth: FastMCP) -> None:
    """ToolError -> isError=true (MCP-conform), but text and structuredContent still carry hints and candidates."""
    result = asyncio.run(_call_raw(mcp_no_auth, "get_ebd", {"ebd_code": "E_0621", "format_version": "FV2610"}))
    assert result.is_error is True
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    text = json.loads(result.content[0].text)
    assert text["error"] == "unknown_ebd"
    assert text["hints"]
    assert "E_0622" in text["candidates"]
    assert result.structured_content == text  # flat, like the successful answers (no {"result": ...} envelope)


def test_expected_tool_error_is_not_logged_as_an_error(mcp_no_auth: FastMCP, caplog: pytest.LogCaptureFixture) -> None:
    """an unknown EBD code is normal traffic, not a server error"""
    with caplog.at_level(logging.DEBUG):
        result = asyncio.run(_call_raw(mcp_no_auth, "get_ebd", {"ebd_code": "E_9999", "format_version": "FV2610"}))
    assert result.is_error is True
    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_expected_tool_error_keeps_its_details_if_error_details_are_masked(
    no_auth_env: None,  # noqa: ARG001
    fixture_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """mask_error_details hides the message of unexpected exceptions only; the ToolError must still arrive"""
    mcp = FastMCP("masked", middleware=[ToolErrorMiddleware()], mask_error_details=True)
    for tool in asyncio.run(build_mcp(EbdStore.load(fixture_data_dir), McpSettings()).list_tools()):
        mcp.add_tool(tool)
    result = asyncio.run(_call_raw(mcp, "get_ebd", {"ebd_code": "E_9999", "format_version": "FV2610"}))
    assert result.is_error is True
    assert result.structured_content is not None
    assert result.structured_content["error"] == "unknown_ebd"
    assert result.structured_content["hints"]

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(tool_functions, "get_ebd", _boom)
    result = asyncio.run(_call_raw(mcp, "get_ebd", {"ebd_code": "E_0622", "format_version": "FV2610"}))
    assert result.is_error is True
    assert isinstance(result.content[0], TextContent)
    assert "secret detail" not in result.content[0].text


def test_unexpected_exception_is_an_error_result_without_structured_content(
    mcp_no_auth: FastMCP, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(tool_functions, "get_ebd", _boom)
    result = asyncio.run(_call_raw(mcp_no_auth, "get_ebd", {"ebd_code": "E_0622", "format_version": "FV2610"}))
    assert result.is_error is True
    assert result.structured_content is None
    assert isinstance(result.content[0], TextContent)
    assert "Error calling tool 'get_ebd'" in result.content[0].text


def test_tool_error_raises_in_default_client_with_message(mcp_no_auth: FastMCP) -> None:
    with pytest.raises(fastmcp.exceptions.ToolError, match="list_ebds or search_ebds"):
        asyncio.run(_call(mcp_no_auth, "get_ebd", {"ebd_code": "E_9999", "format_version": "FV2610"}))


@pytest.mark.parametrize(
    ("tool", "arguments", "error"),
    [
        pytest.param("list_ebds", {"format_version": "FV0000"}, "unknown_format_version", id="list_ebds"),
        pytest.param(
            "find_ebds_by_pruefidentifikator",
            {"pruefidentifikator": "99999", "format_version": "FV2610"},
            "no_pid_mapping",
            id="find_ebds_by_pruefidentifikator",
        ),
        pytest.param("search_ebds", {"query": "!!", "format_version": "FV2610"}, "empty_query", id="search_ebds"),
        pytest.param(
            "get_result_code",
            {"ebd_code": "E_0622", "result_code": "Z99", "format_version": "FV2610"},
            "unknown_result_code",
            id="get_result_code",
        ),
        pytest.param("get_ebd", {"ebd_code": "E_9999", "format_version": "FV2610"}, "unknown_ebd", id="get_ebd"),
        pytest.param(
            "explain_ebd_outcomes",
            {"ebd_code": "E_0622", "format_version": "FV2610", "assume": {"999": True}, "result_codes": ["A04"]},
            "invalid_assume",
            id="explain_ebd_outcomes",
        ),
        pytest.param(
            "explain_ebd_outcomes",
            {"ebd_code": "E_0622", "format_version": "FV2610", "result_codes": []},
            "missing_result_codes",
            id="explain_ebd_outcomes_missing_codes",
        ),
        pytest.param(
            "get_ebd",
            {
                "ebd_code": "E_0622",
                "format_version": "FV2610",
                "view": "step",
                "step_number": "50",
                "assume": {"10": False},
            },
            "step_unreachable",
            id="get_ebd_step_unreachable",
        ),
    ],
)
def test_every_tool_reports_tool_errors_as_is_error(
    mcp_no_auth: FastMCP, tool: str, arguments: dict[str, Any], error: str
) -> None:
    result = asyncio.run(_call_raw(mcp_no_auth, tool, arguments))
    assert result.is_error is True
    assert isinstance(result.content[0], TextContent)
    assert json.loads(result.content[0].text)["error"] == error


# --- settings (1:1 from ahbicht-functions) -------------------------------------------------------------------------


def test_auth_disabled_explicitly(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    assert McpSettings().auth_enabled is False


def test_missing_auth_config_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    with pytest.raises(ValueError, match="MCP auth is not configured") as exc_info:
        McpSettings()
    assert "MCP_AUTH0_ISSUER_BASE_URL" in str(exc_info.value)
    assert "MCP_AUTH0_AUDIENCE" in str(exc_info.value)
    assert "MCP_ENTRA_TENANT_ID" in str(exc_info.value)
    assert "MCP_ENTRA_AUDIENCE" in str(exc_info.value)
    assert "MCP_AUTH_DISABLED=true" in str(exc_info.value)


def test_auth_configured_and_disabled_is_contradictory(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.hochfrequenz.de/")
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", "https://ebd.hochfrequenz.app/mcp")
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    with pytest.raises(ValueError, match="MCP_AUTH_DISABLED=true"):
        McpSettings()


def test_auth_enabled_when_issuer_and_audience_set(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.hochfrequenz.de/")
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", "https://ebd.hochfrequenz.app/mcp")
    settings = McpSettings()
    assert settings.auth_enabled is True
    [provider] = settings.auth_providers
    assert provider.kind == "auth0"
    assert provider.issuer == "https://auth.hochfrequenz.de/"
    assert provider.jwks_uri == "https://auth.hochfrequenz.de/.well-known/jwks.json"
    assert settings.base_url == "https://ebd.hochfrequenz.app"
    assert settings.resource_uri == "https://ebd.hochfrequenz.app/mcp"


def test_issuer_is_normalized_with_trailing_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.hochfrequenz.de")
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", "https://ebd.hochfrequenz.app/mcp")
    assert McpSettings().auth_providers[0].issuer == "https://auth.hochfrequenz.de/"


def test_partial_auth_config_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", "https://ebd.hochfrequenz.app/mcp")
    with pytest.raises(ValueError, match="partially configured"):
        McpSettings()


def test_audience_must_end_in_mcp(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.hochfrequenz.de/")
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", "https://ebd.hochfrequenz.app/mcp/")  # trailing slash
    with pytest.raises(ValueError, match="ending in exactly '/mcp'"):
        McpSettings()


# --- settings: Microsoft Entra ID ----------------------------------------------------------------------------------


def _set_entra(monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def test_entra_and_auth0_together(dual_auth_env: None) -> None:  # noqa: ARG001
    settings = McpSettings()
    assert [p.kind for p in settings.auth_providers] == ["auth0", "entra"]
    entra = settings.auth_providers[1]
    assert entra.issuer == _ENTRA_ISSUER
    assert entra.jwks_uri == f"https://login.microsoftonline.com/{_ENTRA_TENANT}/discovery/v2.0/keys"
    assert entra.audience == _ENTRA_AUDIENCE
    assert settings.resource_uri == _AUDIENCE  # the Auth0 audience, the Entra one is no URL


def test_entra_only_needs_mcp_resource(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with pytest.raises(ValueError, match="MCP_RESOURCE must be set"):
        McpSettings()
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd.hochfrequenz.app/mcp")
    settings = McpSettings()
    assert [p.kind for p in settings.auth_providers] == ["entra"]
    assert settings.base_url == "https://ebd.hochfrequenz.app"


@pytest.mark.parametrize(
    "audience",
    [
        pytest.param("api://ebd-mcp", id="api-uri"),
        pytest.param(f"{_ENTRA_AUDIENCE},{_ENTRA_TENANT}", id="list"),
        pytest.param("https://ebd.hochfrequenz.app/mcp", id="url"),
    ],
)
def test_entra_audience_must_be_the_client_id_guid(monkeypatch: pytest.MonkeyPatch, audience: str) -> None:
    """v2 access tokens always carry the API app's client id as `aud`; anything else would 401 every token"""
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=audience)
    with pytest.raises(ValueError, match="client-id GUID"):
        McpSettings()


def test_entra_audience_is_normalized_to_lower_case(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE.upper())
    [entra] = McpSettings().auth_providers
    assert entra.audience == _ENTRA_AUDIENCE


def test_mcp_resource_must_equal_the_auth0_audience(auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_RESOURCE", "https://other.test/mcp")
    with pytest.raises(ValueError, match="must equal MCP_AUTH0_AUDIENCE"):
        McpSettings()


def test_mcp_resource_equal_to_the_auth0_audience_is_fine(auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)  # as the hf-apps-collection stacks set it
    assert McpSettings().resource_uri == _AUDIENCE


def test_entra_issuer_host_is_normalized(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    issuer = f"https://LOGIN.microsoftonline.com/{_ENTRA_TENANT}/v2.0"
    _set_entra(monkeypatch, MCP_ENTRA_ISSUER=issuer, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    assert McpSettings().entra_issuer == _ENTRA_ISSUER


def test_entra_issuer_override(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd.hochfrequenz.app/mcp")
    _set_entra(monkeypatch, MCP_ENTRA_ISSUER=_ENTRA_ISSUER + "/", MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    [entra] = McpSettings().auth_providers
    assert entra.issuer == _ENTRA_ISSUER
    assert entra.jwks_uri == f"https://login.microsoftonline.com/{_ENTRA_TENANT}/discovery/v2.0/keys"


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({"MCP_ENTRA_TENANT_ID": _ENTRA_TENANT}, id="tenant-only"),
        pytest.param({"MCP_ENTRA_AUDIENCE": _ENTRA_AUDIENCE}, id="audience-only"),
        pytest.param({"MCP_ENTRA_ISSUER": _ENTRA_ISSUER}, id="issuer-only"),
    ],
)
def test_partial_entra_config_raises(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd.hochfrequenz.app/mcp")
    _set_entra(monkeypatch, **env)
    with pytest.raises(ValueError, match="Entra auth is partially configured"):
        McpSettings()


def test_partial_entra_config_raises_next_to_complete_auth0(auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_ENTRA_TENANT_ID", _ENTRA_TENANT)
    with pytest.raises(ValueError, match="Entra auth is partially configured"):
        create_app()


def test_entra_and_auth_disabled_is_contradictory(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with pytest.raises(ValueError, match="MCP_AUTH_DISABLED=true"):
        McpSettings()


@pytest.mark.parametrize(
    ("env", "message"),
    [
        pytest.param({"MCP_ENTRA_TENANT_ID": "hochfrequenz.de"}, "tenant GUID", id="domain-as-tenant"),
        pytest.param({"MCP_ENTRA_ISSUER": f"https://sts.windows.net/{_ENTRA_TENANT}/"}, "v2.0 issuer", id="v1-issuer"),
        pytest.param(
            {"MCP_ENTRA_ISSUER": f"http://login.microsoftonline.com/{_ENTRA_TENANT}/v2.0"}, "v2.0 issuer", id="http"
        ),
        pytest.param({"MCP_ENTRA_ISSUER": "https:///v2.0"}, "v2.0 issuer", id="no-host"),
        pytest.param(
            {"MCP_ENTRA_ISSUER": f"https://login.microsoftonline.com/{_ENTRA_TENANT}/v2.0?x=/v2.0"},
            "v2.0 issuer",
            id="query",
        ),
        pytest.param(
            {"MCP_ENTRA_ISSUER": "https://login.microsoftonline.com/hochfrequenz.de/v2.0"}, "v2.0 issuer", id="no-guid"
        ),
        pytest.param(
            {"MCP_ENTRA_ISSUER": f"https://login.microsoftonline.com/x/{_ENTRA_TENANT}/v2.0"},
            "v2.0 issuer",
            id="extra-path",
        ),
        pytest.param(
            {"MCP_ENTRA_ISSUER": f"https://user@login.microsoftonline.com/{_ENTRA_TENANT}/v2.0"},
            "v2.0 issuer",
            id="userinfo",
        ),
        pytest.param(
            {"MCP_ENTRA_ISSUER": f"https://login.microsoftonline.com:8443/{_ENTRA_TENANT}/v2.0"},
            "v2.0 issuer",
            id="port",
        ),
    ],
)
def test_invalid_entra_config_raises(monkeypatch: pytest.MonkeyPatch, env: dict[str, str], message: str) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd.hochfrequenz.app/mcp")
    _set_entra(monkeypatch, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE, **env)
    with pytest.raises(ValueError, match=message):
        McpSettings()


def test_entra_tenant_guid_is_normalized_to_lower_case(monkeypatch: pytest.MonkeyPatch) -> None:
    """Entra writes the tenant GUID in lower case into `iss`; an upper-case config must still match."""
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=f" {_ENTRA_TENANT_UPPER} ", MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    [entra] = McpSettings().auth_providers
    assert entra.issuer == _ENTRA_ISSUER


def test_entra_issuer_override_guid_is_normalized(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    issuer = f"https://login.microsoftonline.com/{_ENTRA_TENANT_UPPER}/v2.0"
    _set_entra(monkeypatch, MCP_ENTRA_ISSUER=issuer, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    assert McpSettings().entra_issuer == _ENTRA_ISSUER


def test_entra_tenant_and_matching_issuer_are_fine(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(
        monkeypatch,
        MCP_ENTRA_TENANT_ID=_ENTRA_TENANT_UPPER,
        MCP_ENTRA_ISSUER=_ENTRA_ISSUER + "/",
        MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE,
    )
    assert McpSettings().entra_issuer == _ENTRA_ISSUER


def test_entra_tenant_and_issuer_must_agree(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(
        monkeypatch,
        MCP_ENTRA_TENANT_ID=_ENTRA_TENANT,
        MCP_ENTRA_ISSUER="https://login.microsoftonline.com/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/v2.0",
        MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE,
    )
    with pytest.raises(ValueError, match="name different tenants"):
        McpSettings()


def test_empty_mcp_resource_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", "")
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with pytest.raises(ValueError, match="MCP_RESOURCE must be set"):
        McpSettings()


def test_values_are_stripped(auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_AUTH0_AUDIENCE", f" {_AUDIENCE}\n")
    monkeypatch.setenv("MCP_ENTRA_TENANT_ID", _ENTRA_TENANT)
    monkeypatch.setenv("MCP_ENTRA_AUDIENCE", f"  {_ENTRA_AUDIENCE} ")
    auth0, entra = McpSettings().auth_providers
    assert auth0.audience == _AUDIENCE
    assert entra.audience == _ENTRA_AUDIENCE


@pytest.mark.parametrize(
    "resource",
    [
        pytest.param("ebd.hochfrequenz.app/mcp", id="no-scheme"),
        pytest.param("ftp://ebd.hochfrequenz.app/mcp", id="ftp"),
        pytest.param("https:///mcp", id="no-host"),
        pytest.param("https://ebd.hochfrequenz.app/mcp?x=1", id="query"),
    ],
)
def test_mcp_resource_must_be_an_http_url(monkeypatch: pytest.MonkeyPatch, resource: str) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", resource)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with pytest.raises(ValueError, match="must be an http\\(s\\) URL"):
        McpSettings()


def test_mcp_resource_must_end_in_mcp_for_entra_only(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_RESOURCE", "https://ebd.hochfrequenz.app/")
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with pytest.raises(ValueError, match="ending in exactly '/mcp'"):
        McpSettings()


def test_ebd_data_dir_default_and_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    assert McpSettings().ebd_data_dir == Path("/app/data")
    monkeypatch.setenv("EBD_DATA_DIR", str(tmp_path))
    assert McpSettings().ebd_data_dir == tmp_path


def test_create_app_propagates_partial_config(no_auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_AUTH0_ISSUER_BASE_URL", "https://auth.hochfrequenz.de/")
    with pytest.raises(ValueError, match="partially configured"):
        create_app()


def test_create_app_requires_auth_config(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("EBD_DATA_DIR", str(fixture_data_dir))
    with pytest.raises(ValueError, match="MCP auth is not configured"):
        create_app()


def test_create_app_fails_fast_without_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("MCP_AUTH_DISABLED", "true")
    monkeypatch.setenv("EBD_DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError, match=r"No format version directory"):
        create_app()


# --- HTTP app: auth on ---------------------------------------------------------------------------------------------


def test_post_mcp_without_token_is_401(auth_client: TestClient) -> None:
    response = auth_client.post("/mcp", headers=_MCP_HEADERS, json=_INITIALIZE)
    assert response.status_code == 401
    assert "resource_metadata=" in response.headers.get("www-authenticate", "")


def test_protected_resource_metadata(auth_client: TestClient) -> None:
    response = auth_client.get("/.well-known/oauth-protected-resource/mcp")
    assert response.status_code == 200
    body = response.json()
    assert body["authorization_servers"] == [_ISSUER]
    assert body["resource"] == _AUDIENCE


def test_cross_origin_client_is_not_blocked_by_origin_guard(auth_client: TestClient) -> None:
    response = auth_client.post("/mcp", headers={**_MCP_HEADERS, "origin": "https://claude.ai"}, json=_INITIALIZE)
    assert response.status_code == 401  # reaches auth, not 403 Forbidden Origin


def test_cors_preflight_for_browser_clients(auth_client: TestClient) -> None:
    headers = {
        "origin": "https://claude.ai",
        "access-control-request-method": "POST",
        "access-control-request-headers": "authorization, content-type, mcp-protocol-version",
    }
    response = auth_client.options("/mcp", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    metadata = auth_client.get("/.well-known/oauth-protected-resource/mcp", headers={"origin": "https://claude.ai"})
    assert metadata.headers["access-control-allow-origin"] == "*"


def test_tools_are_annotated_read_only_idempotent_closed_world(mcp_no_auth: FastMCP) -> None:
    for tool in asyncio.run(mcp_no_auth.list_tools()):
        assert tool.annotations is not None, tool.name
        assert tool.annotations.read_only_hint is True, tool.name
        assert tool.annotations.idempotent_hint is True, tool.name
        assert tool.annotations.open_world_hint is False, tool.name


def test_foreign_host_is_rejected_by_host_guard(auth_client: TestClient) -> None:
    response = auth_client.post("/mcp", headers={**_MCP_HEADERS, "host": "evil.example"}, json=_INITIALIZE)
    assert response.status_code == 421


def test_valid_token_is_accepted(auth_client: TestClient, jwks: list[str], private_key: rsa.RSAPrivateKey) -> None:
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {_token(private_key)}"}
    response = auth_client.post("/mcp", headers=headers, json=_INITIALIZE)
    assert response.status_code == 200, response.text
    assert "mcp-session-id" not in response.headers  # stateless: no session bound to one process
    assert jwks == ["https://auth.example/.well-known/jwks.json"]


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"exp": int(time.time()) - 60}, id="expired"),
        pytest.param({"aud": "https://other.test/mcp"}, id="wrong-audience"),
        pytest.param({"iss": "https://evil.example/"}, id="wrong-issuer"),
        pytest.param({"exp": None}, id="no-exp"),
        pytest.param({"nbf": int(time.time()) + 3600}, id="not-yet-valid"),
    ],
)
def test_invalid_token_is_401(
    auth_client: TestClient,
    jwks: list[str],  # noqa: ARG001
    private_key: rsa.RSAPrivateKey,
    overrides: dict[str, Any],
) -> None:
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {_token(private_key, **overrides)}"}
    assert auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401


def test_token_signed_with_foreign_key_is_401(
    auth_client: TestClient,
    jwks: list[str],  # noqa: ARG001
) -> None:
    """Same kid and claims as a valid token, but signed with a different RSA key -> signature check must fail."""
    forged = _token(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {forged}"}
    assert auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401


# --- HTTP app: Auth0 and Entra -------------------------------------------------------------------------------------


def test_protected_resource_metadata_lists_both_issuers(dual_auth_client: TestClient) -> None:
    body = dual_auth_client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert body["authorization_servers"] == [_ISSUER, _ENTRA_ISSUER]
    assert body["resource"] == _AUDIENCE


def test_entra_and_auth0_tokens_are_accepted(
    dual_auth_client: TestClient, jwks: list[str], private_key: rsa.RSAPrivateKey, entra_key: rsa.RSAPrivateKey
) -> None:
    for token in (_entra_token(entra_key), _token(private_key)):
        headers = {**_MCP_HEADERS, "authorization": f"Bearer {token}"}
        response = dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE)
        assert response.status_code == 200, response.text
    # each token is checked against the keys of its own issuer
    assert jwks == [
        f"https://login.microsoftonline.com/{_ENTRA_TENANT}/discovery/v2.0/keys",
        "https://auth.example/.well-known/jwks.json",
    ]


def test_entra_only_deployment_accepts_entra_token(
    monkeypatch: pytest.MonkeyPatch,
    fixture_data_dir: Path,
    jwks: list[str],  # noqa: ARG001
    private_key: rsa.RSAPrivateKey,
    entra_key: rsa.RSAPrivateKey,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("EBD_DATA_DIR", str(fixture_data_dir))
    monkeypatch.setenv("MCP_RESOURCE", _AUDIENCE)
    _set_entra(monkeypatch, MCP_ENTRA_TENANT_ID=_ENTRA_TENANT, MCP_ENTRA_AUDIENCE=_ENTRA_AUDIENCE)
    with TestClient(create_app(), base_url="https://ebd.test") as client:
        assert client.get("/.well-known/oauth-protected-resource/mcp").json()["authorization_servers"] == [
            _ENTRA_ISSUER
        ]
        auth0 = {**_MCP_HEADERS, "authorization": f"Bearer {_token(private_key)}"}
        assert client.post("/mcp", headers=auth0, json=_INITIALIZE).status_code == 401  # Auth0 is not configured
        entra = {**_MCP_HEADERS, "authorization": f"Bearer {_entra_token(entra_key)}"}
        assert client.post("/mcp", headers=entra, json=_INITIALIZE).status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"exp": int(time.time()) - 60}, id="expired"),
        pytest.param({"aud": "00000003-0000-0000-c000-000000000000"}, id="wrong-audience"),  # e.g. a Graph token
        pytest.param(
            {"iss": "https://login.microsoftonline.com/aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee/v2.0"}, id="wrong-tenant"
        ),
        pytest.param({"aud": _AUDIENCE}, id="auth0-audience-in-entra-token"),
        pytest.param({"iss": f"https://sts.windows.net/{_ENTRA_TENANT}/"}, id="v1-token"),
        pytest.param({"exp": None}, id="no-exp"),
        pytest.param({"nbf": int(time.time()) + 3600}, id="not-yet-valid"),
    ],
)
def test_invalid_entra_token_is_401(
    dual_auth_client: TestClient,
    jwks: list[str],  # noqa: ARG001
    entra_key: rsa.RSAPrivateKey,
    overrides: dict[str, Any],
) -> None:
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {_entra_token(entra_key, **overrides)}"}
    response = dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE)
    assert response.status_code == 401
    assert 'error="invalid_token"' in response.headers["www-authenticate"]
    assert "resource_metadata=" in response.headers["www-authenticate"]


def test_entra_token_signed_with_foreign_key_is_401(
    dual_auth_client: TestClient,
    jwks: list[str],  # noqa: ARG001
) -> None:
    forged = _entra_token(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {forged}"}
    assert dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401


def test_token_signed_with_the_other_issuers_key_is_401(
    dual_auth_client: TestClient,
    jwks: list[str],
    private_key: rsa.RSAPrivateKey,
    entra_key: rsa.RSAPrivateKey,
) -> None:
    """An Entra token signed with Auth0's key (and vice versa) must not pass: each issuer has its own keys."""
    for token in (_entra_token(private_key), _token(entra_key)):
        headers = {**_MCP_HEADERS, "authorization": f"Bearer {token}"}
        assert dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401
    assert jwks == [  # each checked against the JWKS its `iss` names
        f"https://login.microsoftonline.com/{_ENTRA_TENANT}/discovery/v2.0/keys",
        "https://auth.example/.well-known/jwks.json",
    ]


def _unsigned_or_hmac_token(claims: dict[str, Any], alg: str, secret: bytes) -> str:
    """a token with `alg` none (empty signature) or HS256 keyed with ``secret``, built by hand"""

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    signing_input = (
        f"{b64(json.dumps({'alg': alg, 'typ': 'JWT', 'kid': _KID}).encode())}.{b64(json.dumps(claims).encode())}"
    )
    signature = b"" if alg == "none" else hmac.new(secret, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{b64(signature)}"


@pytest.mark.parametrize("case", ["auth0-none", "auth0-HS256", "entra-none", "entra-HS256"])
def test_algorithm_confusion_is_401(
    dual_auth_client: TestClient,
    jwks: list[str],  # noqa: ARG001
    private_key: rsa.RSAPrivateKey,
    entra_key: rsa.RSAPrivateKey,
    case: str,
) -> None:
    """`alg: none`, and HS256 keyed with the issuer's public key (as served in its JWKS), must not pass"""
    kind, alg = case.split("-")
    now = int(time.time())
    issuer, audience, key = (
        (_ENTRA_ISSUER, _ENTRA_AUDIENCE, entra_key) if kind == "entra" else (_ISSUER, _AUDIENCE, private_key)
    )
    claims = {"iss": issuer, "aud": audience, "sub": "attacker", "iat": now, "exp": now + 3600}
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {_unsigned_or_hmac_token(claims, alg, public_pem)}"}
    assert dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401


def test_unknown_issuer_is_logged_truncated(
    dual_auth_client: TestClient, private_key: rsa.RSAPrivateKey, caplog: pytest.LogCaptureFixture
) -> None:
    long_issuer = "https://evil.example/" + "x" * 5000
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {_token(private_key, iss=long_issuer)}"}
    with caplog.at_level(logging.DEBUG, logger="ebd_mcp.auth"):
        assert dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401
    [record] = [r for r in caplog.records if r.name == "ebd_mcp.auth" and "unknown issuer" in r.getMessage()]
    assert record.levelno == logging.DEBUG
    assert len(record.getMessage()) < 200


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("not-a-jwt", id="no-jwt"),
        pytest.param("a.%%%.c", id="bad-base64"),
        pytest.param("e30.WyJpc3MiXQ.c", id="payload-is-no-object"),  # payload ["iss"]
        pytest.param("e30.eyJpc3MiOiAxfQ.c", id="iss-is-no-string"),  # payload {"iss": 1}
    ],
)
def test_malformed_token_is_401(dual_auth_client: TestClient, token: str) -> None:
    headers = {**_MCP_HEADERS, "authorization": f"Bearer {token}"}
    assert dual_auth_client.post("/mcp", headers=headers, json=_INITIALIZE).status_code == 401


def test_create_app_fails_if_host_guard_wrapped_no_mcp_route(
    auth_env: None,  # noqa: ARG001
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _NotARoute:  # makes the isinstance(route, Route) check in create_app match nothing
        pass

    monkeypatch.setattr("ebd_mcp.server.Route", _NotARoute)
    with pytest.raises(RuntimeError, match="Host/Origin guard"):
        create_app()


def test_healthz_with_auth_needs_no_token(auth_client: TestClient) -> None:
    response = auth_client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "data_commit" in response.json()


# --- HTTP app: auth off / MCP disabled -----------------------------------------------------------------------------


def test_healthz_and_mcp_without_auth(no_auth_env: None) -> None:  # noqa: ARG001
    with TestClient(create_app()) as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert client.post("/mcp", headers=_MCP_HEADERS, json=_INITIALIZE).status_code == 200


def test_mcp_disabled_serves_only_healthz(no_auth_env: None, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ARG001
    monkeypatch.setenv("MCP_ENABLE", "false")
    with TestClient(create_app()) as client:
        assert client.get("/healthz").status_code == 200
        assert client.post("/mcp", headers=_MCP_HEADERS, json=_INITIALIZE).status_code == 404


# --- server version -------------------------------------------------------------------------------------------------


async def _server_version(mcp: FastMCP) -> str:
    client = Client(mcp)  # `async with Client(mcp) as client` would make `client` Any (untyped __aenter__)
    async with client:
        assert client.server_info is not None
        return client.server_info.version


def test_server_version_is_ours_not_fastmcps(mcp_no_auth: FastMCP) -> None:
    version = asyncio.run(_server_version(mcp_no_auth))
    assert version != fastmcp.__version__


def test_server_version_from_env(monkeypatch: pytest.MonkeyPatch, no_auth_env: None, fixture_data_dir: Path) -> None:  # noqa: ARG001
    monkeypatch.setenv("EBD_MCP_VERSION", "9.8.7")
    mcp = build_mcp(EbdStore.load(fixture_data_dir), McpSettings())
    assert asyncio.run(_server_version(mcp)) == "9.8.7"


def test_server_identity_and_not_here_block(mcp_no_auth: FastMCP) -> None:
    async def read() -> tuple[Implementation, str | None]:
        client = Client(mcp_no_auth)
        async with client:
            assert client.server_info is not None
            return client.server_info, client.instructions

    info, instructions = asyncio.run(read())
    assert info.name == "ebd"
    assert info.website_url == "https://ebd.hochfrequenz.app"
    assert info.icons is not None
    assert len(info.icons) == 1
    icon = info.icons[0]
    assert icon.src == "https://ebd.hochfrequenz.app/favicon/android-chrome-192x192.png"
    assert icon.mime_type == "image/png"
    assert icon.sizes == ["192x192"]
    assert instructions is not None
    assert len(instructions) <= 2000
    assert instructions.count("Not here:") == 1
    assert (
        "Not here: content of a Prüfidentifikator (segments, codes) → AHB-Tabellen "
        "(get_ahb, https://ahb-tabellen.hochfrequenz.app/mcp)." in instructions
    )
    assert instructions.index("Not here:") < instructions.index("Without format_version")


def test_max_routes_is_described_per_result_code(mcp_no_auth: FastMCP) -> None:
    tools = {t.name: t for t in asyncio.run(mcp_no_auth.list_tools())}
    description = tools["get_result_code"].parameters["properties"]["max_routes"]["description"]
    assert "per Ergebnis-Code" in description
    assert "max. 20" in description
