import { redirect } from "next/navigation";
import { auth, signOut } from "../lib/auth";
import { HostRuntime } from "./host-runtime";
import type { ShellDestination } from "../../src/runtime";

async function signOutAction() {
  "use server";
  await signOut({ redirectTo: "/login" });
}

export async function HostPage({ destination = "home" }: { destination?: ShellDestination }) {
  const session = await auth();
  // With an account that can't be checked just now, the page loads and says OCEAN is unavailable: /v1/runtime answers 503.
  if (!session) redirect("/login");
  return <HostRuntime destination={destination} signOutAction={signOutAction} />;
}
