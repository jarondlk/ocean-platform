"""Charts and maps for chat answers come from tool results only, and a bad result gives no figure."""
from assistant import figures
from assistant.tools import Tools, OceanData
from tests.test_edna_pages import data  # noqa: F401  (fixture)


def test_detection_share_by_year_uses_the_tool_counts(data):  # noqa: F811
    tools = Tools(OceanData(data))
    args = {"taxon": "Engraulis japonicus", "group_by": "year"}
    figure = figures.build("detection_frequency", args, tools.detection_frequency(**args), tools.data)
    assert figure == {"kind": "share", "by": "year", "taxon": "Engraulis japonicus",
                      "columns": [{"key": "2020", "samples": 1, "detected": 1}, {"key": "2021", "samples": 2, "detected": 1}]}


def test_site_groups_and_sample_lists_become_maps(data):  # noqa: F811
    tools = Tools(OceanData(data))
    args = {"taxon": "Engraulis japonicus", "group_by": "site"}
    figure = figures.build("detection_frequency", args, tools.detection_frequency(**args), tools.data)
    assert figure["kind"] == "map" and {p["label"] for p in figure["points"]} == {"Asamushi", "Otsuchi-Surface"}
    asamushi = next(p for p in figure["points"] if p["label"] == "Asamushi")
    assert (asamushi["samples"], asamushi["detected"]) == (2, 1)
    samples = figures.build("list_samples", {}, tools.list_samples(), tools.data)
    assert samples["kind"] == "map" and sum(p["samples"] for p in samples["points"]) == 3


def test_no_figure_for_errors_odd_shapes_or_other_tools(data):  # noqa: F811
    tools = Tools(OceanData(data))
    assert figures.build("detection_frequency", {"group_by": "year"}, {"error": "x"}, tools.data) is None
    assert figures.build("detection_frequency", {"group_by": "year"}, {"taxon": "x", "groups": [{"year": 2020}]}, tools.data) is None
    assert figures.build("detection_frequency", {"group_by": "year"}, "not a dict", tools.data) is None
    assert figures.build("sample_taxa", {}, {"taxa": []}, tools.data) is None
    split = {"taxon": "x", "split_at_c": 18.5, "groups": [{"group": "cooler", "samples": 4, "samples_with_taxon": 1},
                                                         {"group": "warmer", "samples": 4, "samples_with_taxon": 3}]}
    assert figures.build("compare_by_sst", {}, split, tools.data)["by"] == "sst"


def test_only_the_last_few_distinct_figures_are_kept():
    many = [{"kind": "map", "taxon": None, "points": [{"n": i}]} for i in range(5)]
    assert figures.keep(many + [many[4]]) == many[2:]
