"""Charts for a person's own data: counted right, named, and never mixed with OCEAN's (no model, no network)."""
import json
from types import SimpleNamespace

from google.genai import types

from assistant import figures
from assistant.own_data import OwnDataset, OwnTools
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)
from tests.test_saved_chats import client, post as save_post, with_figures  # noqa: F401  (fixture)
from tests.test_user_data_chat import FILES, assistant, dataset, mine  # noqa: F401  (fixtures)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

ANCHOVY = "Engraulis japonicus"


def ask(own, name, **args):
    return figures.build_own(name, args, getattr(own, name)(**args), own)


def test_detections_by_month_name_their_dataset(mine):  # noqa: F811
    assert ask(mine, "my_detection_frequency", taxon=ANCHOVY, group_by="month") == [
        {"kind": "own", "dataset": "Survey", "not_shown": 0, "figure": {"kind": "share", "by": "month", "taxon": ANCHOVY, "columns": [
            {"key": "6", "samples": 4, "detected": 3}, {"key": "7", "samples": 2, "detected": 1}]}}]


def test_the_ranking_of_their_own_taxa_names_the_dataset_and_can_be_saved(mine, client):  # noqa: F811
    (found,) = ask(mine, "my_detection_frequency", years=[2024, 2023], months=[6, 7], date_to="2030-01-01")
    counts = mine.my_detection_frequency()["datasets"][0]
    assert found["dataset"] == "Survey" and found["figure"]["samples"] == counts["samples_examined"] == 6
    assert [(t["taxon"], t["detected"]) for t in found["figure"]["taxa"]] == [(r["taxon"], r["samples_with_taxon"]) for r in counts["top_taxa"]]
    assert ask(mine, "my_detection_frequency", group_by="month") == []
    http, _ = client
    assert save_post(http, "save", with_figures([found, found["figure"]])).status_code == 200
    assert save_post(http, "save", with_figures([{**found["figure"], "taxa": found["figure"]["taxa"][:1]}])).status_code == 422


def test_sites_become_a_map_with_the_persons_own_names(mine):  # noqa: F811
    (found,) = ask(mine, "my_detection_frequency", taxon=ANCHOVY, group_by="site")
    assert {p["label"]: (p["lat"], p["lon"], p["samples"], p["detected"]) for p in found["figure"]["points"]} == {
        "Mock Bay": (38.31, 141.52, 3, 2), "Mock Cape": (38.25, 141.6, 3, 2)}


def test_a_map_counts_every_matching_sample_not_only_those_listed(mine):  # noqa: F811
    (found,) = ask(mine, "my_samples", months=[6], limit=1)
    assert {p["label"]: p["samples"] for p in found["figure"]["points"]} == {"Mock Bay": 2, "Mock Cape": 2}
    (found,) = ask(mine, "my_datasets")
    assert {p["label"]: p["samples"] for p in found["figure"]["points"]} == {"Mock Bay": 3, "Mock Cape": 3}


def test_sites_without_coordinates_are_counted_as_not_shown(ocean):  # noqa: F811
    files = {**FILES, "samples": FILES["samples"].replace(b"38.25,141.6", b",")}
    (found,) = ask(OwnTools([dataset(files=files)], ocean), "my_samples")
    assert [p["label"] for p in found["figure"]["points"]] == ["Mock Bay"] and found["not_shown"] == 1


def test_a_comparison_keeps_two_shares(mine):  # noqa: F811
    args = {"site": "Mock Bay", "taxon": ANCHOVY, "radius_km": 300}
    (found,) = ask(mine, "compare_my_site", **args, same_months=True)
    assert found["figure"] == {"kind": "compare", "taxon": ANCHOVY, "site": "Mock Bay", "radius_km": 300.0, "months": [6, 7],
                               "yours": {"samples": 3, "detected": 2}, "ocean": {"samples": 2, "detected": 1}}
    assert ask(mine, "compare_my_site", **args)[0]["figure"]["months"] is None


def test_nothing_is_drawn_where_a_zero_would_mislead(mine):  # noqa: F811
    assert ask(mine, "my_detection_frequency", taxon="Not a fish", group_by="month") == []
    assert ask(mine, "compare_my_site", site="Mock Bay", taxon="Mystery fish", radius_km=300) == []  # not in OCEAN's data
    assert ask(mine, "compare_my_site", site="Mock Bay", taxon=ANCHOVY, radius_km=5) == []  # no OCEAN samples there
    assert ask(mine, "my_samples", place="Nowhere") == []
    assert figures.build_own("my_samples", {}, {"datasets": [{}], "sources": [{}]}, mine) == []


def test_each_dataset_has_its_own_chart_even_with_the_same_name(ocean):  # noqa: F811
    smaller = {**FILES, "samples": b"\n".join(line for line in FILES["samples"].split(b"\n") if b"Mock Cape" not in line)}
    own = OwnTools([dataset(), dataset(identifier="b" * 32, files=smaller)], ocean)
    first, second = ask(own, "my_samples")
    assert first["dataset"] == second["dataset"] == "Survey"
    assert (len(first["figure"]["points"]), len(second["figure"]["points"])) == (2, 1)
    many = OwnTools([OwnDataset(f"{i:032d}", f"S{i}", "", dataset().load) for i in range(5)], ocean)
    assert len(ask(many, "my_samples")) == figures.MAX_FIGURES


def answer(assistant, own, *calls):  # noqa: F811
    """What the page gets when the model makes these lookups, one per step, and then answers."""
    turns = iter([*(types.Part(function_call=types.FunctionCall(name=n, args=a)) for n, a in calls), types.Part(text="ok")])

    def reply(model, contents, config):
        yield SimpleNamespace(usage_metadata=None, candidates=[SimpleNamespace(content=SimpleNamespace(parts=[next(turns)]))])
    assistant.client.models.generate_content_stream = reply
    return list(assistant.stream([], "Hi", own))[-1]["figures"]


def test_an_answer_carries_both_kinds_apart(assistant, mine):  # noqa: F811
    by_month = {"taxon": ANCHOVY, "group_by": "month"}
    ocean_chart, own_chart = answer(assistant, mine, ("my_datasets", {}), ("detection_frequency", by_month), ("my_detection_frequency", by_month))
    assert ocean_chart["kind"] == "share" and own_chart["kind"] == "own"
    assert "Survey" not in json.dumps(ocean_chart)
    # The overview's map only when the answer used nothing else.
    (only,) = answer(assistant, mine, ("my_datasets", {}))
    assert only["figure"]["kind"] == "map"
    assert answer(assistant, mine) == []


def test_own_charts_are_saved_as_built_and_nothing_else_is(client, mine):  # noqa: F811
    client, _ = client  # noqa: F811
    built = [*ask(mine, "my_detection_frequency", taxon=ANCHOVY, group_by="month"), *ask(mine, "my_samples"),
             *ask(mine, "compare_my_site", site="Mock Bay", taxon=ANCHOVY, radius_km=300)]
    assert save_post(client, "save", with_figures(built)).status_code == 200
    opened = save_post(client, "get", {"id": "cabc123"}).json()["chat"]
    assert opened["messages"][1]["figures"] == built
    for bad in ({**built[0], "figure": built[0]}, {**built[0], "dataset": None}, {**built[0], "note": "x"}, built[2]["figure"]):
        assert save_post(client, "save", with_figures([bad])).status_code == 422
