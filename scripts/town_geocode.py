"""Town / municipality pins for listings that name a place but carry no coordinates.

A row gets an approximate pin (loc_approx=True, loc_src="town") from, most precise first:
  1. Nominatim, for a street-level-free address or district (Japan: 静岡県伊東市富戸, then the
     municipality 静岡県伊東市), accepted only when the hit is a settlement or administrative
     area (not a station, police box or lake) inside the row's country and, when the town has
     a static anchor, within ANCHOR_KM of it;
  2. the static anchor for the town (major Japanese resort towns, Italian and US ski towns);
  3. Nominatim for "town, region, country" when no anchor exists.
An explicit Japanese municipality takes precedence over a portal search area. Static anchors
are scoped to the region as well as the country.
Rows that only name a region ("Tuscany, Tuscany") are never pinned: a region centroid is no pin.

Every answer, hits and misses, is cached in data/geocode_cache.json (local, gitignored), so a
run with a warm cache makes no requests and gives the same pins. Uncached queries are spent
from a per-run lookup budget, at most one request per NOMINATIM_DELAY seconds (Nominatim's
usage policy), with an identifying User-Agent. A 403/429 stops lookups for the run.
"""
import json, math, os, re, tempfile, time, unicodedata

import requests

if __package__:
    from .view_fields import TOWN_PIN
else:
    from view_fields import TOWN_PIN

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE_PATH = os.path.join(ROOT, "data", "geocode_cache.json")
NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = "land-app-research/1.0 (+https://github.com/Horizon88/land-app; personal property research)"
NOMINATIM_DELAY = 1.1
ANCHOR_KM = 25
COUNTRY_CODES = {"Japan": "jp", "Italy": "it", "USA": "us", "Croatia": "hr", "Dominican Republic": "do",
                 "Albania": "al"}
COUNTRY_BOXES = {"Japan": (24.0, 46.0, 122.0, 146.5), "Italy": (35.4, 47.2, 6.5, 18.6),
                 "USA": (18.0, 71.5, -180.0, -66.0), "Croatia": (42.3, 46.6, 13.4, 19.5),
                 "Dominican Republic": (17.3, 20.0, -72.1, -68.2), "Albania": (39.6, 42.7, 19.2, 21.1)}
# Settlements and administrative areas; anything else (stations, shops, lakes) is a miss.
PLACE_TYPES = {"city", "town", "village", "hamlet", "suburb", "quarter", "neighbourhood", "borough",
               "municipality", "city_district", "district", "locality", "isolated_dwelling"}
JA_PREF = {"Hokkaido": "北海道", "Nagano": "長野県", "Shizuoka": "静岡県", "Kanagawa": "神奈川県",
           "Yamanashi": "山梨県", "Gunma": "群馬県", "Niigata": "新潟県", "Okinawa": "沖縄県"}

# Royal Resort groups properties by search area, which can cross prefecture lines.
# Keep unrecognized municipality names in Japanese instead of guessing an English name.
JA_TOWNS = {"伊東市": "Ito", "熱海市": "Atami", "函南町": "Kannami", "箱根町": "Hakone",
            "湯河原町": "Yugawara", "東伊豆町": "Higashiizu", "三島市": "Mishima", "真鶴町": "Manazuru",
            "開成町": "Kaisei", "伊豆の国市": "Izunokuni", "伊豆市": "Izu", "下田市": "Shimoda",
            "長泉町": "Nagaizumi", "軽井沢町": "Karuizawa"}
PREF_NAMES = {v: k for k, v in JA_PREF.items()}
JA_MUNICIPALITY = re.compile(r"^(東京都|北海道|京都府|大阪府|.{2,3}?県)(?:[^市町村郡]+郡)?(.+?[市町村区])")

# (country, normalized region) -> normalized town -> town centre / town hall.
STATIC = {
    ("Japan", "hokkaido"): {
        "niseko": (42.8048, 140.6874), "kutchan": (42.9017, 140.7590), "rusutsu": (42.7484, 140.9019),
        "makkari": (42.7653, 140.8156), "rankoshi": (42.8105, 140.5266), "toyako": (42.5536, 140.7624),
        "furano": (43.3420, 142.3832), "kamifurano": (43.4556, 142.4672), "biei": (43.5882, 142.4670),
        "higashikawa": (43.6995, 142.5103),
    },
    ("Japan", "nagano"): {
        "hakuba": (36.6982, 137.8619), "otari": (36.7756, 137.8672), "karuizawa": (36.3484, 138.5970),
        "miyota": (36.3256, 138.5089), "nozawaonsen": (36.9226, 138.4405), "yamanouchi": (36.7445, 138.4127),
        "shinano": (36.8070, 138.2070), "fujimi": (35.9145, 138.2406), "hara": (35.9644, 138.2178),
        "chino": (35.9957, 138.1587), "tateshina": (36.2380, 138.3133),
    },
    ("Japan", "niigata"): {
        "myoko": (37.0253, 138.2535), "yuzawa": (36.9343, 138.8177),
    },
    ("Japan", "gunma"): {
        "minakami": (36.6786, 138.9993),
    },
    ("Japan", "yamanashi"): {
        "hokuto": (35.7765, 138.4237), "yamanakako": (35.4108, 138.8752),
        "fujikawaguchiko": (35.4975, 138.7550),
    },
    ("Japan", "kanagawa"): {
        "hakone": (35.2324, 139.1069), "yugawara": (35.1475, 139.1083),
    },
    ("Japan", "shizuoka"): {
        "atami": (35.0961, 139.0717), "ito": (34.9658, 139.1020), "izu": (34.9767, 138.9468),
        "higashiizu": (34.7727, 139.0410), "kawazu": (34.7556, 138.9876), "minamiizu": (34.6420, 138.8580),
        "nishiizu": (34.7722, 138.7756), "matsuzaki": (34.7525, 138.7790), "shimoda": (34.6795, 138.9453),
        "kannami": (35.0830, 138.9530),
    },
    ("Japan", "okinawa"): {
        "okinawa": (26.3344, 127.8056), "naha": (26.2124, 127.6809), "onna": (26.4975, 127.8536),
        "nago": (26.5917, 127.9775), "ishigaki": (24.3406, 124.1556), "miyakojima": (24.8055, 125.2811),
    },
    ("Italy", "aosta valley"): {
        "courmayeur": (45.7967, 6.9690), "pre saint didier": (45.7640, 6.9850), "la thuile": (45.7130, 6.9510),
        "aosta": (45.7370, 7.3201), "breuil cervinia": (45.9336, 7.6297), "cervinia": (45.9336, 7.6297),
        "valtournenche": (45.8770, 7.6240), "ayas": (45.8317, 7.7270), "champoluc": (45.8317, 7.7270),
        "gressoney la trinite": (45.8330, 7.8240), "gressoney saint jean": (45.7760, 7.8270),
        "cogne": (45.6086, 7.3572),
    },
    ("Italy", "piedmont"): {
        "sestriere": (44.9580, 6.8790), "sauze d oulx": (45.0270, 6.8590), "bardonecchia": (45.0780, 6.7030),
        "cesana torinese": (44.9530, 6.7930), "claviere": (44.9380, 6.7520),
        "alagna valsesia": (45.8540, 7.9380), "macugnaga": (45.9690, 7.9660),
        "limone piemonte": (44.2010, 7.5760), "cuneo": (44.3845, 7.5427),
    },
    ("Italy", "lombardy"): {
        "bormio": (46.4670, 10.3710), "livigno": (46.5380, 10.1360), "madesimo": (46.4370, 9.3580),
        "ponte di legno": (46.2590, 10.5100), "aprica": (46.1540, 10.1500),
        "chiesa in valmalenco": (46.2670, 9.8500),
    },
    ("Italy", "veneto"): {
        "cortina d ampezzo": (46.5405, 12.1357), "arabba": (46.4970, 11.8760), "asiago": (45.8750, 11.5100),
    },
    ("Italy", "trentino alto adige"): {
        "selva di val gardena": (46.5560, 11.7600), "ortisei": (46.5750, 11.6720),
        "corvara in badia": (46.5500, 11.8740), "corvara": (46.5500, 11.8740), "canazei": (46.4770, 11.7710),
        "madonna di campiglio": (46.2290, 10.8260), "san martino di castrozza": (46.2620, 11.8010),
        "folgaria": (45.9160, 11.1710),
    },
    ("Italy", "friuli venezia giulia"): {
        "sappada": (46.5670, 12.6840), "tarvisio": (46.5050, 13.5780),
    },
    ("USA", "wyoming"): {
        "jackson": (43.4799, -110.7624),
    },
    ("USA", "montana"): {
        "big sky": (45.2847, -111.3683), "whitefish": (48.4106, -114.3528),
    },
    ("USA", "colorado"): {
        "aspen": (39.1911, -106.8175), "telluride": (37.9375, -107.8123),
        "steamboat springs": (40.4850, -106.8317), "crested butte": (38.8697, -106.9878),
        "vail": (39.6403, -106.3742),
    },
    ("USA", "utah"): {
        "park city": (40.6461, -111.4980),
    },
    ("USA", "idaho"): {
        "ketchum": (43.6807, -114.3637), "sun valley": (43.6971, -114.3517),
    },
    ("USA", "new mexico"): {
        "taos": (36.4072, -105.5731),
    },
}


def norm(s):
    """'Prè-Saint-Didier' -> 'pre saint didier'; "Casole d'Elsa" -> 'casole d elsa'."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[\s'’`.,\-_/]+", " ", s).strip()


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def in_country(cf, lat, lon):
    box = COUNTRY_BOXES.get(cf)
    return bool(box) and box[0] <= lat <= box[1] and box[2] <= lon <= box[3]


def resolve_address(row):
    """Use the explicit Japanese municipality for both the pin and its displayed label."""
    if row.get("cf") != "Japan":
        return
    m = JA_MUNICIPALITY.match((row.get("address") or "").strip())
    if not m:
        return
    region, town = PREF_NAMES.get(m[1], m[1]), JA_TOWNS.get(m[2], m[2])
    if row.get("name"):
        old = f"· {row.get('a')}, {row.get('rg')}"
        row["name"] = row["name"].replace(old, f"· {town}, {region}", 1)
    row["a"], row["rg"] = town, region


def valid_hit(hit, cf):
    """Cached coordinates must be JSON numbers in the same bounds as live results."""
    if not isinstance(hit, dict):
        return False
    kind, lat, lon = hit.get("type"), hit.get("lat"), hit.get("lon")
    return (isinstance(kind, str) and kind in PLACE_TYPES and type(lat) in (float, int)
            and type(lon) in (float, int) and in_country(cf, lat, lon))


def place(row):
    """-> (town, [precise queries], fallback query) or None for rows naming only a region."""
    cf, rg = row.get("cf") or "", (row.get("rg") or "").strip()
    loc = (row.get("a") or "").strip()
    town, sub = loc, ""
    m = re.fullmatch(r"(.+?)\s*\((.+)\)", loc)
    if m:
        town, sub = m.group(1).strip(), m.group(2).strip()
    if not town or norm(town) in {norm(rg), norm(cf), ""} or cf not in COUNTRY_CODES:
        return None
    precise = []
    if cf == "Japan":
        pref = JA_PREF.get(rg, "")
        addr = re.sub(r"[（(].*?[）)]", "", row.get("address") or "").strip()
        if addr:
            full = addr if re.search(r"[都道府県]", addr) else f"{addr}, {pref}".strip(", ")
            # OSM often files a 大字 without its 郡: 神奈川県足柄下郡箱根町仙石原 -> 神奈川県箱根町仙石原
            short = re.sub(r"(?<=[都道府県])[^都道府県郡]+?郡", "", full)
            muni = JA_MUNICIPALITY.match(addr)
            precise += [full, short]
            if muni and muni.group(0) != addr:
                precise += [muni.group(0), re.sub(r"(?<=[都道府県])[^都道府県郡]+?郡", "", muni.group(0))]
        for part in re.split(r"[・/]", sub):
            if part.strip():
                precise.append(f"{part.strip()}, {pref}".strip(", "))
    fallback = ", ".join(x for x in (town, rg if norm(rg) != norm(cf) else "", cf) if x)
    return town, list(dict.fromkeys(precise)), fallback


class Geocoder:
    def __init__(self, path=None, lookups=0, session=None, deadline=None,
                 sleep=time.sleep, clock=time.time, log=lambda *a: None):
        path = CACHE_PATH if path is None else path
        self.path, self.lookups, self.deadline = path, lookups, deadline
        self.session, self.sleep, self.clock, self.log = session, sleep, clock, log
        self.last = 0.0
        self.requests = 0
        self.dirty = False
        self.cache = {}
        if path and os.path.exists(path):
            try:
                with open(path) as f:
                    cache = json.load(f)
                if isinstance(cache, dict):
                    self.cache = cache
            except (json.JSONDecodeError, UnicodeDecodeError):
                self.log("geocode: ignoring unreadable cache")

    def lookup(self, query, cf):
        """-> (lat, lon) or None. Hits and misses are cached; budget/network failures are not."""
        key = f"{cf}|{query}"
        if key in self.cache:
            hit = self.cache[key]
            if hit is None:
                return None
            if valid_hit(hit, cf):
                return hit["lat"], hit["lon"]
            del self.cache[key]
        if self.lookups <= 0:
            return None
        wait = self.last + NOMINATIM_DELAY - self.clock()
        if self.deadline is not None and self.clock() + max(wait, 0) + 20 >= self.deadline:
            self.lookups = 0
            return None
        if wait > 0:
            self.sleep(wait)
        self.lookups -= 1
        self.requests += 1
        session = self.session or requests.Session()
        self.session = session
        try:
            r = session.get(NOMINATIM, params={"q": query, "format": "jsonv2", "limit": 8,
                                               "countrycodes": COUNTRY_CODES[cf]},
                            headers={"User-Agent": UA, "Accept-Language": "en"}, timeout=20)
        except requests.RequestException as e:
            self.log(f"geocode {query}: {e.__class__.__name__}")
            return None
        finally:
            self.last = self.clock()
        if r.status_code in (403, 429):
            self.log(f"geocode: HTTP {r.status_code}, no more lookups this run")
            self.lookups = 0
            return None
        if r.status_code != 200:
            return None
        try:
            results = r.json()
        except ValueError:
            return None
        hit = None
        for x in results if isinstance(results, list) else []:
            if not isinstance(x, dict):
                continue
            kind = x.get("addresstype") or x.get("type")
            try:
                lat, lon = round(float(x["lat"]), 5), round(float(x["lon"]), 5)
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            candidate = {"lat": lat, "lon": lon, "type": kind, "name": str(x.get("display_name") or "")[:80]}
            if valid_hit(candidate, cf):
                hit = candidate
                break
        self.cache[key] = hit
        self.dirty = True
        return (hit["lat"], hit["lon"]) if hit else None

    def locate(self, row):
        """-> (lat, lon) approximate town pin, or None."""
        row = row.copy()
        resolve_address(row)
        return self._locate(row)

    def _locate(self, row):
        p = place(row)
        if not p:
            return None
        town, precise, fallback = p
        cf = row["cf"]
        anchor = STATIC.get((cf, norm(row.get("rg"))), {}).get(norm(town))
        for q in precise:
            hit = self.lookup(q, cf)
            if hit and (anchor is None or km(hit, anchor) <= ANCHOR_KM):
                return hit
        if anchor:
            return anchor
        return self.lookup(fallback, cf)

    def pin(self, row):
        """Set an approximate town pin on a row without coordinates. -> True when pinned."""
        if row.get("lat") is not None and row.get("lon") is not None:
            return False
        resolve_address(row)
        hit = self._locate(row)
        if not hit:
            return False
        row["lat"], row["lon"] = round(hit[0], 5), round(hit[1], 5)
        row["loc_approx"], row["loc_src"] = True, TOWN_PIN
        return True

    def save(self):
        if not (self.dirty and self.path):
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=1, sort_keys=True)
                f.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            os.unlink(tmp)
            raise
        self.dirty = False
