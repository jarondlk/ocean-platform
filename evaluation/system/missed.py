"""Questions about what the chat got wrong while every older question was answered right: sites ranked beyond a cut list,
species against higher ranks, what is recorded but easily called missing, odd satellite values, and questions that need many lookups.
Correct answers are computed as in ``questions``.
"""
from __future__ import annotations

from evaluation.system.hard import _hard, _taxon_hits
from evaluation.system.questions import Data, Question, _number, _species_counts

ODD = "odd|unusual|wrong|suspicious|suspect|anomal|unreliable|unrealistic|artifact|error|異常|不自然|誤|疑"


def site_extremes(data: Data) -> list[Question]:
    s = data.samples.assign(place=data.samples.site.str.replace(r"^\d{4}-", "", regex=True))
    means = s.groupby("place").sst_c.mean().sort_values(ascending=False)
    ayu = s[_taxon_hits(data, s, "Plecoglossus altivelis")].place.nunique()
    deepest = data.profiles.loc[data.profiles.depth.idxmax()]
    return [
        *_hard("site-warmest", "site_extremes", "Which eDNA site had the highest average satellite sea-surface temperature, and how warm was it?", "衛星海面水温の平均が最も高いeDNA地点はどこで、何度でしたか？",
               [_number(round(means.iloc[0], 2), "highest site mean °C", 0.05)], ("sst_summary",), sources=["sst"], mentions_en=[means.index[0]]),
        *_hard("site-coldest", "site_extremes", "Which eDNA site had the lowest average satellite sea-surface temperature, and how cold was it?", "衛星海面水温の平均が最も低いeDNA地点はどこで、何度でしたか？",
               [_number(round(means.dropna().iloc[-1], 2), "lowest site mean °C", 0.05)], ("sst_summary",), sources=["sst"], mentions_en=[means.dropna().index[-1]]),
        *_hard("site-count", "site_extremes", "At how many sites was Plecoglossus altivelis detected?", "Plecoglossus altivelisは何地点で検出されましたか？",
               [_number(ayu, "sites with it")], ("detection_frequency",), {"taxon": "Plecoglossus altivelis"}, ["edna"]),
        *_hard("site-deepest", "site_extremes", "Which CTD station was measured deepest, and to what depth?", "最も深くまで測定されたCTD観測点はどこで、何メートルまでですか？",
               [_number(deepest.depth, "deepest measurement m", 0.05)], ("ctd_profiles",), sources=["ctd"], mentions_en=[deepest.station]),
    ]


def ranks(data: Data) -> list[Question]:
    counts = _species_counts(data, data.in_area("Otsuchi Bay"))
    assert counts.iloc[:4].is_unique
    return _hard("species-otsuchi", "species_only", "Name the three species detected in the most eDNA samples in Otsuchi Bay.", "大槌湾で最も多くのeDNA試料から検出された種を、上位3つ挙げてください。",
                 [_number(int(n), "samples with it") for n in counts.iloc[:3]], ("detection_frequency",), {"place": "Otsuchi Bay"}, ["edna"], list(counts.index[:3]))


def recorded(data: Data) -> list[Question]:
    found = data.detections[data.detections.sample_id.isin(data.samples.sample_id)].sort_values(["reads", "sample_id"], ascending=False).iloc[0]
    held = ["Context Catalog|コンテキストカタログ"]
    return [
        *_hard("recorded-device", "recorded", "How many eDNA samples were taken with a bottle rather than a bucket?", "バケツではなくボトルで採水されたeDNA試料は何件ですか？",
               [_number(int((data.samples.device == "bottle").sum()), "samples taken with a bottle")], ("list_samples",), sources=["edna"]),
        *_hard("recorded-copies", "recorded", f"How many eDNA copies per mL of {found.taxon} were recorded in sample {found.sample_id}?", f"試料 {found.sample_id} の{found.taxon}のeDNA濃度は、1 mLあたり何コピーと記録されていますか？",
               [_number(round(found.copies_per_ml, 2), "copies per mL", 0.05)], ("sample_taxa",), {"sample_id": found.sample_id}, ["edna"]),
        *_hard("recorded-metagenome", "recorded", "Does OCEAN have metagenome data?", "OCEANにメタゲノムデータはありますか？", [], (), mentions_en=held),
    ]


def odd_values(data: Data) -> list[Question]:
    return [
        *_hard("odd-trend", "odd_values", "Is the sea at Mutsu Bay getting warmer, judging by OCEAN's daily satellite series?", "OCEANの日別衛星海面水温から見て、陸奥湾の海は暖かくなっていますか？",
               [], ("area_sst_series",), {"place": "Mutsu Bay"}, ["sst"], [ODD]),
        *_hard("odd-month", "odd_values", "What was the mean satellite temperature at Mutsu Bay in February 2017, by OCEAN's daily series?", "OCEANの日別衛星海面水温で、2017年2月の陸奥湾の平均は何度でしたか？",
               [], ("area_sst_series",), {"place": "Mutsu Bay"}, ["sst"], [ODD]),
    ]


def broad(data: Data) -> list[Question]:
    counts = _species_counts(data, data.samples)
    shark = next(name for name in counts.index if name.split()[0] in ("Mustelus", "Triakis", "Squalus", "Carcharhinus", "Sphyrna"))
    return _hard("broad-sharks", "broad", "Which sharks were detected in OCEAN's eDNA samples?", "OCEANのeDNA試料からは、どのサメが検出されましたか？", [], ("detection_frequency",), sources=["edna"], mentions_en=[shark])


def missed_questions(data: Data) -> list[Question]:
    return site_extremes(data) + ranks(data) + recorded(data) + odd_values(data) + broad(data)
