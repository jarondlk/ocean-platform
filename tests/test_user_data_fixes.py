"""Trying to break the fixes of late December 2026: encodings, open quotes, measurements beside species, refused changes, and datasets saved before them. All data is invented."""
import gzip
import hashlib
import json
import random
import uuid

import pytest
from sqlalchemy import text

from api.user_data_chat import switched_on
from api.user_data_checks import _Report, check
from api.user_data_layouts import _decode
from api.user_data_names import KnownNames
from api.user_data_sites import taxon_in
from assistant.own_data import Unavailable
from tests.test_user_data import client, codes, named, post, upload  # noqa: F401  (fixtures)
from tests.test_v1_host import independent  # noqa: F401  (fixture)

SAMPLES = "sample_id,site,collected_at\nA1,Bay,2024-06-01\nA2,Bay,2024-07-01\nA3,Cove,2024-07-01\n"
FISH = "Engraulis japonicus"


def run(detections, samples=SAMPLES):
    return check("edna", {"samples": samples.encode(), "detections": detections.encode()})


# ---- Encodings ----

def decoded(content, encoding):
    return _decode(content.encode(encoding), "samples", _Report())


JAPANESE = "試料番号,地点,採水日,備考\n" + "S1,女川湾,2024-01-01,晴れ\n" * 5
FRENCH = "sample_id,site,collected_at,remarks\n" + "S1,Baie de Sète,2024-01-01,très bon\n" * 5


@pytest.mark.parametrize("encoding, content", [
    *[(encoding, content) for encoding in ("cp932", "euc_jp") for content in
      (JAPANESE, "sample_id,site\nS1,湾\n", "sample_id,site\nS1,みやぎ\n", "sample_id,site\nS1,オナガワ\n", "水温(℃),x\n1,2\n", JAPANESE + "Z,調査A区1,2024-01-01,\n")],
    ("cp932", "sample_id,site\nS1,ｵﾅｶﾞﾜ\n"), ("cp932", "sample_id,taxon\nS1,ﾎﾞﾗ\nS1,ﾏｱｼﾞ\n"),
    *[("cp1252", content) for content in (FRENCH, "a,b\nS1,Büsum Außenhafen\n", "a,b\nS1,A Coruña\n", "a,b\nS1,São João\n", "a,temp (°C)\n1,2\n", "a,Chl (µg/L)\n1,2\n", "a,b\nS1,Île d'Yeu\n")],
])
def test_a_file_in_an_older_encoding_is_read_as_written(encoding, content):
    assert decoded(content, encoding) == content


@pytest.mark.parametrize("extra", ["L’Île", "€5", "Œil"])
def test_usual_windows_characters_do_not_turn_accents_into_kanji(extra):
    content = FRENCH + f"Z,{extra},2024-01-01,\n"
    assert decoded(content, "cp1252") == content


@pytest.mark.parametrize("text_", ["density (kg/m³)", "area (m²)", "5±1", "Ø", "½ mile", "Nº4"])
def test_a_lone_sign_does_not_turn_into_kana(text_):
    content = f"a,b\n1,{text_}\n"
    assert decoded(content, "cp1252") == content


@pytest.mark.parametrize("extra", ["St湾1", "C池2", "ｵﾅｶﾞﾜ"])
def test_one_mixed_name_does_not_garble_a_whole_euc_jp_file(extra):
    content = JAPANESE + f"Z,{extra},2024-01-01,\n"
    assert decoded(content, "euc_jp") == content


# ---- Quotation marks ----

@pytest.mark.parametrize("detections, reads", [
    (f'sample_id,taxon,reads\nA1,{FISH} 5" net,3\nA2,x,4\n', 7), (f'sample_id,taxon,reads\nA1,"{FISH}",3\nA2,"x",4', 7),
    (f'sample_id,taxon,reads,remarks\nA1,{FISH},3,"one\ntwo"\nA2,x,4,ok\n', 7), (f'sample_id,taxon,reads,remarks\nA1,{FISH},7,"a\nb"', 7),
    (f"sample_id,taxon,reads\rA1,{FISH},3\rA2,x,4\r", 7), (f'sample_id,taxon,reads\r\nA1,"{FISH}",3\r\nA2,x,4\r\n', 7),
])
def test_proper_quotation_marks_raise_no_alarm(detections, reads):
    report = run(detections)
    assert report["ok"] and report["summary"]["reads"] == reads


@pytest.mark.parametrize("detections", [
    f'sample_id,taxon,reads\nA1,"{FISH},3\nA2,"x",4\n', f'sample_id\ttaxon\treads\nA1\t"{FISH}\t3\nA2\tx\t4\n',
    f'sample_id,taxon,reads\n"A1,{FISH},3\nA2,x,4\n', f'sample_id,taxon,reads,remarks\nA1,{FISH},3,"x\nA2,x,4,y"\n',
])
def test_a_quotation_mark_that_takes_rows_is_always_refused(detections):
    assert "open_quote" in codes(run(detections))


def test_a_long_remark_over_two_lines_is_allowed():
    samples = 'sample_id,site,collected_at,remarks\nA1,Bay,2024-06-01,"Net lost, rain, wind, cloud\nback at 9"\nA2,Bay,2024-07-01,\n'
    assert run(f"sample_id,taxon,reads\nA1,{FISH},3\n", samples)["ok"]


# ---- Species beside measurements ----

def species(*columns):
    names = ",".join(columns)
    report = run(f"sample_id,{names}\nA1,{','.join('5' for _ in columns)}\nA2,{','.join('2' for _ in columns)}\n")
    return {name for name, _ in report["names"]}


def test_no_species_is_lost_to_the_list_of_measurements():
    names = [FISH, "Mugil cephalus", "Sebastes", "Oplegnathus fasciatus", "ボラ", "マアジ", "Phoxinus", "Salmo salar", "Depressa sp", "Tempus", "ASV 1", "OTU12"]
    assert species(*names) == set(names)


def test_known_measurements_are_left_out():
    assert species(FISH, "pH", "Depth (m)", "water_temp", "Salinity (psu)", "DO (mg/L)", "Turbidity (NTU)", "水温", "replicate") == {FISH}


@pytest.mark.parametrize("column", ["minimumDepthInMeters", "Conductivity (mS/cm)", "sampling_depth", "Mean temp", "DNA_ng_ul", "NO3", "Ct", "altitude", "採水深度", "電気伝導度"])
def test_other_usual_columns_are_not_species(column):
    report = run(f"sample_id,{FISH},{column}\nA1,5,5\nA2,2,2\n")
    # No list can hold them all, so the person is told of each that doesn't look like a species.
    assert {name for name, _ in report["names"]} == {FISH} or [p["column"] for p in report["problems"] if p["code"] == "maybe_not_species"] == [column]


def test_usual_species_columns_raise_no_doubt():
    names = [FISH, "Takifugu", "Sebastes cheni", "Mugil.cephalus", "Engraulis_japonicus", "マアジ", "スズキ属の一種", "Gobiidae sp.", "k__Metazoa;s__Mugil cephalus"]
    report = run("sample_id," + ",".join(names) + "\nA1" + ",3" * len(names) + "\nA2" + ",0" * len(names) + "\n")
    assert "maybe_not_species" not in {p["code"] for p in report["problems"]}


def test_long_texts_take_no_longer_than_their_size():
    import time

    start = time.perf_counter()
    run(f'sample_id,taxon,reads,remarks\nA1,{FISH},3,"a{" " * 100_000}b\nc"\n')
    check("ctd", {"profiles": ("cast_id,station,date,depth_m," + "(" * 100_000 + "\nC,S,2024-06-01,1,2\n").encode()})
    assert time.perf_counter() - start < 1


# ---- More names than the report lists ----

@pytest.mark.parametrize("listed", [1999, 2000, 2600])
def test_a_rare_species_is_counted_however_many_names_there_are(listed):
    pick, samples = random.Random(listed), [f"A{i}" for i in range(40)]
    spellings, found = ["Mugil cephalus", "mugil  cephalus", "Mugil_cephalus", "Bora"], set()
    rows = [f"{sample},Invented {i},5" for i in range(listed) for sample in pick.sample(samples, 2)]
    for name in spellings:
        found.add(hit := pick.choice(samples))
        rows += [f"{sample},{name},{4 if sample == hit else 0}" for sample in samples]
    files = {"samples": ("sample_id,site,collected_at\n" + "".join(f"{s},Bay,2024-06-01\n" for s in samples)).encode(),
             "detections": ("sample_id,taxon,reads\n" + "\n".join(rows)).encode()}
    known = KnownNames([{"name": "Mugil cephalus", "rank": "species", "family": "Mugilidae"}])
    page = taxon_in(files, None, known.lookup({"Bora": "Mugil cephalus"}), "Mugil cephalus")
    assert (page["samples"], page["detected"], page["unmatched"]) == (40, len(found), listed)


# ---- A refused change ----

@pytest.mark.parametrize("change", [{"names": {"Not in the file": None}}, {"chat": True}, {"status": "off"}, {"status": "ready"}, {"units": {"salinity": "PSU"}}])
def test_a_change_refused_in_one_part_is_refused_whole(client, change):  # noqa: F811
    http, engine = client
    dataset = post(http, "create", {"name": "First", "kind": "edna"}).json()["dataset"]["id"]
    upload(http, dataset, "samples", SAMPLES.encode())

    def kept():
        with engine.connect() as connection:
            return [tuple(row) for row in connection.execute(text("SELECT * FROM user_dataset"))]
    before = kept()
    refused = post(http, "update", {"id": dataset, "name": "Second", "details": {"time_zone": "UTC", "notes": "new"}, **change})
    assert refused.status_code in (409, 422) and kept() == before


# ---- Datasets saved before the fixes ----

def saved_before(named, samples, detections, **summary):  # noqa: F811
    """A ready dataset with these files, and the report that the check of 23 December made of them."""
    http, engine = named
    dataset = post(http, "create", {"name": "Old", "kind": "edna"}).json()["dataset"]["id"]
    upload(http, dataset, "samples", SAMPLES.encode())
    upload(http, dataset, "detections", f"sample_id,taxon,reads\nA1,{FISH},3\n".encode())
    post(http, "update", {"id": dataset, "status": "ready"})
    post(http, "update", {"id": dataset, "chat": True})
    with engine.begin() as connection:
        for role, content in (("samples", samples), ("detections", detections)):
            connection.execute(text("UPDATE user_dataset_file SET content_gzip = :c, size_bytes = :n, sha256 = :h WHERE role = :r"),
                               {"c": gzip.compress(content), "n": len(content), "h": hashlib.sha256(content).hexdigest(), "r": role})
        report = json.loads(connection.scalar(text("SELECT report_json FROM user_dataset")))
        report["summary"].update(summary.pop("summary", {}))
        del report["rules"]
        connection.execute(text("UPDATE user_dataset SET report_json = :r"), {"r": json.dumps({**report, **summary})})
        owner = uuid.UUID(str(connection.scalar(text("SELECT user_id FROM user_dataset"))))
    return dataset, switched_on(http.app.state.chat_session_factory, owner)[0]


# Files the check accepted then and refuses now.
REFUSED_NOW = [
    (SAMPLES.encode(), f'sample_id,taxon,reads,remarks\nA1,{FISH},3,"net\nA2,{FISH},4,\nA3,{FISH},4,\n'.encode()),
    (SAMPLES.replace("A3,Cove,2024", "A3,Cove,0201").encode(), f"sample_id,taxon,reads\nA1,{FISH},3\n".encode()),
]


@pytest.mark.parametrize("samples, detections", REFUSED_NOW)
def test_the_chat_says_an_old_dataset_is_unavailable_rather_than_empty(named, samples, detections):  # noqa: F811
    with pytest.raises(Unavailable):
        saved_before(named, samples, detections)[1].load()


@pytest.mark.parametrize("samples, detections", REFUSED_NOW)
def test_an_old_dataset_that_can_no_longer_be_read_is_not_a_zero(named, samples, detections):  # noqa: F811
    saved_before(named, samples, detections)
    answer = post(named[0], "taxon", {"name": FISH})
    assert answer.status_code != 200 or not any(d["detected"] == 0 for d in answer.json()["datasets"])


@pytest.mark.parametrize("samples, detections, old", [
    *[(samples, detections, {}) for samples, detections in REFUSED_NOW],
    (SAMPLES.replace("Bay", "Baie de Sète").encode("cp1252"), f"sample_id,taxon,reads\nA1,{FISH},3\n".encode(), {"sites": [["Baie de S鑼e", 2], ["Cove", 1]]}),
])
def test_every_site_listed_for_an_old_dataset_opens(named, samples, detections, old):  # noqa: F811
    dataset, _ = saved_before(named, samples, detections, **old)
    sites = post(named[0], "sites").json()["sites"]
    assert bool(sites) is bool(old) and all(post(named[0], "site", {"id": dataset, "key": site["key"]}).status_code == 200 for site in sites)


def test_an_old_dataset_has_the_same_species_everywhere(named):  # noqa: F811
    detections = f"sample_id,{FISH},replicate\nA1,5,1\nA2,0,2\nA3,3,1\n".encode()
    dataset, own = saved_before(named, SAMPLES.encode(), detections, names=[["replicate", 3], [FISH, 2]], summary={"taxa": 2, "detections": 5})
    assert set(own.load().detections.taxon) == {FISH}
    assert [n["name"] for n in post(named[0], "get", {"id": dataset}).json()["dataset"]["names"]] == [FISH]
