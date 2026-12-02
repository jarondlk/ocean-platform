import "server-only";
import { auth } from "./auth";
import { proxyAssistant, proxyRequest } from "./proxy";
import { hostSettings } from "./settings";

export async function hostProxy(request: Request) {
  try { return await proxyRequest(request, hostSettings(process.env), () => auth()); }
  catch { return Response.json({ error: { code: "host_unavailable", message: "The v1 host is unavailable" } }, { status: 503, headers: { "Cache-Control": "no-store" } }); }
}

export async function hostAssistantProxy(request: Request) {
  try { return await proxyAssistant(request, hostSettings(process.env), () => auth()); }
  catch { return Response.json({ error: { code: "host_unavailable", message: "The v1 host is unavailable" } }, { status: 503, headers: { "Cache-Control": "no-store" } }); }
}
