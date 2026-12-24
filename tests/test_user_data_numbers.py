"""Rates, sites, months and comparisons of a person's own data against a count made here, by other means, from invented surveys.

The expected numbers never come from the code under test: `Survey` draws a survey and counts it with plain Python, and
the same survey is then written out in every layout the upload accepts.
"""
from collections import Counter
import csv
from datetime import datetime, timedelta
import io
import random

import pytest

from api.user_data_chat import frames
from api.user_data_checks import check
from api.user_data_names import KnownNames
from api.user_data_sites import site_page, taxon_in
from assistant import figures
from assistant.own_data import OwnDataset, OwnTools
from tests.test_assistant_tools import tools as ocean  # noqa: F401  (fixture)

TAXA = [{"name": n, "rank": r, "family": f} for n, r, f in (
    ("Engraulis japonicus", "species", "Engraulidae"), ("Mugil cephalus", "species", "Mugilidae"), ("Takifugu", "genus", "Tetraodontidae"),
    ("Takifugu niphobles", "species", "Tetraodontidae"), ("Sebastes inermis", "species", "Sebastidae"))]
KNOWN = KnownNames(TAXA)
FISH = [t["name"] for t in TAXA] + ["Inventus fictus"]
SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


class Survey:
    """Water samples around midnight and the turn of the year, controls, empty samples, and fish found in two variants."""

    def __init__(self, seed):
        pick = random.Random(seed)
        self.samples, self.reads = [], {}
        for i in range(40):
            local = datetime(2023, 12, 30) + timedelta(days=pick.choice((0, 1, 2, 3, 40, 200, 367)), hours=pick.randrange(24), minutes=pick.randrange(60))
            site = pick.choice(("松島湾", "Bay, north", "Cape"))
            self.samples.append({"id": f"S{i:02d}", "site": site, "local": local, "utc": local - timedelta(hours=9), "control": i % 9 == 4,
                                 "lat": {"松島湾": 38.31, "Bay, north": 38.4, "Cape": 38.25}[site] + pick.randrange(5) / 1000, "lon": 141.5 + pick.randrange(5) / 1000})
            if i % 7:  # the others have no detections at all
                for fish in FISH:
                    if pick.random() < 0.4:
                        self.reads[f"S{i:02d}", fish] = [pick.randrange(1, 500) for _ in range(pick.choice((1, 1, 2)))]

    water = property(lambda self: [s for s in self.samples if not s["control"]])

    def counts(self, fish, group=None, among=None):
        """{group: (samples, samples with the fish)}; with no group, one such pair."""
        chosen, hit = among or self.water, {i for i, name in self.reads if name == fish}
        if group is None:
            return len(chosen), sum(s["id"] in hit for s in chosen)
        total, found = Counter(map(group, chosen)), Counter(group(s) for s in chosen if s["id"] in hit)
        return {key: (n, found[key]) for key, n in total.items()}

    # -- the same survey in different layouts ------------------------------
    def sample_file(self, delimiter=",", encoding="utf-8", japanese=False, slash=False):
        names = ["試料番号", "調査地点", "採水日時", "緯度", "経度", "陰性対照"] if japanese else ["sample_id", "site", "collected_at", "lat", "lon", "is_control"]
        form = "%Y/%m/%d %H:%M" if slash else "%Y-%m-%d %H:%M"
        return text([names] + [[s["id"], s["site"], s["local"].strftime(form), s["lat"], s["lon"], "yes" if s["control"] else ""] for s in self.samples], delimiter, encoding)

    def long(self, delimiter=",", encoding="utf-8"):
        rows = [[i, fish, f"asv{fish[:3]}{k}", n] for (i, fish), many in self.reads.items() for k, n in enumerate(many)]
        random.Random(1).shuffle(rows)
        return text([["sample_id", "taxon", "asv_id", "reads"]] + rows, delimiter, encoding)

    def wide(self, delimiter=",", encoding="utf-8"):
        ids, rows = [s["id"] for s in self.samples], []
        for fish in FISH:
            for k in range(2):
                rows.append([fish, *[(self.reads.get((i, fish), []) + ["", ""])[k] for i in ids]])
        return text([["学名", *ids]] + rows + [["Total", *[1] * len(ids)]], delimiter, encoding)

    def matrix(self, delimiter=",", encoding="utf-8"):
        return text([["", *FISH]] + [[s["id"], *[sum(self.reads.get((s["id"], f), [0])) for f in FISH]] for s in self.samples], delimiter, encoding)


def text(rows, delimiter, encoding):
    out = io.StringIO()
    csv.writer(out, delimiter=delimiter).writerows(rows)
    return out.getvalue().encode(encoding)


LAYOUTS = {
    "template": lambda s: (s.sample_file(), s.long()),
    "wide, tabs, Shift-JIS, Japanese names": lambda s: (s.sample_file("\t", "cp932", japanese=True, slash=True), s.wide("\t", "cp932")),
    "matrix from R, byte-order mark": lambda s: (s.sample_file(encoding="utf-8-sig"), s.matrix(encoding="utf-8-sig")),
    "one of each": lambda s: (s.sample_file(encoding="cp932"), s.wide("\t")),
}


@pytest.fixture(params=[(layout, seed) for layout in LAYOUTS for seed in (1, 2)], ids=lambda p: f"{p[0]}-{p[1]}")
def case(request):
    layout, seed = request.param
    survey = Survey(seed)
    files = dict(zip(("samples", "detections"), LAYOUTS[layout](survey)))
    report = check("edna", files, "Asia/Tokyo")
    assert report["ok"], report["problems"]
    names = {written: KNOWN.rows[name] for written, name in KNOWN.matched(report["names"], {}).items()}
    return survey, files, report, names


def share(samples, detected):
    return {"samples": samples, "detected": detected, "share": round(detected / samples, 4)}


def test_the_check_counts_what_is_in_the_files(case):
    survey, _, report, _ = case
    summary, days = report["summary"], sorted(s["utc"].date().isoformat() for s in survey.samples)
    found = {i for i, _ in survey.reads}
    assert summary["samples"] == 40 and summary["controls"] == sum(s["control"] for s in survey.samples) and summary["with_coordinates"] == 40
    assert (summary["first"], summary["last"]) == (days[0], days[-1])
    assert summary["reads"] == sum(map(sum, survey.reads.values())) and summary["detections"] >= len(survey.reads)
    assert summary["samples_without_detections"] == sum(s["id"] not in found for s in survey.water)
    assert dict(report["sites"]) == Counter(s["site"] for s in survey.water)


def test_species_pages_agree_with_the_hand_count(case):
    survey, files, _, _ = case
    for fish in FISH:
        page = taxon_in(files, "Asia/Tokyo", {fish})
        assert {k: page[k] for k in ("samples", "detected", "share")} == share(*survey.counts(fish))
        assert {m.pop("month"): m for m in page["by_month"]} == {m: share(*n) for m, n in survey.counts(fish, lambda s: s["utc"].month).items()}
        by_site = {site: n for site, n in survey.counts(fish, lambda s: s["site"]).items() if n[1]}
        assert {s["site"]: (s["samples"], s["detected"]) for s in page["sites"]} == by_site
        for site in page["sites"]:
            days = [s["utc"].date().isoformat() for s in survey.water if s["site"] == site["site"] and (s["id"], fish) in survey.reads]
            assert (site["first"], site["last"]) == (min(days), max(days))


def test_site_pages_agree_with_the_hand_count(case):
    survey, files, _, names = case
    for site in {s["site"] for s in survey.water}:
        here = [s for s in survey.water if s["site"] == site]
        page = site_page(files, "Asia/Tokyo", site, names)
        assert page["samples"] == len(here)
        assert {m["month"]: m["samples"] for m in page["samples_by_month"]} == Counter(s["utc"].strftime("%Y-%m") for s in here)
        expected = {fish: survey.counts(fish, among=here)[1] for fish in FISH}
        assert {t["name"]: t["samples_detected"] for t in page["taxa_found"]} == {fish: n for fish, n in expected.items() if n}
        assert page["taxa"] == sum(n > 0 for n in expected.values())
        assert all(t["share"] == round(t["samples_detected"] / len(here), 4) and t["own"] is (t["name"] == "Inventus fictus") for t in page["taxa_found"])
        middle = sorted(s["lat"] for s in here)
        assert page["lat"] == pytest.approx((middle[(len(middle) - 1) // 2] + middle[len(middle) // 2]) / 2, abs=1e-5)


def test_the_chat_and_its_charts_agree_with_the_hand_count(case, ocean):  # noqa: F811
    survey, files, _, names = case
    own = OwnTools([OwnDataset("a" * 32, "Survey", "", lambda: frames(files, "Asia/Tokyo", names))], ocean)
    groups = {"month": lambda s: s["utc"].month, "year": lambda s: s["utc"].year, "season": lambda s: SEASON[s["utc"].month], "site": lambda s: s["site"]}
    for fish in FISH:
        for by, group in groups.items():
            args = {"taxon": fish, "group_by": by}
            (row,) = own.my_detection_frequency(**args)["datasets"]
            if fish == "Takifugu":  # asked by genus, the species in it count too: see the next test
                continue
            assert (row["samples_examined"], row["samples_with_taxon"]) == survey.counts(fish)
            expected = survey.counts(fish, group)
            assert {g[by]: (g["samples"], g["detected"]) for g in row["groups"]} == expected
            (drawn,) = figures.build_own("my_detection_frequency", args, {"datasets": [row], "sources": [own.datasets[0].source]}, own)
            marks = drawn["figure"]["points"] if by == "site" else drawn["figure"]["columns"]
            assert {m["label" if by == "site" else "key"]: (m["samples"], m["detected"]) for m in marks} == {str(k): n for k, n in expected.items()}
    (whole,) = own.my_datasets()["datasets"]
    assert whole["samples"] == len(survey.water) and {s["site"]: s["samples"] for s in whole["sites"]} == Counter(s["site"] for s in survey.water)


def test_a_genus_in_the_chat_includes_its_species(ocean):  # noqa: F811
    survey = Survey(1)
    files = {"samples": survey.sample_file(), "detections": survey.long()}
    own = OwnTools([OwnDataset("a" * 32, "Survey", "", lambda: frames(files, "Asia/Tokyo", KNOWN.rows))], ocean)
    either = {i for i, fish in survey.reads if fish.startswith("Takifugu")}
    assert own.my_detection_frequency(taxon="Takifugu")["datasets"][0]["samples_with_taxon"] == sum(s["id"] in either for s in survey.water)


def test_a_comparison_agrees_with_a_count_of_each_side(ocean):  # noqa: F811
    survey = Survey(2)
    files = {"samples": survey.sample_file(), "detections": survey.long()}
    own = OwnTools([OwnDataset("a" * 32, "Survey", "", lambda: frames(files, "Asia/Tokyo", KNOWN.rows))], ocean)
    here = [s for s in survey.water if s["site"] == "Cape"]
    (row,) = own.compare_my_site("Cape", taxon="Engraulis japonicus", radius_km=300, same_months=True)["datasets"]
    samples, detected = survey.counts("Engraulis japonicus", among=here)
    assert (row["yours"]["samples"], row["yours"]["samples_with_taxon"]) == (samples, detected)
    months = {s["utc"].month for s in here}
    near = {s["site"] for s in row["ocean_sites"]}
    theirs = [s for s in ocean.data.samples.to_dict("records") if not s["is_control"] and s["month"] in months and any(s["site"].endswith(name) for name in near)]
    hit = {d["sample_id"] for d in ocean.data.detections.to_dict("records") if d["taxon"] == "Engraulis japonicus"}
    assert row["ocean_nearby"]["samples"] == len(theirs) and row["ocean_nearby"]["samples_with_taxon"] == sum(s["sample_id"] in hit for s in theirs)


# -- one thing at a time ------------------------------------------------------------

HEAD = "sample_id,site,collected_at,lat,lon\n"


def one(ocean, samples, detections, answers=None, zone="Asia/Tokyo"):  # noqa: F811
    files = {"samples": samples.encode(), "detections": detections.encode()}
    report = check("edna", files, zone)
    names = {written: KNOWN.rows[name] for written, name in KNOWN.matched(report["names"], answers or {}).items()}
    return report, files, names, OwnTools([OwnDataset("a" * 32, "Survey", "", lambda: frames(files, zone, names))], ocean)


def row_of(result):
    return result["datasets"][0]


BAY = HEAD + "A1,Bay,2024-06-01 12:00,38.3,141.5\n"


def test_the_same_moment_is_the_same_day_however_its_zone_is_given(ocean):  # noqa: F811
    for when, zone in (("2024-01-01 08:59", "Asia/Tokyo"), ("2023-12-31 23:59", "UTC"), ("2024-01-01T08:59+09:00", None), ("2023-12-31T23:59Z", "Asia/Tokyo"), ("20231231 23:59", "UTC")):
        report, files, names, _ = one(ocean, HEAD + f"A1,Bay,{when},38.3,141.5\n", "sample_id,taxon,reads\nA1,Mugil cephalus,3\n", zone=zone)
        assert report["summary"]["first"] == "2023-12-31"
        assert site_page(files, zone, "Bay", names)["samples_by_month"] == [{"month": "2023-12", "samples": 1}]


@pytest.mark.xfail(strict=True, reason="Any column of whole numbers in a samples-as-rows table is read as a species, so 'Temperature' is found in every sample")
def test_a_column_of_measurements_is_not_a_fish():
    report = check("edna", {"samples": (BAY + "A2,Bay,2024-06-02 12:00,38.3,141.5\n").encode(),
                            "detections": b"sample_id,Replicate,Temperature,Mugil cephalus\nA1,1,21,3\nA2,1,22,0\n"}, "Asia/Tokyo")
    assert [name for name, _ in report["names"]] == ["Mugil cephalus"] or not report["ok"]


@pytest.mark.xfail(strict=True, reason="Names beyond the 2,000 kept in the report are treated as unmatched, so a fish OCEAN has shows as 0% on its page")
def test_a_fish_beyond_the_stored_names_is_not_reported_as_absent(ocean):  # noqa: F811
    many = "".join(f"A1,Inventus fictus{i},5\nA2,Inventus fictus{i},5\n" for i in range(2100))
    report, _, names, own = one(ocean, BAY + "A2,Bay,2024-06-02 12:00,38.3,141.5\n", "sample_id,taxon,reads\n" + many + "A1,Mugil cephalus,3\n")
    assert report["ok"]
    assert "Mugil cephalus" in names and not row_of(own.my_sample_taxa("A1"))["taxa"][-1]["not_matched"]


@pytest.mark.xfail(strict=True, reason="Sites beyond the 20,000 characters kept in the report vanish from every list and page without a word")
def test_sites_left_out_of_the_list_are_mentioned():
    rows = "".join(f"A{i},松島湾調査地点その{i:04d}番,2024-06-01 12:00,38.3,141.5\n" for i in range(1200))
    report = check("edna", {"samples": (HEAD + rows).encode(), "detections": b"sample_id,taxon,reads\nA1,Mugil cephalus,3\n"}, "Asia/Tokyo")
    assert len(report["sites"]) == report["summary"]["sites"] or [p for p in report["problems"] if p["code"] != "no_empty_samples"]


@pytest.mark.xfail(strict=True, reason="A site whose name has a line break in it (Alt+Enter in Excel) is counted in the summary but is on no list, map or page")
def test_a_site_name_with_a_line_break_is_listed_or_refused():
    report = check("edna", {"samples": (HEAD + 'A1,"Bay\nNorth",2024-06-01 12:00,38.3,141.5\n').encode(), "detections": b"sample_id,taxon,reads\nA1,Mugil cephalus,3\n"}, "Asia/Tokyo")
    assert report["sites"] or not report["ok"]


@pytest.mark.xfail(strict=True, reason="Spellings of one fish that all match OCEAN's name count as several taxa in the chat, but as one on the site page")
def test_spellings_of_one_fish_count_once_in_a_sample(ocean):  # noqa: F811
    _, files, names, own = one(ocean, BAY, "sample_id,taxon,reads\nA1,Mugil cephalus,3\nA1,Mugil_cephalus,4\n")
    assert site_page(files, "Asia/Tokyo", "Bay", names)["taxa"] == 1
    assert row_of(own.my_samples())["samples"][0]["taxa_detected"] == 1 and row_of(own.my_sample_taxa("A1"))["taxa_total"] == 1


@pytest.mark.xfail(strict=True, reason="Asked by the name in the person's file, a comparison says OCEAN doesn't have a fish the person matched to OCEAN's name")
def test_a_comparison_by_the_written_name_uses_the_accepted_match(ocean):  # noqa: F811
    _, _, _, own = one(ocean, BAY, "sample_id,taxon,reads\nA1,Engraulis japonicas,3\n", {"Engraulis japonicas": "Engraulis japonicus"})
    asked, matched = (row_of(own.compare_my_site("Bay", taxon=name, radius_km=300)) for name in ("Engraulis japonicas", "Engraulis japonicus"))
    assert matched["yours"] == asked["yours"] and matched["ocean_nearby"]["samples"]
    assert asked["ocean_nearby"] == matched["ocean_nearby"]


@pytest.mark.xfail(strict=True, reason="A place that is also one of OCEAN's named areas is searched as a box, so the person's own site of that name has no samples")
def test_an_own_site_named_like_an_area_is_found_by_its_name(ocean):  # noqa: F811
    _, _, _, own = one(ocean, HEAD + "A1,Mutsu Bay,2024-06-01 12:00,,\n", "sample_id,taxon,reads\nA1,Mugil cephalus,3\n")
    assert row_of(own.my_samples(place="Mutsu Bay"))["total"] == 1


@pytest.mark.parametrize("site", ["東京湾　お台場", "Bay  north"])
@pytest.mark.xfail(strict=True, reason="A site name with a full-width or double space is never found by compare_my_site, which closes up the spaces of the question only")
def test_a_site_with_unusual_spaces_can_be_compared(ocean, site):  # noqa: F811
    _, _, _, own = one(ocean, BAY.replace("Bay", site), "sample_id,taxon,reads\nA1,Mugil cephalus,3\n")
    assert row_of(own.compare_my_site(site, radius_km=300)).get("your_site")


@pytest.mark.xfail(strict=True, reason="A year mistyped as 0201 passes the check, and then every chat lookup in the dataset fails")
def test_an_impossible_year_is_refused_or_readable(ocean):  # noqa: F811
    report, _, _, own = one(ocean, BAY.replace("2024", "0201"), "sample_id,taxon,reads\nA1,Mugil cephalus,3\n")
    assert not report["ok"] or row_of(own.my_datasets())["samples"] == 1


@pytest.mark.xfail(strict=True, reason="The place is used as a search pattern for site codes, so an unclosed bracket in a site name makes the lookup fail")
def test_a_site_name_with_an_open_bracket_can_be_looked_up(ocean):  # noqa: F811
    _, _, _, own = one(ocean, BAY.replace("Bay", "St.3 (outer"), "sample_id,taxon,reads\nA1,Mugil cephalus,3\n")
    assert row_of(own.my_samples(place="St.3 (outer"))["total"] == 1


def test_a_survey_of_controls_only_and_one_without_fish_have_no_rates(ocean):  # noqa: F811
    _, files, _, own = one(ocean, "sample_id,site,collected_at,is_control\nA1,Bay,2024-06-01 12:00,yes\n", "sample_id,taxon,reads\nA1,Mugil cephalus,3\n")
    assert taxon_in(files, "Asia/Tokyo", {"Mugil cephalus"})["share"] is None and row_of(own.my_datasets())["samples"] == 0
    _, files, _, own = one(ocean, BAY, "sample_id,taxon,reads\nA1,Mugil cephalus,0\n")
    assert taxon_in(files, "Asia/Tokyo", {"Mugil cephalus"})["detected"] == 0 and row_of(own.my_datasets())["taxa"] == 0
