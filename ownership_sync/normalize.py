"""Normalization helpers: make 'Ave' == 'Avenue', 'NW' == 'Northwest', etc."""
import re
from difflib import SequenceMatcher

_ABBR = {
    "street": "st", "avenue": "ave", "boulevard": "blvd", "road": "rd", "drive": "dr", "lane": "ln",
    "court": "ct", "place": "pl", "highway": "hwy", "parkway": "pkwy", "circle": "cir", "square": "sq",
    "north": "n", "south": "s", "east": "e", "west": "w",
    "northwest": "nw", "northeast": "ne", "southwest": "sw", "southeast": "se",
}
# Words that carry no identity in a facility name (so "X Senior Living" ~ "Bellhaven at X").
_NAME_NOISE = {"bellhaven", "the", "at", "of", "and", "senior", "living", "care", "center", "centre",
               "health", "healthcare", "community", "communities", "nursing", "rehabilitation", "rehab",
               "assisted", "campus", "commons", "retirement", "home"}


def _tokens(s):
    return re.sub(r"[^a-z0-9 ]", " ", (s or "").lower().replace("&", " and ")).split()


def street_key(street: str) -> str:
    return " ".join(_ABBR.get(t, t) for t in _tokens(street))


def zip5(z: str) -> str:
    return (z or "").strip()[:5]


def name_core(name: str) -> str:
    return " ".join(t for t in _tokens(name) if t not in _NAME_NOISE)


def name_similarity(a: str, b: str) -> float:
    ca, cb = name_core(a), name_core(b)
    if not ca or not cb:
        return 0.0
    return SequenceMatcher(None, ca, cb).ratio()


def same_name(a: str, b: str) -> bool:
    return " ".join(_tokens(a)) == " ".join(_tokens(b))


def addr_key(street, zipcode) -> str:
    return f"{street_key(street)}|{zip5(zipcode)}"
