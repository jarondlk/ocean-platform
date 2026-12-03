"""How long an answer usually takes, from the latest system evaluation run.

The chat shows an estimate when a question is sent and refines it as each data lookup starts.
Answer time depends mostly on how many lookups the assistant makes (about 5 s for one, 12 s
for four in the first cloud run), which is unknown when the question is sent but visible as
lookups happen. So the table holds, per language:

- ``start``: total answer time (median and 90th percentile);
- ``after[k]``: time still to go once lookup k has started, over answers that made at least k
  lookups.

When a run recorded when each lookup started (``tool_seconds``), the time still to go is exact.
Older runs only have totals; lookups are then assumed evenly spaced, with writing the answer
counting as one more step. Cells with fewer than ``MIN_N`` answers are left out and the
estimate falls back to both languages, then to fewer lookups.
"""
from __future__ import annotations

VERSION = 1
MAX_LOOKUPS = 4
MIN_N = 5


def quantile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    i = (len(ordered) - 1) * p
    low = int(i)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (i - low)


def _cell(values: list[float]) -> dict | None:
    if len(values) < MIN_N:
        return None
    return {"median": round(quantile(values, 0.5), 1), "upper": round(quantile(values, 0.9), 1), "n": len(values)}


def _lookup_starts(item: dict) -> list[float]:
    total, starts = float(item["seconds"]), item.get("tool_seconds")
    if starts and len(starts) == len(item.get("tool_calls") or []):
        return [float(s) for s in starts]
    n = len(item.get("tool_calls") or [])
    return [total * k / (n + 1) for k in range(1, n + 1)]


def build(items: list[dict]) -> dict:
    """The estimate table from evaluation items (answers that failed or have no time are skipped)."""
    usable = [i for i in items if i.get("seconds") is not None and not i.get("outcome_error")]
    table: dict = {"version": VERSION, "max_lookups": MAX_LOOKUPS, "by_lang": {}}
    for lang in ("all", "en", "ja"):
        group = [i for i in usable if lang == "all" or i.get("lang") == lang]
        after = {}
        for k in range(1, MAX_LOOKUPS + 1):
            left = []
            for item in group:
                starts = _lookup_starts(item)
                if len(starts) >= k:
                    left.append(max(0.0, float(item["seconds"]) - starts[k - 1]))
            cell = _cell(left)
            if cell:
                after[str(k)] = cell
        start = _cell([float(i["seconds"]) for i in group])
        if start:
            table["by_lang"][lang] = {"start": start, "after": after}
    return table


def estimate(table: dict | None, lang: str, lookups: int) -> dict | None:
    """Seconds still to go once ``lookups`` lookups have started (0: the question was just sent)."""
    if not table or table.get("version") != VERSION:
        return None
    for key in (lang, "all"):
        row = (table.get("by_lang") or {}).get(key)
        if not row:
            continue
        if lookups <= 0:
            cell = row["start"]
        else:
            k = min(lookups, table.get("max_lookups", MAX_LOOKUPS))
            cell = next((row["after"].get(str(j)) for j in range(k, 0, -1) if row["after"].get(str(j))), None)
        if cell:
            return {"seconds": cell["median"], "upper": max(cell["upper"], cell["median"]), "lookups": lookups}
    return None
