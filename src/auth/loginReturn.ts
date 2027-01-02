/**
 * Whether a query string is a return from the login provider: `state` together with `code` (success)
 * or `error`, each with a value (as `hasAuthParams` in Auth0's React SDK). Anything else, such as
 * `?postcode=1`, is an ordinary URL.
 */
export function isLoginReturn(search: string): boolean {
  const params = new URLSearchParams(search);
  return Boolean(
    params.get("state") && (params.get("code") || params.get("error")),
  );
}
