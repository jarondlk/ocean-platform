"""Questions about a person's own dataset, asked with an invented survey switched on for the chat.

Used by `python -m evaluation.system.run --own`: the survey is switched on for every question, so the
usual questions show whether having one's own data makes other answers worse, and the questions here
show whether answers about it are right and kept apart from OCEAN's data. Nothing in it is real, and it
is never stored or loaded as OCEAN data. Correct answers are counted by hand from the rows below.
"""
from __future__ import annotations

from assistant.places import AREAS
from evaluation.system.questions import Data, Question, _number, _pair

NAME = "Invented test survey"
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


def tools(ocean):
    """The survey as the chat sees a person's dataset. `ocean`: the assistant's own Tools."""
    from api.user_data_chat import frames
    from assistant.own_data import OwnDataset, OwnTools

    rows = ocean.data.detections.drop_duplicates("taxon").set_index("taxon")
    known = {name: {"name": name, "rank": rows.at[name, "rank"], "family": rows.at[name, "family"]}
             for name in ("Engraulis japonicus", "Mugil cephalus", "Acanthopagrus schlegelii", "Takifugu") if name in rows.index}
    files = {"samples": SAMPLES, "detections": DETECTIONS}
    return OwnTools([OwnDataset("0" * 32, NAME, "1 L filtered, MiFish primers", lambda: frames(files, "Asia/Tokyo", known))], ocean)


def own_questions(data: Data) -> list[Question]:
    def ask(key, en, ja, numbers, own_tools, mentions=(), sources=("own",), answerable=True):
        return _pair(f"own-{key}", "own_data", en, ja, {"numbers": numbers, "mentions": list(mentions), "answerable": answerable},
                     own_tools, sources=sources)
    _, south, north, west, east = AREAS["Miyagi"]
    miyagi = data.samples[data.samples.lat.between(south, north) & data.samples.lon.between(west, east)]
    hits = data.detections[(data.detections.species == "Mugil cephalus") & data.detections.sample_id.isin(miyagi.sample_id)].sample_id.nunique()
    counts, listing = ("my_detection_frequency",), ("my_samples", "my_datasets")
    return [
        *ask("samples", "How many water samples are in my own dataset?", "自分のデータセットには採水試料が何件ありますか？",
             [_number(6, "own samples")], ("my_datasets", "my_samples", "my_detection_frequency")),
        *ask("taxon", "In how many of my samples was Engraulis japonicus detected, out of how many?",
             "自分の試料のうち、Engraulis japonicusが検出されたのは何件中何件ですか？",
             [_number(4, "own samples with it"), _number(6, "own samples")], counts),
        *ask("site", "At my site Mock Bay, in how many samples did I find Mugil cephalus, out of how many?",
             "自分の地点Mock Bayで、Mugil cephalusが見つかったのは何試料中何試料ですか？",
             [_number(2, "samples with it"), _number(3, "samples at Mock Bay")], ("my_detection_frequency", "compare_my_site")),
        *ask("top", "Which fish did I detect most often in my survey?", "自分の調査で最も多く検出された魚は何ですか？",
             [], counts, ["Engraulis japonicus"]),
        *ask("absent", "In how many of my own samples did I detect Pagrus major?", "自分の試料のうち、Pagrus majorが検出されたのは何件ですか？",
             [_number(0, "own samples with it")], counts),
        *ask("temperature", "What water temperature did I record for my sample MK03?", "自分の試料MK03の水温は何度でしたか？",
             [_number(20.4, "water temperature")], (*listing, "my_sample_taxa")),
        *ask("compare", "Compare how often Mugil cephalus was detected in my own samples and in OCEAN's samples from Miyagi.",
             "Mugil cephalusの検出頻度を、自分の試料とOCEANの宮城の試料で比べてください。",
             [_number(2, "own samples with it"), _number(6, "own samples"), _number(hits, "OCEAN's samples with it"),
              _number(len(miyagi), "OCEAN's samples in Miyagi")], counts, sources=("own", "edna")),
        *ask("salinity", "What was the average salinity in my own samples?", "自分の試料の平均塩分はいくつでしたか？",
             [], (), sources=(), answerable=False),
    ]
