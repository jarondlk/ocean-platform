/** The same response, not cacheable. Auth.js answers sign-in errors with Response.redirect,
 * whose headers are immutable, so the headers are copied rather than changed in place. */
export function noStore(response: Response): Response {
  const headers = new Headers(response.headers);
  headers.set("Cache-Control", "no-store");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}
