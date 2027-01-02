"""Tax-advantaged Pacific listings from open agency sites -> listings.json.

Sources (plain HTML, enumerated from their sitemaps or index pages, checked Dec 2026):
  cr  bluezonerealty.com, osatropicalproperties.com (property sitemaps)
  pa  www.panama-real-estate.com (PanamaRE listing sitemaps)
      These three sources target 10+ acres or at least one acre with coastal/mountain features.
      Blue Zone and PanamaRE use property pins (PanamaRE falls back to town centres), Osa approximate centres.
  pa  casasolution.com (Panama; Chiriqui-heavy)  sitemap_index -> aios-listings-sitemap*.xml
  ni  remax-nicaragua.com                          sitemap.xml -> /nicaragua/<town>/<slug>-<id>
  vu  firstnationalvanuatu.com (Port Vila)         googlesitemap.xml + /, /buy links (robots: 10 s crawl delay)
  vu  ljhooker.vu                                  Buying.aspx?Page=n -> Listing.aspx?Id=...
  fj  professionalsfiji.com                        wp-sitemap-realestate-sales-1.xml; if detail pages keep
                                                   timing out, the /search/ result cards instead
Not used: realtor.com (robots.txt disallows generic crawlers) and the landrelay worker.

Politeness: one UA naming the project, robots.txt honoured, at least 1.5 s
between requests to a host (or the robots Crawl-delay if longer), 30 s timeouts, at most 2
retries on timeouts / 5xx. A 401, 403, 429 or challenge page, or robots.txt that can't be read (5xx,
401/403/429, unreachable, a challenge), stops that source: the fetcher refuses further requests to the host.

Only for-sale listings: rentals, sold and under-contract listings are skipped, as are commercial
property (offices, shops, hotels, businesses). Coordinates come from the page's map link when it
has one (RE/MAX, Professionals Fiji); otherwise from TOWNS below, a hand-made table of town /
suburb / province centres, and the row is marked loc_approx. Prices are converted with FX below.
Panama and Nicaragua rows carry coast_side ("Pacific" / "Caribbean" / "Interior") from the
province or department; all are kept.

Rows get rb "src:pacific-<source>" and only that source's rows change. A complete refresh (the whole
enumeration checked - a real sitemap, not cut by --max-per-source, at least half the URLs already
cached - no block, and a current detail result for every listed URL) replaces them, unless it has fewer than
half the rows held. Any other run is partial: it updates and adds rows, keeps the rows it didn't
reach or couldn't fetch, and drops only confirmed removals (a page that is gone, sold, rented or
commercial, a URL that left a checked enumeration, a duplicate of another source's listing).
Keep a source unchanged if there are no candidates, or the merge would shrink it by more than 20% on a run
with detail parse rejections. Apply this check separately to each source after deduplication.
Measured fields are carried over from the old row as in italy_homes.py. foreign_note is per country;
clean_listings.py moves it to docs/foreign_notes.json.

listings.json is only replaced once the merge and global_distances.py have both succeeded on a
temporary copy in the same directory and the result has been read back; otherwise it is left
alone and the script exits 1.

Each run fetches at most --max-new new or stale detail pages per source. The cache
(data/pacific_tax_haven_cache.json) uses URL and sitemap lastmod, or REFRESH_DAYS without a lastmod.
Estate land entries also get a one-time recheck when the area parser version changes. Fiji
search cards only fill URLs without a detail entry, and stay due for a detail fetch.

Usage: python3 scripts/pacific_tax_haven.py [--countries pa,cr,ni,vu,fj] [--max-per-source N]
                                            [--portals bluezone,osa,panamare] [--budget-minutes N]
                                            [--max-new N] [--dry-run] [--out PATH]
"""
import math
import signal
import zlib
import argparse, html, json, os, re, subprocess, sys, tempfile, time, unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import contextmanager
from email.message import Message
from urllib.parse import urljoin, urlparse, urlsplit

import requests
from bs4 import BeautifulSoup, ParserRejectedMarkup, UnicodeDammit
from urllib3.exceptions import HTTPError as Urllib3Error
from urllib3.util import Retry

if __package__:
    from .view_fields import VIEW_CARRY
    from . import shards
    from .land_classes import possession_rights
    from .listings_update import locked_listings
    from .ca_signals import FOREIGN as CA_FOREIGN, signals
else:
    from view_fields import VIEW_CARRY
    import shards
    from land_classes import possession_rights
    from listings_update import locked_listings
    from ca_signals import FOREIGN as CA_FOREIGN, signals

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
CACHE = os.path.join(ROOT, "data", "pacific_tax_haven_cache.json")
ROBOTS_PRODUCT = "land-app"
UA = f"Mozilla/5.0 (compatible; {ROBOTS_PRODUCT} research; +https://horizon88.github.io/land-app)"
TIMEOUT, RETRIES, MIN_GAP, REFRESH_DAYS, MAX_NEW, KEEP_SHARE = 30, 2, 1.5, 14, 60, 0.5
MIN_SHARE_WITH_REJECTIONS = 0.8
# USD per unit, mid-market mid-December 2026 (VUV ~120/USD, FJD ~2.3/USD), rounded.
FX = {"USD": 1.0, "VUV": 1 / 120, "FJD": 0.43, "AUD": 0.64, "NZD": 0.57, "EUR": 1.08}
CARRY = VIEW_CARRY + ("v", "price_drops", "total_drop_pct", "distress", "distress_breakdown", "code", "warn",
                      "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = {
    "Costa Rica": CA_FOREIGN["Costa Rica"],
    "Panama": ("Panama: territorial tax - foreign-source income untaxed; no tax on foreign dividends/interest. "
               "Foreigners can hold titled freehold in their own name or via a company; restrictions within 10 km "
               "of borders and on some islands; many beach/island plots are ROP rights-of-possession, not titled - "
               "insist on titled land. Transfer tax 2%, annual property tax with primary-home exemption up to USD 120k."),
    "Nicaragua": ("Nicaragua: foreigners can own titled freehold (restriction within 5 km of borders/ coast zone "
                  "rules - first 50 m from high tide is public). Mostly territorial tax for foreign-source income; "
                  "transfer taxes ~1-4%. Title quality and political/expropriation risk are material - title "
                  "insurance and registry search essential."),
    "Vanuatu": ("Vanuatu: no personal income tax, no capital gains, inheritance or wealth tax. No freehold for "
                "non-citizens - land is held on registered leases of up to 75 years (renewable), widely used by "
                "foreigners; FIPA approval for some investments. Stamp duty ~7% on lease transfers."),
    "Fiji": ("Fiji: worldwide tax for residents (not a tax haven) but no CGT on most private residences after "
             "holding; ~90% of land is iTaukei native lease (up to 99 years). Foreigners may buy freehold outside "
             "urban residential areas subject to approval; urban freehold land must be built on within 2 years."),
}
# Same scale as the other merges (realtor_pacific_scrape.py uses -20 for Fiji and Vanuatu leases).
FRICTION = {"Costa Rica": 0, "Panama": 0, "Nicaragua": -10, "Vanuatu": -20, "Fiji": -20}
# Lat/lon bounds used to reject a bad map pin (Fiji crosses the antimeridian).
BOX = {"Costa Rica": (8, 11.5, -86.2, -82.4), "Panama": (7.0, 9.7, -83.1, -77.1), "Nicaragua": (10.7, 15.1, -87.7, -82.6),
       "Vanuatu": (-20.3, -13.0, 166.5, 170.3), "Fiji": (-21.1, -12.4, 176.0, -178.0)}
PA_CARIBBEAN, NI_CARIBBEAN = {"bocas del toro", "colon", "guna yala", "kuna yala"}, \
    {"raccn", "raccs", "costa caribe norte", "costa caribe sur", "atlantico norte", "atlantico sur", "rio san juan",
     "zelaya", "corn island", "bluefields", "puerto cabezas", "bilwi", "san juan de nicaragua"}
NI_PACIFIC = {"rivas", "managua", "granada", "leon", "chinandega", "carazo", "masaya", "san juan del sur", "tola"}
# Provinces / departments, for the structured region field (Panama: Caribbean provinces, else Pacific).
PA_PROVINCES = {"bocas del toro", "chiriqui", "cocle", "colon", "darien", "herrera", "los santos", "panama",
                "panama oeste", "veraguas", "guna yala", "kuna yala"}
NI_DEPARTMENTS = {**dict.fromkeys(("rivas", "managua", "granada", "leon", "chinandega", "carazo", "masaya"), "Pacific"),
                  **dict.fromkeys(("raccn", "raccs", "costa caribe norte", "costa caribe sur", "atlantico norte",
                                   "atlantico sur", "rio san juan", "zelaya"), "Caribbean"),
                  **dict.fromkeys(("boaco", "chontales", "esteli", "jinotega", "madriz", "matagalpa",
                                   "nueva segovia"), "Interior")}

# Approximate centres (lat, lon) for towns, suburbs and provinces, most specific first when matched.
TOWNS = {
    "Costa Rica": {
        "ojochal": (9.086, -83.649), "uvita": (9.165, -83.738), "dominical": (9.254, -83.863),
        "dominicalito": (9.223, -83.834), "platanillo": (9.282, -83.823), "quepos": (9.431, -84.162),
        "manuel antonio": (9.401, -84.156), "portalon": (9.352, -83.969), "sierpe": (8.865, -83.473),
        "puerto jimenez": (8.538, -83.305), "san isidro": (9.373, -83.703), "tinamastes": (9.295, -83.769),
        "coronado": (9.052, -83.611), "palmar norte": (8.963, -83.469),
    },
    "Panama": {
        "alto boquete": (8.735, -82.435), "bajo boquete": (8.781, -82.433), "volcancito": (8.797, -82.449),
        "jaramillo": (8.800, -82.420), "los naranjos": (8.832, -82.433), "valle escondido": (8.775, -82.445),
        "palmira": (8.737, -82.333), "caldera": (8.651, -82.383), "potrerillos": (8.672, -82.483),
        "boquete": (8.780, -82.441), "cerro punta": (8.850, -82.572), "bambito": (8.817, -82.617),
        "volcan": (8.771, -82.638), "dolega": (8.567, -82.417), "cochea": (8.533, -82.390),
        "san pablo viejo": (8.462, -82.486), "boqueron": (8.500, -82.567), "bugaba": (8.483, -82.617),
        "la concepcion": (8.514, -82.622), "gualaca": (8.530, -82.300), "alanje": (8.400, -82.550),
        "david": (8.427, -82.431), "boca chica": (8.223, -82.213), "horconcitos": (8.317, -82.150),
        "las lajas": (8.170, -81.860), "san felix": (8.290, -81.870), "remedios": (8.230, -81.830),
        "puerto armuelles": (8.284, -82.862), "paso canoas": (8.533, -82.833),
        "coronado": (8.532, -79.900), "san carlos": (8.484, -79.950), "gorgona": (8.549, -79.874),
        "punta chame": (8.652, -79.700), "chame": (8.578, -79.885), "el valle": (8.600, -80.130),
        "rio hato": (8.383, -80.167), "farallon": (8.358, -80.143), "santa clara": (8.373, -80.110),
        "anton": (8.400, -80.267), "penonome": (8.517, -80.357), "pedasi": (7.531, -80.026),
        "playa venao": (7.433, -80.192), "cambutal": (7.270, -80.484), "tonosi": (7.403, -80.442),
        "las tablas": (7.765, -80.274), "chitre": (7.961, -80.430), "santa catalina": (7.632, -81.257),
        "torio": (7.530, -81.080), "mariato": (7.650, -80.890), "santiago": (8.100, -80.983),
        "bocas del toro": (9.340, -82.242), "isla colon": (9.380, -82.270), "portobelo": (9.550, -79.650),
        "panama city": (8.983, -79.517), "ciudad de panama": (8.983, -79.517),
        # provinces
        "chiriqui": (8.450, -82.350), "veraguas": (8.100, -81.100), "los santos": (7.600, -80.350),
        "herrera": (7.850, -80.700), "cocle": (8.450, -80.400), "panama oeste": (8.750, -79.850),
        "colon": (9.250, -79.900), "darien": (8.200, -77.800), "panama": (9.000, -79.500),
    },
    "Nicaragua": {
        "san juan del sur": (11.253, -85.870), "tola": (11.439, -85.939), "popoyo": (11.470, -86.100),
        "altagracia": (11.566, -85.578), "moyogalpa": (11.541, -85.697), "ometepe": (11.500, -85.580),
        "rivas": (11.437, -85.826), "granada": (11.930, -85.956), "masaya": (11.975, -86.094),
        "jinotepe": (11.850, -86.200), "carazo": (11.800, -86.250), "managua": (12.136, -86.251),
        "leon": (12.435, -86.879), "las penitas": (12.358, -87.020), "chinandega": (12.629, -87.131),
        "matagalpa": (12.925, -85.917), "esteli": (13.092, -86.354), "jinotega": (13.091, -86.000),
        "corn island": (12.169, -83.044), "bluefields": (12.014, -83.764),
    },
    "Vanuatu": {
        "second lagoon": (-17.756, 168.334), "first lagoon": (-17.750, 168.322), "erakor": (-17.765, 168.335),
        "elluk": (-17.735, 168.335), "bellevue": (-17.745, 168.325), "tassiriki": (-17.722, 168.318),
        "malapoa": (-17.725, 168.300), "nambatri": (-17.735, 168.311), "tebakor": (-17.738, 168.325),
        "colardeau": (-17.727, 168.302), "seaside": (-17.733, 168.310), "paray": (-17.733, 168.318),
        "paradise point": (-17.770, 168.300), "eratap": (-17.790, 168.370), "dream cove": (-17.700, 168.260),
        "narpow": (-17.775, 168.305), "pango": (-17.776, 168.290), "bukura": (-17.787, 168.345),
        "teouma": (-17.790, 168.400), "klems hill": (-17.700, 168.280), "mele": (-17.690, 168.270),
        "rentapao": (-17.730, 168.450), "white sands": (-17.790, 168.470), "whitesands": (-17.790, 168.470),
        "eton": (-17.750, 168.530), "havannah": (-17.560, 168.270), "undine bay": (-17.530, 168.350),
        "moso": (-17.530, 168.250), "lelepa": (-17.600, 168.210), "port vila": (-17.734, 168.322),
        "santo": (-15.512, 167.177), "luganville": (-15.512, 167.177), "tanna": (-19.520, 169.350),
        "efate": (-17.680, 168.380),
    },
    "Fiji": {
        "denarau": (-17.770, 177.380), "fantasy": (-17.785, 177.445), "wailoaloa": (-17.770, 177.410),
        "namaka": (-17.775, 177.440), "nadi": (-17.800, 177.420), "cuvu": (-18.170, 177.570),
        "korotogo": (-18.170, 177.530), "momi": (-17.910, 177.270), "lautoka": (-17.617, 177.450),
        "savusavu": (-16.780, 179.330), "labasa": (-16.430, 179.380), "taveuni": (-16.850, -179.970),
        "pacific harbour": (-18.240, 178.060), "navua": (-18.220, 178.170), "sigatoka": (-18.140, 177.510),
        "coral coast": (-18.200, 177.700), "suva": (-18.141, 178.441), "nausori": (-18.030, 178.530),
        "rakiraki": (-17.400, 178.080), "ba": (-17.530, 177.670), "koro": (-17.300, 179.400),
        "kadavu": (-19.050, 178.200), "ovalau": (-17.680, 178.800), "levuka": (-17.680, 178.840), "vanua levu": (-16.600, 179.200),
        "viti levu": (-17.800, 178.000),
    },
}

def log(*a): print(*a, file=sys.stderr)

def norm(s):
    s = unicodedata.normalize("NFKD", html.unescape(s or "")).encode("ascii", "ignore").decode()
    return " ".join(s.lower().replace("-", " ").split())

def text(node): return " ".join(node.stripped_strings) if node else ""


class ListingHistory:
    """Keep URL identity checks separate from the history of retired URLs."""

    def __init__(self, path, country, rb, cache, key, stored_ref=None):
        store = shards.store_for(path)
        rows = store.load([country]) if store else shards.read_json(path, default=[])
        self.saved, self.ids, self.urls = {}, {}, []
        # Snapshot the last verified sale by ID before a direct miss or index
        # omission can replace or prune the detail, including redirect aliases.
        active = {}
        for entry in cache[key].values():
            ref = entry.get("c", {}).get("id")
            if ref and "at" in entry:
                ref = str(ref)
                active[ref] = max(active.get(ref, ("", 0)), alias_time(entry))
        for row in rows:
            url = row.get("u")
            if not url or (row.get("rb") or "").split("+")[0] != rb:
                continue
            self.urls.append(url)
            ref = row.get("source_id")
            if stored_ref:
                ref = stored_ref(url, ref)
            if ref:
                ref = str(ref)
                self.ids[url] = ref
                self.saved[url] = {k: row[k] for k in ("r", "first_seen") if k in row}
                if ref in active:
                    self.saved[url]["active_at"] = active[ref]
        # Keep unresolved IDs outside the page cache, which can be pruned or
        # overwritten by a different occupant. Migrate old URL-bound backups first.
        self.retired = cache.setdefault("_history", {}).setdefault(key, {})
        for entry in cache[key].values():
            old = entry.pop("history", None)
            if old and old.get("source_id"):
                self.retired.setdefault(str(old["source_id"]), {k: old[k] for k in ("r", "first_seen") if k in old})
        # The cache is saved before publication. Only a row read back from the
        # shard proves recovery succeeded and supersedes the backup.
        for ref in self.ids.values():
            self.retired.pop(ref, None)

    def reconcile(self, missing, withdrawn, *, listed=None):
        """A missing URL retires the page. Only a verified withdrawal retires the ID."""
        for url, ref in self.ids.items():
            if url in missing or (listed is not None and url not in listed):
                self.retired[ref] = self.saved[url]
        for ref, since in withdrawn.items():
            # A repeated Sold page can be the only surviving alias. Compare its
            # original date with the sale even after the active URL disappeared.
            # GHG reports current withdrawals without alias timestamps.
            active = self.retired.get(ref, {}).get("active_at")
            if since is None or not active or since >= tuple(active):
                self.retired.pop(ref, None)
        return {ref: {k: v for k, v in saved.items() if k in ("r", "first_seen")}
                for ref, saved in self.retired.items()}


def alias_time(entry):
    """Repeated checks of an unchanged withdrawal don't make it newer than a relisting."""
    return tuple(entry.get("withdrawn_since", (entry.get("at", ""), entry.get("verified_ns", 0))))


def withdrawal_evidence(entry, url_ref=None):
    """Carry a verified withdrawal across a URL miss without making the miss an ID-wide removal."""
    ref = entry.get("superseded_ref") or entry.get("source_id") or url_ref
    # The first withdrawal has only its own verification time. Later checks
    # and missing pages must keep that original time, never the retry time.
    if ref and ("withdrawn_since" in entry or entry.get("why") in ("not for sale", "commercial", "other country")):
        return {"superseded_ref": str(ref), "withdrawn_since": alias_time(entry)}
    return {}


def detail_matches(soup, url, ref, expected, final_url=None):
    """A known ID can confirm a changed slug. A conflicting ID always overrides a matching URL."""
    known = {str(v) for v in expected if v}
    if known and known != {str(ref)}:
        return False
    requested = urlparse(url)
    # A redirect is evidence even if the destination omits all canonical tags.
    targets = []
    if final_url and final_url != url:
        if not known:
            return False
        targets.append(final_url)
    for tag in soup.select('link[rel~="canonical" i][href], meta[property="og:url" i][content]'):
        targets.append(urljoin(final_url or url, (tag.get("href") or tag.get("content") or "").strip()))
    for link in targets:
        target = urlparse(link)
        if target.netloc != requested.netloc:
            return False
        old, new = requested.path.rstrip("/"), target.path.rstrip("/")
        if old != new and (not known or old.rpartition("/")[0] != new.rpartition("/")[0]):
            return False
    return True

# An explicit phone label allows arbitrary groupings (7–15 digits). Keep
# unlabeled patterns narrow so bare property IDs, prices and years survive.
# Allow short contact instructions, but don't scan past an ID or price label.
PROPERTY_FIELD = r"(?:id|ref|reference|price|priced|usd|rs|mur|vuv)\b"
CONTACT_WORD = rf"(?!{PROPERTY_FIELD})[^\W\d_]+(?:['’\-][^\W\d_]+)*"
CONTACT_SEP = r"[\s:#,;|/\u2010-\u2015\u2212-]+"
PHONE_PREFIX = (r"\b(?:call|whatsapp|phone|tel(?:ephone)?|mobile|cell|contact)\b"
                r"(?:\s+(?:number|no)\b)?[\s:#.\u2010-\u2015-]*")
PHONE_LABEL = (rf"{PHONE_PREFIX}(?:(?:{CONTACT_WORD}\s+){{0,4}}(?:on|at)\b[\s:,-]+|"
               r"(?:(?:me|us|our|the|sales|team|agent|office|directly|today|now|anytime)\b[\s:,-]+){0,4})")
TITLE_EMAIL = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
# Match periods inside honorifics and initials before blurb() splits sentences.
# Initials can run directly into a surname. Keep ordinary word-final stops intact.
OWNER_DETAIL = r"(?:contact(?:\s+name)?|name|phone(?:\s+number)?|mobile|tel(?:ephone)?|e-?mail)\b"
OWNER_INSTRUCTION = rf"(?:{PHONE_PREFIX}|\be-?mail{CONTACT_SEP})"
PUBLIC_OWNER = r"the (?:crown|state|(?:local |national )?(?:government|council)|municipality|city|public|same family)\b"
TITLE_OWNER_ROLE = r"\b(?:the\s+)?(?:registered\s+)?(?:owner|proprietor)(?:s|['’]s)?\b(?:\(s\))?"
OWNER_PREFIX = (rf"{OWNER_INSTRUCTION}?(?:{TITLE_OWNER_ROLE}|\bowned\s+by\b(?!\s+{PUBLIC_OWNER}))"
                rf"(?:(?:\s+|\s*/\s*){OWNER_DETAIL}(?:\s*(?:and|[&/])\s*{OWNER_DETAIL})*)?")
NAME_ABBREVIATION = r"(?:mr|mrs|ms|mx|dr|prof|rev|hon|[^\W\d_])\."
# Leave the next contact intact for OWNER_VALUES, even after a long name.
OWNER_WORD = rf"(?!listing\b|{PHONE_PREFIX}|{TITLE_EMAIL})(?:(?:{NAME_ABBREVIATION})+(?:{CONTACT_WORD})?|{CONTACT_WORD})"
TITLE_OWNER_LABEL = rf"{OWNER_PREFIX}{CONTACT_SEP}(?:{OWNER_WORD}{CONTACT_SEP}){{0,4}}"
OWNER_NAME_JOIN = r"(?:,?\s+|\s*[&/+]\s*)"
OWNER_NAMES = rf"(?!(?:asking|about|for)\b){OWNER_WORD}(?:{OWNER_NAME_JOIN}{OWNER_WORD})*"
# Predicates can introduce a name without punctuation. Keep ordinary sale terms.
OWNER_PREDICATE = (r"\s+(?:is|are)(?:\s*:\s*|\s+)(?!(?:offering|selling|willing|open|available|seeking|looking|"
                   r"accepting|financing|motivated|ready|negotiable)\b)")
TITLE_OWNER_FIELD = rf"{OWNER_PREFIX}(?:(?<=by)\s+|{OWNER_PREDICATE}|\s*[:,\u2010-\u2015\u2212]\s*|\s+-\s+){OWNER_NAMES}"
# A contact instruction identifies the person even without a colon or commas.
OWNER_DIRECT = rf"{OWNER_INSTRUCTION}{TITLE_OWNER_ROLE}\s+{OWNER_NAMES}"
# Anchor a trailing role to a contact instruction so a title before the name survives.
OWNER_AFTER_NAME = (rf"{OWNER_INSTRUCTION}{OWNER_NAMES}\s*(?:\(\s*{TITLE_OWNER_ROLE}\s*\)|[,\u2010-\u2015-]\s*{TITLE_OWNER_ROLE})"
                    r"(?:,?\s+for\s+(?:(?:a|more)\s+)?(?:viewing|details|information)\b)?")
# A dot between digits is a separator. A full stop before a space ends the sentence.
PHONE_NUMBER = r"\(?\d(?:[\s()\u2010-\u2015-]*\.?\d){6,14}\b"
CONTACT_JOIN = r"\s*(?:or|and|[/,&;|])\s*"
PHONE_LIST = rf"{PHONE_NUMBER}(?:{CONTACT_JOIN}(?:\+\s*)?{PHONE_NUMBER})*"
OWNER_VALUE = rf"(?:\(?{TITLE_EMAIL}\)?|(?:{PHONE_PREFIX})?(?:\+\s*)?{PHONE_NUMBER})"
OWNER_VALUES = rf"{OWNER_VALUE}(?:{CONTACT_JOIN}{OWNER_VALUE})*"
# Joint owners may share a number, including one given before the last name.
OWNER_CONTACT = (rf"(?:{TITLE_OWNER_LABEL}|{TITLE_OWNER_FIELD}{CONTACT_SEP}){OWNER_VALUES}"
                 rf"(?:{CONTACT_JOIN}{OWNER_NAMES}{CONTACT_SEP}{OWNER_VALUES})*"
                 rf"(?:{CONTACT_JOIN}{OWNER_NAMES})?")
TITLE_CONTACT = re.compile(
    rf"{OWNER_CONTACT}|{TITLE_OWNER_FIELD}|{OWNER_DIRECT}|{OWNER_AFTER_NAME}|"
    rf"(?:{PHONE_LABEL}(?:\+\s*)?|\+\s*){PHONE_LIST}|"
    rf"(?:\b(?:contact|e-?mail)\b[\s:.-]*)?{TITLE_EMAIL}|"
    r"\(\s*\d{2,4}\s*\)[\s.-]*\d{3,4}[\s.-]*\d{4}\b|"
    r"\b(?:\d{3}|\d)[\s.-]\d{3}[\s.-]\d{4}\b|"
    r"\b(?!(?:19|20)\d\d[.-](?:19|20)\d\d\b)\d{3,4}[.-]\d{4}\b", re.I)


def redact_title(value):
    """Remove just the contact from a heading or place, preserving the listing name."""
    if not value:
        return value
    cleaned, count = TITLE_CONTACT.subn(" ", " ".join(html.unescape(value).split()))
    if not count:
        return value
    return " ".join(cleaned.removesuffix(" .").split()).strip(" |,:;–—-")


# Emails, international numbers (+000 000 0000) and local ones (0000-0000), but not year ranges.
DASHES = re.compile(r"[\u00ad\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
HONORIFIC = r"(?:mr|mrs|ms|dr|prof|sr|jr)\."
# Older copy may include spaces inserted around inline @ signs and domain dots.
EMAIL = r"[\w.+-]+\s*@\s*[\w-]+\s*\.\s*[\w-]+(?:\.[\w-]+)*"
REGIONAL_PREFIX = r"(?:\+?1[\s./-]*)?(?:\((?:441|246)\)|441|246)[\s./-]*"
# Count seven digits regardless of grouping only after a region or contact
# cue. A date following a cue ("call by 12/3/2026") isn't a phone number.
CONTACT_DATE = r"(?:(?:\d{1,2}[/.-]){2}(?:19|20)\d\d|(?:19|20)\d\d(?:[/.-]\d{1,2}){2})\b"
LOCAL_NUMBER = r"\(?\s*\d(?:\)?[\s./-]*\d){6}"
PHONE_CUE = (r"(?:\b(?:call|text|sms|whatsapp|phone|tel(?:ephone)?|cell|mobile|contact|agent)\b|"
             r"[📞☎📱]\ufe0f?)[\s:.-]*(?:\(\s*(?:mobile|cell|home|office|work|whatsapp)\s*\)[\s:.-]*)?")
# Explicit prices take precedence over the bare seven-digit phone pattern.
CURRENCY = r"(?:[$€£]|\b(?:USD|BMD|BBD|BDS|FJD|VUV|VT|AUD|NZD|EUR|GBP|CAD)\b)"
SEVEN_DIGIT_PRICE = re.compile(rf"{CURRENCY}\s*\d{{7}}\b|\b\d{{7}}\s*{CURRENCY}(?!\s*\d)", re.I)
# Keep initials and honorifics with a labelled owner or contact.
NAME_WORD = rf"(?:{HONORIFIC}|(?:[^\W\d_]\.)+|[^\W\d_]+)"
CONTACT_ROLE = r"contact(?:[ -]persons?)?"
CO_ROLE = rf"(?:agent|broker|seller|{CONTACT_ROLE})"
OWNER_ROLE = (r"(?:registered )?(?:property |(?:home|land)[ -]?)?(?:owner|proprietor)(?:s|\(s\))?(?:['’]s?)?"
              rf"(?:\s*(?:/|&|and\b)\s*{CO_ROLE})?")
OWNER_FIELD = rf"{OWNER_ROLE}(?: {CONTACT_ROLE})?(?:(?: full)? names?| details)?"
# Older blurbs flattened adjacent label/value nodes to a single space.
FLAT_OWNER = (rf"{OWNER_FIELD}\s+(?!(?:asking|about|for|financing|finance|occupied|occupancy|is|are|will|can|has|offers?)\b)"
              rf"(?={NAME_WORD}\s+{NAME_WORD})")
# Dash separators can touch both words. Keep ordinary owner-occupied copy.
OWNER_DASH = r"\s*-(?!(?:occupied|occupancy|financed|financing|managed|built|operated)\b)"
# A flattened owner field can introduce sale terms or a listing reference.
# Exclude those values only from the name rule. Still scan the rest for contacts.
OWNER_TERMS = (rf"{OWNER_PREFIX}[\s:,-]+(?:is\s+|are\s+)?"
               rf"(?:(?:about|for|asking)\s+)?(?:(?:listing\s+)?{PROPERTY_FIELD}|offering\s+financing\b)")
OWNER_LABEL = (rf"\b(?!{OWNER_TERMS})(?:owned by\b|for sale by {OWNER_ROLE}(?=\s+{NAME_WORD})|"
               rf"{FLAT_OWNER}|{OWNER_FIELD}(?: directly)?"
               rf"(?:\s*[:,=(\[|]|{OWNER_DASH}|\s+(?:is|are)\b(?!\s+(?:willing|able|prepared|open)\s+to\b)))"
               rf"(?!\s+{PUBLIC_OWNER})")
# In "Name - Owner: phone" the role identifies the preceding name. In
# "Bay - Owner: Name" the name follows the label and Bay can be retained.
TRAILING_OWNER = re.compile(
    rf"(?:the )?{OWNER_ROLE}(?=\s*(?:of\b|at\b|[,.!?|]|/(?!\s*{CO_ROLE}\b)|:?$|(?:[:,/–—-]\s*)*"
    rf"(?:[(\[]\s*{PHONE_CUE}|(?:{PHONE_CUE})?(?:[+\d]|\(\s*\d|{EMAIL}|\[contact\]))))", re.I)
# Scan through initials in either label order, before splitting sentences.
OWNER = (rf"{OWNER_LABEL}\s*(?:{NAME_WORD}[\s'’-]+){{0,8}}|"
         rf"\b{NAME_WORD}(?:[\s'’-]+{NAME_WORD}){{0,7}}\s*"
         rf"(?:[(\[]\s*(?:the )?{OWNER_ROLE}\s*[)\]]|"
         rf"(?:[,|-]\s*|\b(?:is|are) ){TRAILING_OWNER.pattern})")
# Descriptions can contain both labelled contacts and unlabelled local numbers.
CONTACT = re.compile(rf"{TITLE_CONTACT.pattern}|{EMAIL}|{OWNER}|\[(?:phone|contact)\]|"
                     r"\+\s?\d[\d\s().-]{6,}\d|"
                     rf"(?:(?<!\d){REGIONAL_PREFIX}{LOCAL_NUMBER}|"
                     # Previously flattened phone links can lack both a cue and an area code.
                     r"(?<![\w$])(?:(?:\(\d{3}\)|\d{3})(?:[\s/.-]*\d{4}|\s\d{2}\s\d{2})|\d{2}\s\d{2}\s\d{3})|"
                     rf"{PHONE_CUE}"
                     r"(?:(?:number|no)\b[\s:.-]*)?"
                     # Names, roles and prepositions between the cue and a local number.
                     rf"(?:(?!{PROPERTY_FIELD}){NAME_WORD}[\s:'’,-]+){{0,8}}"
                     rf"(?:[#@]\s*)?(?!\s*{CONTACT_DATE})(?:{REGIONAL_PREFIX})?"
                     rf"(?:{LOCAL_NUMBER}|\(?\s*\d{{4}}\)?[\s.-]?\d{{4}})|"
                     r"\b(?!(?:19|20)\d\d[.-](?:19|20)\d\d\b)\d{4}[.-]\d{4})"
                     r"(?:\)?\s*(?:x|ext\.?)\s*\d+)?\b", re.I)
# Visible URLs can carry private query values just like image links. Drop
# the sentence before truncation, without relying on a list of token names.
PRIVATE_URL = r"(?:(?:https?:)?//|www\.)\S*[?#@]\S+|(?<!\S)\S+\?\S*=\S+"
BLURB_TOKEN = re.compile(rf"(?P<contact>{PRIVATE_URL}|{CONTACT.pattern})|\b(?:{HONORIFIC}|(?:tel|ext|no)\.)\s+|"
                         r"(?P<boundary>(?<=[.!?])\s+)", re.I)

def blurb(s, n=600):
    """Omit sentences carrying contact details or explicitly labelled owner names."""
    s = " ".join(html.unescape(s or "").split())
    # Consume whole contacts before considering sentence breaks inside
    # titles, phone labels and extensions. Keep the original punctuation.
    kept, start, private = [], 0, False
    # Mask prices only for the scan. Keep offsets and word characters so
    # nearby contacts (including numeric email addresses) are still found.
    scan = SEVEN_DIGIT_PRICE.sub(lambda m: "x" * len(m[0]), DASHES.sub("-", s))
    for match in BLURB_TOKEN.finditer(scan):
        if match.lastgroup == "contact":
            private = True
        elif match.lastgroup == "boundary":
            if not private:
                kept.append(s[start:match.start()])
            start, private = match.end(), False
    if not private:
        kept.append(s[start:])
    return " ".join(kept)[:n]

# Only forward simple public resize, quality and version parameters. Media
# providers use many different names for signatures and access tokens.
PUBLIC_IMAGE_PARAM = re.compile(r"(?:w|h|width|height|q|quality|v)=[0-9]+", re.I)
# Cloudinary delivery types and signatures can occur on custom CDN domains.
PRIVATE_IMAGE_PATH = re.compile(r"/(?:(?:image|video|raw)/(?:authenticated|private)|s--[^/]+--)/", re.I)


def public_images(urls):
    """Omit private URLs entirely. Removing a signature can leave an unusable image."""
    images = []
    for url in urls or ():
        if not isinstance(url, str):
            continue
        try:
            parts = urlparse(html.unescape(url))
        except ValueError:
            continue
        if parts.username is not None or parts.fragment:
            continue
        if PRIVATE_IMAGE_PATH.search(urllib.parse.unquote(parts.path)):
            continue
        if parts.query and not all(PUBLIC_IMAGE_PARAM.fullmatch(p) for p in parts.query.split("&")):
            continue
        images.append(url)
    return images


def redact_cached_contacts(cache, *, before_redact=None):
    """Scrub all persisted candidates, including older entries outside this crawl's budget."""
    for key, pages in cache.items():
        if key.startswith("_"):
            continue
        for entry in pages.values():
            candidate = entry.get("c")
            if not candidate:
                continue
            if candidate.get("imgs"):
                candidate["imgs"] = public_images(candidate["imgs"])
            desc = candidate.get("desc")
            if desc and (cleaned := blurb(desc, n=None)) != " ".join(html.unescape(desc).split()):
                if before_redact:
                    before_redact(candidate)
                candidate["desc"] = cleaned
            for field in ("title", "town", "region", "kind", "status"):
                if candidate.get(field):
                    candidate[field] = redact_title(candidate[field])
            if candidate.get("places"):
                candidate["places"] = [redact_title(place) for place in candidate["places"]]


# ---------------------------------------------------------------- parsing helpers
NOT_IN_WORD = r"(?<![a-z])"     # codes can follow the number without a space: '$333,000FJD'
CURRENCIES = ((rf"FJ\$|{NOT_IN_WORD}FJD\b", "FJD"), (rf"{NOT_IN_WORD}VUV\b|{NOT_IN_WORD}VT\b|\bvatu\b", "VUV"), (rf"{NOT_IN_WORD}AUD\b|A\$", "AUD"),
              (rf"{NOT_IN_WORD}NZD\b|NZ\$", "NZD"), (rf"{NOT_IN_WORD}EUR\b|€", "EUR"), (rf"{NOT_IN_WORD}USD\b|US\$", "USD"), (r"\$", None))

AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(million|mil|m|k)(?![a-z\d²]))?", re.I)

def parse_price(s, dollar="USD"):
    """'$711,000' / 'Offers above VUV 27,000,000' / '$375,000 FJD' / 'FJ$1.2m' -> (amount, currency) or None.
    A bare "$" is the site's own dollar (USD in Panama / Nicaragua, FJD on a Fiji site); dollar=None rejects it.
    The currency is the one written right before or after the amount, so 'AUD 175,000 (14,000,000 VUV)' is
    AUD 175,000; when no amount has one next to it, the first amount in the string's only currency."""
    s = " ".join(html.unescape(s or "").replace("\xa0", " ").split())
    def value(m, cur):
        n = float(m[1].replace(",", "")) * {"million": 1e6, "mil": 1e6, "m": 1e6, "k": 1e3}.get((m[2] or "").lower(), 1)
        return (n, cur) if n > 0 else None
    amounts = list(AMOUNT.finditer(s))
    for m in amounts:
        before, after = s[:m.start()], s[m.end():]
        cur = next((c or dollar for pat, c in CURRENCIES
                    if re.search(rf"(?:{pat})[\s:=]*(?:\$\s*)?$", before, re.I) or re.match(rf"\s*(?:{pat})", after, re.I)),
                   None)
        if cur: return value(m, cur)
    named = {c for pat, c in CURRENCIES if c and re.search(pat, s, re.I)}
    cur = named.pop() if len(named) == 1 else dollar if not named and "$" in s else None
    return value(amounts[0], cur) if amounts and cur else None

def to_usd(price): return int(round(price[0] * FX[price[1]]))

UNITS = [(r"sq\.?\s*f(?:ee)?t\.?|ft²|ft2|square\s+f(?:ee|oo)t", 0.09290304),
         (r"sq\.?\s*vr?s?\.?|varas?(?:\s+cuadradas?)?|v²", 0.698737),
         (r"m²|m2\b|m\s*2\b|sqm\b|sq\.?\s*m(?:t|tr|eters?|etres?)?\b\.?|square\s+met(?:er|re)s?|metros?(?:\s+cuadrados?)?", 1),
         (r"hectares?\b|ha\b", 10000), (r"acres?\b|ac\b", 4046.86), (r"manzanas?\b|mz\b", 7025.6)]
AREA = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:" + "|".join(f"({u})" for u, _ in UNITS) + ")", re.I)

def area_m2(s, *, prefer_m2=False):
    """Convert the first area, checking dual-unit PanamaRE fields before using explicit m²."""
    n = exact = converted = None
    for m in AREA.finditer(html.unescape(s or "").replace("\xa0", " ")):
        factor = next(f for g, (_, f) in zip(m.groups()[1:], UNITS) if g)
        value = float(m[1].replace(",", "")) * factor
        if n is None:
            n = value
        if not prefer_m2:
            break
        if factor == 1:
            # A preceding conversion can disambiguate a secondary "4.900 m²".
            # Never reinterpret a leading decimal to force agreement.
            if converted is not None and re.fullmatch(r"\d{1,3}\.\d{3}", m[1]):
                dotted = float(m[1].replace(".", ""))
                if math.isclose(dotted, converted, rel_tol=.25):
                    value = dotted
            exact = value
        else:
            converted = value
        if exact is not None and converted is not None:
            if not math.isclose(exact, converted, rel_tol=.25):
                return None
            n = exact
            break
    if n is None: return None
    return round(n, 1) if n < 100 else int(round(n))

PRICE_ON_REQUEST = re.compile(r"(?:price\s+)?(?:on|upon)\s+(?:request|application)|POA|[ie]nquire\s+within", re.I)
RENT_FREQUENCY = r"(?:monthly|weekly|nightly|daily|yearly|annual(?:ly)?)"
RENT_UNIT = re.compile(r"(?:(?:(?:^|\s+)per\s+|\s*/\s*)(?:month|week|night|day|year|annum)|"
                       rf"(?:^|\s+){RENT_FREQUENCY})$", re.I)
NOT_FOR_SALE = re.compile(r"\b(sold|under contract|for rent|rent|rents|rentals?|rented|leased|for lease|"
                          r"alquiler|alquila|per month|monthly)\b|/\s*month", re.I)
# Titles are looser ("house for sale with vacation rentals"), so only the explicit phrases count there.
NOT_FOR_SALE_TITLE = re.compile(r"\b(sold|under contract|under offer|not for sale|withdrawn|to let|"
                                r"sale pending|sale agreed|deposit taken|let agreed|"
                                r"reserved (?:(?:solely|exclusively|only) )?for "
                                r"(?:(?:a|an|the|one|our) )?(?:\w+ )?(?:buyer|investor|client|purchaser)|"
                                r"for rent|for lease|alquiler|se alquila|per month)\b|"
                                r"/\s*month|^\W*rental\b", re.I)
# These describe what a buyer receives. Keep independent status markers in the same title.
SALE_TERMS = re.compile(r"\bsold\s+(?:as[\s-]+is|(?:(?:fully|partly|partially)\s+)?(?:un)?furnished)\b", re.I)
STATUS_SEPARATOR = r"[\s_\u2010-\u2015\u2212-]+"
UNAVAILABLE = r"(?:unavailable|not available|no longer available)(?: for sale| for purchase| to buy| to purchase)?"
TITLE_UNAVAILABLE = rf"(?:(?:(?:this|the) )?property is )?{UNAVAILABLE}"
# Check standalone labels before normalizing away delimiters. Keep descriptive
# phrases like "reserved parking" and "leased solar panels".
TITLE_LABEL = re.compile(r"(?:^|[(\[:|\u2010-\u2015\u2212-])\s*(?:sold|leased|pending|reserved|rented|"
                         rf"off{STATUS_SEPARATOR}market|{TITLE_UNAVAILABLE.replace(' ', STATUS_SEPARATOR)}"
                         rf"(?!{STATUS_SEPARATOR}(?:to|for)\b))"
                         r"[.!]*\s*(?:$|[)\]:|\u2010-\u2015\u2212-])", re.I)


# Strip buyer eligibility before checking standalone title labels. Match the
# same separators as status_text without losing the delimiters around "Sold".
# Remove only the status phrase, leaving any other withdrawal in the same
# field visible. "Not for sale to ..." qualifies the audience. For "Reserved
# for", require a group so a named or individually identified buyer still counts.
# Qualifiers can be hyphenated ("first-time buyers"). Don't read past
# an individual reservation into a separate eligibility label.
BUYER_GROUP = (r"(?:non )?(?:(?:(?!(?:buyer|investor|purchaser|client)\b)[a-z]+ ){0,3}(?:buyers|investors|purchasers)|"
               r"(?:foreign|overseas|international|local|mauritian|permanent) [a-z]+s|"
               r"(?:mauritian )?(?:passport|(?:id|identity) card) holders|"
               r"holders of|people with|foreigners|expatriates|locals|mauritians|citizens|nationals|residents)\b")
BUYER_RESTRICTION = re.compile(
    (r"\b(?:not for sale(?= to [a-z])|"
     rf"reserved (?:(?:exclusively|solely|only) )?for(?= {BUYER_GROUP}))").replace(" ", STATUS_SEPARATOR), re.I)


def status_text(label):
    """Normalize status separators while keeping price units like /month intact."""
    return re.sub(STATUS_SEPARATOR, " ", label or "").strip()


def without_buyer_restrictions(label):
    return BUYER_RESTRICTION.sub(" ", (label or "").replace("_", " "))


def for_sale(status=(), titles=()):
    """False for rentals and sold / under-contract listings. Status / type fields are matched broadly, titles
    only on explicit phrases; descriptions are never checked ('sold unfurnished' is fine there)."""
    return not (any(NOT_FOR_SALE.search(s or "") for s in status) or
                any(TITLE_LABEL.search(s) or NOT_FOR_SALE_TITLE.search(SALE_TERMS.sub(" ", status_text(s)))
                    for s in map(without_buyer_restrictions, titles)))


# Additional explicit status labels used by the St. Lucia and Mauritius portals.
GONE = re.compile(r"\b(sold|under offer|under contract|reserved|let agreed|sale agreed|sale pending|pending|"
                  r"deposit taken|off market|withdrawn|not for sale|leased|rented)\b", re.I)
# Availability must describe the property, not buyer eligibility ("Not available to foreigners").
STATUS_ONLY = re.compile(rf"\b(?:to let|inactive|expired)\b|\b{UNAVAILABLE}[.!]*$", re.I)

MIXED_USE = re.compile(r"\bmixed[\s_\u2010-\u2015\u2212-]*use\b", re.I)


def gone(status, titles=()):
    labels = [status_text(without_buyer_restrictions(s)) for s in status]
    return not for_sale(labels, titles) or any(GONE.search(s) or STATUS_ONLY.search(s) for s in labels)


COMMERCIAL = re.compile(r"commercial|office|retail|showroom|business|industrial|warehouse|medical|hotel|hostel|"
                        r"restaurant|\bshops?\b|bodega|\blocal\b|resort|motel", re.I)
# Titles mention shops and resorts nearby, so only these words mark a commercial listing there.
COMMERCIAL_TITLE = re.compile(r"\b(commercial|(?<!\bhome[\s_\u2010-\u2015-])office|retail|showroom|industrial|"
                              r"warehouse|hotel|hostel|motel|restaurant|business for sale)\b", re.I)
OFFICE_CONTACT = re.compile(r"\b(?:call|contact|phone|email|visit)\s+(?:(?:our|the)\s+)?(?:sales\s+)?office\b"
                            r"(?=\s*(?:$|[^\w\s]|\d|(?:for|to|on|at|today|now)\b))", re.I)
# Mask only the nearby venues. A separate use ("Hotel for sale near the
# beach", "near the restaurant - Office Building") still decides the listing.
# Try a short venue name before standalone "beach" (as in "Beach View Hotel").
# Never consume a separate commercial use as part of the name.
VENUE_WORD = rf"(?!(?:and|or|with|for)\b|{COMMERCIAL_TITLE.pattern})[^\W\d_]+(?:['’-][^\W\d_]+)*"
AMENITY = (r"(?:(?:a|an|the|local|popular|new|luxury)\s+)*"
           rf"(?:(?:{VENUE_WORD}\s+){{0,3}}?(?:hotel|hostel|motel|restaurant)s?|"
           r"beach(?:es)?|(?:shop|school|park|bank|supermarket|office|cafe|bar)s?)\b")
DISTANCE = r"\d+(?:[.,]\d+)?\s*(?:k?m|(?:kilo)?met(?:er|re)s?|miles?|mi|feet|ft|yards?)"
NEARBY = re.compile(r"\b(?:near(?:by)?|beside|opposite|across (?:the (?:street|road) )?from|close to|next to|adjacent to|"
                    rf"overlooking|views? (?:of|over|towards?)|{DISTANCE} (?:away )?(?:from|to)|"
                    r"(?:walking distance|short walk|minutes?|steps?) (?:to|from|of))\s+"
                    rf"{AMENITY}(?:(?:,\s*(?:and\s+)?|\s+(?:and|&|or)\s+){AMENITY})*"
                    rf"|\b{AMENITY}\s+nearby\b", re.I)


def commercial_title(title, keywords=COMMERCIAL_TITLE):
    """Check property use before owner redaction can consume an adjacent label."""
    # Ignore email addresses and office instructions, keeping a separate "Office Building".
    title = re.sub(TITLE_EMAIL, " ", title or "")
    return MIXED_USE.search(title) or keywords.search(NEARBY.sub(" ", OFFICE_CONTACT.sub(" ", title)))


KINDS = (("apartment", r"apartment|condo|penthouse|\bunits?\b|\bflat\b|studio|apartamento"),
         ("house", r"house|home|casa|cottage|chalet|bungalow|cabin|townhouse|duplex|residence"),
         ("villa", r"\bvillas?\b"),
         ("land", r"\bland|\blots?\b|plots?\b|acreage|vacant|rural|farms?\b|fincas?|terreno|hectares?|\bblock\b|"
                  r"horticulture|development site|island|estate lot|manzanas?"))

def classify(kind, title="", description=""):
    """(tp, t) or a skip reason. Only explicit commercial fields justify removal."""
    if COMMERCIAL.search(kind or "") or COMMERCIAL_TITLE.search(title or ""): return "commercial"
    if description and (COMMERCIAL.search(title) or COMMERCIAL_TITLE.search(description)): description = ""
    for s in (kind, title, description):
        for tp, pat in KINDS:
            if s and re.search(pat, s, re.I): return tp, tp
    return "unknown type"

def jsonld(soup, kind):
    for s in soup.select('script[type="application/ld+json"]'):
        try: j = json.loads(s.string or s.get_text(), strict=False)
        except ValueError: continue
        for g in (j if isinstance(j, list) else j.get("@graph", [j]) if isinstance(j, dict) else []):
            if isinstance(g, dict) and g.get("@type") == kind: return g
    return {}

def pin(soup, cf):
    """lat/lon from a Google Maps link or embed (q=lat,lon or @lat,lon), if it falls inside the country."""
    for a in soup.select('a[href*="google."], iframe[src*="google."]'):
        m = re.search(r"[?&]q=(-?\d+\.\d+),\s*(-?\d+\.\d+)|@(-?\d+\.\d+),(-?\d+\.\d+)", a.get("href") or a.get("src"))
        if m:
            lat, lon = float(m[1] or m[3]), float(m[2] or m[4])
            if in_box(cf, lat, lon): return lat, lon
    return None

def in_box(cf, lat, lon):
    la0, la1, lo0, lo1 = BOX[cf]
    return la0 <= lat <= la1 and ((lon >= lo0 or lon <= lo1) if lo0 > lo1 else lo0 <= lon <= lo1)

def locate(cf, *places):
    """TOWNS entry for the most specific place: strings in order, each split on commas, first part that
    names a town (dict order puts 'alto boquete' before 'boquete' and towns before provinces)
    -> (lat, lon, that part, TOWNS key)."""
    table = TOWNS[cf]
    for p in places:
        for part in (p or "").split(","):
            n = f" {norm(part)} "
            k = next((k for k in table if f" {k} " in n), None)
            if k: return (*table[k], part.strip(), k)
    return None

# Vanuatu province / Fiji division by TOWNS key (default when the key isn't listed).
DIVISION = {"Vanuatu": ({"santo": "Sanma", "luganville": "Sanma", "tanna": "Tafea"}, "Shefa"),
            "Fiji": ({k: "Northern" for k in ("savusavu", "labasa", "taveuni", "vanua levu")} |
                     {k: "Central" for k in ("suva", "nausori", "navua", "pacific harbour")} |
                     {k: "Eastern" for k in ("koro", "kadavu", "ovalau", "levuka")}, "Western")}

def words(s): return " " + re.sub(r"[^a-z0-9]+", " ", norm(s)).strip() + " "

def side(cf, region, *places):
    """Coast side from the province / department field when it names one, else from whole place names in the
    region and places ('Colonial house' isn't Colon)."""
    if cf not in ("Panama", "Nicaragua"): return None
    r = re.sub(r"^(?:provincia|province|departamento|department|region autonoma)(?: de la| de| of)? |"
               r" (?:province|department)$", "", words(region).strip())
    if cf == "Panama" and r in PA_PROVINCES: return "Caribbean" if r in PA_CARIBBEAN else "Pacific"
    if cf == "Nicaragua" and r in NI_DEPARTMENTS: return NI_DEPARTMENTS[r]
    n = "|".join(words(p) for p in (region, *places) if p)
    has = lambda keys: any(f" {k} " in n for k in keys)
    if cf == "Panama": return "Caribbean" if has(PA_CARIBBEAN) else "Pacific"
    if has(NI_CARIBBEAN): return "Caribbean"
    return "Pacific" if has(NI_PACIFIC) else "Interior"

def candidate(cf, **c):
    """Fill in coordinates (pin, else TOWNS) and the derived fields; None if it can't be placed or priced."""
    if not c.get("price") or c["price"][1] not in FX: return None
    hit = locate(cf, *c.get("places", ()))
    if c.get("lat") is None:
        if not hit: return None
        c["lat"], c["lon"] = hit[:2]
        c["approx"] = True
    if cf in DIVISION and not c.get("region") and hit:
        c["region"] = DIVISION[cf][0].get(hit[3], DIVISION[cf][1])
    c.setdefault("approx", False)
    c["usd"] = to_usd(c["price"])
    c["side"] = side(cf, c.get("region"), *c.get("places", ()))
    c.pop("places", None)
    if c["tp"] == "land" and c.get("beds"): c["tp"], c["t"] = "house", "land + house"
    return c

# ---------------------------------------------------------------- HTTP
def request_target(url):
    """Only log the origin and path, including after a redirect."""
    parts = urlsplit(url)
    return parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1], query="", fragment="").geturl()


class Blocked(Exception):
    def __init__(self, reason="", *, url=None, status=None):
        self.target = request_target(url) if url else None
        self.status = status
        super().__init__(f"{reason} on {self.target}" if self.target else reason)


class Disallowed(Blocked): pass     # robots.txt: skip that URL; during enumeration it skips the source

class _RequestDeadline(Exception):
    """Interrupt urllib3 without its OSError handling wrapping requests.Timeout as a protocol error."""
    response = None

class _CallerAlarm(BaseException):
    """Carry cancellation through HTTP error translation and retry handling."""

@contextmanager
def _defer_alarm():
    """Keep SIGALRM pending while exchanging the request and caller handlers."""
    mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, mask)

class RateLimited(Blocked):
    """A non-challenge 429. Hosts remain blocked unless a source handles it inside _get."""
    def __init__(self, url, response):
        super().__init__("HTTP 429", url=url, status=429)
        self.response = response

class CutShort(Exception):
    """Enumeration stopped before a genuine end of results: the URLs found so far are usable, but the list
    may be missing listings, so the run is partial and nothing is dropped for being absent from it."""
    def __init__(self, urls, why): super().__init__(why); self.urls = urls

# A challenge or block interstitial. Ordinary pages can load /cdn-cgi/challenge-platform scripts or carry a
# reCAPTCHA form, so neither counts on its own.
WEB_TARGET = r"(?:(?:this|the|that)\s+)?(?:requested\s+)?(?:(?:web\s*)?(?:page|site)|url|resource|server)"
WEB_DENIAL = (rf"access\s+to\s+{WEB_TARGET}\s+(?:has\s+been\s+|is\s+)?denied|"
              rf"you\s+(?:do\s+not|don['’]t)\s+have\s+permission\s+to\s+access\s+{WEB_TARGET}")
# Read the rest of the sentence before treating a bare denial as a block.
# The next chunk may say who is barred from the property.
BODY_DENIAL = (r"\baccess\s+(?:has\s+been\s+|is\s+)?denied\b"
               r"(?!\s+(?:to|for)\s+(?:non[-\s]?)?(?:residents?|owners?|tenants?|guests?|visitors?|the public)\b)")
VERIFICATION = (
    rf"\b(?:{WEB_DENIAL}|you(?:\s+have|['’]ve)\s+been\s+blocked|(?:re|h)?captcha\s+(?:is\s+)?required|"
    r"complete\s+the\s+challenge\s+to\s+continue|"
    r"human\s+verification|(?:verify(?:ing)?|confirm(?:ing)?|prov(?:e|ing))\s+(?:that\s+)?you(?:\s+are|['’]re)\s+"
    r"(?:(?:a\s+)?human|not\s+(?:a\s+)?(?:robot|bot))|complete\s+the\s+security\s+check|"
    r"(?:complete|solve|pass)\s+(?:(?:the|a|this)\s+)?(?:re|h)?captcha|"
    r"(?:checking|verifying)\s+your\s+browser)\b")
CHALLENGE_TITLE = re.compile(rf"just\s+a\s+moment|captcha|attention\s+required|access\s+denied|"
                             rf"\b403\s+forbidden\b|\bsecurity\s+check\b|{VERIFICATION}", re.I)
CHALLENGE_ID_PREFIX = re.compile(r"challenge-(?:form|running|error-text)", re.I)
# Quoted IDs can follow a script's dot or an adjacent attribute's closing quote.
# Keep the leading boundary for unquoted IDs.
CHALLENGE = re.compile(rf"cf[-_]chl|<title(?:\s[^<>]*)?>[^<]*(?:{CHALLENGE_TITLE.pattern})|"
                       r"attention required! \| cloudflare|"
                       rf"(?:id\s*=\s*[\"']|(?:^|\s)id\s*=\s*){CHALLENGE_ID_PREFIX.pattern}", re.I)
HEADING = re.compile(r"<(title|h[12])\b[^<>]*>(.*?)(?:</\1\s*>|$)", re.I | re.S)
HIDDEN_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", re.I)
VERIFICATION_TEXT = re.compile(VERIFICATION, re.I)
FULL_PAGE_PROMPT = re.compile(rf"{VERIFICATION}|{BODY_DENIAL}", re.I)
CONTACT_FORM = re.compile(r"contact|enquir|inquir|send[-_ ]?message", re.I)

def _contact_form(form):
    """Exempt embedded enquiry widgets, not a verification form on its own."""
    # CAPTCHA providers may themselves insert a response textarea.
    if (any(CONTACT_FORM.search(str(form.get(key, ""))) for key in ("id", "class", "action", "name"))
            or form.select_one('textarea[name*="message" i]')):
        return True
    # A verification page may ask for an email or phone itself. Require
    # listing or enquiry context for generic fields and CAPTCHA placeholders.
    heading = form.find_previous(["h1", "h2"])
    return bool(heading and re.search(r"\b(?:for sale|contact|enquir\w*|inquir\w*)\b", text(heading), re.I)
                and form.select_one('input[type="email" i], input[type="tel" i], .g-recaptcha, .h-captcha, .cf-turnstile'))

def _visible_prompt(markup, pattern):
    try:
        fragment = BeautifulSoup(markup, "html.parser")
    except ParserRejectedMarkup as exc:
        raise Blocked("Cannot check markup for a challenge") from exc
    for tag in fragment.find_all(True):
        if (tag.name in ("script", "style", "template") or tag.has_attr("hidden")
                or HIDDEN_STYLE.search(tag.get("style", ""))):
            tag.extract()
        elif tag.name == "br":
            tag.replace_with(" ")
    for form in fragment.find_all("form"):
        if _contact_form(form):
            form.extract()
        elif VERIFICATION_TEXT.search(form.get_text(" ")) or VERIFICATION_TEXT.search(form.get_text()):
            return True
    for heading in fragment.find_all(["h1", "h2"]):
        if CHALLENGE_TITLE.search(heading.get_text()) or CHALLENGE_TITLE.search(heading.get_text(" ")):
            return True
    return pattern.search(fragment.get_text()) or pattern.search(fragment.get_text(" "))

def _challenge_marker(body, *, from_start=True, complete=True):
    if CHALLENGE.search(body):
        return True
    if "&" in body:
        body = html.unescape(body)
        if CHALLENGE.search(body):
            return True
    # Inline tags can split words. Confirm heading hits in context so hidden
    # text and CAPTCHA headings inside enquiry forms don't stop a listing.
    prompt = FULL_PAGE_PROMPT if complete else VERIFICATION_TEXT
    for heading in HEADING.finditer(body):
        if "<" in heading[2]:
            if not _visible_prompt(heading[2], CHALLENGE_TITLE):
                continue
        elif not CHALLENGE_TITLE.search(heading[2]):
            continue
        if heading[1].lower() == "title":
            return True
        return bool(_visible_prompt(body, prompt))
    # A prompt can be ordinary paragraph text. A sliding window might have
    # lost the opening contact form, so check those only on the full pass.
    if from_start and re.search(r"\b(?:human|robot|bot|security|verify|confirm|prove|verification|browser|"
                                r"denied|permission|blocked|required(?=\s*[.!<]|$)|complete|solve|pass|(?:re|h)?captcha)\b", body, re.I):
        return bool(_visible_prompt(body, prompt))
    return False

def _has_challenge_body(body):
    if _challenge_marker(body):
        return True
    if "<" not in body:
        return False
    page = BeautifulSoup(body, "html.parser")
    for title in page.find_all("title"):
        if CHALLENGE_TITLE.search(" ".join(title.get_text().split())):
            return True
    return any(CHALLENGE_ID_PREFIX.match(tag["id"]) for tag in page.find_all(id=True))

def _header_block(response, *, inspect_429=False):
    # Requests joins repeated fields with commas.
    if any(value.strip().lower() == "challenge" for value in response.headers.get("CF-Mitigated", "").split(",")):
        return f"challenge page (HTTP {response.status_code})"
    if response.status_code in (401, 403) or (response.status_code == 429 and not inspect_429):
        return f"HTTP {response.status_code}"

def _body_challenge(response):
    if not response.content:
        return False
    # Keep the extra DOM check for retryable 429s without parsing every sitemap
    # and listing twice. Check all encodings before accepting or retrying a page.
    check = _has_challenge_body if response.status_code == 429 else _challenge_marker
    try:
        body = response.text
        if check(body):
            return True
        # Requests defaults HTML to Latin-1 even when the document has a BOM.
        detected = UnicodeDammit(response.content, is_html=True).unicode_markup
        if detected is None:
            raise Blocked(f"Cannot decode HTTP {response.status_code} markup for a challenge")
        if detected != body and check(detected):
            return True
        headers = Message()
        headers["Content-Type"] = response.headers.get("Content-Type", "")
        for encoding in dict.fromkeys(("utf-8", headers.get_content_charset() or "utf-8")):
            fallback = response.content.decode(encoding, errors="replace")
            if fallback not in (body, detected) and check(fallback):
                return True
        return False
    except (ParserRejectedMarkup, LookupError, ValueError) as exc:
        raise Blocked(f"Cannot check HTTP {response.status_code} markup for a challenge") from exc

def _body_chunks(response):
    """Decode the wire stream ourselves. urllib3 can accept an unfinished gzip member."""
    encoding = response.headers.get("Content-Encoding", "identity").strip().lower()
    if encoding not in ("identity", "gzip"):
        raise requests.exceptions.ContentDecodingError("unsupported content encoding")
    raw = response.raw
    raw.decode_content = False
    # read1 returns available bytes without waiting for a slow challenge body.
    read, amount = (raw.read1, 65536) if hasattr(raw, "read1") else (raw.read, 1)
    decoder = None
    while chunk := read(amount):
        if encoding == "identity":
            yield chunk
            continue
        # Each concatenated member must end with a valid checksum and size.
        while chunk:
            if decoder is None or decoder.eof:
                decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            decoded = decoder.decompress(chunk)
            if decoded:
                yield decoded
            chunk = decoder.unused_data
    if encoding == "gzip" and (decoder is None or not decoder.eof):
        raise requests.exceptions.ContentDecodingError("incomplete gzip response")
    if getattr(raw, "length_remaining", None):
        raise requests.exceptions.ContentDecodingError("incomplete HTTP response")

def _read_body(response, *, policy=False):
    if response.status_code in (202, 206) or "Content-Range" in response.headers:
        what = "robots.txt policy" if policy else "response"
        raise Blocked(f"incomplete {what} (HTTP {response.status_code})")
    if response._content is not False:
        if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
            raise Blocked("Cannot verify predecoded response")
        return
    body = bytearray()
    for chunk in _body_chunks(response):
        # Scan every read with overlap for split markers. The final full scan
        # handles arbitrarily long tags without quadratic rescanning on trickles.
        start = max(0, len(body) - 512)
        body.extend(chunk)
        if _challenge_marker(body[start:].decode("utf-8", "replace"), from_start=start == 0, complete=False):
            # Never expose a truncated response for a second decoding pass.
            # The response context closes the unread stream as we unwind.
            if policy:
                raise Blocked(f"robots.txt HTTP {response.status_code} challenge")
            raise Blocked(f"challenge page (HTTP {response.status_code})")
    response._content_consumed = True
    response._content = bytes(body)

def _robots_path(value):
    # requote_uri keeps brackets for IPv6 hosts, but request preparation
    # escapes them in paths and queries (e.g. filter[]=1).
    value = requests.utils.requote_uri(value).replace("[", "%5B").replace("]", "%5D")
    # Compare percent escapes by octet, without decoding reserved characters like /.
    return re.sub(r"%[0-9a-fA-F]{2}", lambda m: m[0].upper(), value)

def _robots_policy(body):
    """Combine matching groups. Python 3.9's robotparser stops at the first rule."""
    groups = []
    agents, directives = [], []
    for line in body.lstrip("\ufeff").splitlines():
        key, sep, value = line.partition("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not sep:
            continue
        if key == "user-agent":
            if directives:
                agents, directives = [], []
            if value:
                agents.append(value.lower())
        elif agents and key in ("allow", "disallow", "crawl-delay"):
            if not directives:
                groups.append((agents, directives))
            directives.append((key, value))

    # Mozilla is a compatibility token, not this crawler's product name.
    selected = [rules for names, rules in groups if ROBOTS_PRODUCT in names]
    if not selected:
        selected = [rules for names, rules in groups if "*" in names]
    rules, gap = [], MIN_GAP
    for group in selected:
        for key, value in group:
            if key == "crawl-delay":
                if re.fullmatch(r"\d+(?:\.\d+)?", value):
                    gap = max(gap, float(value))
            elif value:
                rules.append((_robots_path(value), key == "allow"))
    # Longest match wins, with Allow winning ties. Match against the same
    # escaped path and query that requests prepares for each hop.
    rules.sort(key=lambda rule: (len(rule[0]), rule[1]), reverse=True)
    return rules, gap

def _robots_match(pattern, target):
    # Only '*' and a terminal '$' are special. Search literal segments in
    # order so many wildcards cannot cause regex backtracking.
    anchored = pattern.endswith("$")
    first, *rest = pattern.removesuffix("$").split("*")
    if not rest:
        return target == first if anchored else target.startswith(first)
    if not target.startswith(first):
        return False
    pos = len(first)
    if anchored:
        suffix = rest.pop()
        if not target.endswith(suffix):
            return False
        target = target.removesuffix(suffix)
    for part in rest:
        index = target.find(part, pos)
        if index < 0:
            return False
        pos = index + len(part)
    return pos <= len(target)

class _CrawlSession(requests.Session):
    def resolve_redirects(self, resp, req, **kwargs):
        # Even with allow_redirects=False Requests drains a redirect to build
        # Response.next. Fetcher inspects the live response and follows hops itself.
        return iter(())

class Fetcher:
    """requests with robots.txt, a per-host gap, retries and block detection. stats counts HTTP statuses.
    Once a host blocks (or its robots.txt can't be read) every later request to it raises Blocked unsent."""
    # Only sources with explicit backoff may inspect a 429 for a possible retry.
    rate_limit_prefix = None

    def __init__(self, timeout=TIMEOUT, *, deadline=None):
        self.s = _CrawlSession()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                               "Accept-Encoding": "identity, gzip"})
        self.timeout, self.robots, self.last, self.stats, self.blocked = timeout, {}, {}, Counter(), {}
        self.retry_at = {}
        self.deadline = deadline

    def _retry_delay(self, host):
        if host not in self.retry_at:
            return 0
        now = time.monotonic()
        retry = self.retry_at[host] - now
        budget = self.timeout if self.deadline is None else self.deadline - now
        if retry >= budget:
            raise Blocked("Retry-After exceeds wait budget")
        return max(0, retry)

    def _wait(self, host, gap):
        dt = max(self.last.get(host, 0) + gap - time.time(), self._retry_delay(host))
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic() - max(0, dt)
            if remaining <= 0: raise Blocked("crawl budget exhausted")
        if dt > 0: time.sleep(dt)
        self.last[host] = time.time()

    def _prepare(self, url):
        return self.s.prepare_request(requests.Request("GET", url))

    def _listing_block(self, response, url):
        inspect = self.rate_limit_prefix is not None and url.startswith(self.rate_limit_prefix)
        return _header_block(response, inspect_429=inspect)

    def _read(self, request, timeout):
        # Return block headers immediately. Waiting for a denial body can
        # turn it into a retryable timeout, sending more traffic to that host.
        settings = self.s.merge_environment_settings(request.url, {}, True, None, None)
        with self.s.send(request, timeout=timeout, allow_redirects=False, **settings) as response:
            if self._listing_block(response, request.url):
                return response
            # Record the delay at header receipt, even if the body times out
            # or this was the last attempt before moving to a sibling URL.
            if (response.status_code >= 500 or response.is_redirect) and "Retry-After" in response.headers:
                # Retry-After is a single field. The date parser tolerates trailing
                # values, so reject duplicates and proxy-combined lists up front.
                headers = getattr(response.raw, "headers", None)
                value = response.headers["Retry-After"].strip()
                if ((hasattr(headers, "getlist") and len(headers.getlist("Retry-After")) > 1)
                        or "," in re.sub(r"^[A-Za-z]+,", "", value)):
                    raise Blocked("invalid Retry-After")
                try:
                    delay = Retry().get_retry_after(response)
                except (Urllib3Error, ValueError, TypeError, OverflowError, OSError,
                        IndexError, UnboundLocalError) as exc:
                    # Python 3.9's email date parser can raise the last two on malformed dates.
                    raise Blocked("invalid Retry-After") from exc
                self.retry_at[urlsplit(request.url).netloc] = time.monotonic() + delay
            policy = request.path_url == "/robots.txt"
            try:
                _read_body(response, policy=policy)
            except Blocked:
                if not policy:
                    self.stats[response.status_code] += 1
                raise
            except _RequestDeadline as exc:
                exc.response = response
                raise
            except (Urllib3Error, OSError, zlib.error) as exc:
                # An unreadable body may hide a challenge or a listing status.
                what = "robots.txt" if policy else f"HTTP {response.status_code}"
                raise Blocked(f"Cannot check {what} body for a challenge") from exc
            return response

    def _request(self, request):
        """Bound the entire eager GET, including headers and body, in the CLI's main thread."""
        if self.deadline is None:
            return self._read(request, self.timeout)
        start = time.monotonic()
        remaining = self.deadline - start
        if remaining <= 0:
            raise Blocked("crawl budget exhausted")

        # Requests resets its socket timeout whenever more bytes arrive. An
        # interval timer also interrupts a trickle inside a single buffered read.
        timeout = min(remaining, self.timeout)
        deadline = start + timeout
        saved = None
        previous = signal.getsignal(signal.SIGALRM)

        def arm_deadline():
            nonlocal saved
            now = time.monotonic()
            if now >= deadline:
                raise _RequestDeadline
            # A pending caller tick may already have armed the deadline
            # as soon as the handler was installed. Keep its saved timer.
            if saved is not None:
                return
            # Leave an earlier caller timer running, including its repeat cycle.
            delay, interval = signal.getitimer(signal.ITIMER_REAL)
            # A zero delay with a positive interval is a due repeat, not
            # a disabled timer. Let its handler run and recheck the deadline.
            if not (delay or interval) or now + delay >= deadline:
                saved = (now + delay if delay else None, interval)
                signal.setitimer(signal.ITIMER_REAL, max(1e-6, deadline - now))

        def alarm(signum, frame):
            nonlocal previous
            if saved is not None:
                raise _RequestDeadline
            if previous == signal.SIG_DFL:
                signal.signal(signum, previous)
                signal.raise_signal(signum)
            elif callable(previous):
                try:
                    previous(signum, frame)
                except BaseException as exc:
                    raise _CallerAlarm from exc
                finally:
                    # A caller can replace or ignore its own handler. Keep
                    # that disposition for later alarms and for restoration.
                    handler = signal.signal(signum, alarm)
                    if handler is not alarm:
                        previous = handler
            # The caller may have rearmed or cancelled its own timer.
            arm_deadline()

        response = None
        try:
            with _defer_alarm():
                signal.signal(signal.SIGALRM, alarm)
            arm_deadline()
            response = self._read(request, timeout)
            if time.monotonic() >= deadline:
                raise _RequestDeadline
            return response
        except _RequestDeadline as exc:
            if remaining <= self.timeout:
                raise Blocked("crawl budget exhausted") from None
            received = response if response is not None else exc.response
            raise requests.Timeout("request deadline exceeded", response=received) from None
        finally:
            with _defer_alarm():
                if saved is not None:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)
                if saved is not None and saved[0] is not None:
                    due, interval = saved
                    signal.setitimer(signal.ITIMER_REAL, max(1e-6, due - time.monotonic()), interval)

    def _robots(self, url):
        p = urlparse(url)
        host = p.netloc
        origin = (p.scheme, host)
        if origin not in self.robots:
            self._wait(host, MIN_GAP)
            try:
                request = self._prepare(f"{p.scheme}://{host}/robots.txt")
                r = self._request(request)
            except requests.RequestException as e:
                self.blocked[host] = f"robots.txt unreachable: {e.__class__.__name__}"
                raise Blocked(self.blocked[host])
            # Rules that can't be read mean no access (RFC 9309: 5xx is a full disallow); other 4xx mean none.
            reason = _header_block(r)
            if not reason and _body_challenge(r):
                reason = f"HTTP {r.status_code} challenge"
            success = 200 <= r.status_code < 300
            missing = 400 <= r.status_code < 500 and r.status_code != 401
            # An interstitial with unfamiliar wording must not become an
            # empty allow-all policy. Some servers omit or mislabel the MIME type.
            policy = r.content.decode("utf-8-sig", "replace") if success else ""
            if not reason and policy.lstrip().startswith("<"):
                reason = "unexpected HTML policy"
            if reason or not (success or missing):
                reason = reason or f"HTTP {r.status_code}"
                self.blocked[host] = f"robots.txt {reason}"
                raise Blocked(self.blocked[host])
            self.robots[origin] = _robots_policy(policy)
        return self.robots[origin]

    def get(self, url):
        """Parsed page, or None for a 404/410. Raises Blocked or requests.RequestException."""
        data = self.get_bytes(url)
        return BeautifulSoup(data, "html.parser") if data is not None else None

    def get_bytes(self, url):
        """Check the actual request target on every hop, including same-host redirects."""
        for _ in range(self.s.max_redirects + 1):
            url = requests.Request("GET", url).prepare().url
            p = urlparse(url)
            if p.scheme not in ("http", "https") or not p.hostname or p.username is not None:
                raise requests.exceptions.InvalidURL("invalid request target")
            host = p.netloc
            if host in self.blocked: raise Blocked(f"{host} blocked earlier: {self.blocked[host]}")
            try:
                r = self._get(url, host)
            except _CallerAlarm as alarm:
                raise alarm.__cause__ from None
            except Disallowed:
                raise
            except Blocked as e:
                self.blocked.setdefault(host, str(e))
                raise
            if r is None or not 300 <= r.status_code < 400:
                self.final_url = url  # Preserve the target even for a redirected 404/410.
                return None if r is None else r.content
            if not r.is_redirect: raise requests.HTTPError("invalid redirect")
            url = urljoin(r.url or url, r.headers["Location"])
        raise requests.TooManyRedirects("redirect limit exceeded")

    def _get(self, url, host):
        rules, gap = self._robots(url)
        for i in range(RETRIES + 1):
            # Preparing after robots.txt also picks up session cookies. Check
            # and send this exact request, including normalized dot segments.
            request = self._prepare(url)
            # HTTPAdapter can collapse leading slashes after preparation.
            # Refuse ambiguous paths regardless of proxy or transport.
            if request.path_url.startswith("//"):
                raise Disallowed("robots.txt disallows ambiguous leading slashes")
            target = _robots_path(request.path_url)
            allowed = next((allow for pattern, allow in rules if _robots_match(pattern, target)), True)
            if not allowed:
                raise Disallowed(f"robots.txt disallows {urlsplit(request.url).path}")
            self._wait(host, gap if i == 0 else gap + 5 * i)
            try:
                r = self._request(request)
            except (requests.Timeout, requests.ConnectionError) as e:
                self.stats[e.__class__.__name__] += 1
                if e.response is not None:
                    raise Blocked("Cannot check incomplete response for a challenge") from e
                if i == RETRIES: raise
                continue
            self.stats[r.status_code] += 1
            reason = self._listing_block(r, request.url)
            if not reason and _body_challenge(r):
                reason = f"challenge page (HTTP {r.status_code})"
            if reason:
                raise Blocked(reason, url=request.url, status=r.status_code)
            if r.status_code == 429: raise RateLimited(url, r)
            if r.status_code in (404, 410): return None
            if r.status_code >= 500 and i < RETRIES: continue
            r.raise_for_status()
            # Same-host hops combine Retry-After with the usual crawl gap.
            # Across hosts, wait before even requesting the new robots.txt.
            if r.is_redirect and urlsplit(urljoin(url, r.headers["Location"])).netloc != host:
                delay = self._retry_delay(host)
                if delay:
                    time.sleep(delay)
            return r

def sitemap(data, index=False):
    """Parse the original XML strictly. HTML recovery would silently close a truncated map."""
    root_name, item = ("sitemapindex", "sitemap") if index else ("urlset", "url")
    try:
        root = ET.fromstring(data or b"")
    except (ET.ParseError, LookupError) as e:
        raise ValueError("invalid sitemap XML") from e
    ns = root.tag[:root.tag.rfind("}") + 1]
    if root.tag != ns + root_name or not len(root): raise ValueError(f"expected nonempty {root_name}")
    out = []
    for child in root:
        loc = (child.findtext(ns + "loc") or "").strip()
        if child.tag != ns + item or not loc: raise ValueError(f"invalid {item} entry")
        out.append((loc, (child.findtext(ns + "lastmod") or "").strip() or None))
    return out

# ---------------------------------------------------------------- Panama: Casa Solution
CASA_INDEX = "https://casasolution.com/sitemap_index.xml"

def casa_urls(f):
    idx = sitemap(f.get_bytes(CASA_INDEX), index=True)
    maps = [u for u, _ in idx if "aios-listings-sitemap" in u]
    if not maps: raise ValueError("no aios-listings sitemaps in the index")
    out = []
    for m in maps:
        out += [(u, lm) for u, lm in sitemap(f.get_bytes(m)) if "/listings/" in u]
    return out

def casa_page(soup, url):
    ld = jsonld(soup, "Residence")
    if not ld: raise ValueError("no Residence JSON-LD")
    title = html.unescape(ld.get("name") or "")
    props = {}
    for p in ld.get("additionalProperty") or []:
        props.setdefault(p.get("name", ""), p.get("value"))
    types = props.get("Property Types") or []
    types = " | ".join(html.unescape(t) for t in (types if isinstance(types, list) else [types]))
    status = text(soup.select_one(".listing-status, .ip-ld-content-status"))
    if not for_sale((types, status), (title,)): return "not for sale"
    kind = classify(types, title)
    if isinstance(kind, str): return kind
    listed = props.get("List Price")
    price = parse_price(f"${listed}") if listed else parse_price(text(soup.select_one(".listing-price")))
    plot = next((area_m2(v) for k, v in props.items() if k.startswith("Lot Size") and area_m2(v)), None)
    living = next((area_m2(v) for k, v in props.items() if "Living Area" in k and area_m2(v)), None)
    beds = props.get("Bedrooms")
    ref = re.search(r"ID Number:\s*(\d+)", text(soup.select_one(".ip-ld-content-details-wrapper, body")))
    addr = html.unescape(ld.get("address") or "")
    parts = [p.strip() for p in addr.split(",") if p.strip()]
    where = re.search(r"\bin ([^,]+(?:,[^,]+)*)$", title)
    prov = parts[-1] if parts else (where[1].split(",")[-1].strip() if where else "")
    hit = locate("Panama", ", ".join(parts[:-1]), where[1] if where else "")
    town = hit[2].strip() if hit else parts[0] if parts else ""
    imgs = [i for i in (ld.get("image") or []) if isinstance(i, str)]
    return candidate("Panama", id=ref[1] if ref else url.rstrip("/").rsplit("/", 1)[1], u=url, title=title,
                     tp=kind[0], t=kind[1], price=price, beds=int(float(beds)) if beds else None,
                     living_m2=None if kind[0] == "land" else living, plot_m2=plot or (living if kind[0] == "land" else None),
                     town=town.title() if town.isupper() else town, region=prov,
                     desc=blurb(ld.get("description")), rop=possession_rights(title, ld.get("description")),
                     imgs=imgs[:10], places=(addr, title, prov))

# ---------------------------------------------------------------- Nicaragua: RE/MAX
def remax_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes("https://www.remax-nicaragua.com/sitemap.xml"))
            if re.search(r"/nicaragua/[^/]+/[^/]+-\d{6,}$", u)]

def labelled(soup):
    """'Label:' value pairs from <li><span class=font-weight-bold>Label:</span> value</li>."""
    out = {}
    for b in soup.select("li .font-weight-bold"):
        k = text(b).rstrip(":").strip()
        out.setdefault(k, " ".join(text(b.parent).split())[len(text(b)):].strip())
    return out

def remax_page(soup, url):
    ld = jsonld(soup, "RealEstateListing")
    if not ld: raise ValueError("no RealEstateListing JSON-LD")
    f = labelled(soup)
    title = html.unescape(ld.get("name") or "")
    offer = ld.get("offers") or {}
    availability = (offer.get("availability") or "InStock").rstrip("/").rsplit("/", 1)[-1]
    if not for_sale((f.get("Contract type"),), (title,)) or availability in ("SoldOut", "OutOfStock", "Discontinued"):
        return "not for sale"
    if availability != "InStock": return "unknown availability"
    kind = classify(f.get("Property type"), title)
    if isinstance(kind, str): return kind
    price = parse_price(f"{offer.get('priceCurrency', '')} {offer.get('price', '')}") or parse_price(f.get("Price"))
    addr = ((ld.get("about") or {}).get("address") or {})
    street, dept = addr.get("streetAddress") or "", addr.get("addressRegion") or ""
    town = url.split("/nicaragua/", 1)[1].split("/")[0].replace("-", " ").title()
    ref = ld.get("identifier") or url.rsplit("-", 1)[1]
    at = pin(soup, "Nicaragua")
    beds = f.get("Bedrooms")
    imgs = list(dict.fromkeys(i["src"] for i in soup.select(f'img[src*="remax-ccamls.com/{ref}/"]')))
    return candidate("Nicaragua", id=ref, u=url, title=title, tp=kind[0], t=kind[1], price=price,
                     beds=int(beds) if (beds or "").isdigit() else None,
                     living_m2=area_m2(f.get("Construction size")) if kind[0] != "land" else None,
                     plot_m2=area_m2(f.get("Lot size")), town=town, region=dept,
                     desc=blurb(ld.get("description")),
                     imgs=(imgs or [ld["image"]] if ld.get("image") else imgs)[:10],
                     lat=at[0] if at else None, lon=at[1] if at else None, places=(street, town, dept))

# ---------------------------------------------------------------- Vanuatu: First National Port Vila
FN = "https://www.firstnationalvanuatu.com"
FN_LISTING = re.compile(r"/buy-(?:residential|rural)-real-estate/[^/?#]+-\d{8,}$")

def fn_urls(f):
    urls = {}
    for u, lm in sitemap(f.get_bytes(FN + "/googlesitemap.xml")):
        if FN_LISTING.search(u): urls[u.replace("http://", "https://")] = lm
    for page in (FN + "/", FN + "/buy"):
        p = f.get(page)
        for a in p.select("a[href]") if p else []:
            u = urljoin(FN, a["href"]).split("?")[0]
            if FN_LISTING.search(u): urls.setdefault(u, None)
    return list(urls.items())

def fn_page(soup, url):
    method = text(soup.select_one(".sale-method"))
    if not method: raise ValueError("no sale method")
    title = text(soup.select_one(".detail-bar h1")) or text(soup.select_one("h1"))
    if not for_sale((method,), (title,)): return "not for sale"
    fields = {}
    group = next((g for g in soup.select(".ld-group") if "Property ID" in text(g)), None)   # not the agents block
    for s in group.select("strong") if group else []:
        v = s.next_sibling
        fields[text(s)] = html.unescape(str(v)).strip() if isinstance(v, str) else text(v)
    slug_kind = re.search(r"-real-estate/([a-z]+)", url)
    kind = classify(fields.get("Property Type"), (slug_kind[1] if slug_kind else "") + " " + title)
    if isinstance(kind, str): return kind
    price = parse_price(text(soup.select_one(".pull-right .price")) or fields.get("Price"))
    head = (soup.select_one('meta[property="og:title"]') or {}).get("content") or text(soup.title)
    suburb = head.split(",")[0].strip()
    bed = text(soup.select_one("li.bed strong"))
    floor = next((area_m2(v) for k, v in fields.items() if re.search(r"Floor|Building", k)), None)
    land = area_m2(fields.get("Land Area")) or area_m2(text(soup.select_one("li.land strong")))
    imgs = []
    for i in soup.select('[data-src*="img.multiarray.com"], img[src*="img.multiarray.com"], [style*="img.multiarray.com"]'):
        m = re.search(r"https://img\.multiarray\.com/[^'\")\s]+", i.get("data-src") or i.get("src") or i.get("style"))
        if m: imgs.append(re.sub(r"cp-rect-\d+x\d+", "cp-rect-1920x1440", m[0]))
    return candidate("Vanuatu", id=fields.get("Property ID") or url.rsplit("-", 1)[1], u=url, title=title,
                     tp=kind[0], t=kind[1], price=price, beds=int(bed) if bed.isdigit() else None,
                     living_m2=floor if kind[0] != "land" else None, plot_m2=land, town=suburb, region="",
                     desc=blurb(text(soup.select_one(".desc"))), imgs=list(dict.fromkeys(imgs))[:10],
                     places=(suburb, url.rsplit("/", 1)[1], title, "port vila"))

# ---------------------------------------------------------------- Vanuatu: LJ Hooker
LJH = "https://www.ljhooker.vu"
LJH_PAGES = 20

def ljh_urls(f):
    """Only an explicit end marker confirms the end. Repeated pages may be stale responses."""
    urls = {}
    for n in range(1, LJH_PAGES + 1):
        url = f"{LJH}/Buying.aspx" + (f"?Page={n}" if n > 1 else "")
        p = f.get(url)
        grid = p.select_one("#ucListings, .listings-container") if p is not None else None
        if grid is None: raise CutShort(list(urls.items()), f"{url}: {'404' if p is None else 'not a results page'}")
        found = list(dict.fromkeys(urljoin(LJH, a["href"]) for a in grid.select('a[href*="Listing.aspx?Id="]')))
        new = [u for u in found if u not in urls]
        if not new:
            if not found and grid.select_one(".no-listings"): return list(urls.items())
            if found: raise CutShort(list(urls.items()), f"{url}: repeated listings")
            raise CutShort(list(urls.items()), f"{url}: results grid with no listings and no end marker")
        urls.update(dict.fromkeys(new))
    raise CutShort(list(urls.items()), f"still new listings on page {LJH_PAGES}")

def ljh_page(soup, url):
    head = text(soup.select_one("h2.listing-suburb"))
    if not head:
        # Under-contract listings come with a different header but are still linked from Buying.aspx.
        if re.search(r"\bUnder Contract\b", text(soup.body)[:2000]): return "not for sale"
        raise ValueError("no listing header")
    m = re.match(r"(.*?)\s*-\s*ID:\s*(\d+)", head)
    town, ref = (m[1], m[2]) if m else (head, url.rsplit("=", 1)[1])
    name = text(soup.select_one("h1.listing-address"))
    headline = text(soup.select_one(".listing-headertitle"))
    method = text(soup.select_one(".listing-method"))
    if not for_sale((method,), (headline,)): return "not for sale"
    info = {text(li.select_one(".property-info-key")): text(li.select_one(".property-info-value"))
            for li in soup.select("li.property-info-item")}
    desc = text(soup.select_one(".listing-description"))
    types = " ".join(filter(None, (info.get("Property Type"), info.get("Category"))))
    kind = classify(types, f"{headline} {name}", desc[:300])
    if isinstance(kind, str): return kind
    # The shown price ("Lots from 14,000,000 VUV", "Offers over $6,000,000 AUD") is the ask; the VUV base
    # amount behind the currency switcher is only a fallback (it can be a whole-estate figure).
    box = soup.select_one(".currency-convertible[data-base-amount]")
    price = parse_price(text(soup.select_one(".listing-detail")), dollar=None) or \
        ((float(box["data-base-amount"]), box.get("data-base-symbol") or "VUV")
         if box and box["data-base-amount"] not in ("", "0") else None)
    beds = info.get("Bedrooms") or ""
    imgs = list(dict.fromkeys(i["src"] for i in soup.select('img[src*="prolist.net.au/PhotoLibrary"]')
                              if "/Agent/" not in i["src"]))
    t = town.title() if town.isupper() else town
    return candidate("Vanuatu", id=ref, u=url, title=headline or f"{name}, {t}", tp=kind[0], t=kind[1], price=price,
                     beds=int(beds) if beds.isdigit() else None,
                     living_m2=area_m2(info.get("Floor Area") or info.get("Building Area")) if kind[0] != "land" else None,
                     plot_m2=area_m2(info.get("Land Area")), town=t, region="",
                     desc=blurb(desc), imgs=imgs[:10], places=(name, town, headline, desc[:300]))

# ---------------------------------------------------------------- Fiji: Professionals
PF = "https://www.professionalsfiji.com"
PF_SEARCH = PF + "/search/?show_in_sale=true&sold=0&order_by=listing_date&order=desc"

def pf_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes(PF + "/wp-sitemap-realestate-sales-1.xml"))
            if "/real-estate/property/" in u]

def pf_id(url): return re.search(r"/property/(\d+)/", url)[1]

def pf_page(soup, url):
    ld = jsonld(soup, "RealEstateListing")
    if not ld: raise ValueError("no RealEstateListing JSON-LD")
    title = html.unescape(ld.get("name") or "")
    status, shown = text(soup.select_one(".property-status")), (ld.get("offers") or {}).get("price")
    if not for_sale((status, shown), (title,)): return "not for sale"
    about = ld.get("about") or {}
    props = {p.get("name"): p for p in about.get("additionalProperty") or []}
    def size(name):
        v = (props.get(name) or {}).get("valueReference") or {}
        return area_m2(f"{v.get('value')} {v.get('unitText')}") if v.get("value") else None
    kind = classify((props.get("Property Type") or {}).get("value"), title)
    if isinstance(kind, str): return kind
    town = (about.get("address") or {}).get("addressLocality") or ""
    beds = about.get("numberOfBedrooms") or (props.get("Bedrooms") or {}).get("value")
    floor = about.get("floorSize") or {}
    floor = area_m2(f"{floor.get('value')} {'sq ft' if floor.get('unitCode') == 'FTK' else 'm2'}") if floor.get("value") else None
    at = pin(soup, "Fiji")
    imgs = list(dict.fromkeys(i.get("src") or i.get("data-src") for i in
                              soup.select('img[src*="idashboard.com.au/media/photos"], [data-src*="idashboard.com.au/media/photos"]')))
    return candidate("Fiji", id=pf_id(url), u=url, title=title, tp=kind[0], t=kind[1],
                     price=parse_price(shown, "FJD") or parse_price(text(soup.select_one(".price")), "FJD"),
                     beds=int(beds) if str(beds or "").isdigit() else None,
                     living_m2=floor or size("Floor Size") if kind[0] != "land" else None,
                     plot_m2=size("Land Size"), town=town, region="", lat=at[0] if at else None, lon=at[1] if at else None,
                     desc=blurb(ld.get("description")), imgs=imgs[:10],
                     places=(town, title))

def pf_cards(soup):
    """Search-result cards -> candidates (no description, town-level location). Fallback when details time out."""
    out = []
    for w in soup.select(".details-wrapper"):
        a = w.find_parent("a")
        if not a or "/real-estate/property/" not in a.get("href", ""): continue
        url, town = a["href"], text(w.select_one(".address"))
        status = text(w.select_one(".property-status"))
        icons = w.select(".property-icons li")
        kind_txt = text(icons[0]).rstrip(" -") if icons and "hidden-lg" in (icons[0].get("class") or []) else ""
        if not for_sale((status,)):
            out.append((url, "not for sale")); continue
        kind = classify(kind_txt, town)
        if isinstance(kind, str):
            out.append((url, kind)); continue
        vals = {(li.img or {}).get("alt", ""): li.select_one("span").get_text("").strip()
                for li in icons if li.img and li.select_one("span")}
        beds = vals.get("Bed icon", "")
        img = w.select_one("img[src]")
        out.append((url, candidate("Fiji", id=pf_id(url), u=url, title=f"{kind_txt or kind[0].title()} in {town}",
                                   tp=kind[0], t=kind[1], price=parse_price(text(w.select_one(".price")), "FJD"),
                                   beds=int(beds) if beds.isdigit() else None, living_m2=None,
                                   plot_m2=area_m2(vals.get("Land Size icon")), town=town, region="", desc="",
                                   imgs=[img["src"]] if img else [], places=(town,))))
    return out

def pf_search(f, limit):
    """All for-sale cards from the paginated search (24 per page)."""
    out = {}
    for n in range(1, 30):
        p = f.get(PF_SEARCH + (f"&pageno={n}" if n > 1 else ""))
        cards = pf_cards(p) if p else []
        new = [(u, c) for u, c in cards if u not in out]
        if not new: break
        out.update(new)
        if limit and len(out) >= limit: break
    return out

# ---------------------------------------------------------------- driver
# ---------------------------------------------------------------- Costa Rica / Panama estates
BLUE = "https://bluezonerealty.com"
OSA = "https://osatropicalproperties.com"
PANAMARE = "https://www.panama-real-estate.com"
ESTATES = {"bluezone", "osa", "panamare"}
ACREAGE = re.compile(r"\b(?:acres?|hectares?|ha|farms?|fincas?|ranch(?:es)?)\b")
SCENERY = re.compile(r"\b(?:ocean|pacific|sea|beach(?:front)?|coast(?:al)?|mountains?|ridge|waterfalls?|highlands?)\b")

def estate_urls(f, base, path, child=None):
    index = base + "/sitemap.xml"
    maps = [index]
    if child:
        maps = [u for u, _ in sitemap(f.get_bytes(index), index=True)
                if re.fullmatch(re.escape(base) + child, u)]
    found = []
    for url in maps:
        for u, lm in sitemap(f.get_bytes(url)):
            if not re.fullmatch(re.escape(base + path) + r"[\w-]+/?", u): continue
            slug = norm(u[len(base + path):])
            if re.search(r"\b(?:rent|rental|sold|condo|apartment|commercial|hotel|office)\b", slug): continue
            if ACREAGE.search(slug) or SCENERY.search(slug) or re.search(r"\b(?:land|lot|estate|villa)\b", slug):
                found.append((u, lm))
    # Slugs are discovery hints only. Confirm the plot size on the detail page.
    if base == PANAMARE:  # older maps contain many expired listings
        found.sort(key=lambda pair: pair[1] or "", reverse=True)
    return sorted(found, key=lambda pair: not ACREAGE.search(norm(pair[0])))

def blue_urls(f):
    return estate_urls(f, BLUE, "/properties/", r"/sitemap-properties-dpages--\d+\.xml")

def osa_urls(f):
    return estate_urls(f, OSA, "/property/")

def panamare_urls(f):
    return estate_urls(f, PANAMARE, "/property/", r"/sitemap-listings-\d+\.xml")

ESTATE_AREA_VERSION = 5  # Recheck individual asks, including mixed package offers.
LOT_TYPES = r"(?:lot|home[ -]?site|parcel|plot)"
LOT_LABEL = rf"{LOT_TYPES}\s+#?(?:[a-z]\d*|\d+[a-z]?)\b"
MULTI_LOT = re.compile(rf"\b{LOT_TYPES}s\b|\b{LOT_LABEL}", re.I)
LOT_NUMBER = r"\d[\d,]*(?:\.\d+)?"
LOT_UNIT = r"(?:m²|m2|sqm|acres?|ha|hectares?)\b"
LOT_SIZE = rf"{LOT_NUMBER}\s*{LOT_UNIT}"
LOT_PRICE = rf"(?:(?:US\$|\$|USD\s*\$?)\s*{AMOUNT.pattern}(?:\s*USD\b)?|{AMOUNT.pattern}\s*(?:USD\b|US\$|\$))"
# Keep the size and price on the same row. A second label, sold notice or
# unrelated dollar amount must not supply the price for this area.
LOT_ROW = re.compile(
    rf"\b(?P<label>{LOT_LABEL}|[a-z]\d+\b)\s*[:(-]?\s*(?P<size>{LOT_SIZE})"
    rf"[\s):,-]*(?:\|[^|$]{{0,60}}\|\s*)?(?:price\s*:?\s*)?"
    rf"(?P<ask>{LOT_PRICE})?", re.I)
LOT_RANGE = re.compile(
    rf"\b{LOT_TYPES}s(?:\s+(?:for sale|available))?[:,]?\s+"
    rf"(?:each\s+)?(?:(?:range|ranging)\s+)?(?:from\s+)?"
    rf"{LOT_NUMBER}\s*(?:{LOT_UNIT})?\s*(?:to|-)\s*({LOT_SIZE})", re.I)
# "Neighbouring" can describe the lots on offer. Exclude only an explicit
# comparison or historical reference, through its own optional price. Never
# consume arbitrary trailing text (in particular, a listing's first lot row).
NEIGHBOUR_LOTS = rf"neighbou?ring\s+(?:{LOT_RANGE.pattern}|{LOT_TYPES}s\b)"
PER_LOT = rf"(?:\bper[\s-]+|/\s*){LOT_TYPES}\b"
SALE_HISTORY = (r"(?:(?:were|have been|recently)\s+)?"
                r"(?:sold\b(?!\s+(?:individually|separately|together|as)\b)|are built up\b)")
OTHER_LOTS = re.compile(
    rf"\b(?:{NEIGHBOUR_LOTS},?\s+{SALE_HISTORY}|"
    rf"(?:unlike|like|than|compared (?:to|with)|similar to)\s+(?:the\s+)?{NEIGHBOUR_LOTS})"
    rf"(?:\s+(?:for|at|from)\s+{LOT_PRICE}(?:\s+(?:{PER_LOT}|each\b))?)?", re.I)
# A hypothetical split or zoning rule must govern the range. "Investment
# potential" or "you could build" after it says nothing about the lot sizes.
RANGE_ASIDE = re.compile(r"\b(?:(?:potential|possible|proposed|future)|"
                         r"zon(?:ing|ed)\s+(?:allows?|permits?|for))\s+(?:\w+\s+)?$|"
                         r"\b(?:can|could|may|might|would|to)\s+(?:be\s+)?(?:\w+ly\s+)?"
                         r"(?:subdivided?|split|divided?)\b", re.I)
INDIVIDUAL_SALE = re.compile(r"\b(?:sold|available|offered|priced)\s+(?:individually|separately)\b", re.I)
INDIVIDUAL_LABEL = (rf"(?:{PER_LOT}|\beach(?:\s+{LOT_TYPES})?|\bindividually|\bseparately|"
                    rf"\bindividual(?:\s+{LOT_TYPES}s?)?|\b{LOT_TYPES}\s+prices?)\b")
START_LABEL = r"\b(?:from|start(?:s|ing)?(?:\s+(?:at|from|prices?))?)\b"
ASK_LINK = (r"(?:\s+prices?)?(?:\s+(?:is|are))?"
            r"(?:\s+(?:priced at|for sale at|starting at|costs?|at|for|of|from))?"
            r"\s*\)?\s*[:=-]?\s*(?:just\s+)?")

def ask_patterns(label):
    """Match both label orders independently, sharing the row currency syntax."""
    # AMOUNT permits trailing commas. In "$600,000, individually at $119,000"
    # the comma separates offers and the label belongs to the second price.
    return (re.compile(rf"{label}{ASK_LINK}(?P<ask>{LOT_PRICE})", re.I),
            re.compile(rf"(?P<ask>{LOT_PRICE})(?<!,)\s*[:(=-]?\s*(?:for\s+)?{label}", re.I))

INDIVIDUAL_ASKS = ask_patterns(INDIVIDUAL_LABEL)
STARTING_ASKS = ask_patterns(START_LABEL)
# A short price list may omit sizes, leaving a range elsewhere on the page.
LABELLED_ASK = re.compile(rf"\b{LOT_LABEL}{ASK_LINK}(?P<ask>{LOT_PRICE})", re.I)
LOT_LIST = re.compile(rf"\b{LOT_TYPES}s\s*[:(]\s*({LOT_SIZE}(?:\s*,?\s*(?:and\s+)?{LOT_SIZE})+)", re.I)
WHOLE_SALE = re.compile(r"\b(?:sold together|all together|combined price|entire (?:property|farm|development)|"
                        r"as a whole|as one|as a single (?:farm|property|estate)|single parcel|package (?:price|deal)|"
                        r"owner financing)\b", re.I)

def individual_lot_price(title, desc, usd, plot, price_text=""):
    """Withhold a project total when the advertised lot is demonstrably smaller."""
    detail = DASHES.sub("-", title + ". " + desc)
    s = OTHER_LOTS.sub(" ", detail)
    header = DASHES.sub("-", price_text)
    offers = s + ". " + header

    def matches(price):
        # Headers and price tables can round the same USD ask differently.
        return price is not None and price[1] == "USD" and math.isclose(price[0], usd, rel_tol=.02)

    def asks(patterns, text):
        return {parse_price(m["ask"]) for pattern in patterns for m in pattern.finditer(text)}

    # Gather every offer before considering exceptions. A package and an
    # individual ask can coexist, even with a partial or repeated price list.
    individual = asks((*INDIVIDUAL_ASKS, LABELLED_ASK), offers)
    sentences = re.split(r"(?<=[.!?])\s+", s)
    starting = asks(STARTING_ASKS, header)
    lot_starts = starting.copy()
    for sentence in sentences:
        prices = asks(STARTING_ASKS, sentence)
        starting.update(prices)
        # A standalone price label or a sentence about lots can qualify a
        # range elsewhere. Generic "Offers starting at ..." cannot by itself
        # turn a hypothetical split into an individual sale.
        if prices and (MULTI_LOT.search(sentence) or re.match(START_LABEL, sentence, re.I)):
            lot_starts.update(prices)
    rows = {}
    matched = []
    priced_rows = False
    for row in LOT_ROW.finditer(detail):
        size = area_m2(row["size"])
        label = row["label"].lower()
        if label not in rows or row["ask"]:
            rows[label] = size
        if row["ask"]:
            priced_rows = True
            if matches(parse_price(row["ask"])):
                matched.append(size)

    if matched:
        if plot <= 1.1 * max(matched): return False
        if len(rows) >= 2: return True
    matching_ask = bool(matched) or any(map(matches, individual | starting))
    if not matching_ask and (WHOLE_SALE.search(offers) or priced_rows):
        return False

    # A lone matching row still needs independent evidence of other lots.
    offered = bool(individual or matched or any(map(matches, lot_starts)) or re.search(PER_LOT, offers, re.I)
                   or INDIVIDUAL_SALE.search(offers))
    for sentence in sentences:
        for m in LOT_RANGE.finditer(sentence):
            if not offered and RANGE_ASIDE.search(sentence[:m.start()]):
                continue
            if plot > 1.1 * area_m2(m[1]):
                return True

    # A stale introductory price need not equal today's ask. Require actual
    # lot sizes as well as pricing wording, never a price gap alone.
    if not (offered or starting):
        return False
    groups = [list(rows.values())]
    for listed in LOT_LIST.finditer(s):
        groups.append([area_m2(m[0]) for m in AREA.finditer(listed[1])])
    for sizes in groups:
        if len(sizes) >= 2:
            largest = max(sizes)
            if plot > 1.1 * largest and (math.isclose(plot, sum(sizes), rel_tol=.02) or plot > 1.5 * largest):
                return True
    return bool(MULTI_LOT.search(s) and any(plot > 1.1 * area_m2(m[1])
                for m in re.finditer(rf"({LOT_SIZE})\s+each\b", s, re.I)))

def estate(soup, url, cf, status, kind, price_text, plot, town, region, gallery, coords=None, beds=""):
    title = text(soup.h1)
    if not title or not status: return "missing title or status"
    if not for_sale([status], [title]): return "not for sale"
    if norm(status) != "for sale": return "unknown status"
    if not kind: return "unknown type"
    if norm(kind) in ("residential", "single family residential"): kind = "house"
    result = classify(kind, title)
    if isinstance(result, str): return result
    tp, label = result
    if tp not in ("land", "house", "villa"): return "outside estate scope"
    price = parse_price(price_text)
    if not plot or not price or price[1] != "USD" or price[0] <= 0: return "missing plot or price"
    overview = text(soup.select_one(".pd-overview, .description-body")) or (soup.select_one('meta[name="description"]') or {}).get("content") or ""
    desc = blurb(overview)
    if plot < 4047 or (plot < 40469 and not SCENERY.search(norm(title + " " + desc))):
        return "outside estate scope"
    photos = (urljoin(url, img["src"]) for img in soup.select(gallery) if img.get("src"))
    imgs = list(dict.fromkeys(u for u in photos if u.startswith("https://") and urlparse(u).hostname))[:12]
    if not imgs or not town: return "missing photos or town"
    lat = lon = None
    if coords:
        lat, lon = map(float, coords)
        if not in_box(cf, lat, lon): return "invalid map pin"
    bed = re.match(r"\d+", beds)
    if tp == "land":
        # Blue Zone's meta description can end before its lot price table.
        # Inspect the full listing copy without publishing it or related cards.
        detail = text(soup.select_one(".property-description__main, .description-body")) or overview
        if individual_lot_price(title, detail, price[0], plot, price_text):
            plot = None
    return candidate(cf, u=url, id=url.rstrip("/").split("/")[-1], title=title, town=town, region=region,
                     rop=cf == "Panama" and possession_rights(title, overview),
                     places=(town, region), lat=lat, lon=lon, price=price, plot_m2=plot,
                     tp=tp, t=label, beds=int(bed[0]) if bed else None, imgs=imgs, desc=desc)

def blue_page(soup, url):
    fields = {text(k): text(k.parent.select_one(".feature")) for k in soup.select("li > strong")}
    # The JSON-LD agent coordinates are the office, not the listing.
    pin = soup.select_one(".map-container[data-lat][data-lng]")
    if not pin: return "missing property pin"
    address = text(soup.select_one("p.feature")).split(",")
    region = re.sub(r"\s*\d+$", "", address[-2].strip()) if len(address) >= 3 else ""
    return estate(soup, url, "Costa Rica", fields.get("Status"), fields.get("Type"),
                  fields.get("Sales Price"), area_m2(fields.get("Lot Area")),
                  fields.get("Neighborhood") or address[0].strip(), region, ".property-intro-2-bg-slider img",
                  (pin["data-lat"], pin["data-lng"]), fields.get("Bedrooms", ""))

def osa_page(soup, url):
    def stat(icon):
        node = soup.select_one(f'.pd-stats use[href="#icon-{icon}"]')
        return text(node.find_parent("li")) if node else ""
    town, _, region = text(soup.select_one(".pd-header__location")).split("·")[-1].partition(",")
    price = text(soup.select_one(".pd-header__price")).partition("ID")[0]
    return estate(soup, url, "Costa Rica", text(soup.select_one(".pd-header__badge")), stat("house"),
                  price, area_m2(stat("lot")),
                  town.strip(), region.strip(), ".pd-gallery img", beds=stat("bed"))

def panamare_land_area(title, description):
    """Some Building Lots show only Sale Price. Require the same acreage in both listing fields."""
    if MULTI_LOT.search(title) or MULTI_LOT.search(description):
        return None
    # "Sale of 23 Hectares" / "Exceptional 23-hectare property". Don't interpret
    # ranges, comma decimals, or an area mentioned only in the description.
    match = re.search(r"(?<![\d.,-])\b\d+(?:\.\d+)?[ -]?(?:hectares?|ha)\b", title, re.I)
    if not match or re.search(r"(?:\d\s*[-–—]|\bto)\s*$", title[:match.start()], re.I):
        return None

    def sizes(value):
        value = re.sub(r"(?<=\d)[-–—](?=hectares?\b|ha\b)", " ", value, flags=re.I)
        return {area_m2(m[0]) for m in AREA.finditer(value)}

    plot = area_m2(match[0].replace("-", " "))
    return plot if sizes(title) == sizes(description) == {plot} else None

def panamare_page(soup, url):
    # Withdrawn pages still return 200, a For Sale breadcrumb and an old USD offer.
    if any(text(node).lower().rstrip(".") == "this property is no longer available"
           for node in soup.select("strong")):
        return "not for sale"
    product = jsonld(soup, "Product")
    address = product.get("location") or {}
    crumbs = jsonld(soup, "BreadcrumbList").get("itemListElement") or []
    if len(crumbs) < 3 or not isinstance(address, dict) or address.get("addressCountry") != "PA":
        return "missing property data"
    # Product calls even undeveloped acreage Floor Size. Only use a labelled land area.
    kind, title = crumbs[2]["name"], text(soup.h1)
    labels = soup.select(".lx-stat-label, .lx-card-label, .lpb-label")
    fields = {text(k): text(k.parent.select_one(".lx-stat-value, .lx-card-value, .lpb-value")) for k in labels}
    def size(label):
        return area_m2(fields.get(label), prefer_m2=True)
    plot = size("Land Area") or size("Lot Size")
    total, built = size("Total Area"), size("Built Area")
    tp = classify(kind, title)
    tp = tp[0] if isinstance(tp, tuple) else None
    if not plot and (tp == "land" or re.search(r"land|farm|lot", kind, re.I)):
        plot = total
        # Some land is filed under Establishments with its acreage as Built Area.
        # Use that only when the title states the same size.
        if not plot and built and any(math.isclose(built, area_m2(m[0]), rel_tol=.02) for m in AREA.finditer(title)):
            plot = built
        if tp == "land" and fields.keys().isdisjoint({"Land Area", "Lot Size", "Total Area", "Built Area", "Bedrooms"}):
            plot = panamare_land_area(title, text(soup.select_one(".description-body")))
    elif not plot and tp in ("house", "villa") and built and total and total > built:
        plot = total  # a house's Total Area is its lot only beside a smaller floor area
    props = product.get("additionalProperty")
    props = [props] if isinstance(props, dict) else props if isinstance(props, list) else []
    coords = next((g.get("value") for g in props if isinstance(g, dict) and g.get("name") == "Coordinates"), None)
    if isinstance(coords, (list, tuple)): coords = ",".join(map(str, coords))
    num = r"\s*(-?\d+(?:\.\d+)?)\s*"
    pin = re.fullmatch(f"{num},{num}", coords) if isinstance(coords, str) else None
    # A missing or misplaced pin falls back to the town centre.
    pin = pin.groups() if pin and in_box("Panama", *map(float, pin.groups())) else None
    return estate(soup, url, "Panama", crumbs[1]["name"], kind, fields.get("Sale Price"),
                  plot, address.get("addressLocality"), address.get("addressRegion"),
                  ".carousel-item img", pin, fields.get("Bedrooms", ""))

SOURCES = {   # key: (country code, country, rb, display name, enumerate, parse detail page)
    "casasolution": ("pa", "Panama", "src:pacific-casasolution", "Casa Solution", casa_urls, casa_page),
    "bluezone": ("cr", "Costa Rica", "src:pacific-bluezone", "Blue Zone Realty", blue_urls, blue_page),
    "osa": ("cr", "Costa Rica", "src:pacific-osa", "Osa Tropical Properties", osa_urls, osa_page),
    "panamare": ("pa", "Panama", "src:pacific-panamare", "PanamaRE", panamare_urls, panamare_page),
    "remax-ni": ("ni", "Nicaragua", "src:pacific-remax-ni", "RE/MAX Nicaragua", remax_urls, remax_page),
    "fn-vanuatu": ("vu", "Vanuatu", "src:pacific-fn-vanuatu", "First National Vanuatu", fn_urls, fn_page),
    "ljhooker-vu": ("vu", "Vanuatu", "src:pacific-ljhooker-vu", "LJ Hooker Vanuatu", ljh_urls, ljh_page),
    "pros-fiji": ("fj", "Fiji", "src:pacific-pros-fiji", "Professionals Fiji", pf_urls, pf_page),
}

REMOVALS = {"outside estate scope", "gone (404)", "not for sale", "commercial"}

def needs_area_review(key, entry):
    return (key in ESTATES and entry.get("c", {}).get("tp") == "land"
            and entry.get("area_version") != ESTATE_AREA_VERSION)

def stale(entry, lastmod, today, key=None):
    if needs_area_review(key, entry): return True
    if entry.get("card"): return True       # a search card stands in until the detail page loads
    if "c" not in entry and entry.get("why") not in REMOVALS: return True  # includes legacy ambiguous skips
    if lastmod: return entry.get("lm") != lastmod
    return (time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(entry["at"], "%Y-%m-%d"))) > REFRESH_DAYS * 86400

def entry(lastmod, today, c):
    return {"lm": lastmod, "at": today, **({"c": c} if isinstance(c, dict) else {"why": c or "no price or location"})}

def scrape(key, f, cache, max_per_source, max_new, today):
    """-> (candidates, report, status). cache[url] = {"lm", "at", "c" | "why", "card"?, "area_version"?}.
    status (for merge): complete - a complete refresh, so rows not in it can go; listed - every listing URL when
    the enumeration was checked and whole, else None; removed - URLs confirmed gone, sold, rented or commercial;
    thin - URLs whose candidate is only a search card or a stale detail;
    parse_rejections - fresh detail parses that failed without confirming removal."""
    cc, cf, rb, name, urls_fn, page_fn = SOURCES[key]
    rep = {"source": name, "country": cf, "enumerated": 0, "fetched": 0, "parsed": 0, "from_cache": 0,
           "skipped": Counter(), "errors": 0, "parse_rejections": 0, "blocked": None, "mode": "detail", "complete": False}
    status = {"complete": False, "listed": None, "removed": set(), "thin": set(), "parse_rejections": 0}
    f.stats = Counter()
    cut = None
    try:
        try:
            urls = urls_fn(f)
        except CutShort as e:
            urls, cut = e.urls, str(e)
        if not urls: raise ValueError(cut or "no listing URLs")
    except Blocked as e:
        rep["blocked"] = str(e); log(f"  {name}: skipped, {e}")
        return [], rep, status
    except (requests.RequestException, ValueError, TypeError, AttributeError) as e:
        rep["blocked"] = f"enumeration failed: {e.__class__.__name__}: {e}"; log(f"  {name}: {rep['blocked']}")
        return [], rep, status
    urls = list(dict(urls).items())
    if max_per_source: urls = urls[:max_per_source]
    elif cut:
        log(f"  {name}: enumeration cut short ({cut}), {len(urls)} URLs treated as partial")
    elif len(urls) < KEEP_SHARE * len(cache):
        log(f"  {name}: {len(urls)} URLs vs {len(cache)} cached - enumeration looks cut short, treated as partial")
    else:
        status["listed"] = {u for u, _ in urls}
    rep["enumerated"] = len(urls)
    due = [u for u, lm in urls if u not in cache or stale(cache[u], lm, today, key)]

    def priority(u):
        # Within the existing budget, revisit likely subdivisions before ordinary stale entries.
        if u not in cache: return 0
        if needs_area_review(key, cache[u]):
            c = cache[u]["c"]
            if MULTI_LOT.search(c["title"] + " " + (c.get("desc") or "")): return 1
        return 2
    todo = sorted(due, key=priority)[:max_new]
    pending = set(due)
    lastmods, fails = dict(urls), 0
    for u in todo:
        if rep["mode"] != "detail": break
        lm = lastmods[u]
        try:
            soup = f.get(u)
        except Disallowed:
            rep["skipped"]["robots.txt disallows"] += 1
            continue
        except Blocked as e:
            rep["blocked"] = str(e); log(f"  {name}: stopped, {e}")
            break
        except (requests.Timeout, requests.ConnectionError) as e:
            rep["errors"] += 1; fails += 1
            log(f"  {name}: {u}: {e.__class__.__name__}")
            if key == "pros-fiji" and fails >= 3:
                rep["mode"] = "search fallback"; log(f"  {name}: detail pages keep failing, using search results")
            continue
        except requests.RequestException as e:
            rep["errors"] += 1; log(f"  {name}: {u}: {e}")
            continue
        rep["fetched"] += 1; fails = 0
        try:
            c = "gone (404)" if soup is None else page_fn(soup, u)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            status["parse_rejections"] += 1
            rep["errors"] += 1; log(f"  {name}: {u}: parse error {e.__class__.__name__}: {e}")
            continue
        if not isinstance(c, dict) and c not in REMOVALS:
            status["parse_rejections"] += 1
            rep["skipped"][c or "no price or location"] += 1
            # Keep the last good detail and its old freshness markers. A first-time
            # miss stays due, behind URLs we haven't tried yet.
            if u not in cache: cache[u] = entry(lm, today, c)
            continue
        cache[u] = entry(lm, today, c)
        # Only a successful full parse can certify a cached land area.
        if key in ESTATES and isinstance(c, dict) and c["tp"] == "land":
            cache[u]["area_version"] = ESTATE_AREA_VERSION
        pending.remove(u)
    if rep["mode"] == "search fallback" and not rep["blocked"]:
        try:
            for u, c in pf_search(f, max_per_source).items():
                # Cards only fill gaps: a detail entry (even a stale one) is better than a town-level card.
                if u in lastmods and (u not in cache or cache[u].get("card")):
                    cache[u] = {**entry(lastmods[u], today, c), "card": True}
        except (Blocked, requests.RequestException, ValueError) as e:
            rep["blocked"] = f"search fallback failed: {e}"; log(f"  {name}: {rep['blocked']}")
    if status["listed"] is not None:          # listings that left a checked, whole enumeration
        for u in set(cache) - status["listed"]: del cache[u]
    status["complete"] = rep["complete"] = status["listed"] is not None and not rep["blocked"] and not pending
    out = []
    for u, _ in urls:
        e = cache.get(u)
        if e is None: continue
        if "c" in e:
            c = e["c"]
            if u not in todo or u in pending:
                rep["from_cache"] += 1
                if (needs_area_review(key, e) and c.get("plot_m2")
                        and individual_lot_price(c["title"], c.get("desc") or "", c["usd"], c["plot_m2"])):
                    c = dict(c, plot_m2=None)
            out.append(c)
            if u in pending: status["thin"].add(u)
        elif u not in pending or e.get("card"):
            rep["skipped"][e["why"]] += 1
            if u not in pending and e["why"] in REMOVALS: status["removed"].add(u)
    rep["parsed"] = len(out)
    rep["parse_rejections"] = status["parse_rejections"]
    rep["http"] = {str(k): v for k, v in sorted(f.stats.items(), key=str)}
    rep["skipped"] = dict(rep["skipped"])
    log(f"  {name}: {rep['enumerated']} URLs, {rep['fetched']} fetched, {rep['from_cache']} cached, "
        f"{len(out)} rows, skipped {rep['skipped']}, {rep['errors']} errors, HTTP {rep['http']}"
        + ("" if rep["complete"] else " (partial)"))
    return out, rep, status

def dedupe(cands):
    """[(key, candidate)] -> same list without repeats: within a source by listing id, across sources on
    (country, type, price rounded to USD 1,000, area to 3 significant figures, town). Earlier entries win.
    Same-priced identical lots of one development at one agency are separate listings, so the second
    key only applies across sources."""
    seen_id, seen_kv, out = set(), {}, []
    for key, c in cands:
        ref = str(c.get("id") or "").strip()
        if ref and (key, ref) in seen_id: continue
        tp, usd, town = c.get("tp"), c.get("usd"), norm(c.get("town"))
        m2 = c.get("plot_m2") if tp == "land" else c.get("living_m2") or c.get("plot_m2")
        if ref and tp and town and usd and m2:
            match = (SOURCES[key][1], tp, round(usd, -3), float(f"{m2:.3g}"), town)
            if seen_kv.setdefault(match, key) != key: continue
        if ref: seen_id.add((key, ref))
        out.append((key, c))
    return out

def to_row(key, c, today):
    """Candidate -> listings.json row (the italy_homes.py layout plus foreign_friction / coast_side)."""
    _, cf, rb, name, _, _ = SOURCES[key]
    price = c["price"]
    row = {"cf": cf, "rg": (c.get("region") or "")[:40], "a": (c.get("town") or "")[:40], "tp": c["tp"], "t": c["t"],
           "beds": c.get("beds"), "usd": c["usd"], "cur": price[1], "lp": str(int(round(price[0]))),
           "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "u": c["u"], "name": c["title"][:140],
           "desc": c.get("desc") or "", "imgs": c.get("imgs") or [], "perks": [], "r": 50, "rb": rb,
           "source": name, "foreign_note": FOREIGN[cf], "foreign_friction": FRICTION[cf],
           "first_seen": today, "loc_approx": bool(c.get("approx"))}
    living, plot = c.get("living_m2"), c.get("plot_m2")
    m2 = plot if c["tp"] == "land" else living
    if m2: row["m2"] = m2
    if living and c["tp"] != "land": row["living_m2"] = living
    if plot: row["plot_m2"] = plot; row["ac"] = round(plot / 4046.86, 3)
    if key in ESTATES and plot:
        sig, km = signals(c["title"] + " " + row["desc"], row["lat"], row["lon"], row["ac"], cf)
        if len(sig) >= 2: row.update(ca_signals=sig, pacific_km=km)
    if cf == "Panama" and c.get("rop"):
        row["tenure"] = "rights of possession"
    if c.get("side"): row["coast_side"] = c["side"]
    return row

def merge(path, fresh, today, dest=None):
    """fresh[key] = scrape status plus "rows" -> each source's rows updated,
    written to dest (default path) when anything changed. Returns {key: (rows now, rows before)} for the
    sources that changed."""
    d = shards.read_json(path)
    rb0 = lambda r: (r.get("rb") or "").split("+")[0]
    merged = {}
    for key, (_, cf, rb, name, _, _) in SOURCES.items():
        if key not in fresh: continue
        st = fresh[key]
        rows, held = st["rows"], [r for r in d if rb0(r) == rb]
        if not rows:
            if held: log(f"  {name}: zero candidates, keeping {len(held)} held rows")
            continue
        listed, removed, thin = st.get("listed"), st.get("removed") or set(), st.get("thin") or set()
        complete = bool(st.get("complete") and len(rows) >= KEEP_SHARE * len(held))
        if st.get("complete") and not complete and held:
            log(f"  {name}: {len(rows)} rows vs {len(held)} held - only confirmed removals applied")
        if listed is not None and len(listed) < KEEP_SHARE * len(held):
            listed = None
        old = {r["u"]: r for r in held}
        new = {}
        for row in rows:
            prev = old.get(row["u"])
            if prev and row["u"] in thin:          # a card or stale detail never replaces a held row
                new[row["u"]] = prev; continue
            if prev:
                row["first_seen"] = prev.get("first_seen") or today
                if cf == "Panama" and prev.get("tenure_verified"):
                    row.update(tenure=prev["tenure"], tenure_verified=True)
                if prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
                    for k in CARRY:
                        if k in prev: row[k] = prev[k]
            new[row["u"]] = row
        now = []
        for r in held:      # in place; a partial run keeps the rows it didn't reach unless confirmed removed
            if r["u"] in new: now.append(new.pop(r["u"]))
            elif not (complete or r["u"] in removed or (listed is not None and r["u"] not in listed)): now.append(r)
        now += new.values()
        # A partial fetch can still prune many held URLs via a seemingly whole
        # sitemap. Compare the proposed inventory, not the bounded fetch count.
        rejected = st.get("parse_rejections", 0)
        if rejected and len(now) < MIN_SHARE_WITH_REJECTIONS * len(held):
            log(f"  {name}: keeping {len(held)} held rows, merge would leave {len(now)} "
                f"with {rejected} parse rejections")
            continue
        # clean_listings.py moves foreign_note to a sidecar, so a held row without one matches a fresh row with it
        same = lambda a, b: a == b or ("foreign_note" not in b and {k: v for k, v in a.items() if k != "foreign_note"} == b)
        if len(now) == len(held) and all(map(same, now, held)): continue
        d = [r for r in d if rb0(r) != rb] + now
        merged[key] = (len(now), len(held))
    if merged:
        dest = dest or path
        with open(dest + ".tmp", "w") as fh:
            json.dump(d, fh, separators=(",", ":"), ensure_ascii=False)
        shards.replace_file(dest + ".tmp", dest)
    return merged

def check_listings(path, n):
    """ValueError unless path holds a JSON list of n listing rows."""
    with open(path) as fh:
        d = json.load(fh)
    if not isinstance(d, list) or len(d) != n or not all(isinstance(r, dict) and r.get("u") for r in d):
        raise ValueError(f"{path}: expected {n} rows, got {len(d) if isinstance(d, list) else type(d).__name__}")

def publish(listings, fresh, today):
    """Merge and run global_distances.py on a temporary copy next to listings, check it, then swap it in.
    Raises (leaving listings untouched) on any failure."""
    with locked_listings(listings) as check_unchanged:
        return _publish_locked(listings, fresh, today, check_unchanged)

def _publish_locked(listings, fresh, today, check_unchanged):
    fd, tmp = tempfile.mkstemp(prefix=".pacific-", suffix="-listings.json", dir=os.path.dirname(os.path.abspath(listings)))
    os.close(fd)
    try:
        merged = merge(listings, fresh, today, dest=tmp)
        if merged:
            with open(tmp) as fh: n = len(json.load(fh))
            rc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), tmp]).returncode
            if rc: raise RuntimeError(f"global_distances.py exited {rc}")
            check_listings(tmp, n)
            os.chmod(tmp, os.stat(listings).st_mode & 0o7777 if os.path.exists(listings) else 0o644)
            check_unchanged()
            shards.replace_file(tmp, listings)
        return merged
    finally:
        if os.path.exists(tmp): os.remove(tmp)
        if os.path.exists(tmp + ".tmp"): os.remove(tmp + ".tmp")

def overlaps(a, b):
    if os.path.realpath(a) == os.path.realpath(b): return True
    try:
        return os.path.samefile(a, b)  # hard links and case-insensitive filesystems
    except FileNotFoundError:
        return False

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--countries", default="pa,cr,ni,vu,fj")
    ap.add_argument("--portals", help="comma-separated source keys: " + ", ".join(SOURCES))
    ap.add_argument("--budget-minutes", "--max-minutes", type=float, help="total crawl budget")
    ap.add_argument("--max-per-source", "--limit", type=int, default=0, help="only the first N listing URLs per source")
    ap.add_argument("--max-new", type=int, default=MAX_NEW, help="detail pages to fetch per source per run")
    ap.add_argument("--dry-run", action="store_true", help="don't touch listings.json or the cache")
    ap.add_argument("--out", help="also write {report, rows} JSON here")
    ap.add_argument("--listings", default=PATH)
    ap.add_argument("--cache", default=CACHE)
    a = ap.parse_args(argv)
    if a.out and (overlaps(a.out, a.listings) or overlaps(a.out, a.cache)):
        ap.error("--out must be separate from --listings and --cache")
    if not a.dry_run and any(overlaps(a.listings, p) for p in (a.cache, a.cache + ".tmp")):
        ap.error("--cache and its temporary file must be separate from --listings")
    want = {c.strip() for c in a.countries.split(",") if c.strip()}
    portals = {k.strip() for k in a.portals.split(",")} if a.portals else set(SOURCES)
    if portals - SOURCES.keys(): ap.error("unknown portal")
    if a.max_per_source < 0 or a.max_new < 0: ap.error("negative page limit")
    deadline = None
    if a.budget_minutes is not None:
        if not 0 < a.budget_minutes * 60 < math.inf: ap.error("invalid crawl budget")
        deadline = time.monotonic() + a.budget_minutes * 60
    today = time.strftime("%Y-%m-%d")
    try:
        with open(a.cache) as fh: cache = {} if a.dry_run else json.load(fh)
    except (OSError, ValueError):
        cache = {}
    cands, reports, status = [], {}, {}
    for key, (cc, *_rest) in SOURCES.items():
        if cc not in want or key not in portals: continue
        if deadline is not None and time.monotonic() >= deadline: break
        f = Fetcher()
        f.deadline = deadline
        got, reports[key], status[key] = scrape(key, f, cache.setdefault(key, {}), a.max_per_source,
                                                a.max_per_source or a.max_new, today)
        cands += [(key, c) for c in got]
    # A stale detail or fallback card cannot establish or lose a duplicate match.
    kept = dedupe([(k, c) for k, c in cands if c["u"] not in status[k]["thin"]])
    kept.extend((k, c) for k, c in cands if c["u"] in status[k]["thin"])
    if len(kept) < len(cands): log(f"  dropped {len(cands) - len(kept)} duplicate listings")
    kept_ids = {id(c) for _, c in kept}
    for key, c in cands:
        if id(c) not in kept_ids: status[key]["removed"].add(c["u"])    # listed by another source (or twice)
    fresh = {k: {**status[k], "rows": []} for k in reports}
    for key, c in kept: fresh[key]["rows"].append(to_row(key, c, today))
    for key, st in fresh.items(): reports[key]["rows"] = len(st["rows"])
    if a.out:
        with open(a.out, "w") as fh:
            json.dump({"generated": today, "report": reports,
                       "rows": [r for st in fresh.values() for r in st["rows"]]}, fh, indent=1, ensure_ascii=False)
    if a.dry_run:
        log(f"pacific-tax-haven: dry run, {sum(len(st['rows']) for st in fresh.values())} rows, nothing merged")
        return reports
    os.makedirs(os.path.dirname(a.cache), exist_ok=True)
    with open(a.cache + ".tmp", "w") as fh:
        json.dump(cache, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(a.cache + ".tmp", a.cache)
    try:
        merged = publish(a.listings, fresh, today)
    except (OSError, ValueError, RuntimeError) as e:
        log(f"pacific-tax-haven: {e.__class__.__name__}: {e} - {a.listings} left unchanged")
        sys.exit(1)
    log("pacific-tax-haven: merged " + (", ".join(f"{SOURCES[k][3]} {n} ({h} before)" for k, (n, h) in merged.items())
                                       or "nothing"))
    return reports

if __name__ == "__main__":
    main()
