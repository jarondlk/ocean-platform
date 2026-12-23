"use client";
/** Local check of the whole signed-in app: the real shell over a fixed admin test identity.
 * Chats and source records go to assistant/dev_server.py; the catalogue summary comes from the
 * captured fixture (see catalogue-dev.tsx); admin routes use the in-memory stand-in.
 * Add &state=unauthorized|forbidden|unavailable|error|loading to see the boundary states,
 * and &catalogue=fail for a failed catalogue overview. */
import { useEffect, useMemo, useState } from "react";
import { RuntimeApp } from "../../../src/runtime-app";
import { REQUIRED_PERMISSIONS, RUNTIME_DESTINATIONS, RUNTIME_VERSION, type RuntimeState, type RuntimeTransport, type ShellDestination } from "../../../src/runtime";
import { createAdminStub } from "./admin-dev";
import "../../../src/catalogue-browser.css";

const permissions = ["chat:use", "data:read", "data:upload", "profile:read", "feedback:write", "users:manage"];
const pending = new Set(["tools", "feedback"]);
const bootstrap = {
  version: RUNTIME_VERSION, deployment: "v1" as const,
  identity: { id: "00000000-0000-0000-0000-000000000001", display_name: "Local test user", role: "admin" as const, account_type: "internal" as const, status: "active" as const, permissions },
  permission_revision: "local-1",
  capabilities: Object.fromEntries(RUNTIME_DESTINATIONS.map((key) => [key, pending.has(key)
    ? { status: "unavailable", reason: "component_pending", required_permissions: [...REQUIRED_PERMISSIONS[key]] }
    : { status: "ready", reason: null, required_permissions: [...REQUIRED_PERMISSIONS[key]] }])),
};

export function ShellDevelopment({ initialDestination = "home" }: { initialDestination?: ShellDestination }) {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const { transport, fetcher } = useMemo(() => {
    if (typeof window === "undefined") return {} as never;
    const state = new URLSearchParams(window.location.search).get("state");
    const transport: RuntimeTransport = { load: async () => {
      if (state === "loading") return new Promise<RuntimeState>(() => undefined);
      if (state && ["unauthorized", "forbidden", "unavailable", "error"].includes(state)) return { status: state as "error", message: "", retryable: true };
      return { status: "ready", bootstrap: structuredClone(bootstrap) as never };
    } };
    const admin = createAdminStub();
    // &catalogue=fail makes the first catalogue summary request fail, to check the error state and its retry.
    let failures = new URLSearchParams(window.location.search).get("catalogue") === "fail" ? 1 : 0;
    const fetcher = async (path: string, init?: RequestInit) => {
      if (path.startsWith("/admin/")) return admin(path, init);
      if (path === "/catalogue/summary" && failures-- > 0) return new Response("", { status: 503 });
      if (path === "/catalogue/summary") {
        const stored = localStorage.getItem("ocean-catalogue-fixture");
        return stored ? new Response(stored, { headers: { "Content-Type": "application/json" } }) : fetch("/catalogue-summary.json", { signal: init?.signal });
      }
      return fetch(path, init);
    };
    return { transport, fetcher };
  }, []);
  if (!mounted) return null;
  return <RuntimeApp initialDestination={initialDestination} transport={transport} fetcher={fetcher} signOutAction={async () => { window.location.href = "/login"; }} />;
}
