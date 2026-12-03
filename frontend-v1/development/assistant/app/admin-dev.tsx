"use client";
/** Local administration check: the real admin pages over an in-memory stand-in for the admin API.
 * The evaluation tab reads /evaluation-sample.json from public/ when present (copy a results file there). */
import { useMemo, useState } from "react";
import { AdminArea } from "../../../src/system-evaluation";
import type { Locale } from "../../../src/model";

const day = 86400000, now = Date.now(), iso = (ms: number) => new Date(ms).toISOString();

/** An in-memory stand-in for the admin API (also used by the local shell check). */
export function createAdminStub() {
    const users = [
      { id: "me", email: "operator@example.org", display_name: "Beta operator", role: "admin", account_type: "internal", status: "active", created_at: iso(now - 30 * day), last_login_at: iso(now - 3 * 60000) },
      { id: "u2", email: "researcher@example.org", display_name: "Field researcher", role: "researcher", account_type: "internal", status: "active", created_at: iso(now - 9 * day), last_login_at: iso(now - 2 * day) },
      { id: "u3", email: "old.member@example.org", display_name: null, role: "viewer", account_type: "internal", status: "suspended", created_at: iso(now - 20 * day), last_login_at: null },
    ];
    const invitations = [
      { id: "i1", email: "new.person@example.org", role: "researcher", account_type: "internal", status: "pending", expires_at: iso(now + 10 * day), accepted_at: null, created_at: iso(now - 4 * day) },
      { id: "i2", email: "late@example.org", role: "viewer", account_type: "internal", status: "expired", expires_at: iso(now - 2 * day), accepted_at: null, created_at: iso(now - 16 * day) },
    ];
    const events: any[] = [{ id: "e0", at: iso(now - 4 * day), action: "admin.invitation_created", actor: "operator@example.org", target_type: "invitation", target_id: "i1", email: "new.person@example.org", role: "researcher", changes: null }];
    let n = 100;
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    const log = (action: string, email: string, extra: object = {}) => events.unshift({ id: "e" + ++n, at: new Date().toISOString(), action, actor: "operator@example.org", target_type: null, target_id: null, email, role: null, changes: null, ...extra });
    return async (path: string, init?: RequestInit) => {
      await new Promise((r) => setTimeout(r, 250));
      const body = JSON.parse(String(init?.body ?? "{}"));
      if (path === "/admin/users/list") return json({ users, invitations, self_id: "me" });
      if (path === "/admin/users/activity") return json({ events });
      if (path === "/admin/invitations/create") {
        const email = String(body.email).trim().toLowerCase();
        if (users.some((u) => u.email === email)) return json({ error: { code: "already_member", message: "" } }, 409);
        const found = invitations.find((i) => i.email === email);
        const record = Object.assign(found ?? { id: "i" + ++n, email, account_type: "internal", accepted_at: null, created_at: new Date().toISOString() },
          { role: body.role, status: "pending", expires_at: iso(Date.now() + body.expires_in_days * day) });
        if (!found) invitations.unshift(record as any);
        log("admin.invitation_created", email, { role: body.role });
        return json({ invitation: record });
      }
      if (path === "/admin/invitations/revoke") {
        const record = invitations.find((i) => i.id === body.id)!; record.status = "revoked"; log("admin.invitation_revoked", record.email);
        return json({ invitation: record });
      }
      if (path === "/admin/users/update") {
        const user = users.find((u) => u.id === body.id)!; const changes: any = {};
        for (const field of ["role", "status"] as const) if (body[field] && body[field] !== user[field]) { changes[field] = { from: user[field], to: body[field] }; (user as any)[field] = body[field]; }
        log("admin.user_updated", user.email, { changes });
        return json({ user });
      }
      if (path === "/admin/evaluation/latest") {
        const sample = await fetch("/evaluation-sample.json").catch(() => null);
        return json(sample?.ok ? { available: true, ...(await sample.json()) } : { available: false });
      }
      return json({ error: { code: "route_unavailable", message: "" } }, 404);
    };
}

export function AdminDevelopment() {
  const [locale, setLocale] = useState<Locale>("en");
  const fetcher = useMemo(createAdminStub, []);
  return <div style={{ height: "100vh", overflow: "auto", background: "var(--canvas)" }}>
    <aside style={{ padding: 8, fontSize: 12, borderBottom: "1px solid var(--line)" }}>Local admin check · sample data ·{" "}
      <button onClick={() => setLocale(locale === "en" ? "ja" : "en")}>{locale === "en" ? "日本語" : "English"}</button>{" "}
      <button onClick={() => { const root = document.documentElement; root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"; }}>Theme</button></aside>
    <AdminArea locale={locale} fetcher={fetcher} />
  </div>;
}
