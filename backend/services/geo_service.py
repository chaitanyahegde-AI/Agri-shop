"""Places and distances: where a farm, a buyer or a mandi is, and how far apart they are.

Locations come from datasets/places.csv (built by datasets/build_datasets.py):
  - towns and cities from GeoNames (CC BY 4.0), and
  - the centre of every district from the Census 2011 district map (DataMeet, MIT licence).
Names are matched leniently, because the same place is spelled many ways (Thiruvallur / Tiruvallur,
Ahmednagar / Ahmadnagar, "KOLAR APMC"). If nothing matches, None is returned and callers say so; the state's
capital is only used as a last resort for delivery routing.
"""
import csv
import math
import os
import re
import unicodedata
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLACES_CSV = os.path.join(ROOT, "datasets", "places.csv")

ROAD_FACTOR = 1.3      # roads are about 30% longer than the straight line between two places in India
STATE_CAPITAL = {"Karnataka": (12.9719, 77.5937), "Maharashtra": (18.5196, 73.8554),   # Pune: farm belt hub
                 "Tamil Nadu": (13.0878, 80.2785), "Telangana": (17.3841, 78.4564),
                 "Andhra Pradesh": (16.5075, 80.6466)}

# district names that changed after 2011, or are written differently in Agmarknet -> name in places.csv
RENAMED = {"chattrapati sambhajinagar": "aurangabad", "chhatrapati sambhajinagar": "aurangabad",
           "dharashiv": "osmanabad", "ahilyanagar": "ahmadnagar", "raigad": "raigarh", "beed": "bid",
           "ysr": "kadapa", "y s r": "kadapa", "cuddapah": "kadapa", "annamayya": "rayachoti",
           "dakshin kannad": "dakshina kannada", "dakshin kannada": "dakshina kannada",
           "uttar kannad": "uttara kannada", "uttar kannada": "uttara kannada", "bengaluru urban": "bangalore",
           "bangalore urban": "bangalore", "bengaluru rural": "bangalore rural", "nilgiris": "the nilgiris",
           "kanyakumari": "kanniyakumari", "sri potti sriramulu nellore": "nellore", "spsr nellore": "nellore",
           "ranga reddy": "rangareddy", "medchal": "rangareddy", "hanamkonda": "warangal", "chengalpet": "chengalpattu"}
# words in mandi / address names that are not place names
NOISE = {"apmc", "market", "yard", "mandi", "rythu", "bazar", "bazaar", "uzhavar", "sandhai", "f", "v", "ffv", "fv",
         "new", "old", "main", "sub", "grain", "veg", "vegetable", "vegetables", "fruit", "fruits", "and", "complex",
         "taluk", "taluka", "district", "dist", "city", "town", "village", "post", "road", "cross", "nagar", "layout",
         "colony", "block", "stage", "phase", "near", "opp", "the", "rural", "urban", "east", "west", "north", "south"}


def _ascii(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z]+", " ", _ascii(s))).strip()


def _skeleton(s):
    """Spelling-tolerant key: Thiruvallur, Tiruvallur -> 'trvlr'; Ahmednagar, Ahmadnagar -> 'ahmdngr'."""
    s = _norm(s).replace(" ", "")
    for a, b in (("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"), ("gh", "g"), ("ph", "p"), ("sh", "s"),
                 ("w", "v"), ("z", "j"), ("y", "i")):
        s = s.replace(a, b)
    if not s:
        return ""
    s = s[0] + re.sub(r"[aeiou]", "", s[1:])
    return re.sub(r"(.)\1+", r"\1", s)


@lru_cache(maxsize=1)
def _index():
    """{state: {"town": {...}, "district": {...}, "town_sk": {...}, "district_sk": {...}}}"""
    idx = {}
    if not os.path.exists(PLACES_CSV):
        return idx
    with open(PLACES_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            st = idx.setdefault(r["state"], {"town": {}, "district": {}, "town_sk": {}, "district_sk": {}})
            pt = (float(r["lat"]), float(r["lng"]))
            st[r["kind"]].setdefault(_norm(r["name"]), pt)
            sk = _skeleton(r["name"])
            if len(sk) >= 3:
                st[r["kind"] + "_sk"].setdefault(sk, pt)
    return idx


def _candidates(name):
    n = _norm(name)
    n = RENAMED.get(n, n)
    out = [n] if n else []
    for part in re.findall(r"\(([^)]*)\)", _ascii(name)) + re.split(r"[,(/-]", _ascii(name)):
        p = _norm(part)
        p = RENAMED.get(p, p)
        if p and p not in out:
            out.append(p)
    words = [w for w in n.split() if len(w) >= 5 and w not in NOISE]
    out += [w for w in sorted(words, key=len, reverse=True) if w not in out]
    cleaned = " ".join(w for w in n.split() if w not in NOISE)
    if cleaned and cleaned not in out:
        out.insert(1, cleaned)
    return out


@lru_cache(maxsize=20000)
def locate(state, *names):
    """First of `names` that can be found in `state` -> (lat, lng, how) with how = 'town' or 'district'; else None."""
    st = _index().get(state)
    if not st:
        return None
    for name in names:
        for c in _candidates(name):
            for kind in ("town", "district"):
                if c in st[kind]:
                    return (*st[kind][c], kind)
            sk = _skeleton(c)
            if len(sk) >= 4:
                for kind in ("town", "district"):
                    if sk in st[kind + "_sk"]:
                        return (*st[kind + "_sk"][sk], kind)
    return None


def point_or_capital(state, *names):
    """(lat, lng) of the first place found, else the state's main city (or Bengaluru)."""
    hit = locate(state, *names)
    if hit:
        return hit[0], hit[1]
    return STATE_CAPITAL.get(state, STATE_CAPITAL["Karnataka"])


@lru_cache(maxsize=20000)
def place(state, name, district):
    """A town/village in a district -> (lat, lng) or None. A town that is more than 100 km from its own district
    is a namesake elsewhere in the state, so the district centre is used instead."""
    town = locate(state, name) if name else None
    dist = locate(state, district) if district else None
    if town and dist and km(town[:2], dist[:2]) > 100:
        town = None
    hit = town or dist
    return (hit[0], hit[1]) if hit else None


def person_point(p):
    """Farmer or customer -> (lat, lng) or None: saved coordinates first, else village / district."""
    if p is None:
        return None
    if p.latitude and p.longitude:
        return float(p.latitude), float(p.longitude)
    return place(p.state or "", p.village or "", p.district or "")


def mandi_point(market, district, state):
    return place(state or "", market or "", district or "")


def km(a, b):
    """Straight-line distance in km between two (lat, lng) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def road_km(a, b):
    """Approximate road distance (straight line x 1.3), or None if a point is unknown."""
    if not a or not b:
        return None
    return round(km(a, b) * ROAD_FACTOR, 1)
