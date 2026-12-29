"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, Copy, MailPlus, RefreshCw, ShieldCheck, UserRound } from "lucide-react";
import type { Fetcher } from "./runtime";
import type { Locale } from "./model";
import {
  createAdminClient, describeEvent, EXPIRY_DAYS, failureText, formatDate, formatWhen, invitationMessage, looksLikeEmail,
  openInvitations, ownDataText, roleName, ROLES, sortPeople,
  type ActivityEvent, type AdminFailure, type Invitation, type People, type Person, type Role,
} from "./people-admin-model";
import { off, useRefocus } from "./page-hooks";
import "./people-admin.css";

const t = (locale: Locale, en: string, ja: string) => locale === "en" ? en : ja;
type Load = { status: "loading" } | { status: "failed"; error: AdminFailure } | { status: "ready"; people: People; activity: ActivityEvent[] | null };

export function PeopleAdmin({ locale, fetcher, onAccessLost }: { locale: Locale; fetcher: Fetcher; onAccessLost?: () => void }) {
  const client = useMemo(() => createAdminClient(fetcher), [fetcher]);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [notice, setNotice] = useState<{ kind: "error" | "done"; text: string } | null>(null);
  const [sent, setSent] = useState<Invitation | null>(null);
  const refocus = useRefocus();

  const refresh = useCallback(async () => {
    const [people, activity] = await Promise.all([client.people(), client.activity()]);
    if (!people.ok) {
      if (people.error.status === 401 || people.error.status === 403) onAccessLost?.();
      setLoad({ status: "failed", error: people.error });
      return;
    }
    setLoad({ status: "ready", people: people.value, activity: activity.ok ? activity.value : null });
  }, [client, onAccessLost]);
  useEffect(() => { void refresh(); }, [refresh]);

  const fail = (error: AdminFailure) => {
    if (error.code === "access_denied" || error.code === "authentication_required") onAccessLost?.();
    setNotice({ kind: "error", text: failureText(error, locale) });
  };

  if (load.status === "loading") return <section className="people-admin"><Heading locale={locale} /><p className="pa-muted" role="status">{t(locale, "Loading people…", "読み込み中…")}</p></section>;
  if (load.status === "failed") return <section className="people-admin"><Heading locale={locale} />
    <div className="pa-panel pa-failed" role="alert"><p>{failureText(load.error, locale)}</p>
      <button className="button secondary" onClick={() => { setLoad({ status: "loading" }); void refresh(); }}><RefreshCw size={15} />{t(locale, "Try again", "再試行")}</button></div></section>;

  const { people, activity } = load;
  const users = sortPeople(people.users, people.self_id);
  const active = users.filter((u) => u.status === "active");
  const pending = people.invitations.filter((i) => i.status === "pending");
  const admins = active.filter((u) => u.role === "admin").length;

  return <section className="people-admin" aria-labelledby="pa-title">
    <Heading locale={locale} summary={t(locale,
      `${active.length} active ${active.length === 1 ? "person" : "people"} · ${pending.length} pending ${pending.length === 1 ? "invitation" : "invitations"}`,
      `有効なメンバー ${active.length}人 · 保留中の招待 ${pending.length}件`)} />
    {notice && <p className={`pa-notice is-${notice.kind}`} role={notice.kind === "error" ? "alert" : "status"}>{notice.text}
      <button className="text-button" onClick={() => { refocus("pa-title"); setNotice(null); }}>{t(locale, "Dismiss", "閉じる")}</button></p>}

    <InviteForm locale={locale} onInvite={async (input) => {
      setNotice(null);
      const result = await client.invite(input);
      if (!result.ok) { fail(result.error); return false; }
      setSent(result.value); await refresh(); return true;
    }} />
    {sent && <SentInvitation locale={locale} invitation={sent} onClose={() => { refocus("pa-title"); setSent(null); }} />}

    <div className="pa-panel">
      <h2>{t(locale, "People", "メンバー")}</h2>
      <ul className="pa-people">
        {users.map((user) => <PersonRow key={user.id} user={user} locale={locale} self={user.id === people.self_id}
          lastAdmin={user.role === "admin" && user.status === "active" && admins <= 1}
          onChange={async (change) => {
            setNotice(null);
            const result = await client.update(user.id, change);
            if (!result.ok) { fail(result.error); return; }
            setNotice({ kind: "done", text: change.role ? t(locale, `${user.email} now has the role ${roleName(change.role, "en")}.`, `${user.email} のロールを「${roleName(change.role, "ja")}」に変更しました。`)
              : change.status === "suspended" ? t(locale, `Suspended ${user.email}.`, `${user.email} を停止しました。`) : t(locale, `Reactivated ${user.email}.`, `${user.email} を再開しました。`) });
            await refresh();
          }} />)}
      </ul>
    </div>

    <Invitations locale={locale} invitations={openInvitations(people.invitations)}
      onRevoke={async (invitation) => {
        setNotice(null);
        const result = await client.revoke(invitation.id);
        if (!result.ok) { fail(result.error); return; }
        setNotice({ kind: "done", text: t(locale, `Withdrew the invitation for ${invitation.email}.`, `${invitation.email} への招待を取り消しました。`) });
        await refresh();
      }}
      onRenew={async (invitation) => {
        setNotice(null);
        const result = await client.invite({ email: invitation.email, role: invitation.role, expires_in_days: 14 });
        if (!result.ok) { fail(result.error); return; }
        setSent(result.value); await refresh();
      }} />

    <div className="pa-panel">
      <h2>{t(locale, "Recent activity", "最近の操作")}</h2>
      {activity === null ? <p className="pa-muted">{t(locale, "The activity log couldn't be loaded.", "操作履歴を読み込めませんでした。")}</p>
        : activity.length === 0 ? <p className="pa-muted">{t(locale, "No invitations or account changes yet.", "招待やアカウントの変更はまだありません。")}</p>
        : <ol className="pa-activity">{activity.slice(0, 50).map((event) => <li key={event.id}>
          <span>{describeEvent(event, locale)}</span>
          <small>{formatWhen(event.at, locale)}{event.actor && event.action.startsWith("admin.") ? ` · ${t(locale, "by", "操作者")} ${event.actor}` : ""}</small>
        </li>)}</ol>}
    </div>
  </section>;
}

function Heading({ locale, summary }: { locale: Locale; summary?: string }) {
  return <header className="pa-heading">
    <h1 id="pa-title" tabIndex={-1}>{t(locale, "People & access", "メンバーとアクセス")}</h1>
    {summary && <p>{summary}</p>}
  </header>;
}

function InviteForm({ locale, onInvite }: { locale: Locale; onInvite: (input: { email: string; role: Role; expires_in_days: number }) => Promise<boolean> }) {
  const [email, setEmail] = useState(""), [role, setRole] = useState<Role>("researcher"), [days, setDays] = useState(14);
  const [busy, setBusy] = useState(false), [touched, setTouched] = useState(false);
  const valid = looksLikeEmail(email);
  return <form className="pa-panel pa-invite" onSubmit={async (event) => {
    event.preventDefault(); setTouched(true);
    if (!valid || busy) return;
    setBusy(true);
    if (await onInvite({ email: email.trim(), role, expires_in_days: days })) { setEmail(""); setTouched(false); }
    setBusy(false);
  }}>
    <h2><MailPlus size={16} />{t(locale, "Invite someone", "招待する")}</h2>
    <p className="pa-muted">{t(locale, "OCEAN doesn't send an email: you'll get a message to send yourself.",
      "OCEANからメールは送信されません。送信用のメッセージが表示されます。")}</p>
    <div className="pa-invite-fields">
      <label className="pa-email">{t(locale, "Google email", "Googleのメールアドレス")}
        <input type="email" value={email} autoComplete="off" spellCheck={false} placeholder="name@example.com" required
          aria-invalid={touched && !valid} aria-describedby={touched && !valid ? "pa-email-error" : undefined} onChange={(event) => setEmail(event.target.value)} onBlur={() => setTouched(email.length > 0)} /></label>
      <label>{t(locale, "Role", "ロール")}
        <select value={role} onChange={(event) => setRole(event.target.value as Role)}>
          {ROLES.map((r) => <option key={r} value={r}>{roleName(r, locale)}</option>)}</select></label>
      <label>{t(locale, "Valid for", "有効期間")}
        <select value={days} onChange={(event) => setDays(Number(event.target.value))}>
          {EXPIRY_DAYS.map((d) => <option key={d} value={d}>{t(locale, `${d} days`, `${d}日`)}</option>)}</select></label>
      <button className="button primary" type="submit" {...off(busy)}>{busy ? t(locale, "Inviting…", "招待中…") : t(locale, "Invite", "招待")}</button>
    </div>
    {touched && !valid && <p className="pa-field-error" id="pa-email-error" role="alert">{t(locale, "Enter a full email address.", "メールアドレスを正しく入力してください。")}</p>}
    {role === "admin" && <p className="pa-field-note"><ShieldCheck size={13} />{t(locale, "Administrators can invite, suspend and change anyone's role.", "管理者は招待・停止・ロール変更ができます。")}</p>}
  </form>;
}

function SentInvitation({ locale, invitation, onClose }: { locale: Locale; invitation: Invitation; onClose: () => void }) {
  const message = invitationMessage(invitation, locale);
  const [copied, setCopied] = useState(false);
  return <div className="pa-panel pa-sent" role="status">
    <h2><Check size={16} />{t(locale, `${invitation.email} can now sign in`, `${invitation.email} がログインできるようになりました`)}</h2>
    <p className="pa-muted">{t(locale, `Until ${formatDate(invitation.expires_at, locale)}. Send them this message:`, `有効期限：${formatDate(invitation.expires_at, locale)}。次のメッセージを送ってください：`)}</p>
    <textarea readOnly value={message} rows={6} onFocus={(event) => event.currentTarget.select()} aria-label={t(locale, "Invitation message", "招待メッセージ")} />
    <div className="pa-actions">
      <button className="button secondary" onClick={async () => {
        try { await navigator.clipboard.writeText(message); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* the text stays selectable */ }
      }}>{copied ? <Check size={15} /> : <Copy size={15} />}{copied ? t(locale, "Copied", "コピーしました") : t(locale, "Copy message", "メッセージをコピー")}</button>
      <button className="text-button" onClick={onClose}>{t(locale, "Done", "完了")}</button>
    </div>
  </div>;
}

type Change = { role?: Role; status?: "active" | "suspended" };
/** Asked before a change that gives someone control over others, or takes their access away. */
export const needsConfirming = (change: Change) => change.role === "admin" || change.status === "suspended";

export function PersonRow({ user, locale, self, lastAdmin, onChange }: { user: Person; locale: Locale; self: boolean; lastAdmin: boolean; onChange: (change: Change) => Promise<void> }) {
  const [busy, setBusy] = useState(false), [asked, setAsked] = useState<Change | null>(null);
  const refocus = useRefocus(), roleId = `pa-role-${user.id}`, actionId = `pa-action-${user.id}`;
  const locked = self || lastAdmin;
  const back = (change: Change) => refocus(change.role ? roleId : actionId);
  const run = async (change: Change) => { if (busy) return; setBusy(true); await onChange(change); back(change); setBusy(false); setAsked(null); };
  const choose = (change: Change) => { if (busy) return; if (change.role === user.role) setAsked(null); else if (needsConfirming(change)) setAsked(change); else void run(change); };
  const lockedWhy = self ? t(locale, "You can't change your own access.", "自分のアクセス権は変更できません。") : t(locale, "The only active administrator.", "唯一の有効な管理者です。");
  const who = <span className="pa-sr"> {user.email}</span>;
  const question = asked?.role ? t(locale, "Make administrator?", "管理者にしますか？") : t(locale, "Suspend?", "停止しますか？");
  return <li className={`pa-person ${user.status === "suspended" ? "is-suspended" : ""}`}>
    <span className="pa-avatar" aria-hidden="true"><UserRound size={15} /></span>
    <div className="pa-who">
      <strong>{user.display_name ?? user.email}{self && <span className="small-badge">{t(locale, "You", "あなた")}</span>}{user.status === "suspended" && <span className="pa-badge-off">{t(locale, "Suspended", "停止中")}</span>}</strong>
      <small>{user.display_name ? user.email + " · " : ""}{t(locale, "Last sign-in", "最終ログイン")}: {formatWhen(user.last_login_at, locale)}{user.own_data?.datasets ? ` · ${ownDataText(user, locale)}` : ""}</small>
    </div>
    <label className="pa-role"><span className="pa-sr">{t(locale, `Role for ${user.email}`, `${user.email} のロール`)}</span>
      <select id={roleId} value={asked?.role ?? user.role} disabled={locked || user.status === "suspended"} {...off(busy)} title={locked ? lockedWhy : undefined}
        onChange={(event) => choose({ role: event.target.value as Role })}>
        {ROLES.map((r) => <option key={r} value={r}>{roleName(r, locale)}</option>)}</select></label>
    <div className="pa-person-actions">
      {locked ? <small className="pa-muted" title={lockedWhy}>{self ? t(locale, "Your account", "あなたのアカウント") : t(locale, "Only admin", "唯一の管理者")}</small>
        : asked ? <span className="pa-confirm" role="group" aria-label={`${question} ${user.email}`}><span>{question}</span>
            <button className="text-button pa-danger" {...off(busy)} onClick={() => void run(asked)}>{asked.role ? t(locale, "Make administrator", "管理者にする") : t(locale, "Suspend", "停止")}</button>
            <button className="text-button" autoFocus {...off(busy)} onClick={() => { if (busy) return; back(asked); setAsked(null); }}>{t(locale, "Cancel", "キャンセル")}</button></span>
        : user.status === "suspended" ? <button id={actionId} className="text-button" {...off(busy)} onClick={() => choose({ status: "active" })}>{t(locale, "Reactivate", "再開")}{who}</button>
        : <button id={actionId} className="text-button pa-danger" {...off(busy)} onClick={() => choose({ status: "suspended" })}>{t(locale, "Suspend", "停止")}{who}</button>}
    </div>
  </li>;
}

function Invitations({ locale, invitations, onRevoke, onRenew }: { locale: Locale; invitations: Invitation[]; onRevoke: (i: Invitation) => Promise<void>; onRenew: (i: Invitation) => Promise<void> }) {
  const [busy, setBusy] = useState<string | null>(null);
  const act = async (invitation: Invitation, action: (i: Invitation) => Promise<void>) => { if (busy) return; setBusy(invitation.id); await action(invitation); setBusy(null); };
  const state = (i: Invitation) => i.status === "pending" ? t(locale, `Waiting · until ${formatDate(i.expires_at, locale)}`, `招待中 · ${formatDate(i.expires_at, locale)}まで`)
    : i.status === "expired" ? t(locale, `Expired ${formatDate(i.expires_at, locale)}`, `${formatDate(i.expires_at, locale)}に期限切れ`)
    : t(locale, "Withdrawn", "取り消し済み");
  return <div className="pa-panel">
    <h2>{t(locale, "Invitations not yet used", "未使用の招待")}</h2>
    {invitations.length === 0 ? <p className="pa-muted">{t(locale, "Everyone you invited has signed in.", "招待した全員がログイン済みです。")}</p>
      : <ul className="pa-invites">{invitations.map((invitation) => <li key={invitation.id} className={`is-${invitation.status}`}>
        <div><strong>{invitation.email}</strong><small>{roleName(invitation.role, locale)} · {state(invitation)}</small></div>
        {invitation.status === "pending"
          ? <button className="text-button pa-danger" {...off(busy === invitation.id)} onClick={() => void act(invitation, onRevoke)}>{t(locale, "Withdraw", "取り消す")}<span className="pa-sr"> {invitation.email}</span></button>
          : <button className="text-button" {...off(busy === invitation.id)} onClick={() => void act(invitation, onRenew)}>{t(locale, "Invite again", "再招待")}<span className="pa-sr"> {invitation.email}</span></button>}
      </li>)}</ul>}
  </div>;
}
