/** People administration for the v1 beta: the API client and the pure helpers behind the admin page. */
import type { Fetcher } from "./runtime";
import type { Locale } from "./model";
import { fileSize } from "./my-data.ts";

export type Role = "viewer" | "researcher" | "admin";
export type AccountType = "research" | "commercial" | "internal";
export type Person = { id: string; email: string; display_name: string | null; role: Role; account_type: AccountType; status: "active" | "suspended"; created_at: string | null; last_login_at: string | null; own_data?: { datasets: number; bytes: number } };
export type InvitationStatus = "pending" | "accepted" | "revoked" | "expired";
export type Invitation = { id: string; email: string; role: Role; account_type: AccountType; status: InvitationStatus; expires_at: string | null; accepted_at: string | null; created_at: string | null };
export type People = { users: Person[]; invitations: Invitation[]; self_id: string };
export type ActivityEvent = { id: string; at: string | null; action: string; actor: string | null; target_type: string | null; target_id: string | null; email: string | null; role: string | null; changes: Record<string, { from: string; to: string }> | null };
export type AdminFailure = { code: string; message: string; status: number };
export type Result<T> = { ok: true; value: T } | { ok: false; error: AdminFailure };

export const ROLES: Role[] = ["researcher", "viewer", "admin"];
export const EXPIRY_DAYS = [7, 14, 30] as const;
const SITE_URLS = ["https://oceaninfobio.com", "https://beta.oceaninfobio.com", "https://dev.oceaninfobio.com"];
/** The address invitations point to: the one this page is served from. */
export function siteUrl(): string {
  const here = typeof location === "undefined" ? "" : location.origin;
  return SITE_URLS.includes(here) ? here : SITE_URLS[0];
}

const ROLE_SET = new Set<string>(ROLES), TYPES = new Set(["research", "commercial", "internal"]);
const INVITE_STATES = new Set(["pending", "accepted", "revoked", "expired"]);
const str = (v: unknown) => typeof v === "string";
const optStr = (v: unknown) => v === null || typeof v === "string";

function person(v: any): v is Person {
  return v && str(v.id) && str(v.email) && optStr(v.display_name) && ROLE_SET.has(v.role) && TYPES.has(v.account_type)
    && (v.status === "active" || v.status === "suspended") && optStr(v.created_at) && optStr(v.last_login_at)
    && (v.own_data === undefined || Number.isFinite(v.own_data?.datasets) && Number.isFinite(v.own_data?.bytes));
}
function invitation(v: any): v is Invitation {
  return v && str(v.id) && str(v.email) && ROLE_SET.has(v.role) && TYPES.has(v.account_type) && INVITE_STATES.has(v.status)
    && optStr(v.expires_at) && optStr(v.accepted_at) && optStr(v.created_at);
}
export function parsePeople(v: any): People | null {
  return v && Array.isArray(v.users) && v.users.every(person) && Array.isArray(v.invitations) && v.invitations.every(invitation) && str(v.self_id) ? v : null;
}
export function parseActivity(v: any): ActivityEvent[] | null {
  return v && Array.isArray(v.events) && v.events.every((e: any) => e && str(e.id) && str(e.action) && optStr(e.at) && optStr(e.actor) && optStr(e.email)) ? v.events : null;
}

export function createAdminClient(fetcher: Fetcher) {
  async function call<T>(path: string, body: object, parse: (v: any) => T | null): Promise<Result<T>> {
    let response: Response;
    try {
      response = await fetcher(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch { return { ok: false, error: { code: "network", message: "", status: 0 } }; }
    let value: any = null;
    try { value = await response.json(); } catch { /* not JSON */ }
    if (!response.ok) return { ok: false, error: { code: str(value?.error?.code) ? value.error.code : "unavailable", message: str(value?.error?.message) ? value.error.message : "", status: response.status } };
    const parsed = parse(value);
    return parsed === null ? { ok: false, error: { code: "invalid_response", message: "", status: response.status } } : { ok: true, value: parsed };
  }
  return {
    people: () => call("/admin/users/list", {}, parsePeople),
    activity: () => call("/admin/users/activity", {}, parseActivity),
    invite: (input: { email: string; role: Role; expires_in_days: number }) =>
      call("/admin/invitations/create", { ...input, account_type: "internal" }, (v) => invitation(v?.invitation) ? v.invitation as Invitation : null),
    revoke: (id: string) => call("/admin/invitations/revoke", { id }, (v) => invitation(v?.invitation) ? v.invitation as Invitation : null),
    update: (id: string, change: { role?: Role; status?: "active" | "suspended" }) =>
      call("/admin/users/update", { id, ...change }, (v) => person(v?.user) ? v.user as Person : null),
  };
}
export type AdminClient = ReturnType<typeof createAdminClient>;

const t = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;

export function roleName(role: Role, locale: Locale): string {
  return { viewer: t(locale, "Viewer", "閲覧者"), researcher: t(locale, "Researcher", "研究者"), admin: t(locale, "Administrator", "管理者") }[role];
}

/** How much a person keeps in My data; nothing for someone who keeps none. */
export function ownDataText(person: Person, locale: Locale): string {
  const own = person.own_data;
  return own?.datasets ? t(locale, `My data: ${own.datasets} ${own.datasets === 1 ? "dataset" : "datasets"}, ${fileSize(own.bytes)}`, `マイデータ：${own.datasets}件、${fileSize(own.bytes)}`) : "";
}

export function looksLikeEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}

export function formatWhen(iso: string | null, locale: Locale, now = Date.now()): string {
  if (!iso) return t(locale, "Never", "なし");
  const at = Date.parse(iso);
  if (Number.isNaN(at)) return "—";
  const minutes = Math.round((now - at) / 60000);
  if (minutes >= 0 && minutes < 1) return t(locale, "Just now", "たった今");
  if (minutes >= 0 && minutes < 60) return t(locale, `${minutes} min ago`, `${minutes}分前`);
  if (minutes >= 0 && minutes < 24 * 60) return t(locale, `${Math.round(minutes / 60)} h ago`, `${Math.round(minutes / 60)}時間前`);
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "ja-JP", { year: "numeric", month: "short", day: "numeric", timeZone: "Asia/Tokyo" }).format(at);
}

export function formatDate(iso: string | null, locale: Locale): string {
  if (!iso || Number.isNaN(Date.parse(iso))) return "—";
  return new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "ja-JP", { year: "numeric", month: "short", day: "numeric", timeZone: "Asia/Tokyo" }).format(Date.parse(iso));
}

/** A message the administrator can paste into their own email or chat; OCEAN sends nothing itself. */
export function invitationMessage(invite: Invitation, locale: Locale): string {
  const until = formatDate(invite.expires_at, locale);
  return locale === "en"
    ? `You're invited to the OCEAN beta.\n\nOpen ${siteUrl()} and choose "Sign in with Google" using ${invite.email}. The invitation works until ${until}.\n\nOCEAN lets you ask questions in plain English or Japanese about Japan's coastal ocean data (eDNA, sea temperature, CTD) and browse every dataset in the Context Catalog.`
    : `OCEANベータ版へのご招待です。\n\n${siteUrl()} を開き、${invite.email} のGoogleアカウントで「Googleでログイン」を選んでください。招待の有効期限は${until}です。\n\nOCEANでは、日本沿岸の海洋データ（eDNA・海水温・CTD）について日本語や英語で質問したり、コンテキストカタログで全データセットを閲覧したりできます。`;
}

export function failureText(error: AdminFailure, locale: Locale): string {
  switch (error.code) {
    case "admin_unavailable": return error.message.includes("database update")
      ? t(locale, "Administration needs a one-time database update before it can be used.", "管理機能を使うには、一度データベースの更新が必要です。")
      : t(locale, "Administration is unavailable right now. Try again shortly.", "現在、管理機能を利用できません。しばらくしてから再試行してください。");
    case "already_member": return t(locale, "This person already has an account.", "この方はすでにアカウントを持っています。");
    case "already_accepted": return t(locale, "This invitation was already used. Suspend the account instead.", "この招待は使用済みです。代わりにアカウントを停止してください。");
    case "self_change_denied": return t(locale, "You can't remove your own administrator access.", "自分の管理者権限は外せません。");
    case "last_admin": return t(locale, "OCEAN needs at least one active administrator.", "有効な管理者が少なくとも1人必要です。");
    case "invalid_email": case "invalid_request": return t(locale, "Check the email address.", "メールアドレスを確認してください。");
    case "access_denied": case "authentication_required": return t(locale, "Your access changed. Refresh the page.", "アクセス権が変わりました。ページを再読み込みしてください。");
    case "rate_limited": return t(locale, "Too many changes at once. Wait a moment and try again.", "操作が多すぎます。少し待ってから再試行してください。");
    case "network": return t(locale, "Couldn't reach OCEAN. Check your connection.", "OCEANに接続できません。接続を確認してください。");
    default: return t(locale, "That didn't work. Try again.", "うまくいきませんでした。もう一度お試しください。");
  }
}

export function describeEvent(event: ActivityEvent, locale: Locale): string {
  const who = event.email ?? "";
  switch (event.action) {
    case "admin.invitation_created": return t(locale, `Invited ${who}${event.role ? ` as ${roleName(event.role as Role, "en").toLowerCase()}` : ""}`, `${who} を招待${event.role ? `（${roleName(event.role as Role, "ja")}）` : ""}`);
    case "admin.invitation_revoked": return t(locale, `Withdrew the invitation for ${who}`, `${who} への招待を取り消し`);
    case "auth.invitation_accepted": return t(locale, `${who} signed in for the first time`, `${who} が初めてログイン`);
    case "admin.user_updated": {
      const parts = Object.entries(event.changes ?? {}).map(([field, change]) =>
        field === "status" ? (change.to === "suspended" ? t(locale, "suspended", "停止") : t(locale, "reactivated", "再開"))
        : field === "role" && ROLE_SET.has(change.to) ? t(locale, `role → ${roleName(change.to as Role, "en").toLowerCase()}`, `ロール → ${roleName(change.to as Role, "ja")}`)
        : `${field} → ${change.to}`);
      return `${who || t(locale, "Account", "アカウント")}: ${parts.join(", ")}`;
    }
    default: return event.action;
  }
}

export function sortPeople(users: Person[], selfId: string): Person[] {
  const rank = (p: Person) => (p.id === selfId ? 0 : 1) * 10 + (p.status === "active" ? 0 : 5) + (p.role === "admin" ? 0 : 1);
  return [...users].sort((a, b) => rank(a) - rank(b) || a.email.localeCompare(b.email));
}

export function openInvitations(invitations: Invitation[]): Invitation[] {
  return invitations.filter((i) => i.status !== "accepted");
}
