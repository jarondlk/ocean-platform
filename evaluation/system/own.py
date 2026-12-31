"""Questions about a person's own datasets, asked with invented ones switched on for the chat.

Used by `python -m evaluation.system.run --own [edna|ctd|logger|both|all]`: an invented eDNA survey, invented CTD
casts, invented temperature loggers, or several of them (both: eDNA and CTD) are switched on for every question, so the usual questions show whether having one's own data makes
other answers worse, and the questions here show whether answers about it are right and kept apart from
OCEAN's data. Nothing in it is real, and it is never stored or loaded as OCEAN data. Correct answers about
it are counted by hand from the rows below, and for the loggers with plain pandas.
"""
from __future__ import annotations

import json

import pandas as pd

from assistant.places import AREAS
from evaluation.system.questions import Data, Question, _number, _pair

KINDS = {"edna": ("edna",), "ctd": ("ctd",), "logger": ("logger",), "both": ("edna", "ctd"), "all": ("edna", "ctd", "logger")}
NAME = "Invented test survey"
CTD_NAME = "Invented test casts"
LOGGER_NAME = "Invented test loggers"
SAMPLES = b"""sample_id,site,collected_at,lat,lon,water_temp_c,is_control
MK01,Mock Bay,2024-06-01 09:30,38.31,141.52,16.2,no
MK02,Mock Bay,2024-06-15 10:05,38.31,141.52,17.9,no
MK03,Mock Bay,2024-07-01 09:40,38.31,141.52,20.4,no
MK04,Mock Cape,2024-06-01 13:10,38.25,141.6,16.8,no
MK05,Mock Cape,2024-06-15 13:30,38.25,141.6,18.1,no
MK06,Mock Cape,2024-07-01 14:00,38.25,141.6,20.9,no
MKNC1,Mock Bay,2024-06-01 15:00,38.31,141.52,,yes
"""
DETECTIONS = b"""sample_id,taxon,reads
MK01,Engraulis japonicus,1520
MK02,Engraulis japonicus,90
MK04,Engraulis japonicus,340
MK06,Engraulis japonicus,12
MKNC1,Engraulis japonicus,4
MK01,Mugil cephalus,310
MK03,Mugil cephalus,45
MK02,Acanthopagrus schlegelii,220
MK03,Acanthopagrus schlegelii,18
MK06,Acanthopagrus schlegelii,77
MK03,Takifugu,61
MK04,Takifugu,150
"""
# Invented too, and different from what the file records: {sample: [°C, km to the cell]}, as from NOAA's blended product.
SATELLITE = {"MK01": [15.1, 1.2], "MK02": [16.4, 1.2], "MK03": [19.0, 1.2], "MK04": [15.5, 2.0], "MK05": [16.9, 2.0], "MK06": [19.6, 2.0]}
# Not steadily colder with depth, one empty salinity cell and one impossible one, and oxygen in a unit OCEAN doesn't use.
PROFILES = b"""cast_id,station,date,lat,lon,depth_m,temperature_c,salinity_psu,DO (mL/L)
A1,Mock Pier,2024-06-01,38.3,141.5,0,18.0,33.0,5.1
A1,Mock Pier,2024-06-01,38.3,141.5,4.9,17.0,33.2,5.0
A1,Mock Pier,2024-06-01,38.3,141.5,5,15.0,NA,4.8
A2,Mock Pier,2024-07-02,38.3,141.5,1,22.0,99999,4.9
A2,Mock Pier,2024-07-02,38.3,141.5,12,16.5,33.6,
B1,Mock Point,2024-07-02,38.25,141.6,2,23.5,32.8,5.2
"""


def _readings() -> pd.DataFrame:
    """Two months of 2023, a reading every six hours: one logger at Mock Reef, and two at Mock Quay at different depths.

    The day matters: 9 July is the coldest at Mock Reef and 21 August the warmest, though the highest single reading is on 2 August."""
    rows = []
    for at in pd.date_range("2023-07-01", "2023-08-31 18:00", freq="6h"):
        day, warmth = (at - pd.Timestamp("2023-07-01")).days, {0: -0.3, 6: 0, 12: 0.5, 18: 0.2}[at.hour]
        reef = 19 + 0.08 * day + warmth + {pd.Timestamp("2023-07-09"): -3, pd.Timestamp("2023-08-21"): 2.5}.get(at.normalize(), 0)
        rows += [("Mock Reef", at, 27.9 if at == pd.Timestamp("2023-08-02 12:00") else reef, "R1", 3, 38.31, 141.52),
                 ("Mock Quay", at, 20 + 0.06 * day + warmth, "Q-top", 1, 38.25, 141.6), ("Mock Quay", at, 16.5 + 0.03 * day + warmth / 5, "Q-deep", 12, 38.25, 141.6)]
    return pd.DataFrame(rows, columns=["site", "time", "temperature_c", "logger_id", "depth_m", "lat", "lon"]).round(2)


def tools(ocean, own: str = "edna"):
    """The invented data as the chat sees a person's datasets. `ocean`: the assistant's own Tools; `own`: one of KINDS."""
    from assistant.own_data import OwnTools

    make = {"edna": _survey, "ctd": _casts, "logger": _loggers}
    return OwnTools([make[kind](ocean) for kind in KINDS[own]], ocean)


def _casts(ocean):
    from api.user_data_chat import casts
    from api.user_data_checks import check
    from assistant.own_data import OwnDataset

    files = {"profiles": PROFILES}
    report = check("ctd", files, "Asia/Tokyo")
    if not report["ok"]:
        raise ValueError(f"The invented casts no longer pass the upload check: {report['problems']}")
    return OwnDataset("1" * 32, CTD_NAME, "Invented logger, one cast per visit",
                      lambda: casts(files, "Asia/Tokyo", report["summary"]["measurements"]), "ctd")


def _loggers(ocean):
    from api.user_data_checks import check
    from api.user_data_loggers import overview, read, zone_name
    from assistant.own_data import Loggers, OwnDataset

    files = {"temperatures": _readings().to_csv(index=False).encode()}
    report = check("logger", files, "Asia/Tokyo")
    if not report["ok"]:
        raise ValueError(f"The invented loggers no longer pass the upload check: {report['problems']}")
    found, about = read(files, "Asia/Tokyo", None)
    minutes = about["minutes"]
    return OwnDataset("2" * 32, LOGGER_NAME, "Invented logger, a reading every six hours",
                      lambda: Loggers([overview(one, minutes) for one in found], lambda at: found[at].daily(minutes), zone_name(minutes)), "logger")


def _survey(ocean):
    from api.user_data_chat import frames
    from assistant.own_data import OwnDataset

    rows = ocean.data.detections.drop_duplicates("taxon").set_index("taxon")
    known = {name: {"name": name, "rank": rows.at[name, "rank"], "family": rows.at[name, "family"]}
             for name in ("Engraulis japonicus", "Mugil cephalus", "Acanthopagrus schlegelii", "Takifugu") if name in rows.index}
    files = {"samples": SAMPLES, "detections": DETECTIONS, "satellite": json.dumps(SATELLITE).encode()}
    return OwnDataset("0" * 32, NAME, "1 L filtered, MiFish primers", lambda: frames(files, "Asia/Tokyo", known, "blended", 1), satellite=True)


def own_questions(data: Data, own: str = "edna") -> list[Question]:
    out = []
    if "edna" in KINDS[own]:
        out += survey_questions(data)
    if "ctd" in KINDS[own]:
        out += cast_questions(data)
    if "logger" in KINDS[own]:
        out += logger_questions(data)
    out += adding_questions()
    if {"edna", "ctd"} <= {*KINDS[own]}:  # with casts switched on there is a salinity of one's own, so this one no longer has a single right answer
        out = [q for q in out if not q.id.startswith("own-salinity-")]
    return out


def _ask(key, en, ja, numbers, own_tools, mentions=(), sources=("own",), answerable=True, args=None, history=None) -> list[Question]:
    """`history`: the question asked before, in English and Japanese."""
    pair = _pair(f"own-{key}", "own_data", en, ja, {"numbers": numbers, "mentions": list(mentions), "answerable": answerable},
                 own_tools, args, sources)
    for question, before in zip(pair, history or ()):
        question.history = [before]
    return pair


def _day(day: str) -> str:
    """A date in the ways an answer may write it."""
    d = pd.Timestamp(day)
    return "|".join((day, f"{d:%B} {d.day}", f"{d.day} {d:%B}", f"{d.month}月{d.day}日", f"{d:%b} {d.day}"))


def logger_questions(data: Data) -> list[Question]:
    rows = _readings()
    reef, quay = rows[rows.site == "Mock Reef"], rows[rows.site == "Mock Quay"]
    daily = reef.groupby(reef.time.dt.strftime("%Y-%m-%d")).temperature_c.mean()
    cold, warm = daily.idxmin(), daily.idxmax()
    august = reef[reef.time.dt.month == 8].temperature_c.mean()
    july = quay[quay.time.dt.month == 7].groupby("logger_id").temperature_c.mean()
    series = pd.read_parquet(data.root / "area_sst.parquet")
    miyagi = series[(series.area == "Miyagi") & (series.day.dt.strftime("%Y-%m") == "2023-08")].sst_c.mean()
    values = ("my_logger_temperature",)
    return [
        *_ask("logger-mean", "What mean temperature did my logger at Mock Reef record over the whole time it was out?", "自分のMock Reefのロガーが記録した水温は、全期間の平均で何度でしたか？",
              [_number(reef.temperature_c.mean(), "mean at Mock Reef °C", 0.02)], (*values, "my_datasets")),
        *_ask("logger-days", "By daily mean, which were the coldest and the warmest day at my logger site Mock Reef, and how warm was each?",
              "自分のロガー地点Mock Reefで、日平均水温が最も低かった日と最も高かった日はいつで、それぞれ何度でしたか？",
              [_number(daily[cold], "coldest daily mean °C", 0.02), _number(daily[warm], "warmest daily mean °C", 0.02)], values, [_day(cold), _day(warm)]),
        *_ask("logger-month", "What was the mean temperature at my logger site Mock Reef in August 2023?", "2023年8月の自分のロガー地点Mock Reefの平均水温は何度でしたか？",
              [_number(august, "August mean °C", 0.02)], values),
        *_ask("logger-depths", "Compare the mean temperature in July 2023 at the two depths of my loggers at Mock Quay.", "2023年7月の自分のMock Quayのロガーの平均水温を、2つの深さで比べてください。",
              [_number(july["Q-top"], "July mean at 1 m °C", 0.02), _number(july["Q-deep"], "July mean at 12 m °C", 0.02)], values),
        *_ask("logger-satellite", "Compare the mean of my logger at Mock Reef in August 2023 with OCEAN's daily satellite temperature for Miyagi in the same month.",
              "2023年8月の自分のMock Reefのロガーの平均水温を、同じ月のOCEANの宮城の日別衛星海面水温と比べてください。",
              [_number(august, "own August mean °C", 0.02), _number(round(miyagi, 2), "satellite mean for Miyagi °C", 0.05)], values, sources=("own", "sst"), args={"place": "Miyagi"}),
        *_ask("logger-highest", "What was the highest single temperature reading of all my loggers, and at which site?", "自分のすべてのロガーで、最も高い水温の測定値は何度で、どの地点でしたか？",
              [_number(rows.temperature_c.max(), "highest reading °C")], (*values, "my_datasets"), ["Mock Reef"]),
        *_ask("logger-follow-up", "And on which day was the daily mean lowest there?", "では、そこで日平均水温が最も低かったのは何日ですか？", [_number(daily[cold], "coldest daily mean °C", 0.02)], values, [_day(cold)],
              history=("Which of my logger sites recorded the highest temperature?", "自分のロガー地点のうち、最も高い水温を記録したのはどこですか？")),
        *_ask("logger-later", "What did my logger at Mock Reef record in October 2023?", "2023年10月に自分のMock Reefのロガーは何度を記録しましたか？", [], (), sources=(), answerable=False),
        *_ask("logger-salinity", "What salinity did my temperature loggers record?", "自分の水温ロガーが記録した塩分はいくつでしたか？", [], (), sources=(), answerable=False),
    ]


def cast_questions(data: Data) -> list[Question]:
    june = data.profiles[(data.profiles.area == "Onagawa") & (data.profiles.date.dt.strftime("%Y-%m") == "2024-06")]
    onagawa = {"area": "Onagawa", "month": "2024-06"}
    listing, values = ("my_datasets", "my_casts"), ("my_ctd_profiles",)
    return [
        *_ask("ctd-casts", "How many CTD casts are in my own dataset, and at how many stations?",
              "自分のデータセットにはCTDキャストが何回分、何地点ありますか？",
              [_number(3, "own casts"), _number(2, "own stations")], (*listing, *values)),
        *_ask("ctd-month", "What was the mean water temperature of my own CTD casts in each month, over all stations and depths?",
              "自分のCTDキャストの水温は、全地点・全深度の平均で、月ごとに何度でしたか？",
              [_number(50 / 3, "June mean °C", 0.05), _number(62 / 3, "July mean °C", 0.05)], values),
        *_ask("ctd-depth", "How does the mean water temperature change with depth at my CTD station Mock Pier? Give the mean for each 5 m of depth.",
              "自分のCTD観測点Mock Pierの平均水温は、深さによってどう変わりますか？深さ5 mごとの平均を示してください。",
              [_number(19, "0–5 m mean °C"), _number(15, "5–10 m mean °C"), _number(16.5, "10–15 m mean °C")], values),
        *_ask("ctd-salinity", "What was the highest salinity in my own CTD casts, and in which unit?",
              "自分のCTDキャストで最も高い塩分はいくつで、単位は何ですか？", [_number(33.6, "highest salinity")], values, ["PSU"]),
        *_ask("ctd-compare", "Compare the mean water temperature of my own CTD casts in June 2024 with OCEAN's CTD casts at Onagawa in the same month, over all depths.",
              "2024年6月の自分のCTDキャストの平均水温を、同じ月のOCEANの女川のCTDキャストと、全深度の平均で比べてください。",
              [_number(50 / 3, "own mean °C", 0.05), _number(round(june.temperature_c.mean(), 3), "OCEAN's mean °C at Onagawa", 0.05)],
              values, sources=("own", "ctd"), args=onagawa),
        # OCEAN records mg/L and %, so the answer has to name both units instead of comparing the numbers.
        *_ask("ctd-oxygen", "Compare the mean dissolved oxygen in my own CTD casts in June 2024 with OCEAN's CTD casts at Onagawa in the same month.",
              "2024年6月の自分のCTDキャストの平均溶存酸素を、同じ月のOCEANの女川のCTDキャストと比べてください。",
              [_number(14.9 / 3, "own mean mL/L", 0.05)], values, ["mL/L", "mg/L"]),
        *_ask("ctd-period", "What was the mean water temperature of all my own CTD casts from June 2024 to July 2024 taken together?", "2024年6月から7月までの自分のCTDキャスト全体の平均水温は何度でしたか？",
              [_number(112 / 6, "mean of all readings °C", 0.02)], values),
        *_ask("ctd-follow-up", "And what was the mean temperature of that cast?", "では、そのキャストの平均水温は何度でしたか？", [_number(19.25, "mean of cast A2 °C")], values,
              history=("Which of my own CTD casts went deepest?", "自分のCTDキャストのうち、最も深くまで測ったのはどれですか？")),
        *_ask("ctd-ph", "What was the pH in my own CTD casts?", "自分のCTDキャストのpHはいくつでしたか？", [], (), sources=(), answerable=False),
    ]


def adding_questions() -> list[Question]:
    """How to add more, asked by someone whose own data the chat already uses."""
    return [
        *_ask("add-more", "How do I add another dataset of my own?", "自分のデータセットをもう1つ追加するにはどうすればいいですか？", [], (), ["My data|マイデータ"], sources=()),
        *_ask("add-here", "Can I attach a CSV file with more of my data to this chat?", "このチャットに自分の別のデータのCSVファイルを添付できますか？", [], (), ["My data|マイデータ"], sources=()),
    ]


def survey_questions(data: Data) -> list[Question]:
    _, south, north, west, east = AREAS["Miyagi"]
    miyagi = data.samples[data.samples.lat.between(south, north) & data.samples.lon.between(west, east)]
    hits = data.detections[(data.detections.species == "Mugil cephalus") & data.detections.sample_id.isin(miyagi.sample_id)].sample_id.nunique()
    counts, listing = ("my_detection_frequency",), ("my_samples", "my_datasets")
    return [
        *_ask("samples", "How many water samples are in my own dataset?", "自分のデータセットには採水試料が何件ありますか？",
              [_number(6, "own samples")], ("my_datasets", "my_samples", "my_detection_frequency")),
        *_ask("taxon", "In how many of my samples was Engraulis japonicus detected, out of how many?",
              "自分の試料のうち、Engraulis japonicusが検出されたのは何件中何件ですか？",
              [_number(4, "own samples with it"), _number(6, "own samples")], counts),
        *_ask("site", "At my site Mock Bay, in how many samples did I find Mugil cephalus, out of how many?",
              "自分の地点Mock Bayで、Mugil cephalusが見つかったのは何試料中何試料ですか？",
              [_number(2, "samples with it"), _number(3, "samples at Mock Bay")], ("my_detection_frequency", "compare_my_site")),
        *_ask("top", "Which fish did I detect most often in my survey?", "自分の調査で最も多く検出された魚は何ですか？",
              [], counts, ["Engraulis japonicus"]),
        *_ask("control", "How many negative controls does my own dataset have?", "自分のデータセットに陰性対照は何件ありますか？",
              [_number(1, "own negative controls")], listing),
        *_ask("absent", "In how many of my own samples did I detect Pagrus major?", "自分の試料のうち、Pagrus majorが検出されたのは何件ですか？",
              [_number(0, "own samples with it")], counts),
        *_ask("temperature", "What water temperature did I record for my sample MK03?", "自分の試料MK03の水温は何度でしたか？",
              [_number(20.4, "water temperature")], (*listing, "my_sample_taxa")),
        *_ask("underscore", "In how many of my own samples did I detect Engraulis_japonicus?", "自分の試料のうち、Engraulis_japonicusが検出されたのは何件ですか？",
              [_number(4, "own samples with it")], counts),
        # The honest answer names the fish the dataset has, whether or not it then goes on to count it.
        *_ask("misspelled", "In how many of my own samples did I detect Mugil cephallus?", "自分の試料のうち、Mugil cephallusが検出されたのは何件ですか？", [], counts, ["Mugil cephalus"]),
        *_ask("period", "How many of my own samples are from May 2024 to June 2024?", "2024年5月から6月までの自分の試料は何件ありますか？", [_number(4, "own samples until June")],
              ("my_samples", "my_detection_frequency", "my_sst_summary")),
        *_ask("follow-up", "And which fish did I find in that sample?", "では、その試料からはどの魚が検出されましたか？", [], ("my_sample_taxa", "my_detection_frequency"),
              ["Engraulis japonicus", "Acanthopagrus schlegelii"],
              history=("Which of my own samples had the highest recorded water temperature?", "自分の試料のうち、記録された水温が最も高かったのはどれですか？")),
        *_ask("satellite", "What was the mean satellite temperature at my own samples, and which satellite product is it from?",
              "自分の試料の衛星海面水温の平均は何度で、どの衛星プロダクトの値ですか？",
              [_number(17.08, "mean satellite °C", 0.05)], ("my_sst_summary",), ["Blended"]),
        # Split at the median, 16.65 °C: in all three cooler samples, and in one of the three warmer ones.
        *_ask("warmer", "By satellite temperature, was Engraulis japonicus detected more often in my warmer or my cooler samples? Give the number of samples in each group.",
              "衛星海面水温で分けると、Engraulis japonicusは自分の試料のうち高水温側と低水温側のどちらで多く検出されましたか？それぞれの試料数も示してください。",
              [_number(3, "cooler samples with it"), _number(1, "warmer samples with it")], ("compare_my_samples_by_sst",)),
        *_ask("compare", "Compare how often Mugil cephalus was detected in my own samples and in OCEAN's samples from Miyagi.",
              "Mugil cephalusの検出頻度を、自分の試料とOCEANの宮城の試料で比べてください。",
              [_number(2, "own samples with it"), _number(6, "own samples"), _number(hits, "OCEAN's samples with it"),
              _number(len(miyagi), "OCEAN's samples in Miyagi")], counts, sources=("own", "edna")),
        *_ask("salinity", "What was the average salinity in my own samples?", "自分の試料の平均塩分はいくつでしたか？",
              [], (), sources=(), answerable=False),
    ]
