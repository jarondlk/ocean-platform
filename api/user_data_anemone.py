"""Turn a folder downloaded from the ANEMONE database into the two tables of the template.

ANEMONE keeps one folder for each water sample. The page picks these files out of the chosen folder and
sends only them, as they are:

- `sample.tsv` (or `.xz`): columns samplename, key and value; place, UTC time and water temperature.
- `community_qc3nn_target.tsv` (or `.xz`): one row per sequence variant with its lineage and reads.
- `README.txt`: says when a sample is a negative control.

They are read by the rules used for OCEAN's own samples (assistant/build_data.py), so both can be compared.
What is stored is the two tables, which the person can download and open; everything after that is as for any file.
"""
from __future__ import annotations

import base64
import binascii
from collections.abc import Iterator
import csv
import io
from itertools import count
import json
import lzma
import math

SAMPLE, COMMUNITY, README = "sample.tsv", "community_qc3nn_target.tsv", "README.txt"
MAX_FOLDERS = 5_000
MAX_ONE = 8 * 1024 * 1024  # of one file, unpacked
MAX_ALL = 64 * 1024 * 1024  # of all files together, unpacked
MAX_LINES = 500_000  # of all files together
MEMORY = 80 * 1024 * 1024  # an .xz file states how much memory it needs; the usual presets need up to 65 MB
RANKS = ("species", "genus", "family", "order", "class")  # most exact first
SAMPLE_COLUMNS = ("sample_id", "site", "collected_at", "lat", "lon", "water_temp_c", "salinity", "volume_ml", "device", "is_control", "project")


class Unreadable(Exception):
    """The folder can't be read. `code` is what the page explains."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _unpack(name: str, content: bytes) -> str:
    if name.endswith(".xz"):
        try:
            reader = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=MEMORY)
            content = reader.decompress(content, max_length=MAX_ONE + 1)
        except (lzma.LZMAError, EOFError) as error:
            raise Unreadable("anemone_unreadable") from error
        if len(content) <= MAX_ONE and not reader.eof:
            raise Unreadable("anemone_unreadable")  # cut off
    if len(content) > MAX_ONE:
        raise Unreadable("anemone_too_large")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise Unreadable("anemone_unreadable") from error


def _rows(text: str, needed: set[str], more: tuple[str, ...] = ()) -> Iterator[dict]:
    """Each row's cells in the columns `needed`, and in those of `more` that the file has."""
    try:
        reader = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
        columns = {name: at for at, name in enumerate(next(reader, ())) if name in needed or name in more}
        if not needed <= columns.keys():
            raise Unreadable("anemone_unreadable")
        for cells in reader:
            if cells:
                yield {name: cells[at] if at < len(cells) else None for name, at in columns.items()}
    except csv.Error as error:
        raise Unreadable("anemone_unreadable") from error


def _folders(bundle: bytes) -> dict[str, dict[str, str]]:
    """{folder: {file: its text}} from the page's bundle, a JSON object of paths and base64 contents."""
    try:
        files = json.loads(bundle)
        packed = {path: base64.b64decode(content, validate=True) for path, content in files.items()}
    except (ValueError, TypeError, AttributeError, binascii.Error, RecursionError) as error:
        raise Unreadable("anemone_unreadable") from error
    folders, total = {}, 0
    for path, content in packed.items():
        folder, _, name = path.rpartition("/")
        plain = name.removesuffix(".xz")
        if plain not in (SAMPLE, COMMUNITY, README):
            continue
        text = _unpack(name, content)
        total += len(text)
        if total > MAX_ALL:
            raise Unreadable("anemone_too_large")
        folders.setdefault(folder, {}).setdefault(plain, text)
        if len(folders) > MAX_FOLDERS:
            raise Unreadable("anemone_too_large")
    return folders


def _site(name: str) -> tuple[str, str]:
    """'20211021T0430-SMD-Shimoda' -> ('SMD', 'Shimoda'); a control keeps its site."""
    parts = name.split("-")[1:]
    if parts and parts[-1] == "NC":
        parts = parts[:-1]
    code = parts[0] if parts else ""
    return code, "-".join(parts[1:]) or code


def _taxon(row: dict) -> str:
    """The most exact rank with a name; ANEMONE writes 'unidentified X' where the match stops above it."""
    names = ((row.get(rank) or "").strip() for rank in RANKS)
    return next((name for name in names if name and not name.startswith("unidentified")), "unidentified")


def _plain(value) -> bool:
    """Whether a spreadsheet shows a cell as it is, and doesn't calculate it."""
    text = str(value)
    if not text.startswith(("=", "+", "-", "@", "\t")) or text == "-":
        return True
    try:
        return math.isfinite(float(text))
    except ValueError:
        return False


def _table(columns, rows) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    # An apostrophe in front makes a spreadsheet show a cell as text.
    writer.writerows([value if _plain(value) else f"'{value}" for value in row] for row in rows)
    return out.getvalue().encode()


def convert(bundle: bytes) -> tuple[bytes, bytes, dict]:
    """(samples table, detections table, {samples, without_file}). `without_file`: samples whose folder has no list of species."""
    samples, reads, listed, lines = [], {}, set(), count(1)

    def read(*args):
        for row in _rows(*args):
            if next(lines) > MAX_LINES or len(samples) + new > MAX_FOLDERS:
                raise Unreadable("anemone_too_large")
            yield row
    for folder, files in sorted(_folders(bundle).items()):
        about: dict[str, dict[str, str]] = {}
        new = 0  # samples of this folder, until they are among `samples`
        for row in read(files.get(SAMPLE, "samplename\tkey\tvalue\n"), {"samplename", "key", "value"}):
            about.setdefault((row["samplename"] or "").strip(), {})[row["key"] or ""] = (row["value"] or "").strip()
            new = len(about)
        new = 0
        control = "NEGATIVE CONTROL" in files.get(README, "")
        for identifier, facts in about.items():
            name, when = facts.get("samp_name", ""), facts.get("collection_date_utc", "")
            position = facts.get("lat_lon", "").split()
            samples.append((_site(name), {
                "sample_id": identifier, "collected_at": when + "Z" if ":" in when and when[-1:].isdigit() and "+" not in when else when,
                "lat": position[0] if len(position) == 2 else "", "lon": position[1] if len(position) == 2 else "",
                "water_temp_c": facts.get("temp", ""), "salinity": facts.get("salinity", ""), "volume_ml": facts.get("samp_size", ""),
                "device": facts.get("samp_collec_device", ""), "is_control": "yes" if name.endswith("-NC") or control else "no",
                "project": facts.get("project_name", "").removeprefix("ANEMONE").strip(" -–")}))
        if COMMUNITY in files:
            listed |= set(about)
            for row in read(files[COMMUNITY], {"samplename", "species", "nreads"}, RANKS):
                try:
                    number = int(row["nreads"])
                except (TypeError, ValueError) as error:
                    raise Unreadable("anemone_unreadable") from error
                # Several sequence variants can belong to one species.
                key = (row["samplename"] or "").strip(), _taxon(row)
                reads[key] = reads.get(key, 0) + number
                listed.add(key[0])
    if not samples:
        raise Unreadable("anemone_no_samples")
    if not listed:
        raise Unreadable("anemone_no_species")
    codes: dict[str, set[str]] = {}
    for (code, site), _ in samples:
        codes.setdefault(site, set()).add(code)
    rows = [[({**facts, "site": f"{site} ({code})" if len(codes[site]) > 1 and code != site else site})[column] for column in SAMPLE_COLUMNS]
            for (code, site), facts in samples]
    return (_table(SAMPLE_COLUMNS, rows), _table(("sample_id", "taxon", "reads"), [[*key, number] for key, number in reads.items()]),
            {"samples": len(samples), "without_file": sum(facts["sample_id"] not in listed for _, facts in samples)})
