import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import test from "node:test";

const ADAPTER = fileURLToPath(new URL("../../../deploy/gcp/beta/serving-frontend/forwarded-adapter.cjs", import.meta.url));
const loads = (service: string, origin: string) => spawnSync(process.execPath, ["--require", ADAPTER, "-e", ""], {
  env: { NODE_ENV: "production", PATH: process.env.PATH, K_SERVICE: service, DEPLOYMENT_ENV: "production", AUTH_MODE: "required", V1_PUBLIC_ORIGIN: origin },
}).status === 0;

test("each Cloud Run service starts only at its own addresses", () => {
  assert(loads("ocean-v1-beta-serving", "https://oceaninfobio.com"));
  assert(loads("ocean-v1-beta-serving", "https://beta.oceaninfobio.com"));
  assert(loads("ocean-v1-dev-serving", "https://dev.oceaninfobio.com"));
  assert.equal(loads("ocean-v1-beta-serving", "https://dev.oceaninfobio.com"), false);
  assert.equal(loads("ocean-v1-dev-serving", "https://oceaninfobio.com"), false);
  assert.equal(loads("toString", "https://oceaninfobio.com"), false);
  assert.equal(loads("other-service", "https://dev.oceaninfobio.com"), false);
});
