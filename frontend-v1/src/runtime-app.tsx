"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowRight, ChevronDown, Database, FolderOpen, Globe2, House, Info, Layers3, LockKeyhole, LogOut, Mail, MessageSquare, Moon, RefreshCw, Settings2, ShieldCheck, Sun, UserRound, Wrench } from "lucide-react";
import { ApplicationShell, ShellDialog, type ShellLink } from "./application-shell";
import { ShellSplitPanels } from "./shell-panels";
import { ReleaseNotes } from "./edna-pages";
import { ContextCatalog } from "./context-catalog";
import { AssistantChat } from "./assistant-chat";
import { HomeView } from "./home-view";
import { AdminArea } from "./system-evaluation";
import { MyData } from "./my-data-page";
import { createCatalogueClient } from "./catalogue-service";
import { createMyDataClient } from "./my-data";
import {
  backgroundRuntimeDecision, capabilityReady, capabilityVisible, createRuntimeTransport, destinationFromLocation, shouldRevalidateRuntime,
  destinationPath, getCapability, parseRuntimeBootstrap, routeAccessible,
  type Fetcher, type RuntimeDestination, type RuntimeState, type RuntimeTransport, type ShellDestination,
} from "./runtime";
import { defaultPresentation, PRESENTATION_STORAGE_KEY, restorePresentation, serializePresentation } from "./presentation";
import { loadStore, saveStore, storeKey, type KeyValueStorage } from "./chat-store";
import type { Locale } from "./model";

export type { ShellDestination } from "./runtime";

type View = RuntimeDestination | "home";
const labels: Record<View, readonly [string, string]> = {
  home: ["Home", "ホーム"], research: ["Ask OCEAN", "OCEANに質問"], catalogue: ["Context Catalog", "コンテキストカタログ"], data: ["My data", "マイデータ"], tools: ["Tools", "ツール"],
  settings: ["Settings", "設定"], administration: ["Administration", "管理"], feedback: ["Feedback", "フィードバック"], about: ["About", "概要"],
};
const primary: View[] = ["home", "research", "catalogue", "data", "tools"];
const support: RuntimeDestination[] = ["settings", "administration", "about", "feedback"];
const icons = { home: House, research: MessageSquare, catalogue: Layers3, data: FolderOpen, tools: Wrench, settings: Settings2, administration: ShieldCheck, about: Info, feedback: MessageSquare };
const canonical = (destination: ShellDestination): View => destination === "admin" ? "administration" : destination;
const label = (destination: View, locale: Locale) => labels[destination][locale === "en" ? 0 : 1];
const language = (locale: Locale, english: string, japanese: string) => locale === "en" ? english : japanese;
/** Beta support contact, chosen by the project owner (2026-11-27). */
export const SUPPORT_EMAIL = "dilokkalayakul.jaronchai.p8@dc.tohoku.ac.jp";
export const supportMailto = (locale: Locale) => `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(language(locale, "OCEAN beta feedback", "OCEANベータへのフィードバック"))}`;

/** On sign-out, forget this browser's copies of chats the account holds exactly as they are here.
 * A chat with any change not yet saved stays, and is saved at the next sign-in. */
export function forgetSavedChats(storage: KeyValueStorage, userId: string) {
  const store = loadStore(storage, userId), unsaved = store.chats.filter(chat => chat.synced !== chat.updated);
  if (unsaved.length === store.chats.length) return;
  if (unsaved.length || store.deleted?.length) saveStore(storage, userId, { ...store, chats: unsaved, activeId: null });
  else storage.removeItem(storeKey(userId));
}

export function RuntimeApp({ initialDestination = "home", transport, fetcher, signOutAction }: {
  initialDestination?: ShellDestination; transport?: RuntimeTransport;
  fetcher?: Fetcher; signOutAction?: () => Promise<void>;
}) {
  const dependency = useMemo(() => transport ?? createRuntimeTransport({ fetcher }), [transport, fetcher]);
  // The authenticated host explicitly supplies a same-origin session transport.
  // Preview and other callers retain the original credential-free defaults.
  const hostCatalogue = useMemo(() => fetcher ? createCatalogueClient({ fetcher }) : undefined, [fetcher]);
  const hostMyData = useMemo(() => fetcher ? createMyDataClient(fetcher) : undefined, [fetcher]);
  const [runtime, setRuntime] = useState<RuntimeState>({ status: "loading" });
  const [destination, setDestination] = useState<View>(() => canonical(initialDestination));
  const [starter, setStarter] = useState<string | undefined>();
  const [preferences, setPreferences] = useState(defaultPresentation);
  const [presentationReady, setPresentationReady] = useState(false);
  const [storageAvailable, setStorageAvailable] = useState(true);
  const [accountOpen, setAccountOpen] = useState(false);
  const generation = useRef(0); const controller = useRef<AbortController | null>(null);
  const deadline = useRef<ReturnType<typeof setTimeout> | null>(null);
  const locale = preferences.locale;
  const reload = useCallback(() => {
    const request = ++generation.current;
    controller.current?.abort();
    if (deadline.current !== null) clearTimeout(deadline.current);
    const nextController = new AbortController(); controller.current = nextController;
    // Revalidation removes all earlier identity/capabilities until the current
    // request succeeds. An older response cannot restore revoked navigation.
    setRuntime({ status: "loading" }); setAccountOpen(false);
    const timer = setTimeout(() => {
      if (request !== generation.current) return;
      nextController.abort(); setRuntime({ status: "error", message: "The v1 service did not respond in time", retryable: true });
    }, 10_000);
    deadline.current = timer;
    void dependency.load(nextController.signal).then((result) => {
      if (nextController.signal.aborted || request !== generation.current) return;
      if (result.status === "ready") {
        try {
          const verified = parseRuntimeBootstrap(result.bootstrap);
          setRuntime({ status: "ready", bootstrap: verified });
        }
        catch { setRuntime({ status: "error", message: "The v1 runtime response could not be verified", retryable: true }); }
      } else setRuntime(result);
    }).catch(() => {
      if (!nextController.signal.aborted && request === generation.current) setRuntime({ status: "error", message: "The v1 service could not be reached", retryable: true });
    }).finally(() => clearTimeout(timer));
  }, [dependency]);
  // Focus and visibility changes recheck identity quietly. The current screen
  // stays mounted (keeping in-flight requests, selections and drafts) unless
  // the account or its permissions changed, or access was revoked.
  const runtimeRef = useRef(runtime); runtimeRef.current = runtime;
  const revalidating = useRef(false); const lastChecked = useRef<number | null>(null);
  const revalidate = useCallback(() => {
    if (runtimeRef.current.status !== "ready") return;
    if (!shouldRevalidateRuntime({ inFlight: revalidating.current, lastCheckedAt: lastChecked.current, now: Date.now() })) return;
    const request = generation.current; revalidating.current = true; lastChecked.current = Date.now();
    const quiet = new AbortController(); const timer = setTimeout(() => quiet.abort(), 10_000);
    void dependency.load(quiet.signal).then((result) => {
      if (quiet.signal.aborted || request !== generation.current) return;
      let next: RuntimeState = result;
      if (result.status === "ready") {
        try { next = { status: "ready", bootstrap: parseRuntimeBootstrap(result.bootstrap) }; }
        catch { return; }
      }
      const decision = backgroundRuntimeDecision(runtimeRef.current, next);
      if (decision === "keep") return;
      if (decision === "clear") { setRuntime(next); return; }
      if (next.status === "ready" && decision === "remount") setAccountOpen(false);
      setRuntime(next);
    }).catch(() => undefined).finally(() => { clearTimeout(timer); revalidating.current = false; });
  }, [dependency]);
  useEffect(() => {
    reload(); lastChecked.current = Date.now();
    const focus = () => revalidate();
    const visible = () => { if (document.visibilityState === "visible") revalidate(); };
    window.addEventListener("focus", focus); document.addEventListener("visibilitychange", visible);
    return () => { ++generation.current; controller.current?.abort(); if (deadline.current !== null) clearTimeout(deadline.current); window.removeEventListener("focus", focus); document.removeEventListener("visibilitychange", visible); };
  }, [reload, revalidate]);
  useEffect(() => {
    try { setPreferences(restorePresentation(localStorage.getItem(PRESENTATION_STORAGE_KEY))); } catch { setStorageAvailable(false); }
    setPresentationReady(true);
    const locate = () => setDestination(canonical(destinationFromLocation(window.location.pathname, window.location.search, initialDestination)));
    locate(); window.addEventListener("popstate", locate); return () => window.removeEventListener("popstate", locate);
  }, [initialDestination]);
  useEffect(() => {
    if (!presentationReady) return;
    try { localStorage.setItem(PRESENTATION_STORAGE_KEY, serializePresentation(preferences)); } catch { setStorageAvailable(false); }
  }, [preferences, presentationReady]);
  useEffect(() => {
    document.documentElement.dataset.theme = preferences.theme;
    document.documentElement.lang = locale;
    document.title = `OCEAN · ${label(destination, locale)}`;
  }, [preferences.theme, locale, destination]);
  const navigate = (link: ShellLink) => {
    const next = canonical(link.id as ShellDestination);
    if (next !== destination) { window.history.pushState(null, "", destinationPath(next)); setDestination(next); }
    // The same section, but one of its inner pages is open: go to its first page. Sections listen for address changes.
    else if (window.location.pathname + window.location.search !== destinationPath(next)) {
      window.history.pushState(null, "", destinationPath(next)); window.dispatchEvent(new PopStateEvent("popstate"));
    }
    requestAnimationFrame(() => document.getElementById("main-content")?.focus({ preventScroll: true }));
  };
  const home = () => navigate({ id: "home", href: destinationPath("home"), label: label("home", locale) });
  const ask = (question?: string) => { setStarter(question); navigate({ id: "research", href: destinationPath("research"), label: label("research", locale) }); };
  const bootstrap = runtime.status === "ready" ? runtime.bootstrap : undefined;
  // Sections that are not integrated yet are hidden instead of leading to a dead end.
  const hiddenWhenUnavailable: RuntimeDestination[] = ["data", "tools", "administration", "feedback"];
  const links = (destinations: View[]): ShellLink[] => destinations.filter((item) => bootstrap && (item === "home" || capabilityVisible(bootstrap, item))
    && !(item !== "home" && hiddenWhenUnavailable.includes(item) && getCapability(bootstrap, item)?.status !== "ready")).map((item) => {
    const Icon = icons[item]; return { id: item, href: destinationPath(item), label: label(item, locale), icon: <Icon size={16} /> };
  });
  const primaryLinks = links(primary), supportLinks = links(support);
  const account = bootstrap?.identity;
  const signingOut = useRef<string | null>(null);
  const forgetChats = () => { try { if (signingOut.current) forgetSavedChats(window.localStorage, signingOut.current); } catch { /* storage is optional */ } };
  // Again when the sign-in page replaces this one: the open chat page may have written its copy meanwhile.
  useEffect(() => forgetChats, []);
  const accountType = account ? language(locale, { research: "Research account", commercial: "Commercial account", internal: "Internal account" }[account.account_type], { research: "研究用アカウント", commercial: "商用アカウント", internal: "内部アカウント" }[account.account_type]) : "";
  const accountRole = account ? language(locale, { viewer: "Viewer", researcher: "Researcher", admin: "Administrator" }[account.role], { viewer: "閲覧者", researcher: "研究者", admin: "管理者" }[account.role]) : "";
  const accessibilityLabel = language(locale, "Account", "アカウント");
  const actions = <>
    {account && <button className="runtime-account" onClick={() => setAccountOpen(true)} aria-label={`${accessibilityLabel}: ${accountType}, ${accountRole}`}><UserRound size={15} /><span><strong>{accountType}</strong>{accountRole}</span><ChevronDown size={12} /></button>}
    <button className="icon-button language-button" aria-label={language(locale, "Switch language: EN", "言語を切り替え: JA")} onClick={() => setPreferences((current) => ({ ...current, locale: current.locale === "en" ? "ja" : "en" }))}><Globe2 size={16} /><span>{locale === "en" ? "EN" : "JA"}</span></button>
    <button className="icon-button" aria-label={language(locale, preferences.theme === "light" ? "Dark theme" : "Light theme", preferences.theme === "light" ? "ダークテーマ" : "ライトテーマ")} onClick={() => setPreferences((current) => ({ ...current, theme: current.theme === "light" ? "dark" : "light" }))}>{preferences.theme === "light" ? <Moon size={17} /> : <Sun size={17} />}</button>
    {signOutAction && <form className="runtime-sign-out" action={signOutAction} onSubmit={() => { signingOut.current = account?.id ?? null; forgetChats(); }}>
      <button type="submit" className="icon-button" aria-label={language(locale, "Sign out", "ログアウト")} title={language(locale, "Sign out", "ログアウト")}>
        <LogOut size={16} /><span>{language(locale, "Sign out", "ログアウト")}</span>
      </button>
    </form>}
  </>;
  const sidebar = <nav aria-label={language(locale, "Account and support", "アカウントとサポート")}>
    {supportLinks.map((link) => <a key={link.id} className={`sidebar-link ${destination === link.id ? "selected" : ""}`}
      href={link.href} aria-current={destination === link.id ? "page" : undefined} onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault(); navigate(link);
      }}>{link.icon}<span>{link.label}</span></a>)}
    <a className="sidebar-link" href={supportMailto(locale)}><Mail size={16} /><span>{language(locale, "Report a problem", "問題を報告")}</span></a>
  </nav>;
  const permitted = bootstrap && (destination === "home" || routeAccessible(bootstrap, destination));
  // Once opened, the chat stays while other sections are shown, so that an answer or a question being written isn't lost.
  const chatOpened = useRef(false); if (destination === "research") chatOpened.current = true;
  const chat = bootstrap && chatOpened.current && routeAccessible(bootstrap, "research") && capabilityReady(bootstrap, "research")
    ? <section className="runtime-destination assistant-page" hidden={destination !== "research"}><AssistantChat key={`${bootstrap.identity.id}:${bootstrap.permission_revision}`} userId={bootstrap.identity.id} locale={locale} fetcher={fetcher} mine={capabilityReady(bootstrap, "data") ? hostMyData : undefined} onAccessLost={reload} starter={starter} onStarterUsed={() => setStarter(undefined)} shown={destination === "research"} /></section> : null;
  const content = !bootstrap ? <RuntimeBoundary state={runtime} locale={locale} retry={reload} />
    : !permitted ? <RuntimeMessage kind="denied" locale={locale} title={language(locale, "Access is restricted", "アクセスが制限されています")}
      detail={language(locale, "Your role doesn't include this page. Ask an administrator if you need it.", "このページはあなたのロールでは利用できません。必要な場合は管理者に依頼してください。")} />
    : destination === "home" ? <HomeView locale={locale} onAsk={ask} onBrowse={() => navigate({ id: "catalogue", href: destinationPath("catalogue"), label: label("catalogue", locale) })} canAsk={capabilityReady(bootstrap, "research")} canBrowse={capabilityReady(bootstrap, "catalogue")} />
    : destination === "research" && chat ? null
    : destination === "catalogue" && capabilityReady(bootstrap, destination) ? <ContextCatalog key={`${bootstrap.identity.id}:${bootstrap.permission_revision}`} accessKey={`${bootstrap.identity.id}:${bootstrap.permission_revision}`} locale={locale} client={hostCatalogue} mine={capabilityReady(bootstrap, "data") ? hostMyData : undefined} onAccessLost={reload} onAsk={capabilityReady(bootstrap, "research") ? ask : undefined} />
    : destination === "data" && capabilityReady(bootstrap, destination) && fetcher ? <MyData key={`${bootstrap.identity.id}:${bootstrap.permission_revision}`} locale={locale} fetcher={fetcher} onAccessLost={reload} onAsk={capabilityReady(bootstrap, "research") ? ask : undefined} />
    : destination === "administration" && capabilityReady(bootstrap, destination) && fetcher ? <AdminArea key={`${bootstrap.identity.id}:${bootstrap.permission_revision}`} locale={locale} fetcher={fetcher} onAccessLost={reload} />
    : destination === "settings" && capabilityReady(bootstrap, destination) ? <section className="runtime-page"><PageHeading destination={destination} locale={locale} /><div className="runtime-preferences"><label>{language(locale, "Language", "言語")}<select value={locale} onChange={(event) => setPreferences((current) => ({ ...current, locale: event.target.value as Locale }))}><option value="en">English</option><option value="ja">日本語</option></select></label><label>{language(locale, "Theme", "テーマ")}<select value={preferences.theme} onChange={(event) => setPreferences((current) => ({ ...current, theme: event.target.value as "light" | "dark" }))}><option value="light">{language(locale, "Light", "ライト")}</option><option value="dark">{language(locale, "Dark", "ダーク")}</option></select></label></div></section>
    : destination === "about" && capabilityReady(bootstrap, destination) ? <section className="runtime-page"><PageHeading destination={destination} locale={locale} /><dl className="runtime-account-details"><div><dt>{language(locale, "Application", "アプリケーション")}</dt><dd>OCEAN</dd></div><div><dt>{language(locale, "Questions and problems", "質問・問題の連絡先")}</dt><dd><a href={supportMailto(locale)}>{SUPPORT_EMAIL}</a></dd></div></dl>
      {hostCatalogue && capabilityReady(bootstrap, "catalogue") && <section className="runtime-releases" aria-labelledby="release-notes-title"><h2 id="release-notes-title">{language(locale, "Data release notes", "データのリリースノート")}</h2>
        <ReleaseNotes client={hostCatalogue} locale={locale} go={(href) => { window.history.pushState(null, "", href); setDestination(canonical("catalogue" as ShellDestination)); }} /></section>}</section>
    : <section className="runtime-destination"><PageHeading destination={destination} locale={locale} />{destination === "research" || destination === "catalogue" ? <ShellSplitPanels
      locale={locale} width={preferences.workspaceWidth} open={preferences.workspaceOpen} active={preferences.mobilePane === "workspace" ? "secondary" : "primary"}
      onWidth={(workspaceWidth) => setPreferences((current) => ({ ...current, workspaceWidth }))} onOpen={(workspaceOpen) => setPreferences((current) => ({ ...current, workspaceOpen }))} onActive={(active) => setPreferences((current) => ({ ...current, mobilePane: active === "secondary" ? "workspace" : "chat" }))}
      primaryLabel={label(destination, locale)} secondaryLabel={language(locale, destination === "catalogue" ? "Inspector" : "Workspace", destination === "catalogue" ? "インスペクター" : "ワークスペース")}
      primary={<PendingDestination destination={destination} locale={locale} />}
      secondary={<RuntimeMessage nested kind="empty" locale={locale} title={language(locale, destination === "catalogue" ? "Select a catalogue object" : "Your research context", destination === "catalogue" ? "カタログ項目を選択" : "リサーチのコンテキスト")} />}
    /> : <><PendingDestination destination={destination} locale={locale} /></>}</section>;

  return <><ApplicationShell locale={locale} current={destination} primaryLinks={primaryLinks} onNavigate={navigate} onHome={home} actions={actions} sidebar={sidebar} dialogOpen={accountOpen}
    notice={!storageAvailable ? language(locale, "Presentation storage is unavailable. Changes last for this session.", "表示設定を保存できません。このセッションの間のみ変更が保持されます。") : undefined}>
    {chat}{content}
  </ApplicationShell>{accountOpen && account && <ShellDialog title={accessibilityLabel} locale={locale} onClose={() => setAccountOpen(false)}><dl className="runtime-account-details"><div><dt>{language(locale, "Name", "名前")}</dt><dd>{account.display_name ?? language(locale, "Not provided", "未提供")}</dd></div><div><dt>{language(locale, "Account type", "アカウント種別")}</dt><dd>{accountType}</dd></div><div><dt>{language(locale, "Role", "ロール")}</dt><dd>{accountRole}</dd></div></dl><button className="button secondary" onClick={() => { setAccountOpen(false); reload(); }}>{language(locale, "Refresh access", "アクセス権を再確認")}<RefreshCw size={15} /></button></ShellDialog>}</>;
}

function PageHeading({ destination, locale }: { destination: RuntimeDestination; locale: Locale }) {
  return <header className="runtime-page-heading"><h1>{label(destination, locale)}</h1></header>;
}

function PendingDestination({ destination, locale }: { destination: RuntimeDestination; locale: Locale }) {
  return <RuntimeMessage nested kind="unavailable" locale={locale} title={language(locale, `${label(destination, locale)} unavailable`, `${label(destination, locale)}は利用できません`)} />;
}

function RuntimeBoundary({ state, locale, retry }: { state: RuntimeState; locale: Locale; retry: () => void }) {
  if (state.status === "ready") return null;
  if (state.status === "loading") return <RuntimeMessage kind="loading" locale={locale} title={language(locale, "Loading…", "読み込み中…")} />;
  if (state.status === "unauthorized") return <RuntimeMessage kind="denied" locale={locale} title={language(locale, "Sign in required", "ログインが必要です")}
    detail={language(locale, "Your session has ended. Sign in again to continue.", "セッションが終了しました。続けるにはもう一度ログインしてください。")}
    action={<a className="button primary" href="/login">{language(locale, "Sign in", "ログイン")}<ArrowRight size={15} /></a>} />;
  if (state.status === "forbidden") return <RuntimeMessage kind="denied" locale={locale} title={language(locale, "Access restricted", "アクセスが制限されています")} retry={retry}
    detail={<>{language(locale, "This account can't use OCEAN right now: it may not be invited yet, or its access was paused. Ask for access at", "このアカウントでは現在OCEANを利用できません。招待されていないか、アクセスが停止されている可能性があります。アクセスの依頼先：")} <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a></>} />;
  return <RuntimeMessage kind="error" locale={locale} retry={retry}
    title={state.status === "unavailable" ? language(locale, "OCEAN unavailable", "OCEANを利用できません") : language(locale, "Connection failed", "接続できませんでした")}
    detail={state.status === "unavailable" ? language(locale, "OCEAN is temporarily unavailable. Please try again in a few minutes.", "OCEANは一時的に利用できません。数分後にもう一度お試しください。")
      : language(locale, "OCEAN couldn't be reached. Check your connection and try again.", "OCEANに接続できませんでした。接続を確認して、もう一度お試しください。")} />;
}

/** `nested`: the page has its own heading, so this one is a level below it. */
function RuntimeMessage({ kind, title, locale, retry, nested, detail, action }: { kind: "loading" | "denied" | "error" | "unavailable" | "empty"; title: string; locale: Locale; retry?: () => void; nested?: boolean; detail?: ReactNode; action?: ReactNode }) {
  const Icon = kind === "denied" ? LockKeyhole : kind === "empty" ? Layers3 : kind === "error" ? Info : Database;
  return <div className={`runtime-state runtime-state-${kind}`} role={kind === "error" ? "alert" : "status"} aria-busy={kind === "loading"}><Icon size={29} strokeWidth={1.4} aria-hidden="true" /><h2 aria-level={nested ? 2 : 1}>{title}</h2>{detail && <p className="runtime-state-detail">{detail}</p>}{(action || retry) && <div className="runtime-state-actions">{action}{retry && <button className="button secondary" onClick={retry}>{language(locale, "Try again", "再試行")}<ArrowRight size={15} /></button>}</div>}</div>;
}
