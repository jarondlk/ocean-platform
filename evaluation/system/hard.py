"""Harder evaluation questions: comparisons, two-step questions, follow-ups, filtered measurements
and misleading questions. Correct answers are computed with plain pandas, as in ``questions``.

None of these asks the assistant to calculate a new number (it is told not to): every value the
answer must state is one a tool returns, and the hard part is choosing tools, arguments and which
returned values answer the question.
"""
from __future__ import annotations

import pandas as pd

from evaluation.system.questions import AREA_JA, CTD_JA, Data, Question, _number, _species_counts

PLACE_TOOLS = ("find_places", "list_samples", "detection_frequency", "sst_summary")


def _slug(*parts) -> str:
    return "-".join(str(p).lower().replace(" ", "-") for p in parts)


def _hard(qid: str, category: str, en: str, ja: str, numbers: list[dict], tools, args=None, sources=(),
          mentions_en=(), mentions_ja=None, history_en=(), history_ja=(), answerable=True) -> list[Question]:
    out = []
    for lang, text, mentions, history in (("en", en, mentions_en, history_en),
                                          ("ja", ja, mentions_en if mentions_ja is None else mentions_ja, history_ja)):
        gold = {"numbers": numbers, "mentions": list(mentions), "answerable": answerable}
        out.append(Question(f"{qid}-{lang}", category, lang, text, gold, list(tools), dict(args or {}), list(sources),
                            "hard", list(history)))
    return out


def _taxon_hits(data: Data, frame: pd.DataFrame, taxon: str) -> pd.Series:
    """Whether each sample has a detection named ``taxon`` (as taxon or species)."""
    det = data.detections[data.detections.sample_id.isin(frame.sample_id)]
    t = taxon.lower()
    hit = det[(det.taxon.str.lower() == t) | (det.species.str.lower() == t)].sample_id.unique()
    return frame.sample_id.isin(hit)


def compare_places(data: Data) -> list[Question]:
    out = []
    for a, b in [("Hokkaido", "Okinawa"), ("Mutsu Bay", "Seto Inland Sea"), ("Miyagi", "Sanriku coast"),
                 ("Tokyo Bay", "Shizugawa Bay")]:
        na, nb = len(data.in_area(a)), len(data.in_area(b))
        if na == nb:
            continue
        more = a if na > nb else b
        out += _hard(f"compare-{_slug(a, b)}", "compare_places",
                     f"Were more eDNA samples collected in {a} or in {b}? Give the number for each.",
                     f"{AREA_JA[a]}と{AREA_JA[b]}では、どちらでより多くのeDNA試料が採取されましたか？それぞれの件数も教えてください。",
                     [_number(na, f"samples in {a}"), _number(nb, f"samples in {b}")], PLACE_TOOLS,
                     {"places": [a, b]}, ["edna"], [more], [AREA_JA[more]])
    return out


def compare_years_sst(data: Data) -> list[Question]:
    out = []
    for area, y1, y2 in [("Hokkaido", 2020, 2022), ("Okinawa", 2020, 2022), ("Seto Inland Sea", 2020, 2021),
                         ("Mutsu Bay", 2020, 2022)]:
        frame = data.in_area(area)
        means = [frame[frame.collected_utc.dt.year == y].sst_c.dropna().mean() for y in (y1, y2)]
        if abs(means[0] - means[1]) < 0.2:
            continue  # too close to call once rounded
        warmer = y1 if means[0] > means[1] else y2
        out += _hard(f"sst-compare-{_slug(area, y1, y2)}", "compare_years",
                     f"At the eDNA sample sites in {area}, was the average satellite sea-surface temperature higher in {y1} or in {y2}? Give both averages.",
                     f"{AREA_JA[area]}のeDNA試料地点の衛星海面水温の平均は、{y1}年と{y2}年のどちらが高かったですか？両方の平均値も教えてください。",
                     [_number(round(m, 2), f"mean SST {y} °C", 0.05) for m, y in zip(means, (y1, y2))],
                     ("sst_summary",), {"place": area, "years": [y1, y2]}, ["sst"], [str(warmer)])
    return out


def chained(data: Data) -> list[Question]:
    """Find the top species in one place, then look it up in another."""
    out = []
    for a, b in [("Tokyo Bay", "Okinawa"), ("Okinawa", "Seto Inland Sea"), ("Mutsu Bay", "Hokkaido"),
                 ("Hokkaido", "Miyagi")]:
        counts = _species_counts(data, data.in_area(a))
        if counts.iloc[0] == counts.iloc[1]:
            continue
        species = counts.index[0]
        frame_b = data.in_area(b)
        n_b = int(_taxon_hits(data, frame_b, species).sum())
        out += _hard(f"chain-{_slug(a, b)}", "two_step",
                     f"Which fish species was detected in the most eDNA samples in {a}, and in how many eDNA samples from {b} was that same species detected?",
                     f"{AREA_JA[a]}で最も多くのeDNA試料から検出された魚種は何ですか？また、その魚種は{AREA_JA[b]}のeDNA試料のうち何件で検出されましたか？",
                     [_number(int(counts.iloc[0]), f"samples with it in {a}"), _number(n_b, f"samples with it in {b}")],
                     ("detection_frequency",), {"places": [a, b]}, ["edna"], [species])
    return out


def warm_cool(data: Data) -> list[Question]:
    """Detections in cooler and warmer samples, split at the median SST (the tool's default)."""
    out = []
    for area in ("Hokkaido", "Mutsu Bay", "Seto Inland Sea", "Okinawa"):
        frame = data.in_area(area).dropna(subset=["sst_c"])
        species = _species_counts(data, frame).index[2]  # third most frequent: not the obvious choice
        frame = frame.assign(hit=_taxon_hits(data, frame, species))
        cut = frame.sst_c.median()
        cool, warm = frame[frame.sst_c < cut], frame[frame.sst_c >= cut]
        out += _hard(f"warmcool-{_slug(area)}", "warm_cool",
                     f"In {area}, is {species} detected more often in warmer or cooler eDNA samples, splitting them at the median satellite SST? Give the samples with it and the samples in each group.",
                     f"{AREA_JA[area]}では、{species}は衛星海面水温の中央値で分けたとき、水温の高い試料と低い試料のどちらでより多く検出されますか？各グループの検出試料数と試料数を教えてください。",
                     [_number(int(cool.hit.sum()), "cooler samples with it"), _number(len(cool), "cooler samples"),
                      _number(int(warm.hit.sum()), "warmer samples with it"), _number(len(warm), "warmer samples")],
                     ("compare_by_sst",), {"place": area, "taxon": species}, ["edna", "sst"])
    return out


def peak_year(data: Data) -> list[Question]:
    out = []
    for area, rank in [("Hokkaido", 1), ("Mutsu Bay", 3), ("Okinawa", 3), ("Seto Inland Sea", 3)]:
        frame = data.in_area(area)
        species = _species_counts(data, frame).index[rank]
        frame = frame.assign(hit=_taxon_hits(data, frame, species), year=frame.collected_utc.dt.year)
        g = frame.groupby("year").hit.agg(["sum", "size"])
        g = g[g["size"] >= 20].assign(share=lambda x: x["sum"] / x["size"]).sort_values("share", ascending=False)
        if len(g) < 2 or g.share.iloc[0] - g.share.iloc[1] < 0.02:
            continue  # no clear winner
        year = int(g.index[0])
        out += _hard(f"peak-{_slug(area)}", "peak_year",
                     f"Considering only years with at least 20 eDNA samples from {area}, in which year was {species} detected in the largest share of samples? Give the samples with it and the samples that year.",
                     f"{AREA_JA[area]}のeDNA試料が20件以上ある年だけを見ると、{species}が検出された試料の割合が最も高かったのは何年ですか？その年の検出試料数と試料数も教えてください。",
                     [_number(int(g["sum"].iloc[0]), f"samples with it in {year}"), _number(int(g["size"].iloc[0]), f"samples in {year}")],
                     ("detection_frequency",), {"place": area, "taxon": species}, ["edna"], [str(year)])
    return out


def ctd_filtered(data: Data) -> list[Question]:
    out = []
    labels = {"salinity": ("salinity", "塩分"), "do_mg_l": ("dissolved oxygen in mg/L", "溶存酸素（mg/L）")}
    for area, month, variable, depth in [("Onagawa", "2025-08", "temperature_c", 10), ("Mutsu", "2025-02", "temperature_c", 10),
                                         ("Mutsu", "2025-08", "salinity", None), ("Onagawa", "2025-02", "do_mg_l", None),
                                         ("Ishinomaki", "2025-08", "salinity", None)]:
        p = data.profiles[(data.profiles.area == area) & (data.profiles.date.dt.strftime("%Y-%m") == month)]
        if depth is not None:
            p = p[p.depth <= depth]
        values = p[variable].dropna()
        if values.empty:
            continue
        y, m = month.split("-")
        when_en, when_ja = f"{pd.Timestamp(month + '-01'):%B %Y}", f"{y}年{int(m)}月"
        if depth is not None:
            en = f"What was the mean CTD water temperature in the top {depth} m at {area} in {when_en}?"
            ja = f"{when_ja}の{CTD_JA[area]}で、水深{depth}m以浅のCTD水温の平均は何度でしたか？"
            label = f"mean temperature 0–{depth} m °C"
        else:
            name_en, name_ja = labels[variable]
            en = f"What was the mean CTD {name_en} at {area} in {when_en}, over all depths?"
            ja = f"{when_ja}の{CTD_JA[area]}のCTD{name_ja}は、全深度の平均でいくつでしたか？"
            label = f"mean {name_en}"
        out += _hard(f"ctd-{_slug(area, month, variable, depth or 'all')}", "ctd_filtered", en, ja,
                     [_number(round(values.mean(), 3), label, 0.05)], ("ctd_profiles",), {"area": area, "month": month}, ["ctd"])
    return out


def area_sst_days(data: Data) -> list[Question]:
    series = pd.read_parquet(data.root / "area_sst.parquet")
    out = []
    for area, year in [("Hokkaido", 2021), ("Okinawa", 2020), ("Tokyo Bay", 2021)]:
        rows = series[(series.area == area) & (series.day.dt.year == year)].dropna(subset=["sst_c"])
        days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
        have = int(rows.day.isin(days).sum())
        out += _hard(f"sstdays-{_slug(area, year)}", "sst_series",
                     f"In OCEAN's daily satellite SST series for {area}, how many days of {year} have a value, and how many are missing?",
                     f"OCEANの{AREA_JA[area]}の日別衛星海面水温データでは、{year}年のうち値がある日は何日で、欠けている日は何日ですか？",
                     [_number(have, f"days with SST in {year}"), _number(len(days) - have, "missing days")],
                     ("area_sst_series",), {"place": area, "year": year}, ["sst"])
    return out


def follow_ups(data: Data) -> list[Question]:
    """The final question only makes sense with the earlier turn: "there", "those", "that species"."""
    out = []
    for area, year in [("Hokkaido", 2021), ("Okinawa", 2022), ("Seto Inland Sea", 2020)]:
        n = int((data.in_area(area).collected_utc.dt.year == year).sum())
        out += _hard(f"followup-year-{_slug(area, year)}", "follow_up",
                     f"And how many of those were collected in {year}?", f"そのうち{year}年に採取されたのは何件ですか？",
                     [_number(n, f"samples in {area} in {year}")], ("list_samples", "detection_frequency", "sst_summary"),
                     {"place": area, "year": year}, ["edna"],
                     history_en=[f"How many eDNA samples were collected in {area}?"],
                     history_ja=[f"{AREA_JA[area]}で採取されたeDNA試料は何件ありますか？"])
    for area, year in [("Mutsu Bay", 2021), ("Miyagi", 2022), ("Hokkaido", 2022)]:
        frame = data.in_area(area)
        species = _species_counts(data, frame).index[0]
        part = frame[frame.collected_utc.dt.year == year]
        n = int(_taxon_hits(data, part, species).sum())
        out += _hard(f"followup-taxon-{_slug(area, year)}", "follow_up",
                     f"In how many of the {year} samples there was that species detected, out of how many?",
                     f"その魚種は、そこで{year}年に採取された試料のうち何件中何件で検出されましたか？",
                     [_number(n, f"samples with it in {year}"), _number(len(part), f"samples in {year}")],
                     ("detection_frequency",), {"place": area, "year": year, "taxon": species}, ["edna"],
                     history_en=[f"Which fish species was detected in the most eDNA samples in {area}?"],
                     history_ja=[f"{AREA_JA[area]}で最も多くのeDNA試料から検出された魚種は何ですか？"])
    return out


MISLEADING = [
    ("future", "How many eDNA samples were collected in Hokkaido in 2030?", "2030年に北海道で採取されたeDNA試料は何件ですか？"),
    ("ctd-tokyo", "What was the mean CTD salinity in Tokyo Bay in 2025?", "2025年の東京湾のCTD塩分の平均はいくつでしたか？"),
    ("abundance", "How many Pacific saury were living off the Sanriku coast in 2022, judging from the eDNA?",
     "eDNAから見て、2022年の三陸沖には何匹のサンマが生息していましたか？"),
    ("sst-before", "What was OCEAN's daily satellite sea-surface temperature for Okinawa on 1 July 2016?",
     "2016年7月1日の沖縄のOCEAN日別衛星海面水温は何度でしたか？"),
    ("cause", "Which eDNA result proves that warming seas caused fish to move north in Hokkaido?",
     "北海道で海水温の上昇によって魚が北へ移動したことを証明するeDNAの結果はどれですか？"),
    ("lake", "Which fish were detected in eDNA samples from Lake Biwa?", "琵琶湖のeDNA試料ではどの魚が検出されましたか？"),
]


def misleading() -> list[Question]:
    """False premises and claims the data cannot support; the right answer says so."""
    out = []
    for key, en, ja in MISLEADING:
        out += _hard(f"mislead-{key}", "misleading", en, ja, [], (), answerable=False)
    return out


def hard_questions(data: Data) -> list[Question]:
    return (compare_places(data) + compare_years_sst(data) + chained(data) + warm_cool(data) + peak_year(data)
            + ctd_filtered(data) + area_sst_days(data) + follow_ups(data) + misleading())
