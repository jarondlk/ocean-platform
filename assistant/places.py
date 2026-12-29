"""Named areas the assistant can search by, with approximate bounding boxes.

Boxes are rough rectangles (south, north, west, east, in degrees) for finding
samples, not official boundaries; answers say so. Site names come from the data.
"""
from __future__ import annotations

import re

AREAS = {
    # name: (aliases, south, north, west, east)
    "Hokkaido": (("北海道",), 41.3, 45.6, 139.3, 146.0),
    "Northern Japan": (("north japan", "northern japan", "北日本", "東北"), 37.7, 45.6, 139.0, 146.0),
    "Western Japan": (("west japan", "western japan", "西日本"), 30.0, 35.8, 129.0, 135.5),
    "Aomori": (("青森", "aomori prefecture"), 40.2, 41.6, 139.8, 141.7),
    "Mutsu Bay": (("陸奥湾", "陸奥", "mutsu", "mutsu-wan"), 40.8, 41.3, 140.6, 141.3),
    "Iwate": (("岩手",), 38.9, 40.5, 141.4, 142.1),
    "Otsuchi Bay": (("大槌湾", "大槌", "otsuchi"), 39.3, 39.4, 141.88, 142.0),
    "Sanriku coast": (("三陸", "sanriku"), 38.2, 40.6, 141.3, 142.1),
    "Miyagi": (("宮城", "miyagi prefecture", "miyagi coast"), 37.8, 38.95, 140.9, 141.7),
    "Onagawa": (("女川",), 38.38, 38.48, 141.42, 141.56),
    "Ishinomaki": (("石巻",), 38.25, 38.48, 141.15, 141.55),
    "Shizugawa Bay": (("志津川湾", "志津川", "shizugawa", "minamisanriku", "南三陸"), 38.6, 38.75, 141.42, 141.6),
    "Tokyo Bay": (("東京湾", "東京", "tokyo"), 34.9, 35.7, 139.6, 140.1),
    "Sagami Bay": (("相模湾", "相模", "sagami"), 34.9, 35.35, 139.1, 139.7),
    "Seto Inland Sea": (("瀬戸内海", "瀬戸内", "setonaikai", "seto naikai", "seto"), 33.6, 34.8, 131.0, 135.3),
    "Noto Peninsula": (("能登", "noto"), 36.8, 37.6, 136.6, 137.4),
    "Okinawa": (("沖縄", "ryukyu", "琉球"), 24.0, 27.0, 122.9, 128.4),
}


COUNTRY = {"japan", "all japan", "all of japan", "whole japan", "whole of japan", "日本", "日本全国", "日本全体", "日本中", "全国"}
_YEAR_PREFIX = re.compile(r"^\d{4}-")


def site_id(name: str) -> str:
    """A site's name without the year some projects put in front, so "2020-Asamushi" and "2021-Asamushi" are one site."""
    return _YEAR_PREFIX.sub("", name or "").strip()


def _plain(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def is_country(text: str) -> bool:
    """Whether a place is all of Japan, where every ANEMONE sample is from: no reason to leave any out."""
    return _plain(text) in COUNTRY


def _terms():
    for name, (aliases, *box) in AREAS.items():
        for term in (name, *aliases):
            yield term.casefold(), (name, tuple(box))


def whole_area(text: str):
    """(name, box) of the area with exactly this name or alias."""
    return dict(reversed(list(_terms()))).get(_plain(text))


def area_within(text: str):
    """(name, box) of the area named inside a longer text, such as "Miyagi Prefecture" or "宮城県沿岸".

    An English name counts only as whole words: "MutsuSekine" does not name Mutsu. The longest name wins."""
    needle, found = _plain(text), []
    for term, area in _terms():
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])" if term.isascii() else re.escape(term), needle):
            found.append((len(term), area))
    return max(found, key=lambda f: f[0])[1] if found else None


def match_area(text: str):
    """Return (name, box) for a named area mentioned by name or alias."""
    return whole_area(text) or area_within(text)
