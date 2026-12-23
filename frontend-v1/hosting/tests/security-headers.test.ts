import assert from "node:assert/strict";
import test from "node:test";
// @ts-expect-error -- the Next config is plain JavaScript without type declarations.
import config from "../next.config.mjs";

test("every path tells browsers to use HTTPS, for this host only", async () => {
  const rules = await config.headers();
  assert.equal(rules.length, 1); assert.equal(rules[0].source, "/:path*");
  const value = rules[0].headers.find((h: { key: string }) => h.key === "Strict-Transport-Security")?.value;
  assert.equal(value, "max-age=86400");
  // legacy.oceaninfobio.com is a separate service and preload lists are hard to leave.
  assert.doesNotMatch(value!, /includeSubDomains|preload/i);
});
