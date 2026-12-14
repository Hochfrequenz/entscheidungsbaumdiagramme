#!/usr/bin/env bash
# Verify the /mcp endpoint of an ebd-mcp deployment.
#
# Checks (mirroring Hochfrequenz/fristenkalender-functions' verify-mcp):
#   1. the MCP endpoint answers an MCP `initialize` request at /mcp
#   2. when auth is ON: RFC 9728 Protected Resource Metadata is public at
#      /.well-known/oauth-protected-resource/mcp and lists the authorization
#      servers: the Hochfrequenz Auth0 tenant and, with EXPECT_ENTRA=1, Microsoft
#      Entra ID (login.microsoftonline.com)
#   3. when auth is ON: an unauthenticated call is rejected with 401 +
#      WWW-Authenticate carrying the resource_metadata pointer
#
# Usage:
#   scripts/verify-mcp.sh <base-url>
#   scripts/verify-mcp.sh https://ebd-stage.hochfrequenz.app
#   EXPECT_AUTH=1 scripts/verify-mcp.sh https://ebd.hochfrequenz.app   # fail if auth is off
#   EXPECT_ENTRA=1 scripts/verify-mcp.sh https://ebd.hochfrequenz.app  # fail if Entra is not advertised (implies EXPECT_AUTH=1)
#   EXPECT_AUTH0=0 EXPECT_ENTRA=1 scripts/verify-mcp.sh <url>           # Entra-only deployment
#
# Exit code is non-zero if any expected check fails.

set -euo pipefail

BASE="${1:-}"
if [[ -z "$BASE" ]]; then
  echo "usage: $0 <base-url>" >&2
  exit 2
fi
BASE="${BASE%/}" # strip trailing slash
EXPECT_AUTH="${EXPECT_AUTH:-0}"
EXPECT_AUTH0="${EXPECT_AUTH0:-1}"
EXPECT_ENTRA="${EXPECT_ENTRA:-0}"
# Entra can only be advertised with auth on, so expecting Entra means expecting auth
if [[ "$EXPECT_ENTRA" == "1" ]]; then
  EXPECT_AUTH=1
fi

fail=0
note() { printf '  %s\n' "$1"; }
ok() { printf '\033[32mPASS\033[0m %s\n' "$1"; }
bad() {
  printf '\033[31mFAIL\033[0m %s\n' "$1"
  fail=1
}

echo "== verifying MCP at ${BASE}/mcp =="

# 1. unauthenticated POST /mcp with an MCP `initialize` request
#    (a bare tools/list without an initialized session is rejected with 400 when auth is off)
initialize='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"verify-mcp","version":"1.0"}}}'
resp="$(curl -si -X POST "${BASE}/mcp" \
  -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' \
  -d "$initialize" || true)"
status="$(printf '%s' "$resp" | sed -n '1s/.* \([0-9]\{3\}\).*/\1/p')"
www_auth="$(printf '%s' "$resp" | grep -i '^www-authenticate:' || true)"

case "$status" in
  401)
    ok "POST /mcp -> 401 (auth is ON)"
    if printf '%s' "$www_auth" | grep -qi 'resource_metadata='; then
      ok "WWW-Authenticate carries a resource_metadata pointer"
    else
      bad "401 without a WWW-Authenticate: Bearer resource_metadata=... header"
      note "got: ${www_auth:-<none>}"
    fi
    # 2. Protected Resource Metadata must be public and list the expected authorization servers
    prm="$(curl -s "${BASE}/.well-known/oauth-protected-resource/mcp" || true)"
    if printf '%s' "$prm" | grep -q '"authorization_servers"'; then
      ok "RFC 9728 metadata is served"
      note "$prm"
      if printf '%s' "$prm" | grep -q 'auth\.hochfrequenz\.de'; then
        ok "authorization servers include the Hochfrequenz Auth0 tenant"
      elif [[ "$EXPECT_AUTH0" == "1" ]]; then
        bad "metadata does not point at auth.hochfrequenz.de -- wrong/misconfigured tenant?"
      else
        note "no Auth0 authorization server (EXPECT_AUTH0=0)"
      fi
      if printf '%s' "$prm" | grep -q 'login\.microsoftonline\.com/[^"]*/v2\.0'; then
        ok "authorization servers include Microsoft Entra ID"
      elif [[ "$EXPECT_ENTRA" == "1" ]]; then
        bad "metadata does not list a login.microsoftonline.com/<tenant>/v2.0 issuer, but EXPECT_ENTRA=1"
      else
        note "no Microsoft Entra ID authorization server (colleague SSO not configured)"
      fi
    else
      bad "no RFC 9728 metadata at /.well-known/oauth-protected-resource/mcp"
      note "got: ${prm:-<none>}"
    fi
    ;;
  200)
    ok "POST /mcp initialize -> 200 (endpoint is live)"
    if [[ "$EXPECT_AUTH" == "1" ]]; then
      bad "auth is DISABLED (MCP_AUTH_DISABLED=true), but EXPECT_AUTH=1 (or EXPECT_ENTRA=1)"
    else
      note "auth appears DISABLED (MCP_AUTH_DISABLED=true) -- fine for local/dev, NOT for prod"
    fi
    ;;
  "")
    bad "no HTTP status from ${BASE}/mcp -- is the app deployed and up?"
    ;;
  *)
    bad "POST /mcp -> unexpected status ${status}"
    note "$(printf '%s' "$resp" | head -1)"
    ;;
esac

echo
if [[ "$fail" -eq 0 ]]; then
  echo "all checks passed"
else
  echo "some checks failed" >&2
fi
exit "$fail"
