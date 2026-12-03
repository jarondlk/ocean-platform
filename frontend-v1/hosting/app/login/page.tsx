import { signIn } from "../../lib/auth";
import { AuthError } from "next-auth";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { landingLanguage, signInProblem } from "../../lib/landing";
import { Landing } from "./landing";
export const dynamic = "force-dynamic";

export default async function Login({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  const lang = landingLanguage(query.lang, (await headers()).get("accept-language"));
  return <Landing lang={lang} problem={signInProblem(query.error)} action={async () => { "use server";
    try { await signIn("google", { redirectTo: "/" }); }
    // No captured values here: the form stays a plain (unbound) server action. The language comes back from the browser.
    catch (error) { if (error instanceof AuthError) redirect("/login?error=Configuration"); throw error; }
  }} />;
}
