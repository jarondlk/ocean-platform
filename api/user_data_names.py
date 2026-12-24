"""Match the names in a person's file to the names OCEAN uses. Pure functions: no storage or network.

A name counts as OCEAN's own only when it is the same apart from letter case, spaces and
underscores. Anything less is a suggestion the person accepts or declines; the file itself is
never changed. Each name ends up as one of:

- same     the same name as OCEAN's
- used     the person accepted the match
- kept     the person declined the suggestion
- ask      there is a suggestion and no answer yet
- unknown  nothing in OCEAN is close
"""
from __future__ import annotations

from collections import defaultdict
from difflib import get_close_matches
import re
import unicodedata

# OCEAN's own two-word names are all less alike than this, so a closer name is nearly always a typo.
CLOSE = 0.9
# "sp.", "cf." and "a/b" say the species is not settled: never suggest one, only the genus.
_UNSETTLED = re.compile(r"(?:^|\s)(?:spp?|cf|aff|nr|or)(?:[.\s]|$)|/", re.I)


def plain(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).replace("_", " ").split()).casefold()


class Lookup:
    """OCEAN's row for any name in a person's file. The stored report lists only the most common names; this has no such limit."""

    def __init__(self, known: KnownNames, answers: dict):
        self.known, self.answers, self.found = known, answers, {}

    def get(self, name: str) -> dict | None:
        if name not in self.found:
            self.found[name] = self.known.rows.get(self.known.by_plain.get(plain(name)) or self.answers.get(name))
        return self.found[name]


class KnownNames:
    def __init__(self, taxa):
        """`taxa`: rows with name, rank and family, as the species list gives them."""
        self.rows = {t["name"]: {"name": t["name"], "rank": t["rank"], "family": t["family"]} for t in taxa}
        self.by_plain = {plain(name): name for name in self.rows}
        self.by_letter = defaultdict(list)
        for text in self.by_plain:
            self.by_letter[text[:1]].append(text)

    def suggest(self, name: str) -> str | None:
        text = plain(name)
        words = text.split()
        if not words:
            return None
        if len(words) > 1 and _UNSETTLED.search(text):
            found = self.by_plain.get(words[0])
            return found if found and self.rows[found]["rank"] == "genus" else None
        if len(words) > 2 and " ".join(words[:2]) in self.by_plain:  # an author or a subspecies follows
            return self.by_plain[" ".join(words[:2])]
        settled = [known for known in self.by_letter[text[0]] if not _UNSETTLED.search(known)]
        close = get_close_matches(text, settled, n=1, cutoff=CLOSE)
        return self.by_plain[close[0]] if close else None

    def matched(self, taxa: list, answers: dict) -> dict[str, str]:
        """{name as written: OCEAN's name} as `match` decides it, without working out suggestions."""
        found = {name: self.by_plain.get(plain(name)) or answers.get(name) for name, _ in taxa}
        return {name: known for name, known in found.items() if known in self.rows}

    def lookup(self, answers: dict) -> Lookup:
        return Lookup(self, answers)

    def match(self, taxa: list, answers: dict) -> list[dict]:
        """`taxa`: [[name as written, samples it is in]]; `answers`: {name as written: OCEAN's name, or None to keep it}."""
        result = []
        for name, samples in taxa:
            same, suggestion = self.by_plain.get(plain(name)), None
            if same:
                status, match = "same", same
            else:
                suggestion, answer = self.suggest(name), answers.get(name)
                if answer in self.rows:
                    status, match = "used", answer
                elif suggestion is None:
                    status, match = "unknown", None
                else:
                    # An accepted name OCEAN no longer has is asked about again.
                    status, match = ("kept" if name in answers and answer is None else "ask"), None
            result.append({"name": name, "samples": samples, "status": status,
                           "match": self.rows.get(match), "suggestion": self.rows.get(suggestion)})
        return result
