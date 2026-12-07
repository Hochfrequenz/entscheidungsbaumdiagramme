"""
Configuration of the read-only EBD MCP server.

The MCP endpoint is an OAuth 2.1 **resource server** with up to two trusted authorization servers (issuers):

  * **Auth0** for customers -- a copy of ``Hochfrequenz/ahbicht-functions`` (``app.mcp_server.settings``). MCP
    clients identify themselves via a Client ID Metadata Document (CIMD; DCR is disabled on the tenant) and do
    PKCE against the Auth0 tenant.
  * **Microsoft Entra ID** for colleagues (Hochfrequenz tenant, SSO), with the variable names of
    ``Hochfrequenz/ahb-tabellen`` (``src/server/mcp/auth.ts``) so that both stacks look alike.

The server only *validates* bearer JWTs (see :mod:`ebd_mcp.auth`) and advertises every configured issuer as an
authorization server via RFC 9728 metadata. It does **not** run the OAuth flow itself.

Env vars (no prefix; each field name IS its environment variable, case-insensitive):
  * ``MCP_AUTH0_ISSUER_BASE_URL``  e.g. ``https://auth.hochfrequenz.de/``
  * ``MCP_AUTH0_AUDIENCE``         the Auth0 API identifier == canonical MCP URI,
                                   e.g. ``https://ebd.hochfrequenz.app/mcp``
  * ``MCP_ENTRA_TENANT_ID``        Entra tenant GUID -> issuer ``https://login.microsoftonline.com/<tenant>/v2.0``
  * ``MCP_ENTRA_AUDIENCE``         ``aud`` of the Entra access tokens; for v2 tokens the client-id GUID of the
                                   API app registration (not the ``api://`` URI)
  * ``MCP_ENTRA_ISSUER``           optional override of the issuer derived from the tenant
  * ``MCP_RESOURCE``               RFC 9728 resource value; defaults to the first http(s) audience (Auth0's)
  * ``MCP_ENABLE``                 set false to serve only ``/healthz`` (no ``/mcp``)
  * ``EBD_DATA_DIR``               directory of the machine-readable EBD data (one directory per format version,
                                   ``FVxxxx/E_xxxx.json``); defaults to ``/app/data`` (the image layout)
  * ``MCP_AUTH_DISABLED``          set true to run ``/mcp`` WITHOUT authentication (local development only)

Auth is mandatory unless explicitly switched off: configure Auth0, Entra or both, or set
``MCP_AUTH_DISABLED=true`` to run ``/mcp`` unauthenticated (local dev). Each of the following raises:
no provider and no opt-out, a partially configured provider (a partial config almost certainly means a
misconfigured deployment), any provider together with ``MCP_AUTH_DISABLED=true`` (contradictory), and an
Entra-only deployment without ``MCP_RESOURCE`` (its audience is no fetchable URL).

Deliberate deviation from ``ahbicht-functions`` and ``ahb-tabellen``, where a missing auth config silently
disables auth: here a forgotten env var must not expose the endpoint, so "auth off" needs an explicit opt-in.

``ebd_data_dir`` lives in the same settings class (one env-driven object per process); it does not
interact with the auth validation.
"""

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENTRA_LOGIN = "https://login.microsoftonline.com"
_ENTRA_V2_SUFFIX = "/v2.0"


@dataclass(frozen=True, kw_only=True)
class AuthProviderConfig:
    """One trusted authorization server: tokens with ``iss == issuer`` are validated against its JWKS and audience"""

    kind: Literal["auth0", "entra"]
    issuer: str  # exact `iss` claim value; also the RFC 9728 authorization server
    jwks_uri: str
    audience: str


def _is_http_url(value: str) -> bool:
    return urlsplit(value).scheme in {"http", "https"}


class McpSettings(BaseSettings):
    """env-driven settings for the EBD MCP server; the tenant choice is just config"""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # feature toggle: set MCP_ENABLE=false to skip serving /mcp without code changes
    mcp_enable: bool = True

    # Auth0 resource-server config (all optional; validated as a pair below)
    mcp_auth0_issuer_base_url: str | None = None
    mcp_auth0_audience: str | None = None

    # Microsoft Entra ID resource-server config (all optional; tenant or issuer, plus audience)
    mcp_entra_tenant_id: str | None = None
    mcp_entra_audience: str | None = None
    mcp_entra_issuer: str | None = None

    mcp_resource: str | None = None  # defaults to the first http(s) audience

    # explicit opt-out of auth (local development); without it a missing auth config is a startup error
    mcp_auth_disabled: bool = False

    # where the machine-readable EBD data lives (EBD_DATA_DIR)
    ebd_data_dir: Path = Path("/app/data")

    @model_validator(mode="after")
    def _check_auth(self) -> "McpSettings":
        """complete providers, or explicitly disabled -- anything else must fail loudly"""
        any_auth0 = bool(self.mcp_auth0_issuer_base_url or self.mcp_auth0_audience)
        any_entra = bool(self.mcp_entra_tenant_id or self.mcp_entra_audience or self.mcp_entra_issuer)
        if any_auth0 and not (self.mcp_auth0_issuer_base_url and self.mcp_auth0_audience):
            raise ValueError(
                "MCP Auth0 auth is partially configured: set BOTH MCP_AUTH0_ISSUER_BASE_URL and "
                "MCP_AUTH0_AUDIENCE (or neither)."
            )
        if any_entra:
            self._check_entra()
        if (any_auth0 or any_entra) and self.mcp_auth_disabled:
            raise ValueError(
                "MCP auth is configured (MCP_AUTH0_* and/or MCP_ENTRA_*) but MCP_AUTH_DISABLED=true is set as well: "
                "remove one of them."
            )
        if not (any_auth0 or any_entra):
            if not self.mcp_auth_disabled:
                raise ValueError(
                    "MCP auth is not configured: set MCP_AUTH0_ISSUER_BASE_URL and MCP_AUTH0_AUDIENCE (Auth0) and/or "
                    "MCP_ENTRA_TENANT_ID and MCP_ENTRA_AUDIENCE (Microsoft Entra ID), "
                    "or MCP_AUTH_DISABLED=true for local development."
                )
            return self
        self._check_resource()
        return self

    def _check_entra(self) -> None:
        if not ((self.mcp_entra_tenant_id or self.mcp_entra_issuer) and self.mcp_entra_audience):
            raise ValueError(
                "MCP Entra auth is partially configured: set MCP_ENTRA_TENANT_ID (or MCP_ENTRA_ISSUER) AND "
                "MCP_ENTRA_AUDIENCE (or none of them)."
            )
        if self.mcp_entra_tenant_id:
            # the `iss` of an Entra token always carries the tenant GUID; a domain name would never match
            try:
                uuid.UUID(self.mcp_entra_tenant_id)
            except ValueError:
                raise ValueError(
                    f"MCP_ENTRA_TENANT_ID must be the tenant GUID, got {self.mcp_entra_tenant_id!r}."
                ) from None
        if not self.entra_issuer.endswith(_ENTRA_V2_SUFFIX) or not self.entra_issuer.startswith("https://"):
            # v1 tokens (iss https://sts.windows.net/<tenant>/) are not supported: the API app must issue v2 tokens
            raise ValueError(
                "MCP Entra issuer must be the https v2.0 issuer 'https://login.microsoftonline.com/<tenant>/v2.0' "
                f"(set requestedAccessTokenVersion=2 in the API app manifest); got {self.entra_issuer!r}."
            )

    def _check_resource(self) -> None:
        if self.mcp_resource is None and not any(_is_http_url(p.audience) for p in self.auth_providers):
            raise ValueError(
                "MCP_RESOURCE must be set to the canonical https URL of the MCP endpoint (e.g. "
                "https://<host>/mcp) when no configured audience is an http(s) URL (e.g. an Entra-only deployment)."
            )
        # The advertised RFC 8707 resource is always <host>/mcp (see base_url), so the resource (and the Auth0
        # audience it defaults to) must have exactly that path -- otherwise it would differ from the token `aud`
        # and every real token would silently 401. Fail loudly instead.
        if urlsplit(self.resource_uri).path != "/mcp":
            raise ValueError(
                "MCP audience/resource must be the canonical MCP URI ending in exactly '/mcp' "
                f"(e.g. https://<host>/mcp); got path {urlsplit(self.resource_uri).path!r}."
            )

    @property
    def entra_issuer(self) -> str:
        """``MCP_ENTRA_ISSUER`` or the v2.0 issuer derived from ``MCP_ENTRA_TENANT_ID``"""
        if self.mcp_entra_issuer:
            return self.mcp_entra_issuer.rstrip("/")
        assert self.mcp_entra_tenant_id is not None  # noqa: S101
        return f"{_ENTRA_LOGIN}/{self.mcp_entra_tenant_id}{_ENTRA_V2_SUFFIX}"

    @property
    def auth_providers(self) -> list[AuthProviderConfig]:
        """the configured authorization servers, Auth0 first (it is the default of the RFC 9728 resource)"""
        providers: list[AuthProviderConfig] = []
        if self.mcp_auth0_issuer_base_url and self.mcp_auth0_audience:
            # Auth0's `iss` has a single trailing slash; RS256 keys at the standard JWKS path
            issuer = self.mcp_auth0_issuer_base_url.rstrip("/") + "/"
            providers.append(
                AuthProviderConfig(
                    kind="auth0",
                    issuer=issuer,
                    jwks_uri=issuer + ".well-known/jwks.json",
                    audience=self.mcp_auth0_audience,
                )
            )
        if (self.mcp_entra_tenant_id or self.mcp_entra_issuer) and self.mcp_entra_audience:
            # https://login.microsoftonline.com/<tenant>/v2.0 -> .../<tenant>/discovery/v2.0/keys (OIDC discovery)
            issuer = self.entra_issuer
            providers.append(
                AuthProviderConfig(
                    kind="entra",
                    issuer=issuer,
                    jwks_uri=issuer.removesuffix(_ENTRA_V2_SUFFIX) + "/discovery" + _ENTRA_V2_SUFFIX + "/keys",
                    audience=self.mcp_entra_audience,
                )
            )
        return providers

    @property
    def auth_enabled(self) -> bool:
        """True when at least one authorization server is configured"""
        return bool(self.auth_providers)

    @property
    def resource_uri(self) -> str:
        """RFC 9728 resource == canonical MCP URI (defaults to the first http(s) audience)"""
        if self.mcp_resource:
            return self.mcp_resource
        audience = next((p.audience for p in self.auth_providers if _is_http_url(p.audience)), None)
        assert audience is not None  # noqa: S101 -- guaranteed by _check_resource
        return audience

    @property
    def base_url(self) -> str:
        """
        Host root of the resource URI (scheme + host, no path).

        RemoteAuthProvider serves the PRM at ``<base_url>/.well-known/oauth-protected-resource<path>``
        and reports ``resource = <base_url> + http_app_path("/mcp")``. Passing the host
        root here keeps that equal to ``resource_uri`` when the resource is ``https://<host>/mcp``.
        """
        parts = urlsplit(self.resource_uri)
        return urlunsplit((parts.scheme, parts.netloc, "", "", ""))
