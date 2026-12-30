"""Named areas the assistant can search by, with approximate bounding boxes.

Boxes are rough rectangles (south, north, west, east, in degrees) for finding
samples, not official boundaries; answers say so. Site names come from the data.
"""
from __future__ import annotations

import re
import unicodedata

AREAS = {
    # name: (aliases, south, north, west, east)
    "Hokkaido": (("北海道",), 41.3, 45.6, 139.3, 146.0),
    "Northern Japan": (("north japan", "northern japan", "北日本", "東北", "tohoku"), 37.7, 45.6, 139.0, 146.0),
    "Western Japan": (("west japan", "western japan", "西日本"), 30.0, 35.8, 129.0, 135.5),
    "Aomori": (("青森", "aomori prefecture"), 40.2, 41.6, 139.8, 141.7),
    "Mutsu Bay": (("陸奥湾", "陸奥", "mutsu", "mutsu-wan", "むつ", "むつ湾", "むつ市"), 40.8, 41.3, 140.6, 141.3),
    "Iwate": (("岩手",), 38.9, 40.5, 141.4, 142.1),
    "Otsuchi Bay": (("大槌湾", "大槌", "otsuchi"), 39.3, 39.4, 141.88, 142.0),
    "Sanriku coast": (("三陸", "sanriku"), 38.2, 40.6, 141.3, 142.1),
    "Miyagi": (("宮城", "miyagi prefecture", "miyagi coast"), 37.8, 38.95, 140.9, 141.7),
    "Onagawa": (("女川",), 38.38, 38.48, 141.42, 141.56),
    "Ishinomaki": (("石巻",), 38.25, 38.48, 141.15, 141.55),
    "Shizugawa Bay": (("志津川湾", "志津川", "shizugawa", "minamisanriku", "南三陸"), 38.6, 38.75, 141.42, 141.6),
    "Tokyo Bay": (("東京湾", "東京", "tokyo"), 34.9, 35.7, 139.6, 140.1),
    "Sagami Bay": (("相模湾", "相模", "sagami"), 34.9, 35.35, 139.1, 139.7),
    "Seto Inland Sea": (("瀬戸内海", "瀬戸内", "瀬戸", "setouchi", "setonaikai", "seto naikai", "seto"), 33.6, 34.8, 131.0, 135.3),
    "Noto Peninsula": (("能登", "noto"), 36.8, 37.6, 136.6, 137.4),
    "Okinawa": (("沖縄", "ryukyu", "琉球"), 24.0, 27.0, 122.9, 128.4),
}


WHOLE_ONLY = {"瀬戸", "むつ", "相模"}  # inside a longer text these often mean another place, such as 瀬戸市 or 相模原
OPPOSITE = re.compile(r"以外|(?:除|のぞ)(?:く|いて|いた)|\bnon-|\b(?:outside|except|excluding|excluded|not|without|minus|other than|apart from|leaving out)\b", re.I)
_EXCEPT = (re.compile(r"(?P<base>.+?)\s*\((?P<out>.+?)(?:以外|を?除く|を?除いて)\)"),  # 北日本(北海道を除く)
           re.compile(r"(?P<base>)(?P<out>.+?)(?:以外|を?除く|を?除いて|を?除いた)(?:の?(?:地域|場所|地点|海域|全域))?"),
           re.compile(r"(?P<out>.+?)(?:以外|を?除く|を?除いて|を?除いた)[の、,\s]*(?P<base>.+)"),
           re.compile(r"(?P<base>.*?)[\s,(]*\b(?:outside|except|excluding|but not|not|without|minus|other than|apart from|leaving out)\b(?:\s+(?:of|for|in|from|counting|including|the)\b)*\s+(?P<out>.+?)\)?", re.I))
_AND = re.compile(r"\s+(?:and|or|plus|vs\.?|versus)\s+|\s*[&+]\s*|\s*(?:と|及び|および|または)\s*", re.I)
EVERYWHERE = {"", "all", "everywhere", "anywhere", "elsewhere", "all sites", "all places", "all areas", "areas", "places", "sites", "全域", "すべて", "全て"}
COUNTRY = {"japan", "all japan", "all of japan", "whole japan", "whole of japan", "日本", "日本全国", "日本全体", "日本中", "全国"}
_YEAR_PREFIX = re.compile(r"^\d{4}-")


def site_id(name: str) -> str:
    """A site's name without the year some projects put in front, so "2020-Asamushi" and "2021-Asamushi" are one site."""
    return _YEAR_PREFIX.sub("", name or "").strip()


def plain(text: str) -> str:
    """Text for comparing: letter case, full-width letters, long-vowel marks (Hokkaidō) and the number of spaces don't matter."""
    text = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", str(text)))
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def is_country(text: str) -> bool:
    """Whether a place is all of Japan."""
    return plain(text) in COUNTRY


def left_out(text: str) -> tuple[str, str] | None:
    """What "Northern Japan except Hokkaido" or "北海道以外" starts from ("": everywhere) and what it leaves out. None: it leaves out nothing, or how is unclear."""
    text = re.sub("のぞ(?=[くい])", "除", " ".join(unicodedata.normalize("NFKC", text).split()))
    if not OPPOSITE.search(text):
        return None
    found = next((m for one in _EXCEPT if (m := one.fullmatch(text))), None)
    if found is None:
        return None
    base, out = found["base"].strip(), found["out"].strip()
    if not base and "の" in out:  # 東北の宮城以外
        base, out = out.split("の", 1)
    if OPPOSITE.search(base + " " + out):
        return None
    return "" if plain(base) in EVERYWHERE else base, out


def joined(text: str) -> list[str]:
    """The parts of "Miyagi and Iwate" or "宮城と岩手"; one part for any other text."""
    parts = [part.strip() for part in _AND.split(" ".join(unicodedata.normalize("NFKC", text).split()))]
    return parts if len(parts) > 1 and all(len(part) > 1 for part in parts) else [text]


def _terms():
    for name, (aliases, *box) in AREAS.items():
        for term in (name, *aliases):
            yield term.casefold(), (name, tuple(box))


def whole_area(text: str):
    """(name, box) of the area with exactly this name or alias."""
    return dict(reversed(list(_terms()))).get(plain(text))


def named_within(text: str, terms) -> list:
    """What `terms` (pairs of a name and what it stands for) finds inside a longer text, without a name that is only part of a longer one found.

    A name in Latin letters counts only as whole words: "MutsuSekine" does not name Mutsu. "Outside Tokyo" names nothing to look in."""
    needle, found = plain(text), []
    if OPPOSITE.search(needle):
        return []
    for term, meant in terms:
        word = plain(term)
        for hit in re.finditer(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])" if word.isascii() else re.escape(word), needle):
            found.append((hit.span(), meant))
    spans = {span for span, _ in found}
    whole = [meant for (a, b), meant in found if not any(c <= a and b <= d and (a, b) != (c, d) for c, d in spans)]
    return list(dict.fromkeys(whole))


def areas_within(text: str) -> list:
    """(name, box) of the areas named inside a longer text, such as "Miyagi Prefecture" or "宮城県沿岸": the smallest first."""
    found = named_within(text, ((term, area) for term, area in _terms() if term not in WHOLE_ONLY))
    return sorted(found, key=lambda area: (area[1][1] - area[1][0]) * (area[1][3] - area[1][2]))


def _shared(a, b) -> float:
    """How much of the smaller of two areas lies in the other."""
    (s1, n1, w1, e1), (s2, n2, w2, e2) = a[1], b[1]
    return max(0, min(n1, n2) - max(s1, s2)) * max(0, min(e1, e2) - max(w1, w2)) / min((n1 - s1) * (e1 - w1), (n2 - s2) * (e2 - w2))


def separate(areas: list) -> bool:
    """Whether areas named in one text are different places ("Miyagi, Okinawa"), and not one place and what it lies in ("Onagawa, Miyagi")."""
    return len(areas) > 1 and all(_shared(a, b) < 0.1 for i, a in enumerate(areas) for b in areas[:i])


def match_area(text: str):
    """Return (name, box) for a named area mentioned by name or alias."""
    return whole_area(text) or next(iter(areas_within(text)), None)
