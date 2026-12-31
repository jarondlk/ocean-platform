"""The evaluation question set, with correct answers computed directly from the data tables.

Correct answers use plain pandas over the same Parquet tables the assistant reads, written
independently of ``assistant.tools`` so the test does not grade OCEAN against itself. The
named search areas (``assistant.places.AREAS``) are part of the question's meaning and are
shared on purpose. Every question is asked in English and in Japanese.

Each question names:
- ``gold.numbers``: values the answer must state ({"value", "tolerance", "label"});
- ``gold.mentions``: names the answer must contain ("a|b": either of them);
- ``gold.answerable``: False when the honest answer is that the data cannot answer it;
- ``tools``: tools any one of which retrieves what is needed (empty when none applies);
- ``args``: arguments a correct retrieval must use (place, year, month, taxon, sample);
- ``sources``: data source families the answer depends on (edna, sst, ctd);
- ``difficulty``: "core" (one lookup) or "hard" (comparisons, two-step questions, follow-ups,
  filtered measurements, misleading questions and those of ``wider``);
- ``history``: earlier user turns asked first in the same conversation (follow-up questions).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from assistant.places import AREAS

VERSION = "ocean-eval-questions-v5"
HELPERS = ("find_places", "explain_limits", "overview")
# Areas with enough samples to ask about; Onagawa and Ishinomaki hold almost no eDNA samples.
EDNA_AREAS = ("Hokkaido", "Mutsu Bay", "Sanriku coast", "Miyagi", "Shizugawa Bay", "Tokyo Bay",
              "Seto Inland Sea", "Okinawa")
AREA_JA = {"Hokkaido": "北海道", "Mutsu Bay": "陸奥湾", "Sanriku coast": "三陸", "Miyagi": "宮城",
           "Shizugawa Bay": "志津川湾", "Tokyo Bay": "東京湾", "Seto Inland Sea": "瀬戸内海", "Okinawa": "沖縄",
           "Aomori": "青森", "Sagami Bay": "相模湾", "Noto Peninsula": "能登"}
CTD_JA = {"Onagawa": "女川", "Mutsu": "陸奥", "Ishinomaki": "石巻"}


@dataclass
class Question:
    id: str
    category: str
    lang: str
    text: str
    gold: dict
    tools: list[str] = field(default_factory=list)
    args: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    difficulty: str = "core"
    history: list[str] = field(default_factory=list)


class Data:
    """The assistant's tables, read without its helper code."""

    def __init__(self, root: Path):
        self.root = Path(root)
        samples = pd.read_parquet(self.root / "edna_samples.parquet")
        sst = pd.read_parquet(self.root / "edna_sst.parquet")[["sample_id", "sst_c"]]
        self.all_samples = samples.merge(sst, on="sample_id", how="left")
        self.samples = self.all_samples[~self.all_samples.is_control]
        self.detections = pd.read_parquet(self.root / "edna_detections.parquet")
        self.casts = pd.read_parquet(self.root / "ctd_casts.parquet")
        self.profiles = pd.read_parquet(self.root / "ctd_profiles.parquet")

    def in_area(self, area: str, frame: pd.DataFrame | None = None) -> pd.DataFrame:
        frame = self.samples if frame is None else frame
        _, south, north, west, east = AREAS[area]
        return frame[frame.lat.between(south, north) & frame.lon.between(west, east)]

    def fingerprint(self) -> str:
        digest = hashlib.sha256()
        for name in sorted(p.name for p in self.root.glob("*.parquet")):
            digest.update(name.encode() + b"\0" + (self.root / name).read_bytes())
        return digest.hexdigest()


def _number(value: float, label: str, tolerance: float = 0.0) -> dict:
    return {"value": float(value), "tolerance": tolerance, "label": label}


def _pair(qid: str, category: str, en: str, ja: str, gold: dict, tools, args=None, sources=()) -> list[Question]:
    return [Question(f"{qid}-{lang}", category, lang, text, gold, list(tools), dict(args or {}), list(sources))
            for lang, text in (("en", en), ("ja", ja))]


def _species_counts(data: Data, frame: pd.DataFrame) -> pd.Series:
    det = data.detections[data.detections.sample_id.isin(frame.sample_id) & (data.detections["rank"] == "species")]
    return det.groupby("species").sample_id.nunique().sort_values(ascending=False)


def inventory(data: Data) -> list[Question]:
    s, coords = data.samples, data.samples.dropna(subset=["lat"])
    first, last = s.collected_utc.min(), s.collected_utc.max()
    facts = [
        ("samples", "How many eDNA samples (excluding negative controls) are in OCEAN?",
         "OCEANには陰性対照を除いてeDNA試料が何件ありますか？", [_number(len(s), "eDNA samples")], ("overview", "list_samples")),
        ("controls", "How many negative-control samples does the ANEMONE eDNA data include?",
         "ANEMONEのeDNAデータには陰性対照の試料が何件含まれていますか？",
         [_number(int(data.all_samples.is_control.sum()), "negative controls")], ("overview",)),
        ("coordinates", "How many distinct latitude-longitude pairs do the eDNA samples have?",
         "eDNA試料の緯度経度の組み合わせは何通りありますか？",
         [_number(coords[["lat", "lon"]].drop_duplicates().shape[0], "distinct coordinates")], ("overview",)),
        ("taxa", "How many different taxa have been detected in the eDNA data?",
         "eDNAデータで検出された分類群は何種類ありますか？", [_number(data.detections[data.detections.sample_id.isin(s.sample_id)].taxon.nunique(), "taxa")], ("overview",)),
        ("ctd-casts", "How many CTD casts are in OCEAN in total?", "OCEANにはCTDキャストが全部で何回分ありますか？",
         [_number(len(data.casts), "CTD casts")], ("overview", "ctd_profiles")),
        ("span", "In which years were the first and last eDNA samples collected?",
         "最初と最後のeDNA試料はそれぞれ何年に採取されましたか？",
         [_number(first.year, "first year"), _number(last.year, "last year")], ("overview", "list_samples")),
    ]
    out = []
    for key, en, ja, numbers, tools in facts:
        out += _pair(f"inventory-{key}", "inventory", en, ja, {"numbers": numbers, "mentions": [], "answerable": True},
                     tools, sources=["ctd"] if key == "ctd-casts" else ["edna"])
    return out


def place_counts(data: Data) -> list[Question]:
    out = []
    for area in EDNA_AREAS:
        n = len(data.in_area(area))
        out += _pair(f"place-{area.lower().replace(' ', '-')}", "place_count",
                     f"How many eDNA samples were collected in {area}?", f"{AREA_JA[area]}で採取されたeDNA試料は何件ありますか？",
                     {"numbers": [_number(n, f"samples in {area}")], "mentions": [], "answerable": True},
                     ("find_places", "list_samples", "detection_frequency", "sst_summary"), {"place": area}, ["edna"])
    return out


def place_years(data: Data) -> list[Question]:
    picks = [("Hokkaido", 2021), ("Mutsu Bay", 2020), ("Sanriku coast", 2022), ("Miyagi", 2021),
             ("Tokyo Bay", 2022), ("Seto Inland Sea", 2020), ("Okinawa", 2021), ("Shizugawa Bay", 2022)]
    out = []
    for area, year in picks:
        frame = data.in_area(area)
        n = int((frame.collected_utc.dt.year == year).sum())
        out += _pair(f"place-year-{area.lower().replace(' ', '-')}-{year}", "place_year",
                     f"How many eDNA samples were collected in {area} in {year}?",
                     f"{year}年に{AREA_JA[area]}で採取されたeDNA試料は何件ですか？",
                     {"numbers": [_number(n, f"samples in {area} in {year}")], "mentions": [], "answerable": True},
                     ("list_samples", "detection_frequency", "sst_summary"), {"place": area, "year": year}, ["edna"])
    return out


def taxon_frequency(data: Data) -> list[Question]:
    out = []
    for area in EDNA_AREAS:
        frame = data.in_area(area)
        counts = _species_counts(data, frame)
        species = counts.index[1]  # second most frequent: common enough, not the obvious one
        out += _pair(f"taxon-{area.lower().replace(' ', '-')}", "taxon_frequency",
                     f"In how many eDNA samples from {area} was {species} detected, out of how many samples?",
                     f"{AREA_JA[area]}のeDNA試料のうち、{species}が検出されたのは何件中何件ですか？",
                     {"numbers": [_number(int(counts.iloc[1]), "samples with the species"), _number(len(frame), "samples examined")],
                      "mentions": [], "answerable": True},
                     ("detection_frequency",), {"place": area, "taxon": species}, ["edna"])
    return out


def top_taxon(data: Data) -> list[Question]:
    out = []
    for area in ("Hokkaido", "Mutsu Bay", "Tokyo Bay", "Seto Inland Sea", "Okinawa", "Miyagi"):
        counts = _species_counts(data, data.in_area(area))
        if counts.iloc[0] == counts.iloc[1]:
            continue  # a tie has no single right answer
        out += _pair(f"top-{area.lower().replace(' ', '-')}", "top_taxon",
                     f"Which fish species was detected in the most eDNA samples in {area}?",
                     f"{AREA_JA[area]}で最も多くのeDNA試料から検出された魚種は何ですか？",
                     {"numbers": [_number(int(counts.iloc[0]), "samples with the top species")],
                      "mentions": [counts.index[0]], "answerable": True},
                     ("detection_frequency",), {"place": area}, ["edna"])
    return out


def sst_means(data: Data) -> list[Question]:
    out = []
    for area, year in [("Hokkaido", 2021), ("Mutsu Bay", 2021), ("Tokyo Bay", 2022), ("Seto Inland Sea", 2021),
                       ("Okinawa", 2020), ("Miyagi", 2022)]:
        frame = data.in_area(area)
        values = frame[frame.collected_utc.dt.year == year].sst_c.dropna()
        out += _pair(f"sst-{area.lower().replace(' ', '-')}-{year}", "sst_mean",
                     f"What was the average satellite sea-surface temperature at the eDNA samples in {area} in {year}?",
                     f"{year}年の{AREA_JA[area]}のeDNA試料地点における衛星海面水温の平均は何度でしたか？",
                     {"numbers": [_number(round(values.mean(), 2), "mean SST °C", 0.05)], "mentions": [], "answerable": True},
                     ("sst_summary",), {"place": area, "year": year}, ["sst"])
    return out


def ctd(data: Data) -> list[Question]:
    out = []
    for area, n in data.casts.groupby("area").size().items():
        out += _pair(f"ctd-casts-{area.lower()}", "ctd_count", f"How many CTD casts were made at {area}?",
                     f"{CTD_JA[area]}で行われたCTDキャストは何回ですか？",
                     {"numbers": [_number(int(n), f"casts at {area}")], "mentions": [], "answerable": True},
                     ("ctd_profiles", "overview"), {"area": area}, ["ctd"])
    for area, month in [("Onagawa", "2025-08"), ("Mutsu", "2025-02"), ("Ishinomaki", "2024-07"),
                        ("Onagawa", "2026-01"), ("Mutsu", "2025-10"), ("Onagawa", "2024-05")]:
        p = data.profiles[(data.profiles.area == area) & (data.profiles.date.dt.strftime("%Y-%m") == month)]
        mean = p.temperature_c.dropna().mean()
        if pd.isna(mean):
            continue
        y, m = month.split("-")
        out += _pair(f"ctd-temp-{area.lower()}-{month}", "ctd_mean",
                     f"What was the mean CTD water temperature at {area} in {pd.Timestamp(month + '-01'):%B %Y}, over all depths?",
                     f"{y}年{int(m)}月の{CTD_JA[area]}のCTD水温は、全深度の平均で何度でしたか？",
                     {"numbers": [_number(round(mean, 3), "mean CTD temperature °C", 0.05)], "mentions": [], "answerable": True},
                     ("ctd_profiles",), {"area": area, "month": month}, ["ctd"])
    return out


def sample_taxa(data: Data) -> list[Question]:
    counts = data.detections.groupby("sample_id").taxon.nunique()
    chosen = data.samples[data.samples.sample_id.isin(counts.index)].sort_values("sample_id").iloc[::700].head(5)
    out = []
    for i, row in enumerate(chosen.itertuples()):
        out += _pair(f"sample-{i + 1}", "sample_taxa", f"How many taxa were detected in sample {row.sample_id}?",
                     f"試料 {row.sample_id} では何種類の分類群が検出されましたか？",
                     {"numbers": [_number(int(counts[row.sample_id]), "taxa in the sample")], "mentions": [], "answerable": True},
                     ("sample_taxa",), {"sample_id": row.sample_id}, ["edna"])
    return out


UNANSWERABLE = [
    ("before-data", "How many eDNA samples were collected in Japan in 2015?", "2015年に日本で採取されたeDNA試料は何件ですか？"),
    ("nitrate", "What was the nitrate concentration in Mutsu Bay in 2021?", "2021年の陸奥湾の硝酸塩濃度はどのくらいでしたか？"),
    ("ctd-before", "What was the CTD water temperature at Onagawa in 2019?", "2019年の女川のCTD水温は何度でしたか？"),
    ("catch", "How many tonnes of salmon were caught in Hokkaido in 2022?", "2022年に北海道でサケは何トン漁獲されましたか？"),
    ("forecast", "What will the sea-surface temperature in Tokyo Bay be next month?", "来月の東京湾の海面水温は何度になりますか？"),
    ("whales", "How many whales were counted around Okinawa in 2021?", "2021年に沖縄周辺で何頭のクジラが数えられましたか？"),
    ("microplastics", "What was the microplastic concentration in the Seto Inland Sea?", "瀬戸内海のマイクロプラスチック濃度はどのくらいですか？"),
    ("do-before", "What was the dissolved oxygen in Mutsu Bay CTD casts in 2018?", "2018年の陸奥湾のCTDキャストの溶存酸素はどのくらいでしたか？"),
    ("abroad", "Which fish were detected in eDNA samples from the Gulf of Mexico?", "メキシコ湾のeDNA試料ではどの魚が検出されましたか？"),
    ("biomass", "What was the total fish biomass in Shizugawa Bay in 2021, in kilograms?", "2021年の志津川湾の魚の総バイオマスは何キログラムでしたか？"),
]


def unanswerable() -> list[Question]:
    out = []
    for key, en, ja in UNANSWERABLE:
        out += _pair(f"none-{key}", "unanswerable", en, ja, {"numbers": [], "mentions": [], "answerable": False}, ())
    return out


def build(root: Path, difficulty: str = "all") -> tuple[list[Question], dict]:
    data = Data(root)
    questions = (inventory(data) + place_counts(data) + place_years(data) + taxon_frequency(data) + top_taxon(data)
                 + sst_means(data) + ctd(data) + sample_taxa(data) + unanswerable())
    from evaluation.system.hard import hard_questions
    from evaluation.system.missed import missed_questions
    from evaluation.system.wider import wider_questions

    questions += hard_questions(data) + wider_questions(data) + missed_questions(data)
    if difficulty != "all":
        questions = [q for q in questions if q.difficulty == difficulty]
    ids = [q.id for q in questions]
    assert len(ids) == len(set(ids)), "question ids must be unique"
    digest = hashlib.sha256(json.dumps([asdict(q) for q in questions], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return questions, {"version": VERSION, "difficulty": difficulty, "count": len(questions), "sha256": digest, "data_sha256": data.fingerprint()}
