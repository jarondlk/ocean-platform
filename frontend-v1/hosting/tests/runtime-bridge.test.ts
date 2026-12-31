import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import ts from "typescript";
import * as runtime from "../../src/runtime.ts";
import * as catalogue from "../../src/catalogue-service.ts";
import * as myData from "../../src/my-data.ts";
import * as chatStore from "../../src/chat-store.ts";
import * as presentation from "../../src/presentation.ts";
import { sessionFetcher } from "../lib/session-fetch.ts";

function ready() {
  const permissions = ["chat:use", "data:read", "data:export", "profile:read", "feedback:write"];
  return runtime.parseRuntimeBootstrap({ version: runtime.RUNTIME_VERSION, deployment: "v1",
    identity: { id: "11111111-1111-4111-8111-111111111111", display_name: "Fixture", role: "researcher", account_type: "research", status: "active", permissions },
    permission_revision: "fixture-permissions-1",
    capabilities: Object.fromEntries(runtime.RUNTIME_DESTINATIONS.map(key => [key, {
      status: ["research", "catalogue", "settings", "about"].includes(key) ? "ready" : "unavailable",
      reason: ["research", "catalogue", "settings", "about"].includes(key) ? null : "Not integrated", required_permissions: [...runtime.REQUIRED_PERMISSIONS[key]],
    }])),
  });
}

/** Evaluate the actual component with only React scheduling/visual children isolated.
 * The client factories and request serialization remain the real implementations. */
function render(destination: "research" | "catalogue", fetcher?: runtime.Fetcher) {
  const require = createRequire(import.meta.url); let state = 0;
  const react = require("react");
  const dependencies: Record<string, unknown> = {
    react: { ...react, useMemo: (f: () => unknown) => f(), useCallback: (f: unknown) => f,
      useState: (initial: unknown) => [state++ === 0 ? { status: "ready", bootstrap: ready() } : typeof initial === "function" ? initial() : initial, () => undefined],
      useRef: (value: unknown) => ({ current: value }), useEffect() {} },
    "lucide-react": new Proxy({}, { get: () => () => null }),
    "./application-shell": { ApplicationShell: () => null, ShellDialog: () => null },
    "./shell-panels": { ShellSplitPanels: () => null },
    "./context-catalog": { ContextCatalog: () => null }, "./edna-pages": { ReleaseNotes: () => null },
    "./assistant-chat": { AssistantChat: () => null }, "./home-view": { HomeView: () => null }, "./system-evaluation": { AdminArea: () => null }, "./my-data-page": { MyData: () => null },
    "./runtime": runtime, "./catalogue-service": catalogue, "./my-data": myData, "./presentation": presentation, "./chat-store": chatStore,
  };
  const source = readFileSync(new URL("../../src/runtime-app.tsx", import.meta.url), "utf8");
  const compiled = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  const module = { exports: {} as { RuntimeApp?: (props: unknown) => any } };
  new Function("require", "module", "exports", compiled)((name: string) => Object.hasOwn(dependencies, name) ? dependencies[name] : require(name), module, module.exports);
  const root = module.exports.RuntimeApp!({ initialDestination: destination, fetcher });
  return root.props.children[0].props.children.find(Boolean).props;
}

test("actual RuntimeApp gives the chat and the catalogue the signed-in session transport", async () => {
  const calls: Array<{ path: string; credentials: RequestCredentials | undefined }> = [];
  const fetcher = sessionFetcher((async (path, init) => { calls.push({ path: String(path), credentials: init?.credentials }); return Response.json({}, { status: 503 }); }) as typeof fetch);
  const chat = render("research", fetcher).children.props;
  assert.equal(chat.fetcher, fetcher); assert.equal(typeof chat.onAccessLost, "function");
  await chat.fetcher("/research/assistant/chat", { method: "POST", body: "{}" });
  const standalone = render("catalogue", fetcher);
  await assert.rejects(standalone.client.snapshots({ scope: catalogue.defaultCatalogueScope() }));
  assert.deepEqual(calls.map(row => row.path), ["/research/assistant/chat", "/catalogue/snapshots"]);
  assert(calls.every(row => row.credentials === "same-origin"));
});

test("RuntimeApp callers without host opt-in get no session transport", () => {
  assert.equal(render("research").children.props.fetcher, undefined);
  assert.equal(render("catalogue").client, undefined);
  assert.equal(render("catalogue").mine, undefined);
});
