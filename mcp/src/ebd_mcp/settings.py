"""
Configuration of the read-only EBD MCP server.

The auth part is a copy of ``Hochfrequenz/ahbicht-functions`` (``app.mcp_server.settings``) so that
cross-repo ops stay uniform. The MCP endpoint is an OAuth 2.1 **resource server**: it *validates*
Auth0-issued bearer JWTs and advertises the tenant as its authorization server via RFC 9728 metadata.
It does **not** run the OAuth flow itself -- MCP clients identify themselves via a Client ID Metadata
Document (CIMD; DCR is disabled on the tenant) and do PKCE against the Auth0 tenant.

Env vars (no prefix; each field name IS its environment variable, case-insensitive):
  * ``MCP_AUTH0_ISSUER_BASE_URL``  e.g. ``https://auth.hochfrequenz.de/``
  * ``MCP_AUTH0_AUDIENCE``         the Auth0 API identifier == canonical MCP URI,
                                   e.g. ``https://ebd.hochfrequenz.app/mcp``
  * ``MCP_RESOURCE``               RFC 9728 resource value; defaults to the audience
  * ``MCP_ENABLE``                 set false to serve only ``/healthz`` (no ``/mcp``)
  * ``EBD_DATA_DIR``               directory of the machine-readable EBD data (one directory per format version,
                                   ``FVxxxx/E_xxxx.json``); defaults to ``/app/data`` (the image layout)
  * ``MCP_AUTH_DISABLED``          set true to run ``/mcp`` WITHOUT authentication (local development only)

Auth is mandatory unless explicitly switched off: set BOTH issuer and audience to enable it, or
``MCP_AUTH_DISABLED=true`` to run ``/mcp`` unauthenticated (local dev). Neither of the two raises, as does
setting exactly one issuer/audience variable (a partial config almost certainly means a misconfigured
deployment) or combining a complete auth config with ``MCP_AUTH_DISABLED=true`` (contradictory).

Deliberate deviation from ``ahbicht-functions``, where a missing auth config silently disables auth: here a
forgotten env var must not expose the endpoint, so "auth off" needs an explicit opt-in.

``ebd_data_dir`` lives in the same settings class (one env-driven object per process); it does not
interact with the auth validation.
"""

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class McpSettings(BaseSettings):
    """env-driven settings for the EBD MCP server; the tenant choice is just config"""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # feature toggle: set MCP_ENABLE=false to skip serving /mcp without code changes
    mcp_enable: bool = True

    # Auth0 resource-server config (all optional; validated as a pair below)
    mcp_auth0_issuer_base_url: str | None = None
    mcp_auth0_audience: str | None = None
    mcp_resource: str | None = None  # defaults to the audience

    # explicit opt-out of auth (local development); without it a missing auth config is a startup error
    mcp_auth_disabled: bool = False

    # where the machine-readable EBD data lives (EBD_DATA_DIR)
    ebd_data_dir: Path = Path("/app/data")

    @model_validator(mode="after")
    def _check_auth_pair(self) -> "McpSettings":
        """both issuer+audience, or explicitly disabled -- anything else must fail loudly"""
        configured = bool(self.mcp_auth0_issuer_base_url) and bool(self.mcp_auth0_audience)
        if configured and self.mcp_auth_disabled:
            raise ValueError(
                "MCP auth is configured (MCP_AUTH0_ISSUER_BASE_URL and MCP_AUTH0_AUDIENCE) but MCP_AUTH_DISABLED=true "
                "is set as well: remove one of them."
            )
        if bool(self.mcp_auth0_issuer_base_url) != bool(self.mcp_auth0_audience):
            raise ValueError(
                "MCP auth is partially configured: set BOTH MCP_AUTH0_ISSUER_BASE_URL and "
                "MCP_AUTH0_AUDIENCE (or MCP_AUTH_DISABLED=true to run /mcp unauthenticated)."
            )
        if not configured and not self.mcp_auth_disabled:
            raise ValueError(
                "MCP auth is not configured: set MCP_AUTH0_ISSUER_BASE_URL and MCP_AUTH0_AUDIENCE, "
                "or MCP_AUTH_DISABLED=true for local development."
            )
        if self.mcp_auth0_audience:
            # The advertised RFC 8707 resource is always <host>/mcp (see base_url), so the
            # audience/resource must have exactly that path -- otherwise it would differ from
            # the token `aud` and every real token would silently 401. Fail loudly instead.
            resource = self.mcp_resource or self.mcp_auth0_audience
            if urlsplit(resource).path != "/mcp":
                raise ValueError(
                    "MCP audience/resource must be the canonical MCP URI ending in exactly '/mcp' "
                    f"(e.g. https://<host>/mcp); got path {urlsplit(resource).path!r}."
                )
        return self

    @property
    def auth_enabled(self) -> bool:
        """True only when the Auth0 issuer+audience pair is present"""
        return bool(self.mcp_auth0_issuer_base_url and self.mcp_auth0_audience)

    @property
    def issuer(self) -> str:
        """normalised issuer with a single trailing slash (Auth0's ``iss`` form)"""
        assert self.mcp_auth0_issuer_base_url is not None  # noqa: S101
        return self.mcp_auth0_issuer_base_url.rstrip("/") + "/"

    @property
    def jwks_uri(self) -> str:
        """Auth0 JWKS endpoint derived from the issuer (RS256 signature validation)"""
        return self.issuer + ".well-known/jwks.json"

    @property
    def resource_uri(self) -> str:
        """RFC 9728 resource == canonical MCP URI (defaults to the audience)"""
        assert self.mcp_auth0_audience is not None  # noqa: S101
        return self.mcp_resource or self.mcp_auth0_audience

    @property
    def base_url(self) -> str:
        """
        Host root of the resource URI (scheme + host, no path).

        RemoteAuthProvider serves the PRM at ``<base_url>/.well-known/oauth-protected-resource<path>``
        and reports ``resource = <base_url> + http_app_path("/mcp")``. Passing the host
        root here keeps that equal to ``resource_uri`` when the audience is ``https://<host>/mcp``.
        """
        parts = urlsplit(self.resource_uri)
        return urlunsplit((parts.scheme, parts.netloc, "", "", ""))
