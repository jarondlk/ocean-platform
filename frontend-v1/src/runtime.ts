/** Explicit v1 bootstrap boundary. Research ready enables context UI; execution requires C20. */
export const RUNTIME_VERSION = "ocean-v1-runtime-v1" as const;
export const MODE_VERSION = "ocean-v1-mode-v1" as const;
export const MAX_RUNTIME_BYTES = 64 * 1024;
export const RUNTIME_DESTINATIONS = ["research", "catalogue", "data", "tools", "settings", "administration", "feedback", "about"] as const;
export type RuntimeDestination = typeof RUNTIME_DESTINATIONS[number];
/** "home" is a page of the app, not a server capability. */
export type ShellDestination = RuntimeDestination | "admin" | "home";
export type RuntimeMode = "service" | "synthetic-preview";
export const REQUIRED_PERMISSIONS: Readonly<Record<RuntimeDestination, readonly string[]>> = Object.freeze({
  research: Object.freeze(["chat:use", "data:read"]), catalogue: Object.freeze(["data:read"]), data: Object.freeze(["data:upload"]), tools: Object.freeze(["data:read"]),
  settings: Object.freeze(["profile:read"]), administration: Object.freeze(["users:manage"]),
  feedback: Object.freeze(["feedback:write"]), about: Object.freeze(["profile:read"]),
});
export type RuntimeIdentity = {
  id: string; display_name: string | null; role: "viewer" | "researcher" | "admin";
  account_type: "research" | "commercial" | "internal"; status: "active"; permissions: string[];
};
export type RuntimeCapability = {
  status: "ready" | "unavailable" | "disabled" | "forbidden";
  reason: string | null; required_permissions: string[];
};
export type ResearchRunCapability = { version: "research-runs-v1"; transport: "http-v1" | "unavailable"; submit_enabled: boolean; dispatch_enabled: boolean; synthesis: "unavailable"; reason: string | null };
export type ResearchEvidenceCapability = { version: "research-evidence-v1"; transport: "http-v1" | "unavailable"; synthesis: "http-v1" | "unavailable"; submit_enabled: boolean; reason: string | null };
export type ResearchExperimentsCapability = {
  version: "research-experiments-v1"; proposal_transport: "http-v1" | "unavailable"; approval_enabled: boolean;
  execution_version: "research-experiment-executions-v1"; execution_transport: "http-v1" | "unavailable";
  execution_source: "unavailable" | "synthetic-fixture" | "retained-operator"; start_enabled: false;
  cancel_enabled: boolean; artifacts_enabled: boolean; reason: string | null;
};
export type RuntimeBootstrap = {
  version: typeof RUNTIME_VERSION; deployment: "v1"; identity: RuntimeIdentity;
  permission_revision: string; capabilities: Record<RuntimeDestination, RuntimeCapability>;
  research_runs?: ResearchRunCapability;
  research_evidence?: ResearchEvidenceCapability;
  research_experiments?: ResearchExperimentsCapability;
};
export type RuntimeState = { status: "loading" } | { status: "ready"; bootstrap: RuntimeBootstrap }
  | { status: "unauthorized" | "forbidden" | "unavailable" | "error"; message: string; retryable: boolean };
export type Fetcher = (input: string, init?: RequestInit) => Promise<Response>;
export type RuntimeTransport = { load(signal?: AbortSignal): Promise<RuntimeState> };

/** Minimum gap between background identity checks triggered by focus/visibility. */
export const RUNTIME_REVALIDATE_INTERVAL_MS = 30_000;

/**
 * Decide whether a focus/visibility event should start a background identity
 * check. Never overlap a running check, and do not repeat one too soon.
 */
export function shouldRevalidateRuntime(state: { inFlight: boolean; lastCheckedAt: number | null; now: number }): boolean {
  if (state.inFlight) return false;
  return state.lastCheckedAt === null || state.now - state.lastCheckedAt >= RUNTIME_REVALIDATE_INTERVAL_MS;
}

/**
 * How a background identity check changes what is on screen.
 * - "replace": same account and permissions; update in place, keep screens mounted.
 * - "remount": account or permissions changed; reset protected views.
 * - "clear": access was revoked or the session ended; leave protected views.
 * - "keep": the check itself failed (network/service); keep the current view.
 *   Every data request is still authorized by the server, so a failed check
 *   never grants access; it only avoids blanking the page on a transient error.
 */
export function backgroundRuntimeDecision(current: RuntimeState, next: RuntimeState): "replace" | "remount" | "clear" | "keep" {
  if (next.status === "unauthorized" || next.status === "forbidden") return "clear";
  if (next.status !== "ready") return current.status === "ready" ? "keep" : "replace";
  if (current.status !== "ready") return "remount";
  return current.bootstrap.identity.id === next.bootstrap.identity.id
    && current.bootstrap.permission_revision === next.bootstrap.permission_revision ? "replace" : "remount";
}

export class RuntimeContractError extends Error {
  constructor(message = "The v1 runtime response is invalid") { super(message); this.name = "RuntimeContractError"; }
}
function fail(message?: string): never { throw new RuntimeContractError(message); }
function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    && [Object.prototype, null].includes(Object.getPrototypeOf(value));
}
function exact(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (!record(value) || Object.keys(value).length !== keys.length || keys.some((key) => !Object.hasOwn(value, key))) return fail();
  return value;
}
function boundedText(value: unknown, maximum: number, nullable = false): string | null {
  if (nullable && value === null) return null;
  if (typeof value !== "string" || Array.from(value).length > maximum || (!nullable && !value.trim())) return fail();
  return value;
}
const identifier = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$/;
const permission = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;
function permissions(value: unknown): string[] {
  if (!Array.isArray(value) || value.length > 256 || value.some((v) => typeof v !== "string" || !permission.test(v)) || new Set(value).size !== value.length) return fail();
  return [...value] as string[];
}

/** Validate then copy every accepted field; identity never comes from preferences. */
export function parseRuntimeBootstrap(value: unknown): RuntimeBootstrap {
  const root = exact(value, ["version", "deployment", "identity", "permission_revision", "capabilities", ...["research_runs", "research_evidence", "research_experiments"].filter(key => record(value) && Object.hasOwn(value, key))]);
  if (root.version !== RUNTIME_VERSION || root.deployment !== "v1" || typeof root.permission_revision !== "string" || !identifier.test(root.permission_revision)) return fail();
  const identity = exact(root.identity, ["id", "display_name", "role", "account_type", "status", "permissions"]);
  if (typeof identity.id !== "string" || !/^[a-f\d]{8}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{12}$/i.test(identity.id)
    || !["viewer", "researcher", "admin"].includes(identity.role as string)
    || !["research", "commercial", "internal"].includes(identity.account_type as string)
    || identity.status !== "active") return fail();
  const actualPermissions = permissions(identity.permissions);
  const displayName = boundedText(identity.display_name, 255, true);
  const rawCapabilities = exact(root.capabilities, RUNTIME_DESTINATIONS);
  const capabilities = {} as Record<RuntimeDestination, RuntimeCapability>;
  for (const destination of RUNTIME_DESTINATIONS) {
    const capability = exact(rawCapabilities[destination], ["status", "reason", "required_permissions"]);
    if (!["ready", "unavailable", "disabled", "forbidden"].includes(capability.status as string)) return fail();
    const required = permissions(capability.required_permissions);
    const fixed = REQUIRED_PERMISSIONS[destination];
    if (required.length !== fixed.length || fixed.some((p) => !required.includes(p))) return fail();
    if (capability.status === "ready" && required.some((p) => !actualPermissions.includes(p))) return fail();
    const reason = boundedText(capability.reason, 1000, true);
    if (capability.status !== "ready" && (reason === null || !reason.trim())) return fail();
    capabilities[destination] = { status: capability.status as RuntimeCapability["status"], reason, required_permissions: required };
  }
  let researchRuns: ResearchRunCapability | undefined;
  if (Object.hasOwn(root, "research_runs")) {
    const runs = exact(root.research_runs, ["version", "transport", "submit_enabled", "dispatch_enabled", "synthesis", "reason"]);
    if (runs.version !== "research-runs-v1" || !["http-v1", "unavailable"].includes(runs.transport as string)
      || typeof runs.submit_enabled !== "boolean" || typeof runs.dispatch_enabled !== "boolean" || runs.synthesis !== "unavailable") return fail();
    const reason = boundedText(runs.reason, 1000, true);
    if (runs.transport === "unavailable" && (runs.submit_enabled || runs.dispatch_enabled || !reason?.trim())) return fail();
    if (runs.submit_enabled && !runs.dispatch_enabled) return fail();
    if (runs.transport === "http-v1" && REQUIRED_PERMISSIONS.research.some(p => !actualPermissions.includes(p))) return fail();
    researchRuns = { version: "research-runs-v1", transport: runs.transport as ResearchRunCapability["transport"], submit_enabled: runs.submit_enabled, dispatch_enabled: runs.dispatch_enabled, synthesis: "unavailable", reason };
  }
  let researchEvidence: ResearchEvidenceCapability | undefined;
  if (Object.hasOwn(root, "research_evidence")) {
    const evidence = exact(root.research_evidence, ["version", "transport", "synthesis", "submit_enabled", "reason"]);
    if (evidence.version !== "research-evidence-v1" || !["http-v1", "unavailable"].includes(evidence.transport as string)
      || !["http-v1", "unavailable"].includes(evidence.synthesis as string) || typeof evidence.submit_enabled !== "boolean") return fail();
    const reason = boundedText(evidence.reason, 1000, true);
    if (evidence.transport === "unavailable" && (evidence.synthesis !== "unavailable" || evidence.submit_enabled || !reason?.trim())) return fail();
    if (evidence.submit_enabled && evidence.synthesis !== "http-v1") return fail();
    if (evidence.transport === "http-v1" && REQUIRED_PERMISSIONS.research.some(p => !actualPermissions.includes(p))) return fail();
    researchEvidence = { version: "research-evidence-v1", transport: evidence.transport as ResearchEvidenceCapability["transport"], synthesis: evidence.synthesis as ResearchEvidenceCapability["synthesis"], submit_enabled: evidence.submit_enabled, reason };
  }
  let researchExperiments: ResearchExperimentsCapability | undefined;
  if (Object.hasOwn(root, "research_experiments")) {
    const experiments = exact(root.research_experiments, ["version", "proposal_transport", "approval_enabled", "execution_version", "execution_transport", "execution_source", "start_enabled", "cancel_enabled", "artifacts_enabled", "reason"]);
    if (experiments.version !== "research-experiments-v1" || experiments.execution_version !== "research-experiment-executions-v1"
      || !["http-v1", "unavailable"].includes(experiments.proposal_transport as string) || !["http-v1", "unavailable"].includes(experiments.execution_transport as string)
      || !["unavailable", "synthetic-fixture", "retained-operator"].includes(experiments.execution_source as string) || experiments.start_enabled !== false
      || typeof experiments.approval_enabled !== "boolean" || typeof experiments.cancel_enabled !== "boolean" || typeof experiments.artifacts_enabled !== "boolean") return fail();
    const reason = boundedText(experiments.reason, 1000, true);
    if (experiments.proposal_transport === "unavailable" && (experiments.approval_enabled || experiments.execution_transport !== "unavailable")
      || experiments.execution_transport === "unavailable" && (experiments.execution_source !== "unavailable" || experiments.cancel_enabled || experiments.artifacts_enabled || !reason?.trim())
      || experiments.execution_transport === "http-v1" && (experiments.execution_source === "unavailable" || reason !== null)
      || experiments.proposal_transport === "http-v1" && ["chat:use", "data:read", "data:export"].some(p => !actualPermissions.includes(p))) return fail();
    researchExperiments = { ...experiments, reason } as ResearchExperimentsCapability;
  }
  return {
    version: RUNTIME_VERSION, deployment: "v1", permission_revision: root.permission_revision,
    identity: { id: identity.id, display_name: displayName, role: identity.role as RuntimeIdentity["role"],
      account_type: identity.account_type as RuntimeIdentity["account_type"], status: "active", permissions: actualPermissions },
    capabilities, ...(researchRuns === undefined ? {} : { research_runs: researchRuns }), ...(researchEvidence === undefined ? {} : { research_evidence: researchEvidence }),
    ...(researchExperiments === undefined ? {} : { research_experiments: researchExperiments }),
  };
}

function destinationKey(destination: RuntimeDestination | ShellDestination): RuntimeDestination {
  return destination === "admin" ? "administration" : destination === "home" ? "about" : destination;
}
export function getCapability(bootstrap: RuntimeBootstrap, destination: RuntimeDestination | ShellDestination): RuntimeCapability | undefined {
  return bootstrap.capabilities[destinationKey(destination)];
}
export function routeAccessible(bootstrap: RuntimeBootstrap, destination: RuntimeDestination | ShellDestination): boolean {
  const key = destinationKey(destination), capability = getCapability(bootstrap, key), required = REQUIRED_PERMISSIONS[key];
  return !!required && !!capability && bootstrap.identity.status === "active"
    && capability.status !== "forbidden" && required.every((p) => bootstrap.identity.permissions.includes(p));
}
export const capabilityVisible = routeAccessible;
export function capabilityReady(bootstrap: RuntimeBootstrap, destination: RuntimeDestination | ShellDestination): boolean {
  return routeAccessible(bootstrap, destination) && getCapability(bootstrap, destination)?.status === "ready";
}
const paths: Record<ShellDestination, string> = {
  research: "/?view=research", catalogue: "/?view=catalogue", data: "/?view=data", tools: "/?view=tools", settings: "/?view=settings",
  administration: "/admin", admin: "/admin", feedback: "/feedback", about: "/about", home: "/",
};
export function destinationPath(destination: RuntimeDestination | ShellDestination): string {
  return paths[destination === "administration" ? "admin" : destination];
}
export function destinationFromPath(pathname: string, fallback: ShellDestination = "research"): ShellDestination {
  const path = pathname.length > 1 ? pathname.replace(/\/$/, "") : pathname;
  return (["administration", "feedback", "about"] as const).find((key) => paths[key] === path) ?? fallback;
}
export function destinationFromLocation(pathname: string, search: string, fallback: ShellDestination = "research"): ShellDestination {
  if (pathname !== "/") return destinationFromPath(pathname, fallback);
  const view = new URLSearchParams(search).get("view");
  return ["research", "catalogue", "data", "tools", "settings"].includes(view ?? "") ? view as ShellDestination : fallback;
}

/** JSON.parse validates syntax; this bounded second pass rejects duplicate keys. */
function uniqueJson(text: string): unknown {
  const value: unknown = JSON.parse(text);
  let offset = 0;
  const space = () => { while (/\s/.test(text[offset] ?? "") && offset < text.length) offset++; };
  function string(): string {
    const start = offset++;
    while (offset < text.length) {
      if (text[offset] === "\\") { offset += 2; continue; }
      if (text[offset++] === '"') return JSON.parse(text.slice(start, offset)) as string;
    }
    return fail();
  }
  function scan(depth: number): void {
    if (depth > 16) return fail();
    space(); const token = text[offset];
    if (token === "{") {
      offset++; space(); const keys = new Set<string>();
      if (text[offset] === "}") { offset++; return; }
      while (offset < text.length) {
        space(); const key = string();
        if (keys.has(key)) return fail("Duplicate v1 runtime JSON key");
        keys.add(key); space(); offset++; scan(depth + 1); space();
        if (text[offset++] === "}") return;
      }
    } else if (token === "[") {
      offset++; space(); if (text[offset] === "]") { offset++; return; }
      while (offset < text.length) { scan(depth + 1); space(); if (text[offset++] === "]") return; }
    } else if (token === '"') { string(); }
    else { while (offset < text.length && !/[\s,}\]]/.test(text[offset])) offset++; }
  }
  scan(0); return value;
}

async function boundedJson(response: Response, maximum: number): Promise<unknown> {
  const length = response.headers.get("content-length");
  if (length !== null && (!/^\d+$/.test(length) || Number(length) > maximum)) { await discardBody(response); return fail(); }
  if (!response.body) return fail();
  const reader = response.body.getReader(), chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maximum) { await reader.cancel(); return fail("The v1 runtime response exceeds its byte limit"); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const bytes = new Uint8Array(total); let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  try { return uniqueJson(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { return fail("The v1 runtime response is not unambiguous UTF-8 JSON"); }
}

async function discardBody(response: Response): Promise<void> {
  try { await response.body?.cancel(); } catch { /* The status still remains authoritative. */ }
}

const failure = (status: "unauthorized" | "forbidden" | "unavailable" | "error"): RuntimeState => ({
  status, retryable: true, message: status === "unauthorized" ? "Sign in through the v1 identity service."
    : status === "forbidden" ? "The current account cannot access this workspace."
    : status === "unavailable" ? "The v1 service is unavailable." : "The v1 service could not be reached. Retry to continue.",
});
export function createRuntimeTransport(options: { fetcher?: Fetcher; tokenProvider?: () => string | undefined | Promise<string | undefined> } = {}): RuntimeTransport {
  const fetcher: Fetcher = options.fetcher ?? ((input, init) => fetch(input, init));
  return {
    async load(signal) {
      try {
        const token = await options.tokenProvider?.();
        if (signal?.aborted) throw new DOMException("The runtime request was cancelled", "AbortError");
        if (token !== undefined && (typeof token !== "string" || !token || token.length > 8192 || /\s/.test(token))) return failure("unauthorized");
        const response = await fetcher("/v1/runtime", {
          method: "GET", credentials: "omit", cache: "no-store", redirect: "error", signal,
          headers: { Accept: "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
        });
        if (signal?.aborted) { await discardBody(response); throw new DOMException("The runtime request was cancelled", "AbortError"); }
        if (!response.ok) await discardBody(response);
        if (response.status === 401) return failure("unauthorized");
        if (response.status === 403) return failure("forbidden");
        if ([404, 409, 410, 501, 503].includes(response.status)) return failure("unavailable");
        if (!response.ok) return failure("error");
        const bootstrap = parseRuntimeBootstrap(await boundedJson(response, MAX_RUNTIME_BYTES));
        if (signal?.aborted) throw new DOMException("The runtime request was cancelled", "AbortError");
        return { status: "ready", bootstrap };
      } catch (error) {
        if (signal?.aborted) throw error;
        return failure(error instanceof RuntimeContractError || error instanceof SyntaxError ? "unavailable" : "error");
      }
    },
  };
}

export function isLoopbackHostname(hostname: string): boolean {
  return ["localhost", "127.0.0.1", "[::1]", "::1"].includes(hostname.toLowerCase());
}
export function parseRuntimeMode(value: unknown, context: { hostname: string; trustedServerSelection: boolean }): RuntimeMode {
  const mode = exact(value, ["version", "mode"]);
  if (mode.version !== MODE_VERSION || !["service", "synthetic-preview"].includes(mode.mode as string)) return fail();
  if (mode.mode === "synthetic-preview" && (!isLoopbackHostname(context.hostname) || context.trustedServerSelection !== true)) return fail("Synthetic preview requires explicit loopback server selection");
  return mode.mode as RuntimeMode;
}
export async function loadRuntimeMode(options: { fetcher?: Fetcher; hostname: string; signal?: AbortSignal }): Promise<RuntimeMode> {
  const fetcher: Fetcher = options.fetcher ?? ((input, init) => fetch(input, init));
  const response = await fetcher("/_ocean/runtime-mode", {
    method: "GET", credentials: "omit", cache: "no-store", redirect: "error", signal: options.signal,
    headers: { Accept: "application/json" },
  });
  if (options.signal?.aborted) { await discardBody(response); throw new DOMException("The runtime mode request was cancelled", "AbortError"); }
  if (!response.ok) await discardBody(response);
  if (response.status === 404) return "service";
  if (!response.ok) return fail("The v1 runtime mode is unavailable");
  return parseRuntimeMode(await boundedJson(response, 2048), { hostname: options.hostname, trustedServerSelection: true });
}
