"""Numbers the chat's lookups give: the right place, whole counts, and lists that say when they are cut (no model, no network)."""
import json
import lzma

import pandas as pd
import pytest

from assistant import figures
from assistant.build_data import build_edna
from assistant.edna_pages import EdnaPages
from assistant.places import match_area
from assistant.tools import OceanData, Tools, fitted
from tests.test_edna_pages import det, sample, write
from tests.test_saved_chats import client, post as save_post, with_figures  # noqa: F401  (fixture)
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)
from tests.test_user_data_chat import dataset, mine  # noqa: F401  (fixture)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

ANCHOVY = "Engraulis japonicus"


def of(folder, samples, detections, casts=None):
    write(folder, samples, detections)
    if casts is not None:
        casts.to_parquet(folder / "ctd_profiles.parquet")
        casts.groupby(["cast_id", "area", "station", "date"], as_index=False).size().to_parquet(folder / "ctd_casts.parquet")
    return Tools(OceanData(folder))


@pytest.fixture
def places(tmp_path):
    """MutsuSekine lies outside the Mutsu Bay box, and OtsuSt1's name is the start of OtsuSt10's."""
    samples = [sample("a1", "2020-Asamushi", "2020-06-03"), sample("a2", "2021-Asamushi", "2021-06-03"), sample("ay", "AsamushiYachtHarbor", "2021-06-04", lat=40.91),
               *(sample(f"m{i}", "MutsuSekine", "2021-07-01", lat=41.375, lon=141.0) for i in range(3)),
               sample("s1", "OtsuSt1", "2021-07-01", lat=35.0, lon=135.9), sample("s10", "OtsuSt10", "2021-07-01", lat=35.0, lon=135.9),
               sample("o", "Okinoshima", "2021-07-01", lat=34.2, lon=130.1), sample("n", "NoPosition", "2021-07-01", lat=None, lon=None)]
    return of(tmp_path / "places", [{**s, "site_code": s["sample_id"].upper()} for s in samples], [det("a1", ANCHOVY)])


# -- which samples a place name means ------------------------------------------

@pytest.mark.parametrize("name, ids", [
    ("MutsuSekine", {"m0", "m1", "m2"}), ("mutsusekine ", {"m0", "m1", "m2"}), ("Mutsu Sekine", {"m0", "m1", "m2"}),
    ("Asamushi", {"a1", "a2"}), ("2020-Asamushi", {"a1"}), ("OtsuSt1", {"s1"}), ("OtsuSt", {"s1", "s10"}), ("AY", {"ay"}),
    ("2020 Asa", {"a1"}), ("Yacht", {"ay"}), ("Sekine", {"m0", "m1", "m2"}),
    ("Achth", set()), ("Shima", set()), ("Tsu", set()),  # only letters inside a word of a site name
    ("Oki", {"o"}),  # not Okinawa
    ("Asamushi, Aomori", {"a1", "a2"}), ("青森県むつ湾", {"a1", "a2", "ay"}), ("Onagawa, Miyagi and Okinoshima", {"o"}),
    ("むつ", {"a1", "a2", "ay"}), ("Ｍｕｔｓｕ　Ｂａｙ", {"a1", "a2", "ay"}), ("相模原", set()),
    ("Mutsu", {"a1", "a2", "ay"}), ("陸奥湾", {"a1", "a2", "ay"}), ("青森県", {"a1", "a2", "ay", "m0", "m1", "m2"}), ("Aomori Prefecture, Japan", {"a1", "a2", "ay", "m0", "m1", "m2"}),
    ("北", set()), ("Mori", set()), ("Sea of Japan", set()), (" - ", set())])
def test_a_site_comes_before_an_area_and_an_area_only_by_its_own_name(places, name, ids):
    assert set(places._select(place=name)[0].sample_id) == ids


MUTSU, SEKINE = {"a1", "a2", "ay"}, {"m0", "m1", "m2"}


@pytest.mark.parametrize("name, ids", [
    ("青森以外", {"s1", "s10", "o"}), ("青森県を除く", {"s1", "s10", "o"}), ("outside Aomori", {"s1", "s10", "o"}), ("Japan except Aomori", {"s1", "s10", "o"}), ("not in Aomori", {"s1", "s10", "o"}),
    ("Aomori except Mutsu Bay", SEKINE), ("陸奥湾以外の青森", SEKINE), ("青森（陸奥湾を除く）", SEKINE), ("青森の陸奥湾以外", SEKINE), ("Aomori (not Mutsu Bay)", SEKINE),
    ("everywhere except Aomori and Okinoshima", {"s1", "s10"}), ("青森とOkinoshima以外", {"s1", "s10"}), ("Aomori other than Asamushi", {"ay", *SEKINE}),
    ("except MutsuSekine", {*MUTSU, "s1", "s10", "o", "n"}),  # a site is known by its name, so a sample without a position stays
    ("青森をのぞく", {"s1", "s10", "o"}), ("non-Aomori", set()), ("Aomori (Mutsu Bay excluded)", set()),
    ("except Atlantis", set()), ("Atlantis except Aomori", set()), ("日本以外", set())])
def test_a_place_left_out_is_never_the_place_taken(places, name, ids):
    assert set(places._select(place=name)[0].sample_id) == ids


@pytest.mark.parametrize("name, ids", [
    ("Mutsu Bay and Okinoshima", {*MUTSU, "o"}), ("陸奥湾とOkinoshima", {*MUTSU, "o"}), ("Mutsu Bay & Atlantis", MUTSU), ("Mutsu Bay or Aomori", {*MUTSU, *SEKINE}),
    ("MutsuSekine, Okinoshima", {*SEKINE, "o"}), ("Sagami Bay, Aomori", {*MUTSU, *SEKINE}), ("Atlantis and Lemuria", set())])
def test_places_named_together_are_taken_together(places, name, ids):
    assert set(places._select(place=name)[0].sample_id) == ids


def test_which_places_were_joined_or_left_out_is_told(places):
    note = lambda name: places._select(place=name)[1][0]  # noqa: E731
    assert "samples of Mutsu Bay and Okinoshima were taken together" in note("Mutsu Bay and Okinoshima") and "look each up alone" in note("Mutsu Bay and Okinoshima")
    assert "only samples of Mutsu Bay" in note("Mutsu Bay and Atlantis") and "'Atlantis'" in note("Mutsu Bay and Atlantis")
    assert "without those of Aomori" in note("青森以外") and "1 sample(s) without a position" in note("青森以外") and "'Atlantis'" in note("except Atlantis")
    assert "'Atlantis'" in note("except Aomori and Atlantis")  # what couldn't be left out
    rows = {"samples_examined": 40, "top_taxa": [{"taxon": t, "rank": "species", "samples_with_taxon": 3} for t in "ab"]}
    title = lambda place: figures.build("detection_frequency", {"place": place}, rows, places.data)["place"]  # noqa: E731
    assert (title("青森以外"), title("Mutsu Bay and Okinoshima")) == ("Japan − Aomori", "Mutsu Bay + Okinoshima")


@pytest.mark.parametrize("place", ["Miyagi and Okinawa", "宮城、沖縄", "Miyagi and Onagawa"])
def test_a_series_is_of_one_area(places, place):
    assert "several areas" in places.area_sst_series(place)["error"]
    assert "not one of the named" in places.area_sst_series("東京以外")["error"]


def test_a_name_with_a_slip_is_told_what_it_may_be(places):
    assert "almost like it: Engraulis japonicus" in places.detection_frequency("Engraulis japonica")["error"]
    assert "almost like it" not in places.detection_frequency("Mola mola")["error"]


def test_counts_of_the_other_sites_need_no_adding_up(many, places):
    found = many.find_places("Japan")
    others = found["other_sites"]
    assert len(found["sites"]) == 10 and len(others["sites"]) == 40 and others["site_count"] == found["site_count"] - 10
    assert others["not_shown"]["sites"] == others["site_count"] - 40
    assert others["samples"] == 400 - sum(s["samples"] for s in found["sites"]) and "other_sites" not in places.find_places("Japan")
    found = places.list_samples(limit=2)
    assert found["site_count"] == 7 and found["samples_by_site"][0] == {"site": "MutsuSekine", "samples": 3} and sum(s["samples"] for s in found["samples_by_site"]) == found["total"]
    edna = many.overview()["edna"]
    assert edna["samples_and_negative_controls"] == edna["samples"] + edna["negative_controls"] == 400


def test_samples_sequenced_twice_and_the_accuracy_of_positions_are_told(places, many, mine):  # noqa: F811
    for found in (many.overview(), places.find_places("Aomori"), places.list_samples(), places.detection_frequency(), places.explain_limits("edna"), places.explain_limits("all")):
        assert any("sequenced twice" in line for line in found["limits"]) and any("9 × 11 km" in line for line in found["limits"])
    assert "sequenced twice" not in str(mine.my_samples()) + str(mine.my_detection_frequency()) + str(mine.my_datasets())  # about OCEAN's samples only


def test_samples_that_no_map_can_show_are_counted(places):
    assert places.list_samples()["samples_at_sites_without_position"] == 1 and "samples_at_sites_without_position" not in places.list_samples(place="Aomori")


def test_a_summary_of_temperatures_still_says_how_many_samples_there_are(places):
    places.data.samples["sst_c"] = [15.0, None] * 5
    found = places.sst_summary()
    assert (found["samples"], found["samples_with_sst"], found["samples_without_sst"]) == (10, 5, 5) and all("samples" not in group for group in found["groups"])


def test_a_mean_over_several_months_is_given(many):
    many.data.profiles.loc[many.data.profiles.date.dt.month == 3, "temperature_c"] = 40.0
    found = many.ctd_profiles(area="M", date_from="2024-02", date_to="2024-04")
    assert (found["mean"], found["min"], found["max"]) == (20.0, 10.0, 40.0)


@pytest.mark.parametrize("name", ["Japan", "japan", "日本", "全国"])
def test_all_of_japan_leaves_nothing_out(places, name):
    found = places.detection_frequency(place=name)
    assert found["samples_examined"] == 10 and "whole country" in found["notes"][0]
    assert places.find_places(name)["samples"] == 10


def test_every_site_gives_the_same_count_as_its_page(places):
    pages = EdnaPages(places.data)
    for site in pages.sites()["sites"]:
        assert places.detection_frequency(place=site["id"])["samples_examined"] == site["samples"], site["id"]


def test_how_a_place_was_read_is_always_told(places):
    note = lambda name: places._select(place=name)[1][0]  # noqa: E731
    assert "read as named area Mutsu Bay" in note("Mutsu") and "read as named area Aomori" in note("青森県")
    assert "exactly this name" in note("MutsuSekine") and "nothing was found" in note("Mori")
    assert "samples of OtsuSt1, OtsuSt10 were taken" in note("Otsu") and note("Mutsu Bay, Aomori").endswith("Also named but not used: Aomori.")


def test_a_note_names_the_first_sites_and_counts_the_rest(many):
    note = many._select(place="Site")[1][0]
    assert "samples of Site000, Site001, Site002, Site003, Site004 and 195 more sites were taken" in note


def test_a_persons_samples_from_abroad_are_said_to_be_included_in_japan():
    from assistant.own_data import OwnTools

    files = {"samples": b"sample_id,site,collected_at,lat,lon\nA,Phuket,2024-06-01 10:00,7.9,98.3\nB,Bise,2024-06-01 10:00,26.7,127.9\n", "detections": b"sample_id,taxon,reads\nA,Mugil cephalus,5\n"}
    row, = OwnTools([dataset(files=files)], None).my_samples(place="日本")["datasets"]
    assert row["total"] == 2 and "outside Japan" in row["notes"][0]


def test_an_area_series_is_not_given_for_a_site_that_only_sounds_like_it():
    assert match_area("MutsuSekine") is None and match_area("Japan") is None and match_area("Oki") is None
    assert match_area("南三陸町")[0] == "Shizugawa Bay"  # the longest name in it, not 三陸
    assert match_area("Tokyo")[0] == match_area("東京")[0] == "Tokyo Bay"


def test_a_ranking_is_titled_with_the_place_its_samples_are_from(places):
    rows = {"samples_examined": 40, "top_taxa": [{"taxon": t, "rank": "species", "samples_with_taxon": 3} for t in "ab"]}
    title = lambda place: figures.build("detection_frequency", {"place": place}, rows, places.data)["place"]  # noqa: E731
    assert (title("MutsuSekine"), title("陸奥湾"), title("Japan")) == ("MutsuSekine", "Mutsu Bay", None)
    assert (title("Sekine"), title("Otsu")) == ("MutsuSekine", "OtsuSt1 +1")  # the sites taken, not the text asked with


# -- maps ----------------------------------------------------------------------

@pytest.fixture
def many(tmp_path):
    """200 sites on a line; the fish only in the last ones by name, at every second one twice."""
    samples = [sample(f"{y}-{i}", f"{y}-Site{i:03d}", f"{y}-06-03", lat=30 + i * 0.05, lon=135) for i in range(200) for y in (2020, 2021)]
    found = [det(f"{y}-{i}", ANCHOVY) for i in range(150, 200) for y in (2020, 2021) if y == 2020 or i % 2]
    casts = pd.DataFrame([{"cast_id": f"2024-{m:02d}-{a}-s{s}", "area": a, "station": f"s{s}", "date": pd.Timestamp(2024, m, 5 + s), "depth": d, "temperature_c": 10.0}
                          for m in range(1, 13) for a in ("M", "O") for s in range(4) for d in range(0, 60, 5)])
    return of(tmp_path / "many", samples, found, casts)


@pytest.mark.parametrize("name, args", [("detection_frequency", {"taxon": ANCHOVY, "group_by": "site"}), ("list_samples", {})])
def test_a_map_holds_every_site_not_only_those_listed(many, client, name, args):  # noqa: F811
    result = getattr(many, name)(**args)
    figure = figures.build(name, args, result, many.data)
    assert len(figure["points"]) <= figures.MAX_POINTS and sum(p["samples"] for p in figure["points"]) == 400
    if args:
        assert sum(p["detected"] for p in figure["points"]) == result["samples_with_taxon"] == 75
    hidden = sum(int(p["label"].split(" +")[1]) for p in figure["points"] if " +" in p["label"])
    assert len(figure["points"]) + hidden == 200
    # A released version keeps charts of known kinds only with exactly these fields.
    assert set(figure) == {"kind", "taxon", "points"} and {k for p in figure["points"] for k in p} <= {"label", "lat", "lon", "samples", "detected"}
    assert save_post(client[0], "save", with_figures([figure])).status_code == 200


def test_a_map_of_few_sites_joins_only_those_at_one_position(places):
    args = {"taxon": ANCHOVY, "group_by": "site"}
    points = {p["label"]: (p["samples"], p["detected"]) for p in figures.build("detection_frequency", args, places.detection_frequency(**args), places.data)["points"]}
    assert points == {"Asamushi": (2, 1), "AsamushiYachtHarbor": (1, 0), "MutsuSekine": (3, 0), "OtsuSt1 +1": (2, 0), "Okinoshima": (1, 0)}


def test_a_persons_sites_at_one_position_share_a_point_and_none_is_called_missing():
    from assistant.own_data import OwnTools

    files = {"samples": b"sample_id,site,collected_at,lat,lon\nA,Top,2024-06-01 10:00,38.3,141.5\nB,Top,2024-06-02 10:00,38.3,141.5\nC,Bottom,2024-06-01 10:00,38.3,141.5\n"
             b"D,Nowhere,2024-06-01 10:00,,\n", "detections": b"sample_id,taxon,reads\nA,Mugil cephalus,5\n"}
    own = OwnTools([dataset(files=files)], None)
    figure, = figures.build_own("my_samples", {}, own.my_samples(), own)
    assert [(p["label"], p["samples"]) for p in figure["figure"]["points"]] == [("Top +1", 3)] and figure["not_shown"] == 1


def test_species_can_be_ranked_alone(tmp_path):
    names = [("Sebastes", "genus", 3), (ANCHOVY, "species", 2), ("Mugil cephalus", "species", 1)]
    tools = of(tmp_path / "ranks", [sample(f"s{i}", "Bise", "2020-06-03") for i in range(3)], [det(f"s{i}", name, rank) for name, rank, n in names for i in range(n)])
    assert [t["taxon"] for t in tools.detection_frequency()["top_taxa"]] == [name for name, _, _ in names]
    found = tools.detection_frequency(rank="Species")
    assert [(t["taxon"], t["samples_with_taxon"]) for t in found["top_taxa"]] == [(ANCHOVY, 2), ("Mugil cephalus", 1)]
    assert found["names_of_other_ranks_left_out"] == 1 and found["samples_examined"] == 3
    assert set(tools.detection_frequency(rank="species", group_by="year")["by_year"][0]) == {"year", "samples", ANCHOVY, "Mugil cephalus"}
    assert "species, genus" in tools.detection_frequency(rank="kind")["error"]


def test_a_species_found_mostly_as_its_genus_says_so(tmp_path):
    samples = [sample(f"s{i}", "Bise", "2020-06-03") for i in range(4)]
    tools = of(tmp_path / "bream", samples, [det("s0", "Takifugu rubripes", genus="Takifugu"), det("s1", "Takifugu", "genus", "Takifugu"), det("s2", "Takifugu", "genus", "Takifugu")])
    found = tools.detection_frequency("Takifugu rubripes")
    assert found["samples_with_taxon"] == 1 and (found["often_named_only_to_genus"]["genus"], found["often_named_only_to_genus"]["samples_with_genus"]) == ("Takifugu", 3)
    assert "often_named_only_to_genus" not in tools.detection_frequency("Takifugu")


def test_whole_genera_and_families_are_ranked_with_what_is_in_them(puffers):
    family, = puffers.detection_frequency(rank="family")["top_taxa"]
    assert family["samples_with_taxon"] == puffers.detection_frequency(family["taxon"])["samples_with_taxon"] and family["rank"] == "family"
    genera = puffers.detection_frequency(rank="genus")
    assert all(g["samples_with_taxon"] == puffers.detection_frequency(g["taxon"])["samples_with_taxon"] for g in genera["top_taxa"]) and "inside the genus" in genera["counting"]


# -- lists that are cut --------------------------------------------------------

def test_sites_are_listed_with_the_most_found_first_and_the_rest_is_counted(many):
    result = many.detection_frequency(taxon=ANCHOVY, group_by="site")
    assert result["groups"][0] == {"site": "Site151", "samples": 2, "detected": 2, "frequency": 1.0} and len(result["groups"]) == 60
    assert sum(g["detected"] for g in result["groups"]) == 75 and result["not_shown"]["groups"] == 140
    assert "groups" in result["not_shown"]["note"]


@pytest.mark.parametrize("name, args, key, shown, missing", [
    ("detection_frequency", {"group_by": "site"}, "by_site", 60, 140), ("ctd_profiles", {"group_by": "cast"}, "groups", 60, 36),
    ("list_samples", {}, "samples", 20, 380)])
def test_a_cut_list_says_how_many_are_missing(many, name, args, key, shown, missing):
    result = getattr(many, name)(**args)
    assert (len(result[key]), result["not_shown"][key]) == (shown, missing) and f"{key}: only" in result["not_shown"]["note"]


def test_satellite_temperatures_by_site_say_what_is_missing(many):
    many.data.samples["sst_c"] = 15.0
    result = many.sst_summary(group_by="site")
    assert len(result["groups"]) == 60 and result["not_shown"]["groups"] == 140 and result["groups"][0]["samples_with_sst"] == 2


def test_the_highest_and_lowest_site_are_found_beyond_the_cut_list(many):
    data = many.data.samples
    data["sst_c"] = data.site.str[-3:].astype(float) / 10
    drop = data[data.sample_id.isin(["2021-0", "2021-199", "2021-198"])].index  # few samples: far down in the list
    data.drop(index=drop, inplace=True)
    result = many.sst_summary(group_by="site")
    assert not {"Site000", "Site199"} & {g["site"] for g in result["groups"]}
    assert (result["site_count"], result["warmest_sites"][0]["site"], result["coolest_sites"][0]["site"]) == (200, "Site199", "Site000")
    found = many.detection_frequency(taxon=ANCHOVY, group_by="site")
    assert (found["site_count"], found["sites_with_taxon"]) == (200, 50) and found["highest_frequency_sites"][0]["frequency"] == 1.0
    assert many.detection_frequency(group_by="site")["site_count"] == 200
    few = many.detection_frequency(taxon=ANCHOVY, group_by="site", place="Site199")
    assert few["site_count"] == 1 and "highest_frequency_sites" not in few


def test_long_name_lists_are_cut_openly_and_whole_ones_say_nothing(tmp_path):
    species = [f"Fish {i:02d}" for i in range(40)]
    tools = of(tmp_path / "names", [sample("s1", "Bise", "2020-06-03")], [det("s1", name) for name in species])
    assert tools.detection_frequency(top=50)["not_shown"]["top_taxa"] == 10
    family = tools.detection_frequency(taxon="F")
    assert len(family["matched_as"]) == 10 and family["not_shown"]["matched_as"] == 30
    assert tools.sample_taxa("s1")["not_shown"]["taxa"] == 10
    assert "not_shown" not in tools.sample_taxa("s1", limit=50) and "not_shown" not in tools.detection_frequency(taxon="Fish 01")


def test_a_persons_sites_beyond_the_list_are_counted_and_all_on_the_map():
    from assistant.own_data import OwnTools

    rows = "".join(f"S{i},Spot {i:02d},2024-06-01 10:00,38.{i:02d},141.5\n" for i in range(80))
    files = {"samples": ("sample_id,site,collected_at,lat,lon\n" + rows).encode(), "detections": b"sample_id,taxon,reads\nS79,Engraulis japonicus,5\n"}
    own = OwnTools([dataset(files=files)], None)
    args = {"taxon": ANCHOVY, "group_by": "site"}
    result = own.my_detection_frequency(**args)
    row, = result["datasets"]
    assert row["groups"][0]["site"] == "Spot 79" and row["not_shown"]["groups"] == 20
    figure, = figures.build_own("my_detection_frequency", args, result, own)
    assert len(figure["figure"]["points"]) == 80 and figure["not_shown"] == 0
    overview, = own.my_datasets()["datasets"]
    assert (overview["site_count"], len(overview["sites"]), overview["not_shown"]["sites"]) == (80, 30, 50)


def test_a_result_too_long_for_the_model_counts_what_it_does_not_show(tmp_path):
    names = [f"Fish with a long name {i:02d}" for i in range(30)]
    tools = of(tmp_path / "long", [sample(f"s{i}", f"Site{i:03d}", "2020-06-03") for i in range(100)], [det(f"s{i}", name) for i in range(100) for name in names])
    result = tools.detection_frequency(group_by="site", top=30)
    before = json.dumps(result, default=str)
    text = fitted(result, 24_000)
    seen = json.loads(text)
    assert len(before) > 24_000 >= len(text) and len(seen["top_taxa"]) == 30 and 1 < len(seen["by_site"]) < 60
    assert len(seen["by_site"]) + seen["not_shown"]["by_site"] == 100 and json.dumps(result, default=str) == before
    assert json.loads(fitted({"a": 1}, 24_000)) == {"a": 1}


def test_each_dataset_of_a_long_result_counts_its_own_rest():
    rows = [{"n": i, "text": "x" * 100} for i in range(60)]
    seen = json.loads(fitted({"datasets": [{"total": 90, "shown": 60, "samples": rows, "not_shown": {"samples": 30, "note": "samples: only the oldest samples are listed."}}, {"groups": rows}]}, 5_000))
    one, two = seen["datasets"]
    assert len(one["samples"]) + one["not_shown"]["samples"] == 90 and one["shown"] == len(one["samples"])
    assert len(two["groups"]) + two["not_shown"]["groups"] == 60 and "groups: only the first are listed." == two["not_shown"]["note"]


def test_the_chat_sends_the_model_whole_text_with_the_right_count(many, monkeypatch):
    from types import SimpleNamespace

    from google.genai import types

    from assistant import agent

    monkeypatch.setattr(agent, "MAX_RESULT_CHARS", 3_000)
    turns = iter([types.Part(function_call=types.FunctionCall(name="detection_frequency", args={"taxon": ANCHOVY, "group_by": "site"})), types.Part(text="ok")])
    sent = []

    def reply(model, contents, config):
        sent.append(contents[-1])
        yield SimpleNamespace(usage_metadata=None, candidates=[SimpleNamespace(content=SimpleNamespace(parts=[next(turns)]))])
    chat = agent.Assistant.__new__(agent.Assistant)
    chat.tools, chat.model, chat.client = many, "m", SimpleNamespace(models=SimpleNamespace(generate_content_stream=reply))
    chat.functions = {"detection_frequency": many.detection_frequency}
    monkeypatch.setattr(chat, "_config", lambda *_: None)
    done = list(chat.stream([], "Where?"))[-1]
    seen = json.loads(sent[1].parts[0].function_response.response["result"])
    assert 0 < len(seen["groups"]) < 60 and len(seen["groups"]) + seen["not_shown"]["groups"] == 200
    assert sum(p["samples"] for p in done["figures"][0]["points"]) == 400


# -- values --------------------------------------------------------------------

def test_a_concentration_never_measured_is_missing_not_zero(tmp_path):
    rows = [{**det("s1", ANCHOVY), "copies_per_ml": 0.0}, {**det("s1", "Mugil cephalus"), "copies_per_ml": 2.5}]
    tools = of(tmp_path / "copies", [sample("s1", "Bise", "2020-06-03")], rows)
    assert {r["taxon"]: r["copies_per_ml"] for r in tools.sample_taxa("s1")["taxa"]} == {ANCHOVY: None, "Mugil cephalus": 2.5}


def test_the_next_build_keeps_unmeasured_concentrations_missing(tmp_path):
    folder = tmp_path / "p" / "run" / "20200603T0000-AMS-Asamushi"
    folder.mkdir(parents=True)
    meta = {"samp_name": "20200603T0000-AMS-Asamushi", "project_name": "ANEMONE P", "collection_date_utc": "2020-06-03T00:00:00Z", "lat_lon": "40.9 140.86"}
    with lzma.open(folder / "sample.tsv.xz", "wt") as out:
        out.write("key\tvalue\n" + "".join(f"{k}\t{v}\n" for k, v in meta.items()))
    fish = lambda name, reads, copies: f"Actinopteri\tO\tF\t{name.split()[0]}\t{name}\t{reads}\t{copies}\n"  # noqa: E731
    with lzma.open(folder / "community_qc3nn_target.tsv.xz", "wt") as out:
        out.write("class\torder\tfamily\tgenus\tspecies\tnreads\tncopiesperml\n" + fish(ANCHOVY, 5, "") + fish(ANCHOVY, 7, "") + fish("Mugil cephalus", 3, 1.5) + fish("Mugil cephalus", 4, 2))
    _, detections = build_edna(tmp_path)
    found = detections.set_index("taxon")
    assert found.reads.to_dict() == {ANCHOVY: 12, "Mugil cephalus": 7}
    assert pd.isna(found.copies_per_ml[ANCHOVY]) and found.copies_per_ml["Mugil cephalus"] == 3.5


@pytest.fixture
def puffers(tmp_path):
    samples = [sample(f"s{i}", "Bise", "2020-06-03") for i in range(4)]
    return of(tmp_path / "puffers", samples, [det("s0", "Takifugu", "genus", "Takifugu"), det("s1", "Takifugu rubripes", genus="Takifugu"),
                                              det("s2", "Takifugu", "genus", "Takifugu"), det("s2", "Takifugu rubripes", genus="Takifugu")])


def test_a_genus_has_both_numbers_and_says_which_is_which(puffers):
    found = puffers.detection_frequency(taxon="takifugu")
    assert (found["samples_with_taxon"], found["samples_where_not_identified_further"]) == (3, 2)
    assert (found["frequency"], found["frequency_where_not_identified_further"]) == (0.75, 0.5) and "samples_where_not_identified_further" in found["counting"]
    page, ranking = EdnaPages(puffers.data).taxon("Takifugu"), puffers.detection_frequency()
    top = next(r for r in ranking["top_taxa"] if r["taxon"] == "Takifugu")
    assert page["samples_detected"] == top["samples_with_taxon"] == found["samples_where_not_identified_further"] and "exactly" in ranking["counting"]
    species = puffers.detection_frequency(taxon="Takifugu rubripes")
    assert species["samples_with_taxon"] == 2 and "counting" not in species and "samples_where_not_identified_further" not in species


def test_a_comparison_counts_a_genus_the_same_way_with_and_without_a_taxon(puffers):
    from api.user_data_chat import frames
    from assistant.own_data import OwnDataset, OwnTools

    files = {"samples": b"sample_id,site,collected_at,lat,lon\nA,My bay,2024-06-01 10:00,40.9,140.86\nB,My bay,2024-06-02 10:00,40.9,140.86\n",
             "detections": b"sample_id,taxon,reads\nA,Takifugu,5\nB,Takifugu rubripes,5\n"}
    names = {"Takifugu": {"name": "Takifugu", "rank": "genus", "family": "F"}, "Takifugu rubripes": {"name": "Takifugu rubripes", "rank": "species", "family": "F"}}
    own = OwnTools([OwnDataset("a" * 32, "Survey", "", lambda: frames(files, "Asia/Tokyo", names))], puffers)
    asked, = own.compare_my_site("My bay", taxon="Takifugu")["datasets"]
    listed, = own.compare_my_site("My bay")["datasets"]
    row = next(r for r in listed["your_taxa"] if r["taxon"] == "Takifugu")
    assert (asked["yours"]["samples_with_taxon"], asked["ocean_nearby"]["samples_with_taxon"]) == (row["your_samples_with_taxon"], row["ocean_samples_with_taxon"]) == (2, 3)
    assert asked["counting"] == listed["counting"] and "Counted the same way" in asked["counting"]


def test_a_name_listed_twice_in_a_sample_is_one_taxon(tmp_path):
    twice = [{**det("s1", "Stichaeidae", "family"), "genus": g, "copies_per_ml": 1.5} for g in ("unidentified Stichaeidae", "unidentified Stichaeinae")]
    tools = of(tmp_path / "twice", [sample("s1", "Bise", "2020-06-03")], [*twice, det("s1", ANCHOVY)])
    found = tools.sample_taxa("s1")
    assert found["taxa_total"] == 2 and found["by_rank"] == {"family": 1, "species": 1}
    assert (found["taxa"][0]["taxon"], found["taxa"][0]["reads"], found["taxa"][0]["copies_per_ml"]) == ("Stichaeidae", 20, 3.0)
    assert tools.list_samples()["samples"][0]["taxa_detected"] == 2


def test_the_overview_counts_sites_and_taxa_as_the_pages_do(tmp_path, many):
    casts = many.data.profiles
    tools = of(tmp_path / "overview", [sample("s1", "2020-Bise", "2020-06-03"), sample("s2", "2021-Bise", "2021-06-03"), sample("nc", "Bise", "2020-06-03", control=True)],
               [det("s1", ANCHOVY), det("nc", "Control only fish")], casts)
    found, pages = tools.overview()["edna"], EdnaPages(tools.data).coverage()
    assert (found["site_names"], found["taxa"]) == (pages["sites"], pages["taxa"]) == (1, 1)


def test_depths_are_listed_from_the_surface_down(many):
    assert [g["depth"] for g in many.ctd_profiles(group_by="depth")["groups"]] == [f"{d}–{d + 5} m" for d in range(0, 60, 5)]


# -- a name OCEAN's data doesn't have ------------------------------------------

def test_a_name_ocean_does_not_know_is_not_a_zero(places):
    for args in ({}, {"group_by": "site"}, {"place": "MutsuSekine"}):
        result = places.detection_frequency("マハゼ", **args)
        assert "マハゼ" in result["error"] and "not a zero" in result["error"]
        assert "samples_with_taxon" not in result and "frequency" not in result and "groups" not in result
        assert figures.build("detection_frequency", {"taxon": "マハゼ", **args}, result, places.data) is None


def test_a_known_name_not_found_at_a_place_is_still_a_zero(places):
    result = places.detection_frequency(ANCHOVY, place="MutsuSekine")
    assert "error" not in result and (result["samples_with_taxon"], result["samples_examined"]) == (0, 3)


# -- periods -------------------------------------------------------------------

@pytest.mark.parametrize("start, end, ids", [
    ("2021-06", "2021-06", {"a2", "ay"}), ("2021", "2021", {"a2", "ay", "m0", "m1", "m2", "s1", "s10", "o", "n"}), ("2020", "2021-06", {"a1", "a2", "ay"}),
    ("2021-06-04", "2021-06-04", {"ay"}), ("2021-06-03", "2021-06-03T09:00", {"a2"}), (None, "2020", {"a1"}),
])
def test_a_month_or_year_as_the_end_is_counted_whole(places, start, end, ids):
    found = places.list_samples(date_from=start, date_to=end, limit=50)
    assert {row["sample_id"] for row in found["samples"]} == ids
    figure = figures._period({"date_from": start, "date_to": end})
    assert figure["date_to"] == {"2021-06": "2021-06-30", "2021": "2021-12-31", "2020": "2020-12-31"}.get(end, end[:10])


def test_casts_of_a_whole_month_are_found(tmp_path):
    casts = pd.DataFrame([{"cast_id": f"c{day}", "area": "Mutsu", "station": "s1", "date": pd.Timestamp(2024, 6, day), "depth": 1.0, "temperature_c": 10.0 + day} for day in (1, 15, 30)])
    tools = of(tmp_path / "casts", [sample("a", "Pier", "2021-06-01")], [det("a", ANCHOVY)], casts)
    groups = tools.ctd_profiles(area="Mutsu", date_from="2024-06", date_to="2024-06")["groups"]
    assert [row["observations"] for row in groups] == [3]


@pytest.mark.parametrize("name, args, known", [
    ("detection_frequency", {"taxon": ANCHOVY}, "season"), ("detection_frequency", {}, "season"), ("sst_summary", {}, "site"),
    ("area_sst_series", {"place": "Mutsu Bay"}, "year"), ("ctd_profiles", {}, "station")])
def test_a_grouping_a_lookup_does_not_have_is_said_not_replaced(many, name, args, known):
    error = getattr(many, name)(**args, group_by="decade")["error"]
    assert "Can't group by 'decade'" in error and known in error


def test_seasons_of_a_series_and_stations_of_casts(many):
    days = pd.date_range("2020-01-01", "2021-12-31")
    many.data.area_sst = pd.DataFrame({"area": "Mutsu Bay", "lat": 40.9, "lon": 140.8, "day": days, "sst_c": days.month.astype(float)})
    seasons = {row["season"]: row for row in many.area_sst_series("Mutsu Bay", group_by="season")["groups"]}
    assert set(seasons) == {"winter", "spring", "summer", "autumn"} and (seasons["winter"]["min"], seasons["winter"]["max"], seasons["summer"]["days"]) == (1, 12, 184)
    many.data.profiles.drop(index=many.data.profiles[(many.data.profiles.station != "s3") & (many.data.profiles.depth > 40)].index, inplace=True)
    found = many.ctd_profiles(group_by="station")
    assert found["max_depth_m"] == 55 and {row["station"]: row["max_depth_m"] for row in found["groups"]}["O s3"] == 55 and found["groups"][0]["max_depth_m"] == 40
    assert [row["year"] for row in many.ctd_profiles(group_by="year")["groups"]] == [2024]
    assert "each of these areas" in many.ctd_profiles(station="s3")["note"] and many.ctd_profiles(station="s3")["areas"] == ["M", "O"]
    assert "note" not in many.ctd_profiles("O", station="s3") and "note" not in many.ctd_profiles()


@pytest.mark.parametrize("place, start, told", [
    ("Mutsu Bay", None, True), ("青森", "2017-04", True), ("Mutsu Bay", "2017-05-01", False), ("Mutsu Bay", "2018", False), ("Miyagi", None, False)])
def test_the_odd_first_months_of_2017_are_pointed_out(many, place, start, told):
    days = pd.date_range("2017-01-01", "2018-12-31")
    many.data.area_sst = pd.concat([pd.DataFrame({"area": area, "lat": 40.9, "lon": 140.8, "day": days, "sst_c": 9.0}) for area in ("Mutsu Bay", "Aomori", "Miyagi")])
    found = many.area_sst_series(place, start)
    assert ("odd_values" in found) == told and found["days_with_sst"] == len(days[days >= (start or "2017")])


def test_days_outside_the_satellite_series_are_not_missing_days(places):
    days = pd.date_range("2023-12-01", "2023-12-31")
    pd.DataFrame({"area": "Mutsu Bay", "lat": 41.0, "lon": 141.0, "day": days, "sst_c": [None if d.day == 5 else 8.0 for d in days]}).to_parquet(places.data.root / "area_sst.parquet")
    result = places.area_sst_series("Mutsu Bay", "2023-12", "2024-12")
    assert (result["calendar_days"], result["missing_days"], result["missing_dates"]) == (31, 1, ["2023-12-05"])
    assert result["period"] == result["series"] == ["2023-12-01", "2023-12-31"]
    outside = places.area_sst_series("Mutsu Bay", "2024", "2024")
    assert "2023-12-31" in outside["error"] and "missing_days" not in outside


@pytest.mark.parametrize("written", ["Engraulis_japonicus", " engraulis   japonicus "])
def test_a_name_with_other_spaces_is_the_same_name(places, written):
    assert places.detection_frequency(written)["samples_with_taxon"] == 1


def test_a_limit_below_one_still_lists_a_sample(places):
    assert places.list_samples(limit=-5)["shown"] == 1
