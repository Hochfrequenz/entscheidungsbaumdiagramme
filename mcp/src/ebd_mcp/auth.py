"""
OAuth 2.1 resource-server auth for ``/mcp`` with several trusted issuers (Auth0 for customers, Microsoft Entra ID
for colleagues), like ``Hochfrequenz/ahb-tabellen`` (``src/server/mcp/auth.ts``).

A token is dispatched to the verifier of its (unverified) ``iss`` claim; that verifier then checks everything:
signature via the issuer's JWKS, ``iss``, ``aud``, ``exp``/``nbf``. A token without ``exp`` is rejected (FastMCP's
:class:`JWTVerifier` alone would accept it; Auth0 and Entra always set it). Reading ``iss`` before the signature check
is safe because it only picks the verifier. An unknown issuer or a failed check gives ``None``, which FastMCP answers
with 401 ``invalid_token`` and the RFC 9728 ``WWW-Authenticate`` pointer.

No scope (``scp``) is required, neither for Auth0 nor for Entra (like ``ahb-tabellen``): issuer and audience bind a
token to the tenant and this API, and the tools only read BDEW data. To limit Entra access to assigned users and
apps, enable "assignment required" on the API's enterprise application.

Why not FastMCP's ``MultiAuth``: it tries every verifier in turn, so each token would be checked against (and fetch
the JWKS of) every issuer, and its metadata lists only the authorization servers of its ``server``. Dispatching on
``iss`` checks a token exactly once, against its own issuer.
"""

import base64
import binascii
import json
import logging

from fastmcp.server.auth import AccessToken, AuthProvider, JWTVerifier, RemoteAuthProvider, TokenVerifier
from pydantic import AnyHttpUrl

from ebd_mcp.settings import AuthProviderConfig, McpSettings

_logger = logging.getLogger(__name__)


def unverified_issuer(token: str) -> str | None:
    """
    The ``iss`` claim of a JWT, decoded WITHOUT verifying it -- only to pick the verifier.

    ``None`` if the token is no well-formed JWT or has no string ``iss``.
    """
    parts = token.split(".")
    if len(parts) != 3:  # noqa: PLR2004 -- header.payload.signature
        return None
    payload = parts[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (binascii.Error, ValueError):  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        return None
    issuer = claims.get("iss") if isinstance(claims, dict) else None
    return issuer if isinstance(issuer, str) else None


_MAX_LOGGED_ISSUER = 100  # the issuer comes from the client: log only a bounded prefix


class MultiIssuerVerifier(TokenVerifier):
    """
    Verifies a bearer JWT with the :class:`JWTVerifier` of its issuer; tokens of other issuers, and tokens without
    ``exp``, are rejected.
    """

    def __init__(self, verifiers: dict[str, TokenVerifier]) -> None:
        super().__init__()
        self.verifiers = verifiers

    async def verify_token(self, token: str) -> AccessToken | None:
        issuer = unverified_issuer(token)
        verifier = self.verifiers.get(issuer) if issuer is not None else None
        if verifier is None:
            shown = (
                issuer if issuer is None or len(issuer) <= _MAX_LOGGED_ISSUER else issuer[:_MAX_LOGGED_ISSUER] + "..."
            )
            _logger.debug("Bearer token rejected: unknown issuer %r", shown)
            return None
        access_token = await verifier.verify_token(token)
        if access_token is not None and access_token.expires_at is None:
            _logger.info("Bearer token rejected: no exp claim (issuer %s)", issuer)
            return None
        return access_token


def _jwt_verifier(provider: AuthProviderConfig) -> JWTVerifier:
    return JWTVerifier(jwks_uri=provider.jwks_uri, issuer=provider.issuer, audience=provider.audience)


def build_auth(settings: McpSettings) -> AuthProvider | None:
    """
    The OAuth 2.1 resource-server auth provider, or ``None`` when auth is off (``MCP_AUTH_DISABLED=true``).

    The RFC 9728 metadata lists every configured issuer as an authorization server, Auth0 first.
    """
    if not settings.auth_enabled:
        _logger.warning("MCP auth is DISABLED (MCP_AUTH_DISABLED=true) -- do not do this in prod")
        return None
    providers = settings.auth_providers
    verifier = MultiIssuerVerifier({p.issuer: _jwt_verifier(p) for p in providers})
    _logger.info("MCP auth accepts tokens of %s", ", ".join(f"{p.kind} ({p.issuer})" for p in providers))
    return RemoteAuthProvider(
        token_verifier=verifier,
        authorization_servers=[AnyHttpUrl(p.issuer) for p in providers],
        # host root so the PRM lands at <root>/.well-known/oauth-protected-resource/mcp
        base_url=settings.base_url,
    )
