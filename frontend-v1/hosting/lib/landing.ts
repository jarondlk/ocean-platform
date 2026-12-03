/** Choices the public sign-in page makes from its address and the browser. */
export type SignInProblem = "denied" | "failed" | null;

/** The message for Auth.js's ?error= value. Only "AccessDenied" is told apart; the value itself is never shown. */
export function signInProblem(error: unknown): SignInProblem {
  if (typeof error !== "string" || !error) return null;
  return error === "AccessDenied" ? "denied" : "failed";
}

/** ?lang= wins; otherwise the browser's first language chooses between Japanese and English. */
export function landingLanguage(param: unknown, acceptLanguage: string | null): "en" | "ja" {
  if (param === "ja" || param === "en") return param;
  return /^\s*ja\b/i.test(acceptLanguage ?? "") ? "ja" : "en";
}
