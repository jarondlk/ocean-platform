/** Choices the public sign-in page makes from its address and the browser. */
export type SignInProblem = "denied" | "failed" | "unavailable" | null;

const ERRORS = { denied: "AccessDenied", unavailable: "Unavailable", failed: "Configuration" } as const;
/** The message for the ?error= value from Auth.js or auth-config.ts. The value itself is never shown. */
export function signInProblem(error: unknown): SignInProblem {
  if (typeof error !== "string" || !error) return null;
  return error === ERRORS.denied ? "denied" : error === ERRORS.unavailable ? "unavailable" : "failed";
}

/** The same page in the other language, keeping its message. */
export const languageUrl = (lang: "en" | "ja", problem: SignInProblem) => `/login?lang=${lang}${problem ? `&error=${ERRORS[problem]}` : ""}`;

/** ?lang= wins; otherwise the browser's first language chooses between Japanese and English. */
export function landingLanguage(param: unknown, acceptLanguage: string | null): "en" | "ja" {
  if (param === "ja" || param === "en") return param;
  return /^\s*ja\b/i.test(acceptLanguage ?? "") ? "ja" : "en";
}
