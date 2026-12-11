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
  * ``MCP_ENTRA_AUDIENCE``         ``aud`` of the Entra v2 access tokens: the client-id GUID of the API app
                                   registration (not the ``api://`` URI, no list); required to be a GUID
  * ``MCP_ENTRA_ISSUER``           optional override of the issuer derived from the tenant (``https://<host>/<tenant
                                   GUID>/v2.0``, e.g. for a national cloud); must agree with the tenant if both are set
  * ``MCP_RESOURCE``               RFC 9728 resource value, ``http(s)://<host>/mcp``; defaults to the first http(s)
                                   audience (Auth0's); with Auth0 configured it must equal ``MCP_AUTH0_AUDIENCE``
  * ``MCP_ENABLE``                 set false to serve only ``/healthz`` (no ``/mcp``)
  * ``EBD_DATA_DIR``               directory of the machine-readable EBD data (one directory per format version,
                                   ``FVxxxx/E_xxxx.json``); defaults to ``/app/data`` (the image layout)
  * ``MCP_AUTH_DISABLED``          set true to run ``/mcp`` WITHOUT authentication (local development only)

Auth is mandatory unless explicitly switched off: configure Auth0, Entra or both, or set
``MCP_AUTH_DISABLED=true`` to run ``/mcp`` unauthenticated (local dev). Each of the following raises:
no provider and no opt-out, a partially configured provider (a partial config almost certainly means a
misconfigured deployment), any provider together with ``MCP_AUTH_DISABLED=true`` (contradictory), and an
Entra-only deployment without ``MCP_RESOURCE`` (its audience is no fetchable URL).

Values are stripped of surrounding whitespace, and an empty value counts as unset (as ``KEY=`` in a compose
``.env`` would otherwise be the empty string). The tenant GUID is normalized to the lower-case form Entra puts in
``iss``.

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

from pydantic import field_validator, model_validator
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


def _normalized_guid(value: str) -> str | None:
    """the canonical lower-case form of a GUID (as in Entra's ``iss``), or ``None`` if ``value`` is none"""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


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

    @field_validator(
        "mcp_auth0_issuer_base_url",
        "mcp_auth0_audience",
        "mcp_entra_tenant_id",
        "mcp_entra_audience",
        "mcp_entra_issuer",
        "mcp_resource",
        mode="before",
    )
    @classmethod
    def _strip_and_empty_to_none(cls, value: object) -> object:
        """`` x `` -> ``x``; an empty (or blank) value counts as unset"""
        if isinstance(value, str):
            return value.strip() or None
        return value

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
            # the `iss` of an Entra token always carries the tenant GUID, in lower case; a domain name would never
            # match, an upper-case GUID neither -- so require a GUID and normalize it
            tenant = _normalized_guid(self.mcp_entra_tenant_id)
            if tenant is None:
                raise ValueError(f"MCP_ENTRA_TENANT_ID must be the tenant GUID, got {self.mcp_entra_tenant_id!r}.")
            self.mcp_entra_tenant_id = tenant
        # the `aud` of a v2 access token (the only kind accepted, see the issuer check) is always the client id of
        # the API app, a GUID in lower case; an api:// URI or a comma list would start fine and then 401 every token
        assert self.mcp_entra_audience is not None  # noqa: S101 -- checked above
        audience = _normalized_guid(self.mcp_entra_audience)
        if audience is None:
            raise ValueError(
                "MCP_ENTRA_AUDIENCE must be the client-id GUID of the API app registration (the `aud` of v2 access "
                f"tokens), not the api:// URI and not a list; got {self.mcp_entra_audience!r}."
            )
        self.mcp_entra_audience = audience
        if self.mcp_entra_issuer:
            self.mcp_entra_issuer = self._checked_entra_issuer(self.mcp_entra_issuer)
            if self.mcp_entra_tenant_id and self.mcp_entra_issuer != self._issuer_of_tenant(self.mcp_entra_tenant_id):
                raise ValueError(
                    f"MCP_ENTRA_TENANT_ID ({self.mcp_entra_tenant_id}) and MCP_ENTRA_ISSUER ({self.mcp_entra_issuer}) "
                    "name different tenants: set only one of them, or make them agree."
                )

    @staticmethod
    def _issuer_of_tenant(tenant: str) -> str:
        return f"{_ENTRA_LOGIN}/{tenant}{_ENTRA_V2_SUFFIX}"

    @staticmethod
    def _checked_entra_issuer(issuer: str) -> str:
        """
        ``issuer`` as the exact v2.0 ``iss`` value ``https://<host>/<tenant GUID>/v2.0`` (GUID in lower case),
        or ``ValueError``.

        v1 tokens (``iss`` ``https://sts.windows.net/<tenant>/``) are not supported: the API app must issue v2 tokens.
        """
        parts = urlsplit(issuer.rstrip("/"))
        try:
            has_port = parts.port is not None
        except ValueError:  # a non-numeric port
            has_port = True
        segments = parts.path.split("/")  # "/<tenant>/v2.0" -> ["", "<tenant>", "v2.0"]
        tenant = _normalized_guid(segments[1]) if len(segments) == 3 else None  # noqa: PLR2004
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or has_port
            or parts.query
            or parts.fragment
            or tenant is None
            or segments[2] != _ENTRA_V2_SUFFIX.removeprefix("/")
        ):
            raise ValueError(
                "MCP Entra issuer must be the https v2.0 issuer 'https://login.microsoftonline.com/<tenant GUID>/v2.0' "
                f"(set requestedAccessTokenVersion=2 in the API app manifest); got {issuer!r}."
            )
        # hostname is lower-cased, as in the `iss` Entra issues
        return urlunsplit(("https", parts.hostname, f"/{tenant}{_ENTRA_V2_SUFFIX}", "", ""))

    def _check_resource(self) -> None:
        if not self.mcp_resource and not any(_is_http_url(p.audience) for p in self.auth_providers):
            raise ValueError(
                "MCP_RESOURCE must be set to the canonical https URL of the MCP endpoint (e.g. "
                "https://<host>/mcp) when no configured audience is an http(s) URL (e.g. an Entra-only deployment)."
            )
        # The advertised RFC 8707 resource is always <host>/mcp (see base_url), so the resource (and the Auth0
        # audience it defaults to) must have exactly that path -- otherwise it would differ from the token `aud`
        # and every real token would silently 401. Fail loudly instead.
        resource = urlsplit(self.resource_uri)
        if resource.scheme not in {"http", "https"} or not resource.hostname or resource.query or resource.fragment:
            raise ValueError(
                "MCP audience/resource must be an http(s) URL like https://<host>/mcp, without query or fragment; "
                f"got {self.resource_uri!r}."
            )
        if resource.path != "/mcp":
            raise ValueError(
                "MCP audience/resource must be the canonical MCP URI ending in exactly '/mcp' "
                f"(e.g. https://<host>/mcp); got path {resource.path!r}."
            )
        # MCP clients ask Auth0 for a token for the advertised resource, and Auth0 puts its API identifier into
        # `aud`: a resource other than the Auth0 audience would start fine and then 401 every customer token
        if self.mcp_auth0_audience and self.resource_uri != self.mcp_auth0_audience:
            raise ValueError(
                f"MCP_RESOURCE ({self.resource_uri}) must equal MCP_AUTH0_AUDIENCE ({self.mcp_auth0_audience}): "
                "the Auth0 API identifier is the canonical MCP URI. Leave MCP_RESOURCE unset or make them agree."
            )

    @property
    def entra_issuer(self) -> str:
        """``MCP_ENTRA_ISSUER`` or the v2.0 issuer derived from ``MCP_ENTRA_TENANT_ID``"""
        if self.mcp_entra_issuer:
            return self.mcp_entra_issuer  # normalized by _check_entra
        assert self.mcp_entra_tenant_id is not None  # noqa: S101
        return self._issuer_of_tenant(self.mcp_entra_tenant_id)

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
