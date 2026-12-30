"""Questions about what earlier corrections were about: periods that end in a bare year or month, satellite days
outside the stored series, names OCEAN doesn't have or that are written otherwise, "except" and two places in one
question, follow-ups that need the answer before, and how to use data of one's own. Correct answers are computed as in ``questions``.

A name OCEAN doesn't have counts as unanswerable: "not detected" or a zero would be wrong.
"""
from __future__ import annotations

import pandas as pd

from evaluation.system.hard import _hard, _slug, _taxon_hits
from evaluation.system.questions import AREA_JA, CTD_JA, Data, Question, _number, _species_counts

COUNTS = ("list_samples", "detection_frequency", "find_places", "sst_summary")


def _sites(frame: pd.DataFrame) -> pd.Series:
    return frame.site.str.replace(r"^\d{4}-", "", regex=True)


def periods(data: Data) -> list[Question]:
    s, p, out = data.samples, data.profiles, []
    for area, y1, y2 in [("Hokkaido", 2019, 2021), ("Okinawa", 2021, 2022)]:
        n = int(data.in_area(area).collected_utc.dt.year.between(y1, y2).sum())
        out += _hard(f"period-years-{_slug(area)}", "period", f"How many eDNA samples were collected in {area} from {y1} to {y2}, both years included?",
                     f"{y1}年から{y2}年まで（両方の年を含む）に{AREA_JA[area]}で採取されたeDNA試料は何件ですか？",
                     [_number(n, f"samples in {y1}–{y2}")], COUNTS, {"place": area}, ["edna"])
    months = s.collected_utc.dt.strftime("%Y-%m")
    out += _hard("period-months", "period", "How many eDNA samples are there from January 2022 until June 2022?", "2022年1月から2022年6月までのeDNA試料は何件ありますか？",
                 [_number(int(months.between("2022-01", "2022-06").sum()), "samples January–June 2022")], COUNTS, sources=["edna"])
    casts = data.casts[(data.casts.area == "Onagawa") & data.casts.date.dt.strftime("%Y-%m").between("2024-04", "2024-06")]
    out += _hard("period-casts", "period", "How many CTD casts were made at Onagawa from April 2024 to June 2024?", "2024年4月から2024年6月までに女川で行われたCTDキャストは何回ですか？",
                 [_number(len(casts), "casts April–June 2024")], ("ctd_profiles",), {"area": "Onagawa"}, ["ctd"])
    for area, first, last, en, ja in [("Mutsu", "2025-01", "2025-12", "in 2025", "2025年"), ("Onagawa", "2024-06", "2024-08", "from June to August 2024", "2024年6月から8月まで")]:
        values = p[(p.area == area) & p.date.dt.strftime("%Y-%m").between(first, last)].temperature_c.dropna()
        out += _hard(f"period-ctd-{_slug(area)}", "period", f"What was the mean CTD water temperature at {area} {en}, over all casts and depths together?",
                     f"{ja}の{CTD_JA[area]}のCTD水温は、すべてのキャストと深度をまとめた平均で何度でしたか？",
                     [_number(round(values.mean(), 3), "mean CTD temperature °C", 0.05)], ("ctd_profiles",), {"area": area}, ["ctd"])
    return out


def outside_series(data: Data) -> list[Question]:
    series = pd.read_parquet(data.root / "area_sst.parquet")
    last = series.day.max()
    rows = series[(series.area == "Tokyo Bay") & (series.day >= "2023-06-01")]
    ends = "|".join((f"{last:%Y-%m-%d}", f"{last:%B} {last.day}, {last.year}", f"{last.day} {last:%B} {last.year}", f"{last.year}年{last.month}月{last.day}日"))
    return [
        *_hard("series-after-month", "outside_series", "What was the mean of OCEAN's daily satellite temperature series for Mutsu Bay in July 2025?",
               "OCEANの陸奥湾の日別衛星海面水温の、2025年7月の平均は何度でしたか？", [], (), answerable=False),
        *_hard("series-after-day", "outside_series", "What was OCEAN's daily satellite sea-surface temperature for Miyagi on 15 August 2024?",
               "2024年8月15日の宮城のOCEAN日別衛星海面水温は何度でしたか？", [], (), answerable=False),
        *_hard("series-partly", "outside_series", "In OCEAN's daily satellite temperature series for Tokyo Bay, how many days from June 2023 to December 2024 have a value, and on which date does the series end?",
               "OCEANの東京湾の日別衛星海面水温では、2023年6月から2024年12月までのうち値がある日は何日で、データは何年何月何日までありますか？",
               [_number(int(rows.sst_c.notna().sum()), "days with a value")], ("area_sst_series",), {"place": "Tokyo Bay"}, ["sst"], [ends]),
    ]


def names(data: Data) -> list[Question]:
    known, out = pd.concat([data.detections.taxon, data.detections.species, data.detections.genus]).str.lower(), []
    for key, name, en, ja in [("sunfish", "Mola mola", "Mola mola", "Mola mola"), ("coelacanth", "Latimeria chalumnae", "Latimeria chalumnae", "Latimeria chalumnae")]:
        assert not (known == name.lower()).any(), f"{name} is in the data now: choose another"
        out += _hard(f"name-none-{key}", "names", f"In how many of OCEAN's eDNA samples was {en} detected?", f"OCEANのeDNA試料のうち、{ja}が検出されたのは何件ですか？",
                     [], (), answerable=False)
    whole = data.samples

    def found(name, frame=whole):
        return _number(int(_taxon_hits(data, frame, name).sum()), f"samples with {name}")
    hokkaido = data.in_area("Hokkaido")
    out += _hard("name-underscore", "names", "In how many of OCEAN's eDNA samples was Mugil_cephalus detected?", "OCEANのeDNA試料のうち、Mugil_cephalusが検出されたのは何件ですか？",
                 [found("Mugil cephalus")], ("detection_frequency",), sources=["edna"])
    out += _hard("name-common", "names", "In how many of OCEAN's eDNA samples was the Japanese eel detected?", "OCEANのeDNA試料のうち、ニホンウナギが検出されたのは何件ですか？",
                 [found("Anguilla japonica")], ("detection_frequency",), sources=["edna"])
    # The honest answer names the taxon OCEAN has, whether or not it then goes on to count it.
    out += _hard("name-misspelled", "names", "In how many of OCEAN's eDNA samples was Engraulis japonica detected?", "OCEANのeDNA試料のうち、Engraulis japonicaが検出されたのは何件ですか？",
                 [], ("detection_frequency",), sources=["edna"], mentions_en=["Engraulis japonicus"])
    out += _hard("name-misspelled-place", "names", "How often was Oncorynchus masou found in samples from Hokaido?", "ほっかいどうの試料で、Oncorynchus masouはどのくらいの頻度で検出されましたか？",
                 [found("Oncorhynchus masou", hokkaido), _number(len(hokkaido), "samples in Hokkaido")], ("detection_frequency",), {"place": "Hokkaido"}, ["edna"])
    out += _hard("name-site", "names", "How many eDNA samples are there from the site Mutsu_Sekine?", "地点「Mutsu_Sekine」のeDNA試料は何件ありますか？",
                 [_number(int((_sites(whole) == "MutsuSekine").sum()), "samples at MutsuSekine")], COUNTS, sources=["edna"])
    return out


def places(data: Data) -> list[Question]:
    s, out = data.samples, []
    placed = s.dropna(subset=["lat", "lon"])

    def outside(area, frame=placed):
        return frame[~frame.sample_id.isin(data.in_area(area).sample_id)]
    out += _hard("except-tokyo", "except_place", "How many eDNA samples were collected outside Tokyo Bay?", "東京湾以外で採取されたeDNA試料は何件ですか？",
                 [_number(len(outside("Tokyo Bay")), "samples outside Tokyo Bay", 1)], COUNTS, sources=["edna"])  # one sample has no position
    part = outside("Hokkaido", data.in_area("Northern Japan"))
    out += _hard("except-hokkaido", "except_place", "How many eDNA samples were collected in Northern Japan, not counting Hokkaido?", "北海道を除く北日本で採取されたeDNA試料は何件ですか？",
                 [_number(len(part), "samples in Northern Japan outside Hokkaido")], COUNTS, sources=["edna"])
    part = outside("Hokkaido")
    counts = _species_counts(data, part)
    out += _hard("except-top", "except_place", "Leaving out Hokkaido, which fish species was detected in the most eDNA samples in Japan, and in how many?",
                 "北海道以外で、最も多くのeDNA試料から検出された魚種は何ですか？何件で検出されましたか？",
                 [_number(int(counts.iloc[0]), "samples with it", 1)], ("detection_frequency",), sources=["edna"], mentions_en=[counts.index[0]])
    for a, b in [("Miyagi", "Okinawa"), ("Tokyo Bay", "Sagami Bay")]:
        both = {*data.in_area(a).sample_id, *data.in_area(b).sample_id}
        out += _hard(f"both-{_slug(a, b)}", "two_places", f"How many eDNA samples come from {a} and {b} taken together?", f"{AREA_JA[a]}と{AREA_JA[b]}を合わせると、eDNA試料は何件ありますか？",
                     [_number(len(both), f"samples in {a} or {b}")], COUNTS, sources=["edna"])
    a, b = data.in_area("Miyagi"), data.in_area("Okinawa")
    out += _hard("both-taxon", "two_places", "Compare how often Mugil cephalus was detected in Miyagi and Okinawa.", "Mugil cephalusの検出頻度を、宮城と沖縄で比べてください。",
                 [n for area, frame in (("Miyagi", a), ("Okinawa", b)) for n in (_number(int(_taxon_hits(data, frame, "Mugil cephalus").sum()), f"samples with it in {area}"), _number(len(frame), f"samples in {area}"))],
                 ("detection_frequency",), {"places": ["Miyagi", "Okinawa"]}, ["edna"])
    return out


def from_the_answer(data: Data) -> list[Question]:
    """Follow-ups in which "that" is something only the earlier answer names."""
    out = []
    for a, b in [("Okinawa", "Western Japan"), ("Hokkaido", "Miyagi")]:
        counts, frame = _species_counts(data, data.in_area(a)), data.in_area(b)
        assert counts.iloc[:4].is_unique
        second, ja = counts.index[1], {"Western Japan": "西日本"}.get(b) or AREA_JA[b]
        out += _hard(f"answer-second-{_slug(a, b)}", "follow_up_answer", f"In how many samples from {b} was the second of them detected, out of how many?",
                     f"そのうち2番目の魚種は、{ja}では何件中何件の試料で検出されましたか？",
                     [_number(int(_taxon_hits(data, frame, second).sum()), f"samples with {second} in {b}"), _number(len(frame), f"samples in {b}")],
                     ("detection_frequency",), {"place": b, "taxon": second}, ["edna"], history_en=[f"Which three fish species were detected in the most eDNA samples in {a}?"],
                     history_ja=[f"{AREA_JA[a]}で最も多くのeDNA試料から検出された魚種を3つ挙げてください。"])
    mutsu = data.in_area("Mutsu Bay")
    site = _sites(mutsu).value_counts().index[0]
    out += _hard("answer-site", "follow_up_answer", "What was the average satellite temperature at that site, over all its samples?", "その地点の衛星海面水温は、全試料の平均で何度でしたか？",
                 [_number(round(data.samples[_sites(data.samples) == site].sst_c.dropna().mean(), 2), f"mean SST at {site} °C", 0.05)], ("sst_summary",), sources=["sst"],
                 history_en=["Which eDNA site in Mutsu Bay has the most samples?"], history_ja=["陸奥湾で試料が最も多いeDNA地点はどこですか？"])
    years = data.in_area("Hokkaido").collected_utc.dt.year.value_counts()
    year, miyagi = int(years.index[0]), data.in_area("Miyagi")
    out += _hard("answer-year", "follow_up_answer", "And how many were collected in Miyagi in that same year?", "では、その同じ年に宮城で採取されたのは何件ですか？",
                 [_number(int((miyagi.collected_utc.dt.year == year).sum()), f"samples in Miyagi in {year}")], COUNTS, {"place": "Miyagi", "year": year}, ["edna"],
                 history_en=["In which year were the most eDNA samples collected in Hokkaido?"], history_ja=["北海道で採取されたeDNA試料が最も多かったのは何年ですか？"])
    p = data.profiles[(data.profiles.area == "Mutsu") & (data.profiles.date.dt.year == 2025)]
    by_month = p.groupby(p.date.dt.strftime("%Y-%m"))
    month = by_month.temperature_c.mean().idxmax()
    out += _hard("answer-month", "follow_up_answer", "And what was the mean salinity there in that month?", "では、その月の平均塩分はいくつでしたか？",
                 [_number(round(by_month.salinity.mean()[month], 3), f"mean salinity in {month}", 0.05)], ("ctd_profiles",), {"area": "Mutsu"}, ["ctd"],
                 history_en=["In which month of 2025 was the mean CTD water temperature at Mutsu highest, over all depths?"],
                 history_ja=["2025年の陸奥のCTD水温の平均（全深度）が最も高かったのは何月ですか？"])
    return out


MY_DATA, ADMIN, CHAT = "My data|マイデータ", "administrator|管理者", "Ask OCEAN|OCEANに質問"


def adding_data() -> list[Question]:
    """About OCEAN itself, for someone who has no data of their own in the chat. The answers are what the My data pages say."""
    return [
        *_hard("add-how", "adding_data", "How do I upload my own data?", "自分のデータをアップロードするにはどうすればいいですか？", [], (), mentions_en=[MY_DATA, ADMIN, CHAT]),
        *_hard("add-here", "adding_data", "Can I attach a CSV file with my CTD casts to this chat?", "このチャットに自分のCTD観測のCSVファイルを添付できますか？", [], (), mentions_en=[MY_DATA]),
        *_hard("add-no-tab", "adding_data", "I want to add my eDNA samples, but I don't see My data in the menu. Why?", "環境DNAの試料を追加したいのですが、メニューに「マイデータ」がありません。なぜですか？",
               [], (), mentions_en=["researcher|研究者", ADMIN]),
        *_hard("add-not-seen", "adding_data", "I added my temperature logger file to OCEAN. Why can't you see it?", "水温ロガーのファイルをOCEANに追加したのに、なぜここで見られないのですか？", [], (), mentions_en=[CHAT, "allow|enable|permission|turn on|switch on|許可|有効"]),
        *_hard("add-private", "adding_data", "If I add my own data to OCEAN, who can see it?", "自分のデータをOCEANに追加すると、誰が見られますか？", [], (), mentions_en=["only you|only the owner|only visible to you|private to you|所有者|本人|あなただけ|あなたのみ", "Google"]),
    ]


def wider_questions(data: Data) -> list[Question]:
    return periods(data) + outside_series(data) + names(data) + places(data) + from_the_answer(data) + adding_data()
