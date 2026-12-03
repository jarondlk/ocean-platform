"use client";
/** Local check of the public sign-in page (the button does nothing here). Try ?lang=ja and ?error=AccessDenied. */
import { useEffect, useState } from "react";
import { Landing } from "../../../../hosting/app/login/landing";
import { landingLanguage, signInProblem, type SignInProblem } from "../../../../hosting/lib/landing";

export default function LoginDevelopmentPage() {
  const [page, setPage] = useState<{ lang: "en" | "ja"; problem: SignInProblem } | null>(null);
  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    setPage({ lang: landingLanguage(query.get("lang"), navigator.language), problem: signInProblem(query.get("error")) });
  }, []);
  return page && <Landing lang={page.lang} problem={page.problem} action={async () => undefined} />;
}
