"""Write one made-up survey in the layouts eDNA tools and laboratories commonly produce.

MOCK DATA: every sample, date, count and place name is invented. The survey is the same in each folder,
so reading any of them must give the same result (tests/test_user_data_layouts.py).
Run `python tests/fixtures/my_data_mock/make.py` after a change.
"""
import csv
from datetime import datetime, timedelta
import io
import lzma
import math
from pathlib import Path

HERE = Path(__file__).parent
# id, site, date, time (Japan), lat, lon, water temperature, control
SAMPLES = [
    ("MK01", "Mock Bay", (2024, 6, 1), "09:30", 38.31, 141.52, 16.2, False), ("MK02", "Mock Bay", (2024, 6, 15), "10:05", 38.31, 141.52, 17.9, False),
    ("MK03", "Mock Bay", (2024, 7, 1), "09:40", 38.31, 141.52, 20.4, False), ("MK04", "Mock Cape", (2024, 6, 1), "13:10", 38.25, 141.60, 16.8, False),
    ("MK05", "Mock Cape", (2024, 6, 15), "13:30", 38.25, 141.60, 18.1, False), ("MK06", "Mock Cape", (2024, 7, 1), "14:00", 38.25, 141.60, 20.9, False),
    ("MKNC1", "Mock Bay", (2024, 6, 1), "15:00", 38.31, 141.52, None, True),
]
IDS = [s[0] for s in SAMPLES]
# class, order, family, genus, species epithet, Japanese name: reads in each sample (MK05 has none)
FISH = [
    ("Actinopteri", "Clupeiformes", "Engraulidae", "Engraulis", "japonicus", "カタクチイワシ", (1520, 90, 0, 340, 0, 12, 4)),
    ("Actinopteri", "Mugiliformes", "Mugilidae", "Mugil", "cephalus", "ボラ", (310, 0, 45, 0, 0, 0, 0)),
    ("Actinopteri", "Spariformes", "Sparidae", "Acanthopagrus", "schlegelii", "クロダイ", (0, 220, 18, 0, 0, 77, 0)),
    ("Actinopteri", "Tetraodontiformes", "Tetraodontidae", "Takifugu", "", "トラフグ属", (0, 0, 61, 150, 0, 0, 0)),
]
name = lambda f: f"{f[3]} {f[4]}".strip()  # noqa: E731
iso = lambda d: "%04d-%02d-%02d" % d  # noqa: E731


def write(folder, file, rows, *, tab=False, encoding="utf-8", title=()):
    text = io.StringIO()
    csv.writer(text, delimiter="\t" if tab else ",", lineterminator="\r\n").writerows([*title, *rows])
    (HERE / folder).mkdir(exist_ok=True)
    (HERE / folder / file).write_bytes(text.getvalue().encode(encoding))


def blank(value):
    return "" if value is None else value


# 1. OCEAN's own template: the reference for the others.
write("1-template", "samples.csv", [["sample_id", "site", "collected_at", "lat", "lon", "water_temp_c", "is_control"]] + [
    [i, s, f"{iso(d)} {t}", a, o, blank(w), "yes" if c else "no"] for i, s, d, t, a, o, w, c in SAMPLES])
write("1-template", "detections.csv", [["sample_id", "taxon", "reads"]] + [[i, name(f), n] for f in FISH for i, n in zip(IDS, f[6]) if n])

# 2. A laboratory's spreadsheet: a title line, species as rows, samples as columns, totals.
write("2-lab-table", "samples.csv", [["Sample", "Station", "Sampling date", "Time", "Latitude", "Longitude", "Water temp (°C)", "Sample type", "Remarks"]] + [
    [i, s, "%d/%d/%d" % d, t, a, o, blank(w), "Negative control" if c else "Sample", ""] for i, s, d, t, a, o, w, c in SAMPLES],
    title=[["MOCK survey 2024"]])
write("2-lab-table", "detections.csv", [["Family", "Species", *IDS, "Total"]] + [[f[2], name(f), *f[6], sum(f[6])] for f in FISH]
      + [["", "Total", *(sum(f[6][k] for f in FISH) for k in range(7)), sum(sum(f[6]) for f in FISH)]], title=[["MOCK MiFish read counts"]])

# 3. The same in Japanese, saved by Excel (Shift-JIS), with empty cells for zero.
write("3-japanese-table", "samples.csv", [["試料番号", "調査地点", "採水日", "採水時刻", "緯度", "経度", "水温(℃)", "試料区分"]] + [
    [i, s, "%d年%d月%d日" % d, t, a, o, blank(w), "陰性対照" if c else "試料"] for i, s, d, t, a, o, w, c in SAMPLES], encoding="cp932")
write("3-japanese-table", "detections.csv", [["科名", "和名", "学名", *IDS, "合計"]] + [[f[2], f[5], name(f), *(n or "" for n in f[6]), sum(f[6])] for f in FISH], encoding="cp932")

# 4. A BIOM table exported to text (QIIME 2): sequence variants as rows, the taxonomy as one text column.
def lineage(f):
    ranks = ("d__Eukaryota", "p__Chordata", "c__" + f[0], "o__" + f[1], "f__" + f[2], "g__" + f[3], "s__" + (f"{f[3]}_{f[4]}" if f[4] else ""))
    return "; ".join(ranks)


rows = []
for k, f in enumerate(FISH):  # each fish has two variants, whose reads add up to the survey's
    rows += [[f"mock{2 * k:030x}", *(n - n // 3 for n in f[6]), lineage(f)], [f"mock{2 * k + 1:030x}", *(n // 3 for n in f[6]), lineage(f)]]
rows.append(["mock" + "f" * 30, 7, 0, 0, 3, 9, 0, 0, "Unassigned"])
write("4-biom-export", "samples.tsv", [["sample-id", "site", "collection-date", "latitude", "longitude", "sample-type"], ["#q2:types"] + ["categorical"] * 2 + ["numeric"] * 2 + ["categorical"]] + [
    [i, s, f"{iso(d)}T{t}:00", a, o, "blank" if c else "sample"] for i, s, d, t, a, o, w, c in SAMPLES], tab=True)
write("4-biom-export", "detections.tsv", [["#OTU ID", *IDS, "taxonomy"], *rows], tab=True, title=[["# Constructed from biom file"]])

# 5. DADA2's taxa table joined to its counts in R: one column per rank, the species as its second word, NA for unknown.
rows = [["", "Kingdom", "Phylum", "Class", "Order", "Family", "Genus", "Species", *IDS]]
for k, f in enumerate(FISH):
    rows.append([f"ASV{k + 1}", "Eukaryota", "Chordata", *f[:4], f[4] or "NA", *f[6]])
rows.append(["ASV9", *["NA"] * 7, 5, 0, 0, 0, 2, 0, 0])
write("5-dada2-r", "samples.csv", [["", "sample_name", "location", "date", "lat", "long", "control"]] + [
    [k + 1, i, s, f"{iso(d)} {t}", a, o, "TRUE" if c else "FALSE"] for k, (i, s, d, t, a, o, w, c) in enumerate(SAMPLES)])
write("5-dada2-r", "detections.csv", rows)

# 6. Darwin Core, as published to GBIF and OBIS: long, with standard names. Times carry their zone.
write("6-darwin-core", "samples.csv", [["eventID", "locality", "eventDate", "decimalLatitude", "decimalLongitude", "sampleType", "countryCode"]] + [
    [i, s, f"{iso(d)}T{t}:00+09:00", a, o, "negative control" if c else "environmental sample", "JP"] for i, s, d, t, a, o, w, c in SAMPLES])
write("6-darwin-core", "detections.csv", [["occurrenceID", "eventID", "basisOfRecord", "scientificName", "family", "genus", "organismQuantity", "organismQuantityType"]] + [
    [f"mock:{i}:{k}", i, "MaterialSample", name(f), f[2], f[3], n, "DNA sequence reads"] for k, f in enumerate(FISH) for i, n in zip(IDS, f[6]) if n])

# 7. A community matrix from R (as used by vegan): samples as rows, fish as columns, R's dots for spaces.
write("7-community-matrix", "samples.csv", [["Sample ID", "Site name", "Date", "Time", "Lat", "Lon", "Is control"]] + [
    [i, s, "%04d%02d%02d" % d, t, a, o, int(c)] for i, s, d, t, a, o, w, c in SAMPLES])
write("7-community-matrix", "detections.csv", [["", *(name(f).replace(" ", ".") for f in FISH)]] + [[i, *(f[6][k] for f in FISH)] for k, i in enumerate(IDS)])

# 9. A long table with one row per sequence variant: each fish has two, whose reads add up to the survey's.
write("9-long-variants", "samples.csv", [["Sample name", "Site", "Collection date", "Lat", "Lon", "Water temperature", "Control"]] + [
    [i, s, f"{iso(d)} {t}", a, o, blank(w), "yes" if c else "no"] for i, s, d, t, a, o, w, c in SAMPLES])
write("9-long-variants", "detections.csv", [["Sample name", "ASV ID", "Species", "Read count"]] + [
    [i, f"mockASV{2 * k + v + 1}", name(f), part] for k, f in enumerate(FISH) for i, n in zip(IDS, f[6]) for v, part in enumerate((n - n // 3, n // 3)) if part])

# 8. Mistakes that must be explained, not guessed at: an unlisted sample, text for a count, day/month dates, an unmarked blank.
write("8-mistakes", "samples.csv", [["sample", "station", "date", "time"]] + [
    [i.replace("MKNC1", "Blank1"), s, "%02d/%02d/%04d" % (d[2], d[1], d[0]) if i == "MK02" else iso(d), t] for i, s, d, t, *_ in SAMPLES if i != "MK06"])
write("8-mistakes", "detections.csv", [["Species", *IDS[:6]]] + [[name(f), *("many" if n == 220 else n for n in f[6][:6])] for f in FISH])

# The same survey as ANEMONE's public database gives it: a folder for each sample (tests/test_user_data_anemone.py).
RANKS = (
    "samplename,superkingdom,kingdom,subkingdom,superphylum,phylum,subphylum,superclass,class,subclass,infraclass,cohort,subcohort,superorder,"
    "order,suborder,infraorder,parvorder,superfamily,family,subfamily,tribe,subtribe,genus,subgenus,section,subsection,series,species group,"
    "species subgroup,species,subspecies,varietas,forma,forma specialis,strain,isolate,sequence,nreads,ncopiesperml").split(",")
FOLDER = HERE / "10-anemone-folder" / "MOCK2024" / "MOCK2024RUN01"
for k, (i, s, d, t, a, o, w, c) in enumerate(SAMPLES):
    utc = datetime(*d, *map(int, t.split(":"))) - timedelta(hours=9)
    named = f"{utc:%Y%m%dT%H%M}-MCK-{s}" + "-NC" * c
    full = f"MOCK2024RUN01__{named}__MiFish"
    facts = {"samp_name": named, "project_name": "ANEMONE MOCK DATA", "lat_lon": f"{a} {o}", "collection_date_utc": f"{utc:%Y-%m-%dT%H:%M:%SZ}", "temp": w}
    found = [{"samplename": full, "class": f[0], "order": f[1], "family": f[2], "genus": f[3], "species": name(f) if f[4] else f"unidentified {f[3]}",
              "sequence": "ACGT", "nreads": f[6][k], "ncopiesperml": 0} for f in FISH if f[6][k]]
    (FOLDER / full).mkdir(parents=True, exist_ok=True)
    for file, rows in (("sample", [["samplename", "key", "value"], *([full, key, value] for key, value in facts.items() if value is not None)]),
                       ("community_qc3nn_target", [RANKS, *([row.get(column, "") for column in RANKS] for row in found)])):
        (FOLDER / full / f"{file}.tsv.xz").write_bytes(lzma.compress("".join("\t".join(map(str, row)) + "\n" for row in rows).encode()))

# 11. Temperature loggers at the survey's two places, for its days: OCEAN's template, HOBOware's CSV export as publicly documented, and mistakes.
START = datetime(2024, 5, 31, 12)


def water(at, warmer=0.0):
    """An invented temperature: warming through June, warmest in the afternoon."""
    days = (at - START).total_seconds() / 86400
    return round(15.8 + 0.15 * days + 0.6 * math.sin((at.hour + at.minute / 60 - 9) / 24 * 2 * math.pi) + warmer, 2)


hours = [START + timedelta(hours=h) for h in range(24 * 32)]
write("11-loggers", "template.csv", [["site", "time", "temperature_c", "logger_id", "depth_m", "lat", "lon"]] + [
    [s, f"{t:%Y-%m-%d %H:%M}", water(t, more), logger, 2, a, o] for s, logger, more, a, o in (("Mock Bay", "ML-1", 0, 38.31, 141.52), ("Mock Cape", "ML-2", -0.7, 38.25, 141.60)) for t in hours])
# In the air until it was set out, as the check must point out; the last rows are what the logger notes itself.
half = [START + timedelta(minutes=30 * k) for k in range(48 * 32)]
for file, unit, value in (("hobo-export.csv", "°C", lambda v: v), ("hobo-fahrenheit.csv", "°F", lambda v: round(v * 9 / 5 + 32, 2))):
    write("11-loggers", file, [["#", "Date Time, GMT+09:00", f"Temp, {unit} (LGR S/N: 10000001, SEN S/N: 10000001)", "Coupler Attached (LGR S/N: 10000001)", "End Of File (LGR S/N: 10000001)"]] + [
        [k + 1, f"{t:%m/%d/%y %I:%M:%S %p}", value(water(t) + (7 if k < 5 else 0)), "", ""] for k, t in enumerate(half)] + [
        [len(half) + 1, f"{half[-1] + timedelta(minutes=9):%m/%d/%y %I:%M:%S %p}", "", "Logged", ""], [len(half) + 2, f"{half[-1] + timedelta(minutes=9):%m/%d/%y %I:%M:%S %p}", "", "", "Logged"]],
          title=[["Plot Title: MOCK 10000001"]])
write("11-loggers", "mistakes.csv", [["site", "time", "temp", "lat"]] + [["Mock Bay", when, value, 38.31] for when, value in (
    ("2024-06-01 07:00", 16.0), ("2024-06-01 08:00", 16.1), ("2024-06-01 09:00", 16.2), ("2024-06-01 10:00", "warm"), ("2024-06-01 10:00", 16.4), ("2024-06-01 10:00", 16.4), ("2024-06-01 25:00", 16.5), ("2024-06-01 12:00", ""), ("2024-06-04 12:00", -999), ("2024-06-05 12:00", 17.1))])
