import { signIn } from "../../lib/auth";
import { AuthError } from "next-auth";
import { redirect } from "next/navigation";
import "./landing.css";
export const dynamic = "force-dynamic";

/** Public landing and sign-in page. Fixed text only: no live data, no account details. */
const COPY = {
  en: {
    tagline: "Japan's coastal ocean data, explained",
    lead: "OCEAN answers questions about fish detected by environmental DNA (eDNA), sea-surface temperature and ocean profiles around Japan — in plain English or Japanese, with the data behind every answer.",
    signIn: "Sign in with Google", invite: "OCEAN is in an invite-only beta. Sign in with the Google account you were invited with.",
    dataTitle: "The data", examplesTitle: "Questions you can ask", howTitle: "How answers work",
    data: [["eDNA", "ANEMONE water samples from coasts, bays and rivers across Japan, 2017–2023, with the fish taxa detected in each."],
      ["Sea-surface temperature", "Daily satellite temperature (MUR) matched to each sample's place and day."],
      ["CTD profiles", "Temperature, salinity, oxygen and chlorophyll by depth at Ishinomaki, Mutsu and Onagawa, 2024–2026."]],
    examples: ["Which fish were most often detected along the Miyagi coast from 2020 to 2023?", "Show one eDNA sample from Mutsu Bay and the fish detected in it.",
      "How does June water temperature relate to Japanese anchovy detection?", "Can eDNA read counts tell us how many fish were present?"],
    how: ["Every number comes from the data, with the sample counts behind it.", "Each answer names its sources and what the data cannot show — for example, eDNA detection is not a count of fish.",
      "Answers are prepared by an AI model and are not scientifically reviewed."],
    contact: "Questions or access requests", other: "日本語",
  },
  ja: {
    tagline: "日本沿岸の海洋データを、わかりやすく",
    lead: "OCEANは、環境DNA（eDNA）で検出された魚、海面水温、海洋観測について、日本語または英語の質問に答えます。すべての回答に根拠となるデータを示します。",
    signIn: "Googleでログイン", invite: "OCEANは招待制のベータ版です。招待されたGoogleアカウントでログインしてください。",
    dataTitle: "データ", examplesTitle: "質問の例", howTitle: "回答のしくみ",
    data: [["環境DNA", "2017〜2023年に日本各地の沿岸・湾・河川で採水されたANEMONEの試料と、各試料で検出された魚類。"],
      ["海面水温", "各試料の場所と日付に対応づけた日別の衛星海面水温（MUR）。"],
      ["CTD観測", "石巻・むつ・女川での水深ごとの水温・塩分・溶存酸素・クロロフィル（2024〜2026年）。"]],
    examples: ["2020〜2023年の宮城県沿岸で最も多く検出された魚は？", "陸奥湾で採水された試料を1件示し、検出された魚を教えてください。",
      "6月の水温とカタクチイワシの検出には関係がありますか？", "環境DNAのリード数から魚の数はわかりますか？"],
    how: ["数値はすべてデータから計算し、その基になった試料数を示します。", "出典と、データでわからないこと（例：環境DNAの検出は魚の数ではない）を示します。",
      "回答はAIモデルが作成したもので、科学的なレビューは受けていません。"],
    contact: "質問・利用の申し込み", other: "English",
  },
} as const;
const CONTACT = "dilokkalayakul.jaronchai.p8@dc.tohoku.ac.jp";

export default async function Login({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const lang = (await searchParams).lang === "ja" ? "ja" : "en", t = COPY[lang];
  return <main className="landing" lang={lang}>
    <header className="landing-top">
      <span className="landing-mark">OCEAN</span>
      <a className="landing-lang" href={lang === "en" ? "/login?lang=ja" : "/login"}>{t.other}</a>
    </header>
    <section className="landing-hero">
      <p className="landing-kicker">{t.tagline}</p>
      <h1>{lang === "en" ? <>Ask the ocean data <span>a question.</span></> : <>海洋データに<span>質問しよう。</span></>}</h1>
      <p className="landing-lead">{t.lead}</p>
      <form action={async () => { "use server";
        try { await signIn("google", { redirectTo: "/" }); }
        catch (error) { if (error instanceof AuthError) redirect("/login"); throw error; }
      }}>
        <button className="button primary landing-signin" type="submit">{t.signIn}</button>
      </form>
      <p className="landing-invite">{t.invite}</p>
    </section>
    <section className="landing-grid" aria-label={t.dataTitle}>
      {t.data.map(([title, text]) => <article key={title}><h2>{title}</h2><p>{text}</p></article>)}
    </section>
    <section className="landing-columns">
      <div><h2>{t.examplesTitle}</h2><ul className="landing-examples">{t.examples.map(q => <li key={q}>{q}</li>)}</ul></div>
      <div><h2>{t.howTitle}</h2><ul className="landing-how">{t.how.map(line => <li key={line}>{line}</li>)}</ul></div>
    </section>
    <footer className="landing-footer">{t.contact}: <a href={`mailto:${CONTACT}`}>{CONTACT}</a></footer>
  </main>;
}
