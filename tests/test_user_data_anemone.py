"""A folder downloaded from the ANEMONE database becomes the template's two tables, read as OCEAN reads its own samples.

The files here have ANEMONE's layout (data_contracts/anemone_mifish.json) with invented values.
"""
import base64
import csv
import io
import json
import lzma
from pathlib import Path

import pytest

from api import user_data_anemone as anemone
from api.user_data_checks import check
from assistant.build_data import build_edna
from tests.test_user_data import OTHER, client, draft, independent, post  # noqa: F401  (fixtures)

COLUMNS = json.loads((Path(__file__).parent.parent / "data_contracts/anemone_mifish.json").read_text())["tables"]["community"]["columns"]
FISH = {"class": "Actinopteri", "order": "Mugiliformes", "family": "Mugilidae", "genus": "Mugil", "species": "Mugil cephalus"}
GOBY = {"class": "Actinopteri", "order": "Gobiiformes", "family": "Gobiidae", "genus": "unidentified Gobiidae", "species": "unidentified Gobiidae"}
NOTHING = {rank: "unidentified Eukaryota" for rank in FISH}


def sample(name, **facts):
    facts = {"samp_name": name, "project_name": "ANEMONE Invented", "lat_lon": "38.25 141.55", "collection_date_utc": "2024-06-01T01:30:00Z", "temp": "16.5",
             "samp_size": "1000", "samp_collec_device": "bucket"} | facts
    return "samplename\tkey\tvalue\n" + "".join(f"RUN01__{name}__MiFish\t{key}\t{value}\n" for key, value in facts.items() if value is not None)


def community(name, *rows):
    lines = [{"samplename": f"RUN01__{name}__MiFish", "sequence": "ACGT" + "A" * i, "ncopiesperml": "1.5", "nreads": reads, **ranks} for i, (ranks, reads) in enumerate(rows)]
    return "\t".join(COLUMNS) + "\n" + "".join("\t".join(str(line.get(column, "")) for column in COLUMNS) + "\n" for line in lines)


def tree():
    files = {}
    for name, facts, rows in (("20240601T0130-TST-Bay-Pier", {}, [(FISH, 100), (FISH, 20), (GOBY, 7), (NOTHING, 3)]),
                              ("20240602T0130-TST-Bay-Pier", {"lat_lon": "", "temp": ""}, [(GOBY, 5)]),
                              ("20240602T0130-TST-Bay-Pier-NC", {}, [(FISH, 1)]),
                              ("20240603T0130-TST-Empty", {}, None),
                              ("20240604T0130-TST-Blank", {}, [])):
        folder = f"ANEMONE/InventedS/RUN01/RUN01__{name}__MiFish/"
        files[folder + "sample.tsv"] = sample(name, **facts)
        if rows is not None:
            files[folder + "community_qc3nn_target.tsv"] = community(name, *rows)
    files["ANEMONE/InventedS/RUN01/RUN01__20240604T0130-TST-Blank__MiFish/README.txt"] = "This is a NEGATIVE CONTROL sample."
    return files


def packed(files, xz=True):
    """As the page sends them."""
    out = {}
    for path, text in files.items():
        content = text if isinstance(text, bytes) else text.encode()
        squeeze = xz and path.endswith(".tsv")
        out[path + ".xz" if squeeze else path] = base64.b64encode(lzma.compress(content) if squeeze else content).decode()
    return json.dumps(out).encode()


def table(content):
    return list(csv.DictReader(io.StringIO(content.decode())))


def test_a_folder_is_read_as_oceans_own_samples_are(tmp_path):
    files = tree()
    samples, detections, told = anemone.convert(packed(files))
    assert told == {"samples": 5, "without_file": 1}
    for path, text in files.items():
        place = tmp_path / path.removeprefix("ANEMONE/")
        place.parent.mkdir(parents=True, exist_ok=True)
        place.with_name(place.name + ".xz").write_bytes(lzma.compress(text.encode())) if path.endswith(".tsv") else place.write_text(text)
    ours, fish = build_edna(tmp_path)
    mine = {row["sample_id"]: row for row in table(samples)}
    assert set(mine) == set(ours.sample_id)
    for row in ours.itertuples():
        other = mine[row.sample_id]
        assert (other["site"], other["is_control"] == "yes", other["project"], other["device"]) == (row.site, row.is_control, row.project, row.device)
        assert other["collected_at"] == row.collected_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        for column in ("lat", "lon", "water_temp_c", "volume_ml"):
            assert (float(other[column]) if other[column] else None) == (None if getattr(row, column) != getattr(row, column) else getattr(row, column))
    named = fish[fish["rank"] != "unresolved"]
    assert {(r["sample_id"], r["taxon"], int(r["reads"])) for r in table(detections) if r["taxon"] != "unidentified"} == set(zip(named.sample_id, named.taxon, named.reads))
    assert anemone.convert(packed(files, xz=False)) == (samples, detections, told)


def test_the_tables_pass_the_check_and_say_what_was_left_out():
    samples, detections, _ = anemone.convert(packed(tree()))
    report = check("edna", {"samples": samples, "detections": detections})
    assert report["ok"], report["problems"]
    summary = report["summary"]
    assert (summary["samples"], summary["controls"], summary["with_coordinates"], summary["taxa"]) == (5, 2, 4, 2)
    assert summary["samples_without_detections"] == 1
    assert {p["code"] for p in report["problems"]} == {"unnamed_rows", "zone_in_times"}  # reads that match no fish; the folder's times state +09:00


def test_the_mock_folder_gives_the_same_survey_as_the_template():
    mock = Path(__file__).parent / "fixtures/my_data_mock"
    folder = {str(f.relative_to(mock)): base64.b64encode(f.read_bytes()).decode() for f in (mock / "10-anemone-folder").rglob("*.xz")}
    samples, detections, told = anemone.convert(json.dumps(folder).encode())
    assert told == {"samples": 7, "without_file": 0}
    for path in (mock / "10-anemone-folder").rglob("community*"):
        assert lzma.decompress(path.read_bytes()).decode().split("\n")[0].split("\t") == COLUMNS
    report = check("edna", {"samples": samples, "detections": detections})
    wanted = check("edna", {f.stem: f.read_bytes() for f in (mock / "1-template").iterdir()}, "Asia/Tokyo")
    assert report["ok"] and {k: report[k] for k in ("summary", "names", "sites", "places")} == {k: wanted[k] for k in ("summary", "names", "sites", "places")}


def test_sites_of_one_name_and_another_code_stay_apart():
    files = {f"{code}/{file}": text for code in ("AAA", "BBB") for file, text in
             (("sample.tsv", sample(f"20240601T0130-{code}-Pier")), ("community_qc3nn_target.tsv", community(f"20240601T0130-{code}-Pier", (FISH, 1))))}
    assert [row["site"] for row in table(anemone.convert(packed(files))[0])] == ["Pier (AAA)", "Pier (BBB)"]


def test_a_time_without_a_zone_is_utc_as_its_name_says():
    for given, expected in (("2024-06-01T01:30", "2024-06-01T01:30Z"), ("2024-06-01T01:30:00Z", "2024-06-01T01:30:00Z"), ("2024-06-01", "2024-06-01"), ("2024-06-01T01:30:00+00:00", "2024-06-01T01:30:00+00:00")):
        files = {"a/sample.tsv": sample("x-TST-Bay", collection_date_utc=given), "a/community_qc3nn_target.tsv": community("x-TST-Bay", (FISH, 1))}
        assert table(anemone.convert(packed(files))[0])[0]["collected_at"] == expected


BOMB = lzma.compress(b"\0" * (anemone.MAX_ONE + 100))
GOOD = {"a/sample.tsv": sample("x-TST-Bay"), "a/community_qc3nn_target.tsv": community("x-TST-Bay", (FISH, 1))}


@pytest.mark.parametrize("bundle, code", [
    (b"not json", "anemone_unreadable"), (b"[]", "anemone_unreadable"), (b'{"a/sample.tsv": 1}', "anemone_unreadable"), (b'{"a/sample.tsv": "%%"}', "anemone_unreadable"),
    (b"{}", "anemone_no_samples"), (packed({"a/other.txt": "x"}), "anemone_no_samples"), (packed({"a/sample.tsv": GOOD["a/sample.tsv"]}), "anemone_no_species"),
    (packed({**GOOD, "a/sample.tsv": "samplename\tvalue\nx\ty\n"}), "anemone_unreadable"),
    (packed({**GOOD, "a/community_qc3nn_target.tsv": GOOD["a/community_qc3nn_target.tsv"].replace("\t1\t", "\tmany\t")}), "anemone_unreadable"),
    (json.dumps({"a/sample.tsv.xz": base64.b64encode(BOMB).decode()}).encode(), "anemone_too_large"),
    (json.dumps({"a/sample.tsv.xz": base64.b64encode(lzma.compress(b"samplename\tkey\tvalue\n" * 50)[:-20]).decode()}).encode(), "anemone_unreadable"),
    (json.dumps({"a/sample.tsv.xz": base64.b64encode(b"nothing packed").decode()}).encode(), "anemone_unreadable"),
    (json.dumps({"a/sample.tsv": base64.b64encode(b"\xff\xfe\x00").decode()}).encode(), "anemone_unreadable")])
def test_a_folder_that_cannot_be_read_is_refused(bundle, code):
    with pytest.raises(anemone.Unreadable) as problem:
        anemone.convert(bundle)
    assert problem.value.code == code


def test_a_readme_is_searched_once_for_each_folder(monkeypatch):
    class Text(str):
        searched = 0

        def __contains__(self, part):
            Text.searched += 1
            return super().__contains__(part)
    unpack = anemone._unpack
    monkeypatch.setattr(anemone, "_unpack", lambda name, content: Text(unpack(name, content)) if name.startswith("README") else unpack(name, content))
    files = {"a/sample.tsv": "samplename\tkey\tvalue\n" + "".join(f"x{n}\tsamp_name\tx-TST-Bay\n" for n in range(9)), "a/README.txt": "NEGATIVE CONTROL",
             "a/community_qc3nn_target.tsv": community("x0", (FISH, 1))}
    assert [row["is_control"] for row in table(anemone.convert(packed(files))[0])] == ["yes"] * 9 and Text.searched == 1


def test_all_files_together_have_a_limit(monkeypatch):
    monkeypatch.setattr(anemone, "MAX_ALL", 500)
    with pytest.raises(anemone.Unreadable, match="anemone_too_large"):
        anemone.convert(packed(tree()))


def give(http, dataset, files, **extra):
    who = extra.pop("claims", {})
    return post(http, "upload", {"id": dataset, "role": "anemone", "filename": "anemone", "content": base64.b64encode(packed(files)).decode(), **extra}, **who)


def test_a_folder_fills_a_draft_and_replaces_saved_files(client):  # noqa: F811
    http, _ = client
    dataset = draft(http)
    answer = give(http, dataset, tree())
    assert answer.status_code == 200 and answer.json()["folder"] == {"samples": 5, "without_file": 1}
    row = answer.json()["dataset"]
    assert [f["filename"] for f in sorted(row["files"], key=lambda f: f["role"])] == ["anemone-detections.csv", "anemone-samples.csv"] and row["report"]["ok"]
    assert post(http, "update", {"id": dataset, "status": "ready", "token": row["token"]}).status_code == 200
    assert b"Mugil cephalus" in base64.b64decode(post(http, "download", {"id": dataset, "role": "detections"}).json()["content"])
    # For a saved dataset both files wait until the person puts them in place.
    fewer = {path: text for path, text in tree().items() if "Empty" not in path}
    assert give(http, dataset, fewer).status_code == 409
    waiting = give(http, dataset, fewer, replace=True).json()["dataset"]
    assert waiting["summary"]["samples"] == 5 and waiting["replacement"]["report"]["summary"]["samples"] == 4
    used = post(http, "replace", {"id": dataset, "action": "use", "token": waiting["replacement"]["token"]}).json()["dataset"]
    assert used["summary"]["samples"] == 4 and used["replacement"] is None


def test_a_refused_folder_changes_nothing_and_ctd_takes_none(client):  # noqa: F811
    http, _ = client
    dataset = draft(http)
    before = give(http, dataset, tree()).json()["dataset"]
    refused = give(http, dataset, {"a/sample.tsv": sample("x-TST-Bay")})
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "anemone_no_species"
    assert post(http, "get", {"id": dataset}).json()["dataset"]["files"] == before["files"]
    ctd = post(http, "create", {"name": "Casts", "kind": "ctd"}).json()["dataset"]["id"]
    assert give(http, ctd, tree()).status_code == 422
    assert give(http, dataset, tree(), claims=OTHER).status_code == 404


def test_each_sample_counts_once_towards_the_limit(monkeypatch):
    monkeypatch.setattr(anemone, "MAX_FOLDERS", 3)
    files = {"a/sample.tsv": "samplename\tkey\tvalue\n" + "".join(f"x{n}\tsamp_name\tx-TST-Bay\n" for n in range(3)),
             "a/community_qc3nn_target.tsv": community("x0", (FISH, 1), (FISH, 2))}
    assert anemone.convert(packed(files))[2]["samples"] == 3
    with pytest.raises(anemone.Unreadable, match="anemone_too_large"):
        anemone.convert(packed({**files, "b/sample.tsv": sample("y-TST-Bay"), "b/community_qc3nn_target.tsv": community("y-TST-Bay", (FISH, 1))}))


@pytest.mark.parametrize("project, written", [("ANEMONE - Mock survey", "Mock survey"), ("ANEMONE +Plus", "'+Plus"), ("ANEMONE Mock", "Mock")])
def test_a_project_name_is_text(project, written):
    files = {"a/sample.tsv": f"samplename\tkey\tvalue\nx\tsamp_name\tx-TST-Bay\nx\tproject_name\t{project}\n", "a/community_qc3nn_target.tsv": community("x", (FISH, 1))}
    assert list(csv.DictReader(io.StringIO(anemone.convert(packed(files))[0].decode())))[0]["project"] == written
