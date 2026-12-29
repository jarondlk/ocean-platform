import assert from "node:assert/strict";
import test from "node:test";
import { landingLanguage, languageUrl, signInProblem } from "../lib/landing.ts";

test("a refused account gets its own message; other sign-in errors a general one; the value is never echoed", () => {
  assert.equal(signInProblem("AccessDenied"), "denied");
  assert.equal(signInProblem("Unavailable"), "unavailable");
  for (const value of ["Configuration", "Verification", "OAuthCallbackError", "<script>"]) assert.equal(signInProblem(value), "failed");
  for (const value of [undefined, "", ["AccessDenied"]]) assert.equal(signInProblem(value), null);
});

test("changing the language keeps the message", () => {
  assert.equal(languageUrl("ja", null), "/login?lang=ja");
  for (const problem of ["denied", "failed", "unavailable"] as const) {
    assert.equal(signInProblem(new URL(languageUrl("en", problem), "https://x.invalid").searchParams.get("error")), problem);
  }
});

test("the page language follows ?lang=, then the browser's first language", () => {
  assert.equal(landingLanguage("ja", "en-US"), "ja");
  assert.equal(landingLanguage("en", "ja-JP,ja;q=0.9"), "en");
  assert.equal(landingLanguage(undefined, "ja-JP,ja;q=0.9,en;q=0.8"), "ja");
  assert.equal(landingLanguage(undefined, "en-GB,ja;q=0.5"), "en");
  assert.equal(landingLanguage("fr", null), "en");
});
