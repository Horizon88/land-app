"""Island markets from open agency sites: Vanuatu, Cook Islands, Grenada and St. Lucia -> per-country shards.

python scripts/caribbean_pacific_islands.py --limit 5 --dry-run
python scripts/caribbean_pacific_islands.py --countries vu,ck --max-minutes 30
python scripts/caribbean_pacific_islands.py --portals realtystlucia,remax-caribbean --max-new 200

Sources (plain HTML, enumerated from sitemaps or index pages, checked Dec 2026):
  vu  raywhitevanuatu.com        estate_property-sitemap.xml   WP Residence; Product JSON-LD pins
  vu  myvanuatu.vu               estate_property-sitemap.xml   same theme, carries the Ray White feed
  vu  iproperty.vu               wp-sitemap-posts-properties-1 Estatik fields, VUV prices
  vu  vanuatulistings.com        sitemap.xml /listing/<uuid>   aggregator (sale + rent), RealEstateListing JSON-LD
  ck  jefftikitaurealestate.com  /listings?category=...        index cards (status badges) -> JSON-LD details
  ck  cookislands-realestate.com /homes and /land indexes      Squarespace pages, NZD asking prices
  gd  realpropertygrenada.com    sitemap.xml /property/<slug>/<n>
  gd  altmangrenada.realestate   sitemap.xml /property/<slug>  robots Crawl-delay 2; St Vincent listings skipped
  gd  remax-caribbeanislands.com sitemap.xml /grenada/ and /st-lucia/ paths (one source, two countries)
  lc  realtystlucia.com          property-sitemap.xml          Houzez; data-map pins
  lc  7thheavenproperties.com    /real-estate/<country>/page/N archives (St. Lucia and Grenada)
  lc  ghgrealestate.com          /wp-json/wp/v2/properties     Houzez REST records (pins, units); page confirms
  lc  paradisepropertiesstlucia.com /real-estate/properties/index/1?page=N  sale index; USD + EC$, no pins
Not used: waterfront.com.vu and copalrealestate.com (HTTP 403), remaxgrenada.com (503), terracaribbean.com
(403 on its sitemap and home page), caribbeanrealestatemls.com (its terms forbid bulk extraction; it
offers an account-gated feed instead), coralreefstlucia.com (a client-side app whose pages carry no price;
the data is only behind its keyed database API), realestate.co.nz (its terms forbid automated access by
listing aggregators; it carries most Cook Islands ads) and chestertonsstlucia.com (HTTP 502).

Politeness: pacific_tax_haven.Fetcher - one UA naming the project, robots.txt honoured, at least 1.5 s
between requests to a host (or the robots Crawl-delay if longer), retries only on timeouts / 5xx. A 403,
429 or challenge page stops that source for the run; nothing tries to get around it.

Only for-sale listings: rentals, sold / under offer / under contract and commercial property (businesses,
hotels, resorts, offices, shops) are skipped. Coordinates come from the page when it carries the listing's
own pin and the pin falls inside the country's box (BOX); otherwise from PLACES, a hand-made table of
town / district / island centres, and the row is marked loc_approx. Prices are converted with FX below.

Rows get rb "src:caribpac-<portal>" and an upsert only ever touches rows with its own rb, so the Vanuatu rows
from pacific_tax_haven.py (First National, LJ Hooker) and realtor_pacific_scrape.py stay as they are. A
listing that unambiguously duplicates a row another source already holds (similar price and size, supported
by town or title) is not added. Our own rows are dropped only on confirmed removal: the page is
gone (404), sold, rented or commercial, or the URL left a sitemap that was read whole.

Each run fetches at most --max-new detail pages per portal that are not in the cache
(data/caribbean_pacific_islands_cache.json, keyed by URL and sitemap lastmod; pages without a lastmod are
refetched after REFRESH_DAYS), so the first full crawl is spread over several runs. --dry-run reads no
cache and writes nothing.
"""
import argparse, datetime, html, json, math, os, re, sys, tempfile, time, unicodedata
from collections import Counter
from urllib.parse import urljoin, urlparse, urlsplit

import requests

if __package__:
    from . import shards
    from .scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from .listings_update import edit_listings
    from .pacific_tax_haven import (Blocked, CARRY, COMMERCIAL, COMMERCIAL_TITLE, CutShort, Disallowed, Fetcher,
                                    PATH, ROOT, UNITS, area_m2, blurb, detail_matches, for_sale, jsonld,
                                    GONE, ListingHistory, MIXED_USE, RENT_UNIT, alias_time, commercial_title, gone,
                                    PRICE_ON_REQUEST, public_images, redact_cached_contacts, redact_title,
                                    sitemap, text, withdrawal_evidence)
    from .view_fields import TOWN_PIN
else:
    import shards
    from scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from listings_update import edit_listings
    from pacific_tax_haven import (Blocked, CARRY, COMMERCIAL, COMMERCIAL_TITLE, CutShort, Disallowed, Fetcher,
                                   PATH, ROOT, UNITS, area_m2, blurb, detail_matches, for_sale, jsonld,
                                   GONE, ListingHistory, MIXED_USE, RENT_UNIT, alias_time, commercial_title, gone,
                                   PRICE_ON_REQUEST, public_images, redact_cached_contacts, redact_title,
                                   sitemap, text, withdrawal_evidence)
    from view_fields import TOWN_PIN

CACHE = os.path.join(ROOT, "data", "caribbean_pacific_islands_cache.json")
REFRESH_DAYS, MAX_NEW, KEEP_SHARE, MIN_USD, MAX_USD = 14, 80, 0.5, 5_000, 60_000_000
COUNTRIES = {"vu": "Vanuatu", "ck": "Cook Islands", "gd": "Grenada", "lc": "St. Lucia"}

# ---------------------------------------------------------------- money
# USD per unit, mid-market mid-December 2026, rounded (VUV as in pacific_tax_haven.py). XCD is pegged at 2.70.
FX = {"USD": 1.0, "VUV": 1 / 120, "NZD": 0.57, "XCD": 1 / 2.7, "AUD": 0.64, "EUR": 1.08, "GBP": 1.27, "CAD": 0.72}
NOT_IN_WORD = r"(?<![a-z])"     # codes can follow the number without a space: '$333,000XCD'
CURRENCIES = ((rf"EC\s?\$|{NOT_IN_WORD}XCD\b|{NOT_IN_WORD}ECD\b|\bEC dollars?\b", "XCD"),
              (rf"{NOT_IN_WORD}VUV\b|{NOT_IN_WORD}VT\b|\bvatu\b", "VUV"),
              (rf"NZ\s?\$|{NOT_IN_WORD}NZD\b", "NZD"), (rf"A\$|AU\$|{NOT_IN_WORD}AUD\b", "AUD"),
              (rf"{NOT_IN_WORD}EUR\b|€", "EUR"), (rf"£|{NOT_IN_WORD}GBP\b", "GBP"),
              (rf"C\$|CA\$|{NOT_IN_WORD}CAD\b", "CAD"),
              (rf"US\s?\$|{NOT_IN_WORD}USD?\b|\bUS dollars?\b", "USD"), (r"\$", None))
AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(million|mil|mn|m|k)(?![a-z\d²]))?", re.I)


def parse_price(s, dollar="USD"):
    """'US$ 450,000' / 'EC$1.2m' / 'VT 27,000,000' / 'NZ$ 850,000' / '$375,000 XCD' -> (amount, currency) or None.
    A bare "$" is the site's own dollar (dollar=None rejects it). The currency is the one written right before
    or after the amount ('USD 175,000 (EC$ 472,500)' is USD 175,000); else the string's only currency."""
    s = " ".join(html.unescape(str(s or "")).replace("\xa0", " ").split())
    def value(m, cur):
        n = float(m[1].replace(",", "")) * {"million": 1e6, "mil": 1e6, "mn": 1e6, "m": 1e6, "k": 1e3}.get((m[2] or "").lower(), 1)
        return (n, cur) if n > 0 else None
    amounts = [m for m in AMOUNT.finditer(s) if float(m[1].replace(",", "")) > 0]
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


def norm(s):
    s = unicodedata.normalize("NFKD", html.unescape(s or "")).encode("ascii", "ignore").decode()
    s = s.replace("'", "").replace("`", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def log(*a): print(*a, file=sys.stderr, flush=True)

# ---------------------------------------------------------------- places
# Lat/lon bounds that reject a bad map pin (an office pin abroad, a theme default, a swapped sign).
BOX = {"Vanuatu": (-20.3, -13.0, 166.5, 170.3), "Cook Islands": (-22.0, -8.9, -166.0, -157.3),
       "Grenada": (11.95, 12.56, -61.85, -61.35), "St. Lucia": (13.70, 14.12, -61.10, -60.86)}


def in_box(cf, lat, lon):
    if lat is None or lon is None: return False
    try: lat, lon = float(lat), float(lon)
    except (TypeError, ValueError): return False
    if not (math.isfinite(lat) and math.isfinite(lon)): return False
    la0, la1, lo0, lo1 = BOX[cf]
    return la0 <= lat <= la1 and lo0 <= lon <= lo1

# Town / district / island centres: name -> (region, lat, lon). The region is the island (Vanuatu, Cook
# Islands), parish (Grenada) or quarter (St. Lucia). Longer names are matched first, so 'Westerhall Point'
# wins over 'Westerhall' and a town over its parish; region names themselves come last.
PLACES = {
    "Vanuatu": {
        "second lagoon": ("Efate", -17.756, 168.334), "first lagoon": ("Efate", -17.750, 168.322),
        "erakor": ("Efate", -17.765, 168.335), "elluk": ("Efate", -17.735, 168.335),
        "bellevue": ("Efate", -17.745, 168.325), "tassiriki": ("Efate", -17.722, 168.318),
        "malapoa": ("Efate", -17.725, 168.300), "nambatri": ("Efate", -17.735, 168.311),
        "tebakor": ("Efate", -17.738, 168.325), "colardeau": ("Efate", -17.727, 168.302),
        "seaside": ("Efate", -17.733, 168.310), "paray": ("Efate", -17.733, 168.318),
        "paradise point": ("Efate", -17.770, 168.300), "eratap": ("Efate", -17.790, 168.370),
        "dream cove": ("Efate", -17.700, 168.260), "narpow": ("Efate", -17.775, 168.305),
        "pango": ("Efate", -17.776, 168.290), "bukura": ("Efate", -17.787, 168.345),
        "teouma": ("Efate", -17.790, 168.400), "klems hill": ("Efate", -17.700, 168.280),
        "mele": ("Efate", -17.690, 168.270), "rentapao": ("Efate", -17.730, 168.450),
        "white sands": ("Efate", -17.790, 168.470), "whitesands": ("Efate", -17.790, 168.470),
        "eton": ("Efate", -17.750, 168.530), "havannah": ("Efate", -17.560, 168.270),
        "undine bay": ("Efate", -17.530, 168.350), "moso": ("Efate", -17.530, 168.250),
        "lelepa": ("Efate", -17.600, 168.210), "tagabe": ("Efate", -17.720, 168.310),
        "anabrou": ("Efate", -17.735, 168.320), "mangaliliu": ("Efate", -17.640, 168.180),
        "takara": ("Efate", -17.550, 168.450), "onesua": ("Efate", -17.530, 168.470),
        "forari": ("Efate", -17.680, 168.550), "nguna": ("Efate", -17.450, 168.350),
        "port vila": ("Efate", -17.734, 168.322),
        "luganville": ("Espiritu Santo", -15.512, 167.177), "aore": ("Espiritu Santo", -15.580, 167.170),
        "port olry": ("Espiritu Santo", -15.040, 167.070), "lenakel": ("Tanna", -19.530, 169.270),
        "lakatoro": ("Malekula", -16.100, 167.420),
        "espiritu santo": ("Espiritu Santo", -15.400, 166.900), "santo": ("Espiritu Santo", -15.512, 167.177),
        "tanna": ("Tanna", -19.520, 169.350), "malekula": ("Malekula", -16.200, 167.500),
        "pentecost": ("Pentecost", -15.700, 168.180), "ambae": ("Ambae", -15.400, 167.850),
        "epi": ("Epi", -16.700, 168.250), "erromango": ("Erromango", -18.800, 169.100),
        "ambrym": ("Ambrym", -16.250, 168.120), "aneityum": ("Aneityum", -20.200, 169.800),
        "maewo": ("Maewo", -15.200, 168.120), "paama": ("Paama", -16.450, 168.230),
        "efate": ("Efate", -17.680, 168.380),
    },
    "Cook Islands": {
        "avarua": ("Rarotonga", -21.207, -159.775), "avatiu": ("Rarotonga", -21.205, -159.785),
        "atupa": ("Rarotonga", -21.206, -159.785), "nikao": ("Rarotonga", -21.205, -159.800),
        "black rock": ("Rarotonga", -21.210, -159.820),
        "blackrock": ("Rarotonga", -21.210, -159.820), "ruaau": ("Rarotonga", -21.220, -159.825),
        "arorangi": ("Rarotonga", -21.230, -159.825), "akaoa": ("Rarotonga", -21.245, -159.830),
        "rutaki": ("Rarotonga", -21.265, -159.800), "vaimaanga": ("Rarotonga", -21.262, -159.790),
        "titikaveka": ("Rarotonga", -21.268, -159.760), "tikioki": ("Rarotonga", -21.270, -159.745),
        "muri": ("Rarotonga", -21.245, -159.725), "ngatangiia": ("Rarotonga", -21.235, -159.735),
        "turangi": ("Rarotonga", -21.225, -159.730), "matavera": ("Rarotonga", -21.217, -159.737),
        "pue": ("Rarotonga", -21.210, -159.745), "tupapa": ("Rarotonga", -21.205, -159.760),
        "takitumu": ("Rarotonga", -21.250, -159.740), "amuri": ("Aitutaki", -18.830, -159.790),
        "arutanga": ("Aitutaki", -18.860, -159.790), "vaipae": ("Aitutaki", -18.870, -159.770),
        "rarotonga": ("Rarotonga", -21.230, -159.780), "aitutaki": ("Aitutaki", -18.855, -159.785),
        "atiu": ("Atiu", -19.990, -158.120), "mangaia": ("Mangaia", -21.920, -157.930),
    },
    "Grenada": {
        "st georges": ("St. George", 12.056, -61.752), "grand anse": ("St. George", 12.030, -61.760),
        "morne rouge": ("St. George", 12.023, -61.770), "true blue": ("St. George", 12.007, -61.775),
        "lance aux epines": ("St. George", 11.998, -61.763), "lanse aux epines": ("St. George", 11.998, -61.763),
        "prickly bay": ("St. George", 12.003, -61.763), "point salines": ("St. George", 11.995, -61.790),
        "calliste": ("St. George", 12.010, -61.780), "egmont": ("St. George", 12.020, -61.730),
        "fort jeudy": ("St. George", 12.005, -61.720), "petite calivigny": ("St. George", 12.015, -61.725),
        "calivigny": ("St. George", 12.010, -61.728), "mount hartman": ("St. George", 12.010, -61.745),
        "woburn": ("St. George", 12.020, -61.738), "belmont": ("St. George", 12.035, -61.748),
        "westerhall point": ("St. David", 12.020, -61.700), "westerhall": ("St. David", 12.030, -61.700),
        "la sagesse": ("St. David", 12.030, -61.680), "perdmontemps": ("St. David", 12.060, -61.690),
        "bacolet": ("St. Andrew", 12.060, -61.640), "grenville": ("St. Andrew", 12.122, -61.624),
        "gouyave": ("St. John", 12.164, -61.729), "victoria": ("St. Mark", 12.190, -61.705),
        "sauteurs": ("St. Patrick", 12.218, -61.640), "levera": ("St. Patrick", 12.220, -61.615),
        "bathway": ("St. Patrick", 12.210, -61.610), "hillsborough": ("Carriacou", 12.481, -61.456),
        "tyrrel bay": ("Carriacou", 12.455, -61.490), "harvey vale": ("Carriacou", 12.460, -61.480),
        "petite martinique": ("Carriacou", 12.525, -61.385), "carriacou": ("Carriacou", 12.490, -61.450),
        "st george": ("St. George", 12.050, -61.740), "st david": ("St. David", 12.050, -61.670),
        "st andrew": ("St. Andrew", 12.130, -61.660), "st patrick": ("St. Patrick", 12.200, -61.640),
        "st john": ("St. John", 12.150, -61.720), "st mark": ("St. Mark", 12.190, -61.690),
        "grenada": ("", 12.110, -61.680),
    },
    "St. Lucia": {
        "rodney bay": ("Gros Islet", 14.075, -60.950), "rodney heights": ("Gros Islet", 14.070, -60.945),
        "cap estate": ("Gros Islet", 14.100, -60.935), "cap maison": ("Gros Islet", 14.095, -60.940),
        "the landings": ("Gros Islet", 14.085, -60.945), "cas en bas": ("Gros Islet", 14.085, -60.925),
        "bois dorange": ("Gros Islet", 14.058, -60.958), "bonne terre": ("Gros Islet", 14.070, -60.945),
        "la feuille": ("Gros Islet", 14.060, -60.935), "monchy": ("Gros Islet", 14.055, -60.935),
        "marisule": ("Gros Islet", 14.045, -60.965), "beausejour": ("Gros Islet", 14.070, -60.945),
        "corinth": ("Gros Islet", 14.040, -60.950), "reduit": ("Gros Islet", 14.070, -60.955),
        "labrellotte": ("Gros Islet", 14.050, -60.965), "smugglers cove": ("Gros Islet", 14.095, -60.940),
        "pigeon island": ("Gros Islet", 14.090, -60.965), "grande riviere": ("Gros Islet", 14.030, -60.930),
        "trouya": ("Gros Islet", 14.075, -60.940), "massade": ("Gros Islet", 14.075, -60.945),
        "choc": ("Castries", 14.035, -60.970), "sunny acres": ("Castries", 14.030, -60.975),
        "vigie": ("Castries", 14.020, -60.995), "la toc": ("Castries", 13.995, -61.010),
        "morne fortune": ("Castries", 13.995, -60.995), "sans soucis": ("Castries", 14.005, -60.985),
        "ciceron": ("Castries", 13.990, -61.000), "bisee": ("Castries", 14.025, -60.975),
        "entrepot": ("Castries", 14.000, -60.970), "la clery": ("Castries", 14.025, -60.980),
        "bocage": ("Castries", 14.025, -60.970), "marigot bay": ("Castries", 13.966, -61.025),
        "marigot": ("Castries", 13.966, -61.025), "garrand": ("Babonneau", 14.020, -60.930),
        "anse chastanet": ("Soufriere", 13.865, -61.075), "jalousie": ("Soufriere", 13.832, -61.068),
        "sugar beach": ("Soufriere", 13.832, -61.068), "fond doux": ("Soufriere", 13.840, -61.050),
        "cedar heights": ("Vieux Fort", 13.745, -60.955), "augier": ("Vieux Fort", 13.760, -60.970),
        "savannes bay": ("Vieux Fort", 13.760, -60.930), "beanfield": ("Vieux Fort", 13.735, -60.960),
        "piaye": ("Laborie", 13.760, -61.020), "saltibus": ("Choiseul", 13.790, -61.030),
        "la caye": ("Dennery", 13.930, -60.900), "ti rocher": ("Micoud", 13.830, -60.920),
        "mamiku": ("Micoud", 13.870, -60.900), "praslin": ("Micoud", 13.880, -60.900),
        "mon repos": ("Micoud", 13.850, -60.900), "bois joli": ("Dennery", 13.925, -60.895),
        "au tabor": ("Anse La Raye", 13.945, -61.042), "anse la verdure": ("Anse La Raye", 13.915, -61.057),
        "roseau": ("Anse La Raye", 13.960, -61.025), "la retraite": ("Gros Islet", 14.060, -60.940),
        "gros islet": ("Gros Islet", 14.080, -60.953), "castries": ("Castries", 14.010, -60.990),
        "babonneau": ("Babonneau", 14.000, -60.940), "anse la raye": ("Anse La Raye", 13.940, -61.040),
        "canaries": ("Canaries", 13.905, -61.065), "soufriere": ("Soufriere", 13.856, -61.057),
        "choiseul": ("Choiseul", 13.775, -61.050), "laborie": ("Laborie", 13.750, -60.995),
        "vieux fort": ("Vieux Fort", 13.725, -60.950), "micoud": ("Micoud", 13.820, -60.900),
        "dennery": ("Dennery", 13.915, -60.890),
    },
}
REGIONS = {cf: {norm(r) for r, _, _ in t.values() if r} for cf, t in PLACES.items()}
_PLACE_RX = {cf: [(re.compile(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])"), k) for k in
                  sorted(t, key=lambda k: (k in REGIONS[cf] or k == norm(cf), -len(k)))] for cf, t in PLACES.items()}


def locate(cf, *strings):
    """First string naming a place in PLACES[cf] -> (place key, region, lat, lon), else None. Within a string a
    town beats a region name and a longer name a shorter one; the country's own name only counts when nothing
    else matched."""
    country = None
    for s in strings:
        n = re.sub(r"^inland ", "", norm(s)).replace("saint ", "st ")   # Cook Islands "Inland - Muri"
        if not n: continue
        for rx, k in _PLACE_RX[cf]:
            if rx.search(n):
                if k != norm(cf): return (k, *PLACES[cf][k])
                country = country or (k, *PLACES[cf][k])
    return country


def place(*strings, cf="St. Lucia"):
    """(town, region) from the first string naming a known place; a region name alone gives town=region."""
    hit = locate(cf, *strings)
    if not hit: return None, None
    return hit[0].title().replace("St ", "St. "), hit[1] or None


FOREIGN = {
    "Vanuatu": ("Vanuatu: no personal income tax, no capital gains, inheritance or wealth tax. No freehold for "
                "non-citizens - land is held on registered leases of up to 75 years (renewable), widely used by "
                "foreigners; FIPA approval for some investments. Stamp duty ~7% on lease transfers."),
    "Cook Islands": ("Cook Islands: all land is customary Maori land - foreigners can only take leases (up to 60 "
                     "years) approved by the High Court (Land Division) and the Business Trade and Investment Board; "
                     "no freehold. Territorial-style tax regime with an international financial centre; NZ "
                     "dollar currency."),
    "Grenada": ("Grenada: foreigners can own freehold but need an Alien Landholding Licence (fee ~10% of value, "
                "waived for some investors / CBI); stamp duty and transfer costs ~5-15%. Citizenship by "
                "investment available via approved real estate. No CGT; worldwide tax only for residents."),
    "St. Lucia": ("St. Lucia: freehold open to foreigners with an Alien Landholding Licence (stamp duty ~2% for "
                  "the buyer, vendor's tax 5%); citizenship by investment via approved real estate. No CGT, no "
                  "inheritance tax; property tax is low."),
}
# Same scale as pacific_tax_haven.py (-20 for Vanuatu leases); Cook Islands leases are court-approved only.
FRICTION = {"Vanuatu": -20, "Cook Islands": -25, "Grenada": -10, "St. Lucia": -10}

# ---------------------------------------------------------------- shared parsing helpers
def _int(v):
    m = re.search(r"\d+", str(v or ""))
    return int(m[0]) or None if m else None     # "Bedrooms: 0" on land pages means none given


def _num(v):
    # Commas are thousands separators only. Stripping a decimal comma can
    # turn a perfectly plausible asking price into another one 100 times larger.
    value = str(v).strip()
    if not re.fullmatch(r"-?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)", value, re.ASCII):
        return None
    n = float(value.replace(",", ""))
    return n if math.isfinite(n) else None


def _slug(url): return urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]


def soup_text(node): return " ".join(text(node).split()) if node else ""


def _imgs(urls, base, n=10):
    out = []
    for u in urls:
        if not isinstance(u, str) or not u.strip() or u.startswith("data:"): continue
        u = urljoin(base, u.strip())
        if u.startswith("http") and not re.search(r"logo|avatar|agent[-_]?photo|headshot", u, re.I) and u not in out:
            out.append(u)
    return out[:n]


def _desc(node):
    if not node: return ""
    for t in node.select("style, script, h2, h3, h5"): t.decompose()
    return " ".join(text(node).split())


def ld_nodes(soup):
    for s in soup.select('script[type="application/ld+json"]'):
        try: j = json.loads(s.string or s.get_text(), strict=False)
        except ValueError: continue
        for g in (j if isinstance(j, list) else j.get("@graph", [j]) if isinstance(j, dict) else []):
            if isinstance(g, dict): yield g


# Portal parsers. Each portal has <key>_urls(f) -> [(url, lastmod or None)] and <key>_page(soup, url) -> a raw
# listing dict (u, id, title, kind, status, price, beds, living_m2, plot_m2, town, region, lat, lon, imgs, desc;
# cf on the two-country portals) or a skip reason. finalize() turns the dict into a candidate.

# ---------------------------------------------------------------- Vanuatu
# Island from a locality / address string. Santo and the outer islands first: Efate is the catch-all for the
# Port Vila suburbs and the Efate coast localities the agencies write without the island.
VU_ISLANDS = (
    (r"espiritu santo|\bsanto\b|luganville|\baore\b|riri river|shark bay|port olry|champagne beach|\bmalo\b|"
     r"matevulu|hog harbou?r|lonnoc|segond|solomons? hill|tukutuk", "Espiritu Santo"),
    (r"\btanna\b|lenakel|port resolution", "Tanna"), (r"malekula|malakula|lakatoro|norsup", "Malekula"),
    (r"pentecost", "Pentecost"), (r"\bambae\b", "Ambae"), (r"\bepi\b", "Epi"), (r"erromango", "Erromango"),
    (r"ambrym", "Ambrym"), (r"aneityum|anatom", "Aneityum"), (r"\bmaewo\b", "Maewo"), (r"\bpaama\b", "Paama"),
    (r"\bemae\b", "Emae"), (r"\bgaua\b|vanua lava|\btorba\b", "Torba"),
    (r"\befate\b|port vila|\bvila\b|\bpango\b|\bmele\b|erakor|havannah|tagabe|elluk|bellevue|malapoa|tassiriki|"
     r"\beton\b|bukura|eratap|teouma|klehm|devils? point|mangaliliu|takara|siviri|undine|nambatu|nambatri|numbatri|"
     r"freshwota|seaside|narpow|paradise point|pangona|nabukatau|bladinier|\bmoso\b|lelepa|nguna|rentapau|"
     r"second lagoon|beverly hills|kakula|forari|\bepau\b|white sands|ifira|iririki|anabrou|tebakor|black sand|"
     r"club hippique|emten|stella mare|colardeau|mele maat|melemaat|anglefish|onesua|ohlen|tanoliu|saratoga|shefa", "Efate"),
)


def vu_island(*texts):
    s = norm(" ".join(t for t in texts if t))
    return next((isle for pat, isle in VU_ISLANDS if re.search(pat, s)), None)


# vanuatulistings.com: an aggregator (Next.js). Sale and rent share /listing/<uuid>; /fr/annonce/ are French copies.
VL = "https://vanuatulistings.com"


def vanuatulistings_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes(VL + "/sitemap.xml"))
            if re.fullmatch(re.escape(VL) + r"/listing/[0-9a-f]{8}-[0-9a-f-]{27}", u)]


def vanuatulistings_page(soup, url):
    ld = jsonld(soup, "RealEstateListing")
    h1 = text(soup.h1)
    if not ld or not h1: return "not a listing"
    offer = ld.get("offers") or {}
    crumbs = " ".join(i.get("name", "") for i in jsonld(soup, "BreadcrumbList").get("itemListElement", []))
    spec = {}
    for p in soup.select("p.uppercase"):
        v = p.find_next_sibling("p")
        if v: spec[text(p).strip().lower()] = text(v)
    rent = ("LeaseOut" in (offer.get("businessFunction") or "")
            or (offer.get("priceSpecification") or {}).get("unitCode") == "MON" or re.search(r"for rent", crumbs, re.I))
    status = ["For Rent" if rent else "For Sale"]
    status += [text(b) for b in soup.select("main span, main div") if GONE.fullmatch(text(b) or "")][:1]
    if gone(status, [h1, text(soup.title)]): return "not for sale"
    kind = spec.get("type", "")
    if COMMERCIAL.search(kind) or COMMERCIAL_TITLE.search(h1): return "commercial"
    price = None
    if _num(offer.get("price")) and offer.get("priceCurrency") in FX:
        price = (_num(offer["price"]), offer["priceCurrency"])
    if not price: return "no price"
    plot = living = None
    for k, v in spec.items():
        v2 = v if re.search(r"[a-z²]", v, re.I) else v + " m²"
        if re.search(r"land|lot|plot|site", k): plot = area_m2(v2)
        elif re.search(r"floor|living|building|size|area", k): living = area_m2(v2)
    addr = (ld.get("contentLocation") or {}).get("address") or {}
    town, region = addr.get("addressLocality"), addr.get("addressRegion") or spec.get("island")
    desc = ""
    h2 = next((h for h in soup.find_all("h2") if text(h).lower() == "description"), None)
    if h2 and h2.find_next_sibling("p"): desc = h2.find_next_sibling("p").get_text("\n", strip=True)
    imgs = ld.get("image") or []
    return dict(u=url, id=_slug(url), title=h1, kind=kind, status=status[0], price=price,
                beds=_int(spec.get("bedrooms")), living_m2=living, plot_m2=plot, town=town,
                region=region or vu_island(town), lat=None, lon=None,
                imgs=_imgs(imgs if isinstance(imgs, list) else [imgs], url), desc=desc or ld.get("description", ""))


# iproperty.vu: WordPress + Estatik. Prices in VUV (an AUD badge next to it is ignored).
IPV = "https://iproperty.vu"


def iproperty_vu_urls(f):
    out = []
    for u, lm in sitemap(f.get_bytes(IPV + "/wp-sitemap-posts-properties-1.xml")):
        m = re.fullmatch(re.escape(IPV) + r"/property/([^/]+)/", u)
        if not m: continue
        slug = norm(m[1])
        if re.search(r"\bwanted\b", slug) or (re.search(r"\bfor (rent|lease)\b", slug) and "for sale" not in slug):
            continue
        out.append((u, lm))
    return out


def iproperty_vu_page(soup, url):
    main = soup.select_one("main.es-post-entity")
    title = text(soup.h1)
    if not main or not title or re.match(r"\W*wanted\b", title, re.I): return "not a listing"
    tax = [c.replace("-", " ") for c in main.get("class", []) if c.startswith("es_")]
    fields = {}
    for li in soup.select("li.es-entity-field"):
        lab = li.select_one(".es-property-field__label")
        if not lab: continue
        key = text(lab).rstrip(": ").lower()
        lab.extract()
        fields[key] = li.get_text("\n", strip=True) if key == "description" else text(li).lstrip(": ").strip()
    price_el = soup.select_one(".es-price")
    if not fields.get("type") and not price_el and not fields.get("lot size"): return "not a listing"
    category = fields.get("category", "")
    # "Status: Active" shows even on leased listings; the badges and body classes carry the real state.
    status = [category, fields.get("status", "")] + [text(b) for b in soup.select("li.es-badge")] + \
             [t for t in tax if t.startswith(("es_category", "es_label"))]
    if gone(status, [title]): return "not for sale"
    kind = ", ".join(x for x in (fields.get("type"), category) if x)
    # Agents tag land / farms "Commercial (Sale)" too; only a commercial-only or business listing counts here.
    if (re.search(r"business", category, re.I) or COMMERCIAL_TITLE.search(title) or
            (re.search(r"commercial", category, re.I) and not re.search(r"land|residential|farm", category, re.I))):
        return "commercial"
    price = parse_price(text(price_el), dollar=None) if price_el else None
    if not price: return "no price"
    town = text(soup.select_one(".es-address"))
    ld = next((g for g in ld_nodes(soup) if g.get("image") and str(g.get("url", "")).rstrip("/") == url.rstrip("/")), {})
    imgs = ld.get("image") or [i.get("src") for i in soup.select(".es-gallery img, [class*=gallery] img")]
    return dict(u=url, id=_slug(url), title=title, kind=kind,
                status=fields.get("status") or category, price=price, beds=_int(fields.get("bedrooms")),
                living_m2=area_m2(fields.get("area")), plot_m2=area_m2(fields.get("lot size")),
                town=town.split(",")[0].strip() if town else None,
                region=vu_island(town, fields.get("neighborhoods")), lat=None, lon=None,
                imgs=_imgs(imgs if isinstance(imgs, list) else [imgs], url), desc=fields.get("description", ""))


# WP Residence theme: raywhitevanuatu.com and myvanuatu.vu (which carries the same Ray White feed).
def wpr_details(soup):
    out = {}
    for d in soup.select(".listing_detail"):
        k, _, v = text(d).partition(":")
        if v: out.setdefault(k.strip().lower(), v.strip())
    return out


def wpr_page(soup, url):
    title = text(soup.h1)
    det = wpr_details(soup)
    if not title or not det: return "not a listing"
    product = next((g for g in ld_nodes(soup) if "Product" in str(g.get("@type"))), {})
    offer = product.get("offers") or {}
    intext = text(soup.select_one(".wpestate_estate_property_design_intext_details"))   # "House , Residential Sold in Port Vila"
    source_id = det.get("source id", "")                                                 # "land-16571", "rental-131339"
    price_text = text(soup.select_one(".price_area")) or det.get("price", "")
    head = soup.select_one(".wpestate_estate_property_design_gallery")
    ribbons = [text(r) for r in soup.select(".ribbon-inside")]
    paren = re.findall(r"\(([^)]*)\)", text(soup.title))                                 # myvanuatu: "... (Sold) | My Vanuatu"
    status = [intext, det.get("source listing status", ""), det.get("source price text", ""), price_text,
              source_id.split("-")[0], *ribbons, *paren]
    if "LeaseOut" in (offer.get("businessFunction") or ""): status.append("For Rent")
    if "SoldOut" in (offer.get("availability") or ""): status.append("Sold")
    if gone(status, [title]) or re.match(r"\W*for lease\b", title, re.I): return "not for sale"
    kind = ", ".join(x for x in (re.sub(r"\s+(For Sale|Sold|For Rent|Leased).*$", "", intext), source_id.split("-")[0]) if x)
    if COMMERCIAL.search(kind) or COMMERCIAL_TITLE.search(title): return "commercial"
    # The JSON-LD offer always says USD; the shown price names its currency (VUV / AUD / USD). A bare "$" is AUD,
    # the dollar the Ray White Vanuatu feed (an Australian network) uses.
    price = parse_price(price_text, dollar="AUD")
    if not price: return "no price"
    addr = product.get("address") or {}
    categs = [x.strip() for x in text(soup.select_one(".property_categs")).split(",") if x.strip()]
    town = addr.get("addressLocality") or (categs[-1] if categs else None)
    region = vu_island(addr.get("addressRegion"), addr.get("addressLocality"), addr.get("streetAddress"), *categs, title) \
        or addr.get("addressRegion")
    lat = lon = None
    geo = product.get("geo") or {}
    gm = soup.select_one("#gmap_wrapper[data-cur_lat][data-cur_long]")   # absent = the site-wide default map centre
    if geo.get("latitude"): lat, lon = _num(geo["latitude"]), _num(geo.get("longitude"))
    elif gm: lat, lon = _num(gm["data-cur_lat"]), _num(gm["data-cur_long"])
    gal = [i.get("data-src") or i.get("src") for i in (head.select("img") if head else [])]
    imgs = product.get("image") if isinstance(product.get("image"), list) else gal
    desc_el = soup.select_one("#wpestate_property_description_section")
    desc = re.sub(r"^\s*Description\s*", "", desc_el.get_text("\n", strip=True)) if desc_el else ""
    rid = det.get("listing id") or det.get("custom id") or det.get("property id") or _slug(url)
    return dict(u=url, id=rid, title=title, kind=kind, status="For Sale", price=price,
                beds=_int(det.get("bedrooms")), living_m2=area_m2(det.get("property size")),
                plot_m2=area_m2(det.get("property lot size")), town=town, region=region, lat=lat, lon=lon,
                imgs=_imgs(imgs, url), desc=desc)


RWV = "https://raywhitevanuatu.com"


def raywhite_vu_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes(RWV + "/estate_property-sitemap.xml"))
            if re.fullmatch(re.escape(RWV) + r"/property/[^/]+/", u) and not re.search(r"/property/for-lease", u)]


MYV = "https://myvanuatu.vu"


def myvanuatu_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes(MYV + "/estate_property-sitemap.xml"))
            if re.fullmatch(re.escape(MYV) + r"/properties/\d+/", u)]

# ---------------------------------------------------------------- Cook Islands
# cookislands-realestate.com (Squarespace). The sitemap mixes listings with guides, businesses and "-deleted"
# pages, so listings come from the /homes and /land indexes (lastmod from the sitemap). /businesses is all
# going-concern businesses. Never ?format=json (robots.txt).
CIRE = "https://www.cookislands-realestate.com"
CIRE_INDEXES = ("/homes", "/land")
CIRE_NOT_LISTING = {"home", "homes", "land", "businesses", "our-team", "contact-us"}
# Status banners: "SOLD", "NOW SOLD", "UNDER CONTRACT", "OFFER NOW ACCEPTED". Matched on whole short heading /
# bold texts only: the boilerplate says "from start to sold".
CIRE_GONE = re.compile(r"\b(?:sold|under\s+contract|under\s+offer|offer\s+(?:now\s+)?accepted|"
                       r"sale\s+pending|deposit\s+taken)\b", re.I)
CIRE_LABELS = ("Village", "Location", "Island", "Property Type", "Business Type", "Land Area", "Land Size", "Size",
               "Section I.D", "Section ID", "Property ID", "Lease Period", "Configuration", "Permitted Usage",
               "Permitted Uses")


def cookislands_re_urls(f):
    lastmod = {u.rstrip("/"): lm for u, lm in sitemap(f.get_bytes(CIRE + "/sitemap.xml"))}
    out = {}
    for path in CIRE_INDEXES:
        soup = f.get(CIRE + path)
        if soup is None: raise CutShort(list(out.items()), f"{path} index is gone")
        for a in (soup.find("main") or soup).select("a[href]"):
            u = urljoin(CIRE, a["href"]).split("?")[0].split("#")[0].rstrip("/")
            if urlparse(u).netloc != urlparse(CIRE).netloc: continue
            slug = _slug(u)
            if not slug or slug in CIRE_NOT_LISTING or slug.endswith("-deleted") or "/" in urlparse(u).path.strip("/"):
                continue
            out[u] = lastmod.get(u)
    return list(out.items())


def _cire_labels(main):
    """'<p><strong>Village </strong>Nikao.</p>' pairs; the label is the bold lead-in of a paragraph."""
    out = {}
    for p in main.select("p, h3, h4"):
        b = p.find("strong")
        if not b: continue
        k = " ".join(text(b).replace("‍", " ").split()).rstrip(" :.").lower()
        for lab in CIRE_LABELS:
            if k.replace(".", "") == lab.lower().replace(".", ""):
                v = " ".join(text(p).replace("‍", " ").split())[len(text(b).strip()):].strip(" :.")
                if v: out.setdefault(lab, v)
    return out


def cookislands_re_page(soup, url):
    slug = _slug(url)
    if slug in CIRE_NOT_LISTING or slug.endswith("-deleted"): return "not a listing"
    if "/businesses" in url: return "commercial"
    main = soup.find("main") or soup
    body = " ".join(text(main).replace("‍", " ").split())
    for el in main.select("h1, h2, h3, h4, strong"):
        t = " ".join(text(el).split())
        if len(t) < 60 and CIRE_GONE.search(t): return "not for sale"
    f = _cire_labels(main)
    # Going-concern / commercial building pages carry "BUSINESS DETAILS" and a "Business Type" label.
    if f.get("Business Type") or any(re.fullmatch(r"business\s+details", " ".join(text(h).split()), re.I)
                                     for h in main.select("h2, h3, h4")):
        return "commercial"
    og = soup.find("meta", property="og:title")
    title = (og.get("content") if og else "") or (soup.title.string if soup.title else "")
    title = re.sub(r"\s*[—|-]\s*Cook Islands Real Estate\s*$", "", title or "").strip()
    title = re.sub(r",\s*Cook Islands (?:property for sale|real estate).*$", "", title, flags=re.I).strip()
    # Price: the red "ASKING ... NZD $ 645,000.00" / "Asking Price NZD $820,000" / "ASKING PRICE : NZD $295,000".
    m = re.search(r"\basking(?:\s+price)?\s*:?\s*((?:NZD|NZ\$|USD|US\$|\$)[^A-Za-z]{0,6}\$?\s*\d[\d,]*(?:\.\d+)?"
                  r"(?:\s*(?:million|m|k)\b)?(?:\s*(?:NZD|USD))?)", body, re.I)
    price = parse_price(m[1], dollar="NZD") if m else None
    if not price: return "no price"     # POA / expressions of interest / no asking line
    # "Residential and Commercial" is the permitted use of most Rarotonga leasehold land, not a commercial listing.
    kind = f.get("Property Type") or ""
    if re.search(r"residential", kind, re.I):
        kind = re.sub(r"\s*(?:and|\+|&|/)\s*commercial\b", "", kind, flags=re.I)
    back = re.search(r"back to (land search|all homes)", body, re.I)
    section = "land" if back and back[1].lower().startswith("land") else "home" if back else ""
    if section == "land" and not re.search(r"\bland\b|section", kind, re.I): kind = (kind + " Land").strip()
    if section == "home" and not re.search(r"home|house|villa|bungalow|cottage", kind, re.I):
        kind = (kind + " Home").strip()
    plot = area_m2(f.get("Land Area")) or area_m2(f.get("Land Size")) or area_m2(f.get("Size"))
    if not plot:
        m2 = re.search(r"section size\s*-?\s*([\d,]+\s*(?:sq\.?\s*m\w*|square met\w+|m2|m²))", body, re.I)
        plot = area_m2(m2[1]) if m2 else None
    mb = re.search(r"\b(two|three|four|2|3|4)\s*x\s*(\d)\s*-?\s*bed", body, re.I)    # "Two x 2-bedroom" units
    if mb:
        beds = ({"two": 2, "three": 3, "four": 4}.get(mb[1].lower()) or int(mb[1])) * int(mb[2])
    else:
        mb = re.search(r"\b(\d{1,2})\s*-?\s*bed(?:room)?s?\b", f.get("Configuration") or body, re.I)
        beds = int(mb[1]) if mb else None
    if section == "land" or re.search(r"vacant|land|section", kind, re.I) and not re.search(r"home|house", kind, re.I):
        beds = None
    town = (f.get("Village") or f.get("Location") or "").strip(" .")
    town = re.sub(r"^(?:(?:front|main|inland|back)\s+r(?:oa)?d\s*-?|inland\s*-)\s*", "", town, flags=re.I).strip(" -")
    island_text = " ".join((f.get("Island") or "", town, title, f.get("Location") or "", body[:1500]))
    hit = locate("Cook Islands", f.get("Island"), town, title, f.get("Location"), body[:1500])
    region = "Aitutaki" if re.search(r"aitutaki", island_text, re.I) else hit[1] if hit else None
    if town.lower() == (region or "").lower(): town = ""
    imgs = []
    for img in main.select(".gallery-slideshow-item-img img, img.gallery-slideshow-item-img, .sqs-gallery img, "
                           ".gallery-grid img, .gallery-strips img, .sqs-image-content img"):
        src = img.get("data-src") or img.get("src") or ""
        if src.startswith("http") and not re.search(r"icon|logo|map\b|map%2b|google\+?earth|site\+?plan|_n\.png$|flights",
                                                     src, re.I):
            imgs.append(src)
    ld = jsonld(soup, "Residence") or jsonld(soup, "Product") or jsonld(soup, "SingleFamilyResidence")
    desc = (ld.get("description") if ld else "") or ""
    if len(desc) < 200:
        cut = re.split(r"PROPERTY AT A GLANCE|Property Details|Slide 1\b|Back to land|Back TO ALL", body, 1, flags=re.I)[0]
        desc = cut if len(cut) > len(desc) else desc
    return dict(u=url, id=slug, title=title, kind=kind, status="For Sale", price=price, beds=beds, living_m2=None,
                plot_m2=plot, town=town or None, region=region, lat=None, lon=None, imgs=_imgs(imgs, url), desc=desc)


# jefftikitaurealestate.com (Next.js). Detail pages show no "Under Offer" status, so the index-card badges
# decide: only "For Sale" and "Section / Land" cards are taken.
JT = "https://www.jefftikitaurealestate.com"
JT_INDEXES = ("/listings?category=properties", "/listings?category=section")
JT_LIVE = re.compile(r"^\s*(for sale|section\s*/\s*land)\b", re.I)


def jefftikitau_urls(f):
    out = {}
    for path in JT_INDEXES:
        soup = f.get(JT + path)
        if soup is None: raise CutShort(list(out.items()), f"{path} index is gone")
        for a in soup.select('a[href^="/listings/"]'):
            u = urljoin(JT, a["href"]).split("?")[0].rstrip("/")
            if _slug(u).startswith("rental-"): continue
            if JT_LIVE.search(next(iter(a.stripped_strings), "")): out[u] = None   # every sitemap lastmod is the same
    return list(out.items())


def jefftikitau_page(soup, url):
    slug = _slug(url)
    if slug.startswith("rental-"): return "not for sale"
    ld = jsonld(soup, "RealEstateListing")
    h1 = soup.find("h1")
    if not ld or not h1: return "not a listing"
    title = " ".join(text(h1).split()) or ld.get("name") or ""
    block = h1.find_parent(class_=re.compile(r"col-span")) or h1.parent.parent
    head = " ".join(text(block).split())
    offer = ld.get("offers") or {}
    avail = (offer.get("availability") or "").rstrip("/").rsplit("/", 1)[-1]
    price_el = h1.find_next_sibling("p")
    price_txt = " ".join(text(price_el).split()) if price_el else ""
    if (avail in ("SoldOut", "PreOrder", "OutOfStock", "Discontinued") or      # PreOrder = under contract
            re.search(r"/\s*(?:night|week|month)|per\s+(?:night|week|month)", price_txt, re.I) or
            re.search(r"\bBook Your Stay\b", head) or re.search(r"\b(sold|under (?:offer|contract))\b", price_txt, re.I)):
        return "not for sale"
    if re.search(r"commercial|restaurant|hospitality|hotel|motel|office|retail|warehouse", title, re.I):
        return "commercial"
    price = parse_price(f"{offer.get('priceCurrency', 'NZD')} {offer['price']}", dollar="NZD") if offer.get("price") else None
    price = price or parse_price(price_txt, dollar="NZD")
    if not price: return "no price"
    mb = re.search(r"\b(\d{1,2})\s+Bedrooms?\b", head)
    beds = int(mb[1]) if mb else _int(ld.get("numberOfRooms"))
    land = re.search(r"\bLand:\s*([\d,.]+\s*m²)", head)
    floor = re.search(r"\bFloor:\s*([\d,.]+\s*m²)", head)
    kind = "Section / Land" if re.search(r"\bsections?\b|\bland\b|\blots?\b", title + " " + slug, re.I) else ""
    loc = [p.strip() for p in ((ld.get("address") or {}).get("addressLocality") or "").split(",") if p.strip()]
    town = loc[0] if loc else None
    region = loc[-1] if len(loc) > 1 else None
    if region not in ("Rarotonga", "Aitutaki"):
        hit = locate("Cook Islands", town, title, head)
        region = hit[1] if hit else region
    imgs = ld.get("image") or []
    ref = re.match(r"(jt\d+)-", slug, re.I)
    return dict(u=url, id=ref[1].upper() if ref else slug, title=title, kind=kind, status="For Sale",
                price=price, beds=beds if kind != "Section / Land" else None,
                living_m2=area_m2(floor[1]) if floor else None, plot_m2=area_m2(land[1]) if land else None,
                town=town, region=region, lat=None, lon=None,
                imgs=_imgs([imgs] if isinstance(imgs, str) else imgs, JT), desc=ld.get("description") or "")

# ---------------------------------------------------------------- Grenada
# Rent / lease words on Grenada status fields (where "lease" never means a sale of a lease).
GD_GONE = re.compile(r"\b(for rent|to rent|for lease|lease|let)\b", re.I)

# realpropertygrenada.com: the number in the URL is not the listing id (one /366 served two properties), so the
# "Ref" fact (PG-xxx) is. data-lat on the page belongs to the "similar listings" cards and is ignored.
RPG = "https://www.realpropertygrenada.com"
RPG_LISTING = re.compile(r"/property/[^/?#]+/\d+/?$")


def realpropertygrenada_urls(f):
    out = {}
    for u, lm in sitemap(f.get_bytes(RPG + "/sitemap.xml")):
        if RPG_LISTING.search(u) and "-to-rent" not in u: out.setdefault(u, lm)
    return list(out.items())


def realpropertygrenada_page(soup, url):
    ld = jsonld(soup, "RealEstateListing")
    if not ld: return "not a listing"
    facts = {text(d.find("span")): text(d.find("b")) for d in soup.select(".facts > div") if d.find("span")}
    about = ld.get("about") or {}
    offer = ld.get("offers") or {}
    title = html.unescape(ld.get("name") or text(soup.select_one("h1")))
    kicker = text(soup.select_one(".title-block .kicker"))           # 'House for sale' / 'Apartment to rent · ...'
    status = facts.get("Status") or text(soup.select_one(".price-wrap .sticker"))
    unit = (offer.get("priceSpecification") or {}).get("unitText") or ""      # "MONTH" on rentals
    # Under-offer listings still say InStock in the JSON-LD; the Status fact decides.
    if (gone((status, kicker.split("·")[0]), (title,)) or GD_GONE.search(status) or unit
            or (offer.get("availability") or "InStock").rsplit("/", 1)[-1] != "InStock"):
        return "not for sale"
    price = parse_price(f"{offer.get('priceCurrency', '')} {offer.get('price', '')}") if offer.get("price") else None
    price = price or parse_price(text(soup.select_one(".price-wrap .price")))
    if not price: return "no price"
    addr, geo = about.get("address") or {}, about.get("geo") or {}
    gal = soup.select_one(".gal[data-photos]")
    photos = gal["data-photos"].split("|") if gal else []
    if not photos:
        im = ld.get("image")
        photos = im if isinstance(im, list) else [im] if im else []
    desc = _desc(soup.select_one("article .prose"))
    if desc.startswith(title): desc = desc[len(title):].strip()
    return dict(u=url, id=facts.get("Ref") or _slug(url), title=title, kind=facts.get("Type") or kicker.split("·")[0].strip(),
                status=status, price=price, beds=_int(facts.get("Bedrooms")) or _int(about.get("numberOfBedrooms")),
                living_m2=area_m2(facts.get("Internal area")), plot_m2=area_m2(facts.get("Land")),
                town=addr.get("addressLocality"), region=addr.get("addressRegion"),
                lat=_num(geo.get("latitude")), lon=_num(geo.get("longitude")),
                imgs=_imgs(photos, RPG), desc=desc or ld.get("description") or "")


# altmangrenada.realestate (agentplus). It also lists St Vincent & the Grenadines (Bequia ...): those are skipped.
ALTMAN = "https://www.altmangrenada.realestate"
GRENADA_WORDS = re.compile(r"\bgrenada\b|carriacou|petite? martinique", re.I)
SVG_WORDS = re.compile(r"st[ .-]*vincent|saint[ -]vincent|bequia|mustique|canouan|union island|petit[e]? nevis|"
                       r"mayreau|grenadines", re.I)


def altman_gd_urls(f):
    out = {}
    for u, lm in sitemap(f.get_bytes(ALTMAN + "/sitemap.xml")):
        path = u.split(ALTMAN, 1)[-1]
        if re.match(r"/property/[^/?#]+$", path) and not SVG_WORDS.search(path): out.setdefault(u, lm)
    return list(out.items())


def altman_gd_page(soup, url):
    ld = jsonld(soup, "RealEstateListing")
    if not ld: return "not a listing"
    ent = ld.get("mainEntity") or {}
    addr = ent.get("address") or {}
    offer = ld.get("offers") or {}
    head = soup.select_one("#myHeader")
    title = html.unescape(text(head.select_one("h1")) if head else ld.get("name") or "")
    place_line = text(head.select_one("h1 + p")) if head else ""          # 'Petite Calivigny, St. George, Grenada'
    country = addr.get("addressCountry") or ""
    if (country and not GRENADA_WORDS.search(country)) or SVG_WORDS.search(place_line) or \
            (not GRENADA_WORDS.search(place_line + " " + country) and SVG_WORDS.search(title)):
        return "other country"
    price_text = " ".join(text(s) for s in head.select("span.text-2xl")) if head else ""
    labels = " ".join(text(x) for x in soup.select("section.block .absolute span, .property-status, .status"))
    status = "For Rent" if "LeaseOut" in (offer.get("businessFunction") or "") else labels or "For Sale"
    if gone((status, price_text), (title,)) or (offer.get("availability") or "InStock").rsplit("/", 1)[-1] != "InStock":
        return "not for sale"
    price = parse_price(f"{offer.get('priceCurrency', '')} {offer.get('price', '')}") if offer.get("price") else None
    price = price or parse_price(price_text)
    if not price: return "no price"
    spec = {}      # header items are labelled by their icon: img[title=Bedrooms / Land Size / Internal Size]
    for i in (head.select("img[title]") if head else []):
        box = i.find_parent("div")
        val = box.find_next_sibling("span") if box else None
        if val: spec[i["title"]] = text(val)
    props = {p.get("name"): p.get("value") for p in ent.get("additionalProperty") or []}
    parts = [p.strip() for p in place_line.split(",") if p.strip()]
    geo = ent.get("geo") or {}
    slider = soup.select_one("[data-images]")
    photos = slider["data-images"].split("|") if slider and slider.get("data-images") else (ld.get("image") or [])
    ref = ld.get("identifier") or re.search(r"Ref:\s*([\w-]+)", text(head) if head else "")
    ref = ref if isinstance(ref, str) else ref[1] if ref else _slug(url)
    return dict(u=url, id=ref, title=title, kind=ent.get("accommodationCategory") or "", status="For Sale",
                price=price, beds=_int(spec.get("Bedrooms") or props.get("Bedrooms")),
                living_m2=area_m2(spec.get("Internal Size") or props.get("Floor area")),
                plot_m2=area_m2(spec.get("Land Size")),
                town=parts[0] if parts else addr.get("addressLocality"),
                region=parts[1] if len(parts) > 2 else None,
                lat=_num(geo.get("latitude")), lon=_num(geo.get("longitude")), imgs=_imgs(photos, ALTMAN),
                # the JSON-LD description has the page CSS leaking into it
                desc=_desc(soup.select_one("#description .generic-page-content")) or ld.get("description") or "")


# remax-caribbeanislands.com: one sitemap for many islands, /<country>/<town>/<slug>-<id>; Grenada and St. Lucia
# kept. The fields sit in an inline `var information = {...}`. Most Grenada entries are leases.
RMC = "https://www.remax-caribbeanislands.com"
RMC_COUNTRIES = {"grenada": "Grenada", "st-lucia": "St. Lucia"}
RMC_LISTING = re.compile(r"^/(grenada|st-lucia)/[^/]+/[^/?#]+-\d{9,}$")


def remax_caribbean_urls(f):
    out = {}
    for u, lm in sitemap(f.get_bytes(RMC + "/sitemap.xml")):
        if RMC_LISTING.match(u.split(RMC, 1)[-1]): out.setdefault(u, lm)
    return list(out.items())


def _rmc_info(soup):
    for s in soup.select("script"):
        m = re.search(r"var information = (\{.*?\});\s*$", s.string or "", re.S | re.M)
        if m:
            try: return json.loads(m[1])
            except ValueError: pass
    return {}


def _rmc_area(v, unit):
    n = _num(v)
    return area_m2(f"{n} {unit}") or None if n and unit else None       # '0.00 Sq. Ft.' means unknown


def remax_caribbean_page(soup, url):
    m = RMC_LISTING.match(url.split(RMC, 1)[-1])
    if not m: return "not a listing"
    cf = RMC_COUNTRIES[m[1]]
    info = _rmc_info(soup)
    boxes = {text(b.select_one(".label")).rstrip(":").strip(): " ".join(text(b.select_one(".content")).split())
             for b in soup.select(".single-property-info .inner-box")}
    if not info and not boxes: return "not a listing"
    country = info.get("country") or ""
    if country and norm(country).replace("saint", "st") != norm(cf).replace("saint", "st"): return "other country"
    title = text(soup.select_one(".header-property-detail h1")) or html.unescape(info.get("listingtitle_en") or "")
    contract = boxes.get("Contract type") or info.get("Contracttype") or ""
    status = info.get("STATUS") or ""
    if (re.search(r"lease|rent", contract, re.I) or (status and not status.lower().startswith("active"))
            or not for_sale((contract,), (title,))):
        return "not for sale"
    if re.search(r"commercial", info.get("mostprobableuse") or "", re.I): return "commercial"
    if info.get("listpriceprivateyn"): return "no price"
    price = parse_price(f"{info.get('CurrencyListPrice', '')} {info.get('listprice', '')}") \
        if _num(info.get("listprice")) else parse_price(boxes.get("Price"))
    if not price: return "no price"
    plot = _rmc_area(info.get("lotsizearea"), info.get("lotsizeUnit")) or area_m2(boxes.get("Lot size")) or None
    living = (_rmc_area(info.get("constructionsize"), info.get("constructionsizeunit"))
              or _rmc_area(info.get("constructionsizeliving"), info.get("constructionsizeunit"))
              or area_m2(boxes.get("Construction size")) or None)
    lat, lon = _num(info.get("latitude")), _num(info.get("longitude"))
    if lat is None:
        a = soup.select_one('iframe[src*="maps.google"]')
        q = re.search(r"[?&]q=(-?\d+\.\d+),\s*(-?\d+\.\d+)", a["src"]) if a else None
        lat, lon = (float(q[1]), float(q[2])) if q else (None, None)
    photos = [a.get("href") for a in soup.select('a[data-fancybox="gallery"]')] or [info.get("mainPhoto")]
    desc = _desc(soup.select_one(".property-description")) or info.get("PublicRemarks_enNoHTML") or ""
    town = info.get("location") or url.split(RMC, 1)[-1].split("/")[2].replace("-", " ").title()
    return dict(u=url, cf=cf, id=info.get("listingkey") or boxes.get("Listing ID") or url.rsplit("-", 1)[-1],
                title=title, kind=info.get("propertytype") or boxes.get("Property type") or "",
                status=contract or "For Sale", price=price,
                beds=_int(info.get("bedroomstotal") or boxes.get("Bedrooms")),
                living_m2=living, plot_m2=plot, town=town, region=info.get("StateDepProv"),
                lat=lat, lon=lon, imgs=_imgs(photos, RMC), desc=desc)


# ---------------------------------------------------------------- St. Lucia
# realtystlucia.com (Houzez + Elementor). The sitemap carries rentals too; old (2018) listings often have an
# empty details list and come back "no price".
RS = "https://realtystlucia.com"


def realtystlucia_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get_bytes(RS + "/property-sitemap.xml"))
            if re.fullmatch(re.escape(RS) + r"/listings/[^/?#]+/", u)]


def rs_details(soup):
    """'Label' -> value from the #property-detail-wrap list (<strong>Label</strong> <span>value</span>)."""
    out = {}
    for li in soup.select("#property-detail-wrap li"):
        k, v = li.find("strong"), li.find("span")
        if k and v: out.setdefault(soup_text(k).rstrip(":"), soup_text(v))
    return out


def realtystlucia_page(soup, url):
    body = soup.find("body")
    if not body or "single-property" not in (body.get("class") or []): return "not a listing"
    ld = jsonld(soup, "RealEstateListing")
    h1 = soup.select_one(".page-title h1, h1.page-title, .page-title")
    title = html.unescape(ld.get("name") or soup_text(h1) or "").strip()
    d = rs_details(soup)
    status, kind = d.get("Property Status", ""), d.get("Property Type", "")
    if gone((status, kind), (title,)) or re.search(r"/rent\b|\bfor-rent\b", url): return "not for sale"
    if re.search(r"commercial|hotel|guest house|business|office|warehouse|resort", kind, re.I) or \
            COMMERCIAL_TITLE.search(title):
        return "commercial"
    price = parse_price(d.get("Price"))           # 'USD$262,000.00'
    if not price: return "no price"
    mp = soup.select_one("[data-map]")
    try: m = json.loads(html.unescape(mp["data-map"])) if mp else {}
    except ValueError: m = {}
    lat, lon = _num((m.get("latitude") or "").strip() or None), _num((m.get("longitude") or "").strip() or None)
    addr = soup_text(soup.select_one("address.item-address"))
    content = soup.select_one(".elementor-widget-houzez-property-content .elementor-widget-container") or \
        soup.select_one("#property-description-wrap")
    if content:
        for a in content.select(".houzez-read-more-link"): a.decompose()
    desc = soup_text(content) or html.unescape(ld.get("description") or "")
    town, region = place(m.get("address"), addr, title, _slug(url).replace("-", " "), desc[:300])
    imgs = [i.get("data-src") or i.get("src") for i in soup.select("#property-lightbox img, .hs-property-gallery-wrap img")]
    imgs = [urljoin(url, i) for i in imgs if i and "/wp-content/uploads/" in i and not re.search(r"logo|Agent|-150x150", i)]
    # The lightbox carries the full-size files; the grid repeats them as -780x780 crops.
    full = [i for i in imgs if not re.search(r"-\d{2,4}x\d{2,4}\.\w+$", i)]
    og = soup.select_one('meta[property="og:image"]')
    return dict(u=url, id=d.get("Property ID") or _slug(url), title=title, kind=kind, status=status, price=price,
                beds=_int(d.get("Bedrooms") or d.get("Bedroom")),
                living_m2=area_m2(d.get("Property Size") or d.get("Building Size") or d.get("Floor Area")),
                plot_m2=area_m2(re.sub(r"\bSF\b", "sq ft", d.get("Land Area") or d.get("Lot Size") or "")),
                town=town or addr or None, region=region, lat=lat, lon=lon,
                imgs=_imgs(full or imgs or [og and og.get("content")], url), desc=desc)


# 7thheavenproperties.com (many countries). Its property sitemaps are mostly long-gone listings that redirect
# to the country archive, so the live listings come from /real-estate/<country>/page/N/ (12 a page).
SH = "https://www.7thheavenproperties.com"
SH_COUNTRIES = {"st-lucia": "St. Lucia", "grenada": "Grenada"}
SH_LISTING = re.compile(re.escape(SH) + r"/real-estate/(" + "|".join(SH_COUNTRIES) + r")/(?!page/)[^/?#]+/$")
SH_MAX_PAGES = 40
SH_COMMERCIAL = re.compile(r"commercial|business|hotel|guest ?house|office|retail|warehouse|industrial|restaurant|"
                           r"\bresorts? for sale\b|\bshops?\b", re.I)


def sevenheaven_cards(soup, slug):
    """Listing URLs on a page that is positively one of the country's archive pages, else None (an error page,
    a challenge or an unrelated template served with HTTP 200)."""
    body = soup.find("body") if soup else None
    if not body or "post-type-archive-property" not in (body.get("class") or []): return None
    hrefs = [a["href"] for a in soup.select(".property--preview a[href]")]
    own = [h for h in hrefs if (m := SH_LISTING.match(h)) and m[1] == slug]
    return own or None


def sevenheaven_urls(f):
    """Every page of each country archive; the 'end' pagination link gives the page count. A missing or
    unrecognized page, or a page count past SH_MAX_PAGES, raises CutShort with what was found."""
    seen, short = {}, []
    for slug in SH_COUNTRIES:
        base = f"{SH}/real-estate/{slug}/"
        first = f.get(base)
        cards = sevenheaven_cards(first, slug)
        if cards is None:
            short.append(f"{base} " + ("missing" if first is None else "not an archive page")); continue
        end = first.select_one("a.page-numbers.end[href], a.end.page-numbers[href]")
        last = int(re.search(r"/page/(\d+)/", end["href"])[1]) if end else 1
        if last > SH_MAX_PAGES: short.append(f"{base}: {last} pages, only {SH_MAX_PAGES} read")
        found = [cards]
        for n in range(2, min(last, SH_MAX_PAGES) + 1):
            pg = f.get(f"{base}page/{n}/")
            cards = sevenheaven_cards(pg, slug)
            if cards is None:
                short.append(f"{base}page/{n}/ " + ("missing" if pg is None else "not an archive page")); break
            found.append(cards)
        for cards in found:
            for u in cards: seen.setdefault(u, None)
    if short: raise CutShort(list(seen.items()), "; ".join(short))
    return list(seen.items())


def _types(g):
    t = g.get("@type")
    return t if isinstance(t, list) else [t]


def sevenheaven_page(soup, url):
    m = SH_LISTING.match(url)
    if not m: return "other country"
    body = soup.find("body")
    if not body or "single-property" not in (body.get("class") or []):
        # Removed listings redirect to their country archive; any other page (an error or maintenance page
        # served with HTTP 200) says nothing about the listing.
        return "gone (404)" if sevenheaven_cards(soup, m[1]) else "unrecognized page"
    cf = SH_COUNTRIES[m[1]]
    graph = list(ld_nodes(soup))
    prop = next((g for g in graph if "Product" in _types(g) and str(g.get("@id", "")).endswith("#property")), {})
    offer = next((g for g in graph if "Offer" in _types(g)), {})
    title = html.unescape(prop.get("name") or soup_text(soup.select_one("h1.property__heading"))).strip()
    cats = prop.get("category") or []
    cats = cats if isinstance(cats, list) else [cats]
    kind = "; ".join([t for t in _types(prop) if t and t != "Product"] + [c for c in cats if isinstance(c, str)])
    labels = " ".join(soup_text(n) for n in soup.select(".property__labels, .property__status, .property__flag, .property__sticker"))
    status = (offer.get("availability") or "").rstrip("/").rsplit("/", 1)[-1]
    if status and status != "InStock" or gone((labels,), (title,)): return "not for sale"
    if any(SH_COMMERCIAL.search(c) for c in cats if isinstance(c, str)) or COMMERCIAL_TITLE.search(title):
        return "commercial"
    price = parse_price(f"{offer.get('priceCurrency', '')} {offer.get('price', '')}") if offer.get("price") else None
    if not price: return "no price"
    spec = {}
    for li in soup.select(".list__item"):
        k, v = li.select_one(".list__item__label"), li.select_one(".list__item__value")
        if k and v: spec.setdefault(soup_text(k).lower(), soup_text(v))
    geo = prop.get("geo") or {}
    mp = soup.select_one(".js-property-map[data-lat]")
    lat = _num(geo.get("latitude") or (mp and mp.get("data-lat")))
    lon = _num(geo.get("longitude") or (mp and mp.get("data-lng")))
    loc = (prop.get("address") or {}).get("addressLocality") or ""
    town, region = place(loc, soup_text(soup.select_one(".property__location")), title, cf=cf)
    imgs = prop.get("image") or []
    desc = soup.select_one(".property__description.hidden-sm") or soup.select_one(".property__description")
    pid = re.search(r"postid-(\d+)", " ".join(body["class"]))
    return dict(u=url, cf=cf, id=str(prop.get("identifier") or (pid and pid[1]) or _slug(url)),
                title=title, kind=kind, status=labels or status, price=price,
                beds=_int(prop.get("numberOfBedrooms") or spec.get("bedrooms")),
                living_m2=area_m2(spec.get("internal area") or spec.get("living area")),
                plot_m2=area_m2(spec.get("land area") or spec.get("lot size") or spec.get("plot size") or spec.get("land size")),
                town=town or loc or None, region=region, lat=lat, lon=lon,
                imgs=_imgs(imgs if isinstance(imgs, list) else [imgs], url),
                desc=soup_text(desc) or html.unescape(prop.get("description") or ""))


def strict_area(value, unit):
    """One complete quantity ('0.35', '.35', '1,500') and an exact unit ('acres', 'Sq Ft') -> m², else None.
    Ranges ('.2 - 1.25'), 'N/A', a missing unit and anything else ambiguous give no denominator."""
    n = _num(value)
    unit = re.sub(r"[,\s]+negotiable$", "", str(unit or "").strip(), flags=re.I)
    if n is None or n <= 0 or not unit: return None
    for pat, factor in UNITS + [(r"sf|sq\.?\s*ft\.?|square\s+feet", 0.09290304)]:
        if re.fullmatch(pat, unit, re.I):
            m2 = n * factor
            return round(m2, 1) if m2 < 100 else int(round(m2))
    return None


# ghgrealestate.com (Golden Hour Group, Houzez). Its WordPress REST route lists every property it carries (St.
# Lucia, the Dominican Republic, Mexico ...) with the Houzez meta: price and its postfix currency, lot and floor
# size with their units, bedrooms and the map pin; country, status and type are class_list taxonomy slugs. The
# detail page is still fetched: it confirms the listing is live and carries the description and photo.
GHG = "https://ghgrealestate.com"
GHG_API = GHG + "/wp-json/wp/v2/properties?per_page=100&_fields=id,link,modified,title,class_list,property_meta&page="
GHG_LISTING = re.compile(re.escape(GHG) + r"/property/[^/?#]+/")
GHG_PAGES = 10
GHG_RECORDS = {}     # listing URL -> its REST record, filled by ghg_urls() for ghg_page()
GHG_COMMERCIAL = {"commercial-property", "hotel", "office", "retail", "restaurant", "warehouse", "industrial",
                  "manufacturing", "religious-commercial-property", "sports-fitness"}
GHG_RESIDENTIAL = {"residential-land", "agricultural-land", "agricultural", "residential-property", "house-for-sale",
                   "villa", "apartment-residential-property"}


def ghg_meta(rec):
    meta = rec.get("property_meta")
    if not isinstance(meta, dict):
        return {}
    return {k: (v[0] if isinstance(v, list) and v else v) for k, v in meta.items()}


GHG_PRICE_LABELS = ("fave_property_price_prefix", "fave_property_price_postfix")


def ghg_total_withdrawn(meta):
    """Only explicit REST evidence can invalidate an earlier ask. Missing or garbled fields cannot."""
    if str(meta.get("fave_show_price_placeholder")) == "1":
        return True
    if any(PRICE_ON_REQUEST.fullmatch(str(meta.get(k) or "").strip()) for k in ("fave_property_price", *GHG_PRICE_LABELS)):
        return True
    for field in GHG_PRICE_LABELS:
        label = str(meta.get(field) or "").strip()
        currency, recurring = RENT_UNIT.subn("", label)
        if recurring and (not currency or any(re.fullmatch(pat, currency, re.I) for pat, _ in CURRENCIES)):
            return True
    return False


def ghg_price(meta):
    """Only a total ask, with an optional currency on either side and no conflicting qualifiers."""
    amount = _num(meta.get("fave_property_price"))
    if str(meta.get("fave_show_price_placeholder")) == "1" or not amount or amount <= 0:
        return None
    currencies = set()
    for field in GHG_PRICE_LABELS:
        label = str(meta.get(field) or "").strip()
        label = re.sub(r"(?:^|[,\s]+)negotiable$", "", label, flags=re.I)
        if not label:
            continue
        currency = next((cur or "USD" for pat, cur in CURRENCIES if re.fullmatch(pat, label, re.I)), None)
        if not currency:
            return None
        currencies.add(currency)
    if len(currencies) > 1:
        return None
    return amount, next(iter(currencies), "USD")


def _terms(rec, tax):
    return [c[len(tax) + 1:] for c in rec.get("class_list") or [] if isinstance(c, str) and c.startswith(tax + "-")]


def ghg_offer(rec):
    """REST can establish a withdrawal even when no detail is due or accessible."""
    rendered = rec.get("title")
    rendered = rendered.get("rendered") if isinstance(rendered, dict) else None
    # An owner field can include a comma and a withdrawal. Check the full title first.
    title = " ".join(html.unescape(rendered).split()) if isinstance(rendered, str) else ""
    offers = _terms(rec, "property_status")
    status = offers + _terms(rec, "property_label")
    if gone(status, (title,)):
        return title, status, "not for sale"
    if "for-sale" not in offers:
        return title, status, "unknown offer"
    types = set(_terms(rec, "property_type"))
    # Commercial land also filed as residential or agricultural can be eligible.
    if (commercial_title(title) or any(MIXED_USE.search(t) for t in types) or types & GHG_COMMERCIAL
            or "commercial-land" in types and not types & GHG_RESIDENTIAL):
        return title, status, "commercial"
    return title, status, None


def ghg_urls(f, withdrawn=None):
    """Read active St. Lucia records and separately collect verified withdrawals by URL and REST ID.
    Keep both on a partial enumeration, including when a later page cannot be read."""
    GHG_RECORDS.clear()
    partial = False
    claims = {}
    eligibility = {}
    aliases = {}
    out = {}

    def discard(url):
        GHG_RECORDS.pop(url, None)
        out.pop(url, None)
        if withdrawn is not None:
            withdrawn.pop(url, None)

    for n in range(1, GHG_PAGES + 1):
        url = GHG_API + str(n)
        try:
            data = f.get_bytes(url)
        except requests.RequestException as e:
            if n == 1:
                raise
            raise CutShort(list(out.items()), f"page {n}: {type(e).__name__}") from e
        try: recs = json.loads(data) if data is not None else None
        except ValueError: recs = None
        if not isinstance(recs, list):
            if n == 1: raise ValueError("REST route missing or not JSON")
            raise CutShort(list(out.items()), f"page {n} unreadable")
        for rec in recs:
            u = rec.get("link") if isinstance(rec, dict) else None
            countries = set(_terms(rec, "property_country")) if isinstance(rec, dict) else set()
            if not isinstance(u, str) or not GHG_LISTING.fullmatch(u) or len(countries) != 1:
                partial = True
                continue
            if "saint-lucia" not in countries:
                continue
            ref = str(rec.get("id"))
            if not re.fullmatch(r"[1-9]\d*", ref):
                partial = True
                continue
            if claims.setdefault(u, ref) != ref:
                # Neither ID can be trusted at this URL. Keep it excluded even
                # if a later REST page repeats the first claim.
                claims[u] = None
                partial = True
                discard(u)
                continue
            _, _, reason = ghg_offer(rec)
            if reason == "unknown offer":
                partial = True
                continue
            hidden = reason is None and ghg_total_withdrawn(ghg_meta(rec))
            eligible = reason is None and not hidden
            # A stale alias can disagree with the current sale. Exclude the
            # entire ID before detail fetches, even if the next page blocks.
            if eligibility.setdefault(ref, eligible) != eligible:
                eligibility[ref] = None
                partial = True
                for alias in aliases.pop(ref, ()):
                    discard(alias)
                continue
            aliases.setdefault(ref, set()).add(u)
            if reason == "not for sale" or hidden:
                if withdrawn is not None:
                    withdrawn[u] = ref
                continue
            GHG_RECORDS[u] = rec
            out[u] = rec.get("modified")
        if getattr(f, "final_url", url) != url:
            raise CutShort(list(out.items()), f"REST page {n} redirected")
        if len(recs) < 100:
            if partial: raise CutShort(list(out.items()), "incomplete REST records")
            return list(out.items())
    raise CutShort(list(out.items()), f"more than {GHG_PAGES} REST pages")


def ghg_page(soup, url, final_url=None):
    rec = GHG_RECORDS.get(url)
    body = soup.find("body")
    if not rec or not body or "single-property" not in (body.get("class") or []): return "not a listing"
    post = re.search(r"\bpostid-(\d+)\b", " ".join(body["class"]))
    if post and rec.get("id") is not None and post[1] != str(rec["id"]):
        return "not a listing"
    # Only a matching WordPress post ID can establish identity across slugs.
    if not post and ((final_url and final_url != url) or not detail_matches(soup, url, None, ())):
        return "conflicting identity"
    countries = set(_terms(rec, "property_country"))
    if len(countries) > 1: return "conflicting country"
    if "saint-lucia" not in countries: return "other country"
    meta = ghg_meta(rec)
    title, status, reason = ghg_offer(rec)
    if reason: return reason
    title = redact_title(title)
    types = set(_terms(rec, "property_type"))
    price = ghg_price(meta)
    if not price: return "no price"
    og = soup.select_one('meta[property="og:image"]')
    desc = soup.select_one("#property-description-wrap")
    if desc:
        for h in desc.select("h2, h3, .block-title-wrap"): h.decompose()
    areas = [t.replace("-", " ") for t in _terms(rec, "property_area")]
    return dict(u=url, id=str(rec.get("id") or _slug(url)), title=title, kind=" ".join(sorted(types)).replace("-", " "),
                status=" ".join(status), price=price, beds=_int(meta.get("fave_property_bedrooms")),
                living_m2=strict_area(meta.get("fave_property_size"), meta.get("fave_property_size_prefix")),
                plot_m2=strict_area(meta.get("fave_property_land"), meta.get("fave_property_land_postfix")),
                town=None, region=", ".join(areas) or None,
                lat=_num(meta.get("houzez_geolocation_lat")), lon=_num(meta.get("houzez_geolocation_long")),
                imgs=_imgs([og and og.get("content")], url), desc=soup_text(desc))


# paradisepropertiesstlucia.com (custom CMS). /real-estate/properties/index/1 is "All Properties for Sale", 12
# cards a page (?page=N); its sitemap is stale (old /property/ slugs redirect to the index). Detail pages carry a
# label/value list (Status, Offer Type, Type, sizes in Sq Ft) and both the USD and the EC$ figure; no map pin.
PP = "https://paradisepropertiesstlucia.com"
PP_INDEX = PP + "/real-estate/properties/index/1"
PP_LISTING = re.compile(re.escape(PP) + r"/property/[a-z0-9-]+")
PP_PAGE = re.compile(re.escape(PP_INDEX) + r"(?:\?page=([1-9]\d*))?")
PP_PAGES = 30


def paradise_cards(soup):
    """Keep a placeholder for every unresolved card so a partial index cannot authorize pruning."""
    cards = []
    for card in soup.select(".property-card") if soup else ():
        urls = set()
        for a in [card] if card.name == "a" else card.select("a[href]"):
            try:
                target = urlsplit(urljoin(PP_INDEX, (a.get("href") or "").strip()))
                url = target._replace(query="", fragment="").geturl().removesuffix("/")
            except ValueError:
                continue
            if PP_LISTING.fullmatch(url):
                urls.add(url)
        cards.append(urls.pop() if len(urls) == 1 else None)
    return cards


def paradise_urls(f):
    seen = {}
    last = 1
    for n in range(1, PP_PAGES + 1):
        url = PP_INDEX if n == 1 else f"{PP_INDEX}?page={n}"
        try:
            page = f.get(url)
        except requests.RequestException as e:
            if not seen:
                raise
            raise CutShort(list(seen.items()), f"page {n}: {type(e).__name__}") from e
        cards = paradise_cards(page)
        if None in cards:
            seen.update(dict.fromkeys(u for u in cards if u))
            raise CutShort(list(seen.items()), "unrecognized listing card")
        if n == 1 and not cards: raise ValueError(f"{url} has no listing cards")
        if not cards or not set(cards).difference(seen):
            raise CutShort(list(seen.items()), f"{url} has no new listing cards")
        seen.update(dict.fromkeys(cards))
        if getattr(f, "final_url", url) != url:
            raise CutShort(list(seen.items()), f"index page {n} redirected")
        # The pager can expose more pages as we advance. Only follow this index's numbered links.
        for a in page.select('.pag, a[rel~="next"], a[href*="?page="]:not(.property-card)'):
            href = (a.get("href") or "").strip()
            m = PP_PAGE.fullmatch(urljoin(url, href))
            if not m or not href or href.startswith("#"):
                raise CutShort(list(seen.items()), "unrecognized pagination")
            number = int(m[1] or 1)
            label = text(a)
            if (label.isdecimal() and int(label) != number) or ("next" in a.get("rel", []) and number <= n):
                raise CutShort(list(seen.items()), "inconsistent page number")
            last = max(last, number)
        if n >= last:
            return list(seen.items())
    raise CutShort(list(seen.items()), f"{last} index pages, only {PP_PAGES} read")


def paradise_fields(soup):
    fields = {}
    for k in soup.select(".detail-list-grid .fea-title"):
        v = k.find_next_sibling(class_=["fea-title", "pro-data"])
        if v and "pro-data" in v["class"]:
            fields.setdefault(soup_text(k).rstrip(":").strip(), soup_text(v))
    return fields


RENT_PERIODS = {"monthly": "month", "weekly": "week", "nightly": "night", "daily": "day",
                "yearly": "year", "annual": "year", "annually": "year", "annum": "year"}


def paradise_price(soup):
    """Distinguish a verified total or withdrawal from conflicting price fields."""
    prices = soup.select(".detail-list-grid .currency_change, .detail-list-grid .currency_change_xcd")
    if prices and all(PRICE_ON_REQUEST.fullmatch(soup_text(node)) for node in prices):
        for node in prices:
            value = node.get("data-og-value", "").strip()
            if value and _num(value) != 0 and not PRICE_ON_REQUEST.fullmatch(value):
                return "no price"
        return "not for sale"

    displayed, amounts, periods = {}, {}, set()
    for node in prices:
        prefix = "EC" if "currency_change_xcd" in node["class"] else "US"
        label = soup_text(node)
        unit = RENT_UNIT.search(label)
        if unit:
            period = unit[0].lower().strip(" /").removeprefix("per ")
            periods.add(RENT_PERIODS.get(period, period))
            label = label[:unit.start()]
        else:
            periods.add(None)
        total = re.fullmatch(prefix + r"\s*\$\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?)", label)
        if not total: return "no price"
        value = _num(total[1])
        if value is None or displayed.setdefault(prefix, value) != value: return "no price"
        raw = node.get("data-og-value", "").strip()
        amount = _num(raw)
        if unit and not amount: return "no price"
        if raw and amount is None: return "no price"
        if amount:
            if amount != value: return "no price"
            amounts[prefix] = amount
    # The portal's conversions vary around the XCD peg (about 2.67–2.73).
    # Check even a display without a usable attribute before choosing the round ask.
    if all(displayed.get(k) for k in ("US", "EC")):
        if not math.isclose(displayed["US"], displayed["EC"] * FX["XCD"], rel_tol=0.02):
            return "no price"
    usd, xcd = amounts.get("US"), amounts.get("EC")
    # Only matching, independently backed rates can retire a verified sale.
    if len(periods) != 1: return "no price"
    if None not in periods: return "not for sale" if usd and xcd else "no price"
    if usd and (usd % 1000 == 0 or not xcd or xcd % 1000): return usd, "USD"
    if xcd: return xcd, "XCD"
    return "no price"


def paradise_page(soup, url, expected=(), fields=None, final_url=None):
    if fields is None: fields = paradise_fields(soup)
    if not re.fullmatch(r"[1-9]\d*", fields.get("Property ID", "")): return "not a listing"
    if not detail_matches(soup, url, fields["Property ID"], expected, final_url): return "conflicting identity"
    og = soup.select_one('meta[property="og:title"]')
    title = (og.get("content") if og else "") or soup_text(soup.select_one("h1"))
    status, kind = fields.get("Status", ""), "; ".join(filter(None, (fields.get("Type"), fields.get("Pro. Style"))))
    offer = fields.get("Offer Type", "").lower()
    if gone((status, offer), (title,)): return "not for sale"
    if offer != "sale": return "unknown offer"
    if re.search(r"commercial", fields.get("Type", ""), re.I) or commercial_title(title): return "commercial"
    title = redact_title(title)
    price = paradise_price(soup)
    if isinstance(price, str): return price
    imgs = []
    for s in soup.select("script.w-json"):
        try: imgs += [i.get("url") for i in json.loads(s.string or "").get("items", []) if isinstance(i, dict)]
        except (ValueError, AttributeError): continue
    head = soup.find(["h3", "h4"], string=re.compile(r"^\s*Property Description\s*$"))
    body = head.find_parent(class_="w-richtext") if head else None
    if body: head.decompose()
    desc = soup_text(body)
    meta_desc = soup.select_one('meta[property="og:description"]')
    split = lambda s: re.fullmatch(r"([\d,.]+)\s*(.+)", s or "")
    living, plot = split(fields.get("Property Size")), split(fields.get("Lot Size"))
    return dict(u=url, id=fields["Property ID"], title=title, kind=kind, status=status, price=price,
                beds=_int(fields.get("Bedrooms")), living_m2=strict_area(*living.groups()) if living else None,
                plot_m2=strict_area(*plot.groups()) if plot else None, town=fields.get("Location"), region=None,
                lat=None, lon=None, imgs=_imgs(imgs, url),
                desc=desc or (meta_desc.get("content") if meta_desc else ""))

# ---------------------------------------------------------------- registry
# key: (countries, display name, enumerate, parse detail page). Order is priority: when two portals carry the
# same listing the earlier one keeps it, so agencies come before the aggregators that copy their feeds.
SOURCES = {
    "raywhite-vu": (("Vanuatu",), "Ray White Vanuatu", raywhite_vu_urls, wpr_page),
    "iproperty-vu": (("Vanuatu",), "iProperty Vanuatu", iproperty_vu_urls, iproperty_vu_page),
    "myvanuatu": (("Vanuatu",), "My Vanuatu", myvanuatu_urls, wpr_page),
    "vanuatulistings": (("Vanuatu",), "Vanuatu Listings", vanuatulistings_urls, vanuatulistings_page),
    "jefftikitau": (("Cook Islands",), "JT Real Estate", jefftikitau_urls, jefftikitau_page),
    "cookislands-re": (("Cook Islands",), "Cook Islands Real Estate", cookislands_re_urls, cookislands_re_page),
    "realpropertygrenada": (("Grenada",), "Real Property Grenada", realpropertygrenada_urls, realpropertygrenada_page),
    "altman-gd": (("Grenada",), "Altman Real Estate Grenada", altman_gd_urls, altman_gd_page),
    "remax-caribbean": (("Grenada", "St. Lucia"), "RE/MAX Caribbean Islands", remax_caribbean_urls, remax_caribbean_page),
    "realtystlucia": (("St. Lucia",), "Realty St. Lucia", realtystlucia_urls, realtystlucia_page),
    "7thheaven": (("St. Lucia", "Grenada"), "7th Heaven Properties", sevenheaven_urls, sevenheaven_page),
    "ghg-lc": (("St. Lucia",), "Golden Hour Group Real Estate", ghg_urls, ghg_page),
    "paradise-lc": (("St. Lucia",), "Paradise Properties St. Lucia", paradise_urls, paradise_page),
}


def rb_of(key): return f"src:caribpac-{key}"


def rb0(row): return (row.get("rb") or "").split("+")[0]


def url_country(key, url):
    """The country a listing URL belongs to, from its path on the two-country portals."""
    if key == "remax-caribbean":
        m = RMC_LISTING.match(url.split(RMC, 1)[-1])
        return RMC_COUNTRIES[m[1]] if m else None
    if key == "7thheaven":
        m = SH_LISTING.match(url)
        return SH_COUNTRIES[m[1]] if m else None
    return SOURCES[key][0][0]

# ---------------------------------------------------------------- candidates
KINDS = (("apartment", r"apartment|condo|penthouse|\bunits?\b|\bflat\b|studio|duplex"),
         ("villa", r"\bvillas?\b"),
         ("house", r"house|\bhomes?\b|cottage|chalet|bungalow|cabin|townhouse|residence\b|single family"),
         ("land", r"\bland\b|\blots?\b|plots?\b|parcel|acreage|vacant|rural|farm|section|hectares?|\bacres?\b|"
                  r"\bblock\b|subdivision|development site|(?:private|whole|entire) island\b|estate lot"))
BUILDING = re.compile(r"house|\bhomes?\b|villa|cottage|bungalow|residence\b|apartment|condo")
BEACH = re.compile(r"\b(?:beach\s?front|ocean\s?front|sea\s?front|water\s?front|absolute beach|on the beach|"
                   r"beachside|beach side)\b", re.I)
ESTATE_M2 = 20_234          # 5 acres


def classify(kind, title, desc=""):
    """-> (tp, label) or a skip reason. The raw kind field decides, then the title, then the description."""
    kind, title = kind or "", title or ""
    if MIXED_USE.search(kind) or commercial_title(title): return "commercial"
    if COMMERCIAL.search(kind) and not re.search(r"land|\blots?\b|residential|house|home|villa|farm|condo|apartment",
                                                 kind, re.I):
        return "commercial"
    for s in (kind, title, desc[:300]):
        for tp, pat in KINDS:
            if s and re.search(pat, s, re.I):
                # a generic "House" / "Residential" type field on a listing its title calls a villa
                return "villa" if tp == "house" and re.search(KINDS[1][1], title, re.I) else tp
    return "unknown type"


def label(tp, title, kind, plot):
    """land / house / villa / apartment, 'estate' for 5+ acres, 'beachfront ...' on the water."""
    t = "estate" if tp != "apartment" and (plot or 0) >= ESTATE_M2 else tp
    return f"beachfront {t}" if BEACH.search(f"{title} {kind}") else t


def finalize(cf, raw):
    """Raw page dict -> candidate (raw fields plus tp, t, usd, lat, lon, approx) or a skip reason."""
    title = " ".join(html.unescape(raw.get("title") or "").split())
    if not title or not raw.get("u"): return "not a listing"
    if gone((raw.get("status") or "",), (title,)): return "not for sale"
    tp = classify(raw.get("kind"), title, raw.get("desc") or "")
    # "4 Bedroom Ocean Vista", or a 'Residential' listing with a floor area
    if tp == "unknown type" and (isinstance(raw.get("beds"), int) and raw["beds"] > 0
                                 or isinstance(raw.get("living_m2"), (int, float)) and 20 <= raw["living_m2"] < 1e5):
        tp = "house"
    if tp in ("commercial", "unknown type"): return tp
    price = raw.get("price")
    if not price or price[1] not in FX or not _num(price[0]): return "no price"
    usd = to_usd(price)
    if not MIN_USD <= usd <= MAX_USD: return "implausible price"
    living, plot = raw.get("living_m2"), raw.get("plot_m2")
    living = living if living and 0 < living < 1e5 else None
    plot = plot if plot and 0 < plot < 1e9 else None
    beds = raw.get("beds") if isinstance(raw.get("beds"), int) and 0 < raw["beds"] < 50 else None
    # bedrooms or a floor area prove a building unless the portal's own type field says land
    if tp == "land" and (beds or living) and (not re.search(KINDS[3][1], raw.get("kind") or "", re.I)
                                              or beds and BUILDING.search(f"{raw.get('kind') or ''} {title}".lower())):
        tp = "house"
    if tp == "land": beds, living = None, None
    town, region = (raw.get("town") or "").strip(" ,.") or None, (raw.get("region") or "").strip(" ,.") or None
    hit = locate(cf, town, region, title, _slug(raw["u"]).replace("-", " "), (raw.get("desc") or "")[:400])
    lat, lon, approx = raw.get("lat"), raw.get("lon"), False
    if not in_box(cf, lat, lon):
        if not hit: return "no location"
        lat, lon, approx = hit[2], hit[3], True
    if hit:
        town = town or hit[0].title()
        region = region or hit[1] or None
    named = locate(cf, region)                  # 'Gros-Islet' / 'Saint George' -> the table's spelling
    if named and named[1] and norm(named[0]) == norm(named[1]): region = named[1]
    if cf == "Vanuatu": region = vu_island(region, town, title) or region
    return dict(raw, cf=cf, title=title, tp=tp, t=label(tp, title, raw.get("kind") or "", plot), price=price, usd=usd,
                beds=beds, living_m2=living, plot_m2=plot, town=town, region=region,
                lat=float(lat), lon=float(lon), approx=approx)


def to_row(key, c, today):
    """Candidate -> listing row (pacific_tax_haven.py's layout)."""
    cf, price = c["cf"], c["price"]
    row = {"cf": cf, "rg": redact_title(c.get("region") or "")[:40], "a": redact_title(c.get("town") or "")[:40],
           "tp": c["tp"], "t": c["t"],
           "beds": c.get("beds"), "usd": c["usd"], "cur": price[1], "lp": str(int(round(price[0]))),
           "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "u": c["u"], "name": redact_title(c["title"])[:140],
           "desc": blurb(c.get("desc")), "imgs": public_images(c.get("imgs"))[:10],
           "perks": ["🏖 beachfront"] if c["t"].startswith("beachfront") else [], "r": 50, "rb": rb_of(key),
           "source": SOURCES[key][1], "foreign_note": FOREIGN[cf], "foreign_friction": FRICTION[cf],
           "first_seen": today, "last_seen": today, "loc_approx": bool(c.get("approx"))}
    if key in ("paradise-lc", "ghg-lc") and c.get("id"): row["source_id"] = str(c["id"])
    if c.get("approx"): row["loc_src"] = TOWN_PIN
    living, plot = c.get("living_m2"), c.get("plot_m2")
    m2 = plot if c["tp"] == "land" else living or plot
    if m2: row["m2"] = m2
    if living: row["living_m2"] = living
    if plot: row["plot_m2"] = plot; row["ac"] = round(plot / 4046.86, 3)
    return row

# ---------------------------------------------------------------- duplicates
def _group(tp): return "land" if tp == "land" else "building"


def _size(r):
    return r.get("plot_m2") if r.get("tp") == "land" else r.get("living_m2") or r.get("plot_m2") or r.get("m2")


def _close(a, b, tol): return bool(a and b) and abs(a - b) <= tol * max(a, b)


def same_listing(a, b):
    """Require corroborating town or title evidence. Different known towns rule out a match."""
    if a.get("cf") != b.get("cf") or not _close(a.get("usd"), b.get("usd"), 0.02): return False
    town_a, town_b = norm(a.get("a") or a.get("town")), norm(b.get("a") or b.get("town"))
    if town_a and town_b and town_a != town_b: return False
    ta, tb = norm(a.get("name") or a.get("title")), norm(b.get("name") or b.get("title"))
    same_title = bool(ta) and ta == tb
    same_town = bool(town_a) and town_a == town_b
    if _group(a.get("tp")) != _group(b.get("tp")):
        return same_title and _close(a.get("usd"), b.get("usd"), 0.005)
    sa, sb = _size(a), _size(b)
    if sa and sb: return (same_town or same_title) and _close(sa, sb, 0.05)
    return same_title or (same_town and _close(a.get("usd"), b.get("usd"), 0.005))


def unique_listings(rows):
    """Collapse repeated IDs within a portal before comparing distinct properties."""
    unique, repeated, seen = [], [], set()
    for key, ref, r in rows:
        ident = (key, r["cf"], str(ref or r["u"]))
        (repeated if ident in seen else unique).append((key, r))
        seen.add(ident)
    return unique, repeated


def cross_duplicates(items):
    """Items are in priority order. Preserve a whole group if a portal has multiple possible matches."""
    matches, buckets = {}, {}
    for i, (key, r) in enumerate(items):
        bucket = buckets.setdefault(r["cf"], [])
        for j in bucket:
            other, row = items[j]
            if key != other and same_listing(r, row):
                matches.setdefault(i, set()).add(j)
                matches.setdefault(j, set()).add(i)
        bucket.append(i)

    dropped, pending = {}, set(matches)
    while pending:
        group, todo = set(), [pending.pop()]
        while todo:
            i = todo.pop()
            group.add(i)
            neighbours = matches[i] & pending
            pending.difference_update(neighbours)
            todo.extend(neighbours)
        if len({items[i][0] for i in group}) != len(group):
            continue
        # Price/size tolerances aren't transitive. Only suppress direct matches to a winner.
        for i in sorted(group):
            if i not in dropped:
                for j in matches[i]:
                    if j > i: dropped.setdefault(j, i)
    refs = [(key, r["u"]) for key, r in items]
    return {refs[j]: refs[i] for j, i in dropped.items()}


def dedupe(rows):
    """[(key, listing id, row)] in priority order -> (kept, dropped) [(key, row)]."""
    unique, dropped = unique_listings(rows)
    duplicates = cross_duplicates(unique)
    kept = []
    for key, r in unique:
        (dropped if (key, r["u"]) in duplicates else kept).append((key, r))
    return kept, dropped

# ---------------------------------------------------------------- crawl
DETAIL_REMOVALS = {"not for sale", "commercial", "other country"}
REMOVALS = DETAIL_REMOVALS | {"gone (404)"}


def due(entry, lastmod, today):
    """Refetch rank of a cached URL: 0 not due, 1 changed or due a refresh, 2 only a retry of an ambiguous skip
    (no price, unknown type ...) whose page has not changed - those go last so they can't starve changed pages."""
    if "at" not in entry or (lastmod and entry.get("lm") != lastmod): return 1
    if not lastmod and (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(entry["at"])).days > REFRESH_DAYS:
        return 1
    if entry.get("why") == "superseded":
        return 0
    return 2 if "c" not in entry and entry.get("why") not in REMOVALS else 0


def entry(lastmod, today, c): return {"lm": lastmod, "at": today, **({"c": c} if isinstance(c, dict) else {"why": c})}


def reconcile_paradise(urls, cache, status):
    """Choose the latest verified detail per property before URL-order deduplication."""
    def verified_ref(e):
        # Legacy skips may still carry a source_id from an earlier withdrawal.
        return e.get("source_id") if e.get("why") in DETAIL_REMOVALS else e.get("c", {}).get("id")

    aliases = {}
    listed = {u for u, _ in urls}
    # Cards carry no ID. Any unresolved detail could be a renamed property, so
    # only explicit withdrawals can retire old inventory until we resolve it.
    resolved = {verified_ref(cache.get(u, {})) for u in listed} - {None}
    for u in listed:
        e = cache.get(u, {})
        if e.get("why") == "superseded" and e.get("source_id") in resolved:
            continue
        if not verified_ref(e):
            status["listed"] = None
            break
    for u, e in cache.items():
        if status["listed"] is not None and u not in listed:
            continue
        ref = verified_ref(e)
        if ref:
            aliases.setdefault(str(ref), []).append(u)
    superseded = set()
    for ref, group in aliases.items():
        if listed.isdisjoint(group):
            continue
        # One crawl shares a timestamp. A confirmed withdrawal wins a tie.
        latest = max(group, key=lambda u: (alias_time(cache[u]), cache[u].get("why") in DETAIL_REMOVALS, u))
        withdrawn = cache[latest].get("why") in DETAIL_REMOVALS
        if withdrawn:
            status.setdefault("withdrawn_ids", {})[ref] = alias_time(cache[latest])
        else:
            superseded.update(u for u in group if u != latest)
        # Invalidate contradictory evidence permanently, even if the winning
        # URL later disappears. Keep each alias's own identity and fetch times.
        for u in group:
            if ("why" in cache[u]) != withdrawn:
                local = {k: v for k, v in cache[u].items() if k in ("lm", "at", "attempt")}
                if not withdrawn:
                    # Keep the start of this URL's negative status, never a live
                    # withdrawal that could be revived by a miss on the new URL.
                    local["withdrawn_since"] = alias_time(cache[u])
                cache[u] = dict(local, source_id=ref, why="superseded", superseded_ns=time.time_ns())
                superseded.add(u)
    if status["listed"] is not None:
        status["removed"].update(listed & superseded)
    return [(u, lm) for u, lm in urls if u not in superseded]


def reconcile_ghg(urls, withdrawn, saved_ids, cache, status, today):
    """REST IDs survive slug edits. Keep the previous detail until the new one validates."""
    partial_index = status["listed"] is None
    known = {u: str(e["c"]["id"]) for u, e in cache.items() if e.get("c", {}).get("id")}
    conflicts = set()
    for u, ref in (saved_ids or {}).items():
        if u in known and known[u] != str(ref):
            conflicts.add(u)
            status["listed"] = None
        # The shard still owns the history even if the cache has the next occupant.
        known[u] = str(ref)
    active = {str(GHG_RECORDS[u]["id"]): u for u, _ in urls}
    rest_ids = {str(rec["id"]) for rec in GHG_RECORDS.values()}
    sold = set(withdrawn.values()) - rest_ids
    for u, ref in withdrawn.items():
        # A reused slug is not evidence against its previous owner.
        if ref not in sold or u in GHG_RECORDS or u in conflicts or known.get(u, ref) != ref:
            status["listed"] = None
            continue
        status["removed"].add(u)
    # Explicit REST use follows the ID even if the detail failed, moved or was never cached.
    # Invalidate only a matching candidate. A reused URL may still hold a different sale.
    for u, lm in urls:
        rec = GHG_RECORDS[u]
        ref = str(rec["id"])
        if ghg_offer(rec)[2] == "commercial":
            sold.add(ref)
            if cache.get(u, {}).get("c", {}).get("id") == ref:
                cache[u] = dict(entry(lm, today, "commercial"), source_id=ref)
        elif cache.get(u, {}).get("source_id") == ref:
            sold.add(ref)
    status["withdrawn_ids"] = dict.fromkeys(sold)
    for old, ref in known.items():
        new = active.get(ref)
        if new == old:
            continue
        replacement = cache.get(new, {})
        # REST may lead the detail page. Retry even if the old URL was reused.
        if replacement.get("why") == "gone (404)":
            replacement["why"] = "missing replacement"
        if old in conflicts or (old in GHG_RECORDS and str(GHG_RECORDS[old]["id"]) != ref):
            continue
        if ref in sold:
            status["removed"].add(old)
            continue
        if not new:
            continue
        if replacement.get("c", {}).get("id") == ref:
            cache.pop(old, None)
        elif status["listed"] is not None:
            status["listed"].add(old)
    for u in status["removed"]:
        cache.pop(u, None)
    # If the new occupant was fetched first, keep it cached until the previous
    # occupant can move. Publishing it now would overwrite the only stored history.
    resolved = sold | {ref for ref, u in active.items() if cache.get(u, {}).get("c", {}).get("id") == ref}
    displaced = {str(ref): u for u, ref in (saved_ids or {}).items()
                 if u in GHG_RECORDS and str(ref) != str(GHG_RECORDS[u]["id"])}
    pending = set()
    for ref, u in displaced.items():
        # Only a complete index can establish that a displaced ID disappeared.
        if ref in resolved or (not partial_index and ref not in rest_ids):
            continue
        # If B cannot move into A's URL, C must also wait to take B's URL.
        while u and u not in pending:
            pending.add(u)
            u = displaced.get(str(GHG_RECORDS[u]["id"]))
    # The old ID can lose its page even while the URL remains listed. Back it
    # up before publication, leaving pending moves with their original rows.
    status["displaced"] = set(displaced.values()) - pending
    return [(u, lm) for u, lm in urls if u not in pending]


def scrape(key, f, cache, want, limit, max_new, today, saved_ids=None, pruned_withdrawals=None):
    """-> (candidates, report, status). cache[url] = {"lm", "at", "c" | "why"} is updated in place.
    status: listed - every listing URL (of the wanted countries) when the enumeration was whole and not cut by
    --limit, else None; removed - URLs confirmed gone, sold, rented, commercial or in another country."""
    if pruned_withdrawals is None:
        pruned_withdrawals = {}
    countries, name, urls_fn, page_fn = SOURCES[key]
    rep = {"source": name, "countries": [c for c in countries if c in want], "enumerated": 0, "fetched": 0,
           "parsed": 0, "from_cache": 0, "skipped": Counter(), "examples": {}, "errors": 0, "blocked": None}
    status = {"listed": None, "removed": set()}
    withdrawn = {}
    cut = None
    if key == "ghg-lc":
        # The deadline can interrupt enumeration before ghg_urls even starts.
        GHG_RECORDS.clear()
    try:
        try:
            with interrupt_at(getattr(f, "deadline", None)):
                urls = urls_fn(f, withdrawn) if key == "ghg-lc" else urls_fn(f)
        except CutShort as e:
            urls, cut = e.urls, str(e)
        if not urls and not withdrawn: raise ValueError(cut or "no listing URLs")
    except BudgetExpired:
        rep["blocked"] = "crawl budget exhausted"
        log(f"  {name}: stopped, crawl budget exhausted")
    except Blocked as e:
        rep["blocked"] = str(e); log(f"  {name}: skipped, {e}")
    except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError) as e:
        rep["blocked"] = f"enumeration failed: {e.__class__.__name__}: {e}"; log(f"  {name}: {rep['blocked']}")
    if rep["blocked"] is not None:
        if key == "ghg-lc":
            # Only apply explicit withdrawals from completed records. A partial
            # index cannot authorize moves or pruning of unrelated sales.
            commercial = [(u, rec.get("modified")) for u, rec in GHG_RECORDS.items()
                          if ghg_offer(rec)[2] == "commercial"]
            if withdrawn or commercial:
                reconcile_ghg(commercial, withdrawn, saved_ids, cache, status, today)
        return [], rep, status
    urls = [(u, lm) for u, lm in dict(urls).items() if url_country(key, u) in want]
    urls.sort(key=lambda p: p[1] or "", reverse=True)       # newest first (stable: index order without lastmod)
    if limit: urls = urls[:limit]
    elif cut: log(f"  {name}: enumeration cut short ({cut}), {len(urls)} URLs treated as partial")
    elif len(urls) < KEEP_SHARE * (held := sum(url_country(key, u) in want for u in cache)):
        log(f"  {name}: {len(urls)} URLs vs {held} cached - enumeration looks cut short, treated as partial")
    else:
        status["listed"] = {u for u, _ in urls}
    rep["enumerated"] = len(urls)
    rank = {u: due(cache[u], lm, today) if u in cache else -1 for u, lm in urls}    # new URLs first
    if key == "ghg-lc":
        for u, lm in urls:
            e = cache.get(u, {})
            rec = GHG_RECORDS[u]
            ref = str(rec["id"])
            if e.get("why") in ("gone (404)", "missing replacement"):
                # A miss belongs to one REST record, but is not a verified withdrawal.
                # Retry active records the next day even if REST modified never changes.
                if e.get("rest_id") != ref:
                    del cache[u]
                    rank[u] = -1
                elif e.get("at") != today:
                    rank[u] = 1
            elif e.get("why") in DETAIL_REMOVALS and (
                    e.get("source_id") != ref or e.get("lm") != lm
                    or e["why"] == "commercial" and ghg_offer(rec)[2] != "commercial"):
                # REST can correct a use classification without advancing modified.
                del cache[u]
                rank[u] = -1
            elif "c" in e:
                if str(e["c"].get("id")) != ref:
                    rank[u] = -1  # A different property can reuse an unchanged URL and lastmod.
                elif (price := ghg_price(ghg_meta(rec))) and price != tuple(e["c"].get("price") or ()):
                    # WordPress can change just the ask or currency without advancing modified.
                    rank[u] = 1
    # Move an invalidated alias behind its replacement once. Subsequent
    # attempts, successful or not, rotate normally under a one-page budget.
    def priority(u):
        e = cache.get(u, {})
        return max(e.get("attempt", 0), e.get("superseded_ns", 0)), rank[u]

    order = sorted((u for u in rank if rank[u]), key=priority)
    todo = set(order[:max_new])
    verified_ns = time.time_ns()
    for u, lm in urls:
        if u not in todo: continue
        try:
            with interrupt_at(getattr(f, "deadline", None)):
                soup = f.get(u)
        except BudgetExpired:
            rep["blocked"] = "crawl budget exhausted"
            log(f"  {name}: stopped, crawl budget exhausted")
            break
        except Disallowed:
            cache.setdefault(u, {})["attempt"] = time.time_ns()
            rep["skipped"]["robots.txt disallows"] += 1; continue
        except Blocked as e:
            rep["blocked"] = str(e); log(f"  {name}: stopped, {e}")
            break
        except requests.RequestException as e:
            cache.setdefault(u, {})["attempt"] = time.time_ns()
            rep["errors"] += 1; log(f"  {name}: {u}: {e.__class__.__name__}")
            continue
        cache.setdefault(u, {})["attempt"] = time.time_ns()
        rep["fetched"] += 1
        try:
            if soup is None:
                redirected = key in ("ghg-lc", "paradise-lc") and getattr(f, "final_url", u) != u
                raw = "conflicting identity" if redirected else "gone (404)"
            elif key == "paradise-lc":
                expected = (cache[u].get("c", {}).get("id"), cache[u].get("source_id"), (saved_ids or {}).get(u))
                fields = paradise_fields(soup)
                raw = page_fn(soup, u, expected=expected, fields=fields, final_url=getattr(f, "final_url", u))
            elif key == "ghg-lc":
                raw = page_fn(soup, u, final_url=getattr(f, "final_url", u))
            else:
                raw = page_fn(soup, u)
            c = finalize(raw.get("cf") or url_country(key, u), raw) if isinstance(raw, dict) else raw
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            rep["errors"] += 1; log(f"  {name}: {u}: parse error {e.__class__.__name__}: {e}")
            continue
        if isinstance(c, dict) and c["cf"] not in want: c = "other country"
        if not isinstance(c, dict) and c not in REMOVALS:
            if "c" in cache[u] or (key == "paradise-lc" and cache[u].get("why") in DETAIL_REMOVALS | {"superseded"}):
                # Only the attempt time advances. Keep the last verified sale or withdrawal.
                rep["skipped"][c] += 1
            else:
                cache[u].update(entry(lm, today, c))
            continue
        result = entry(lm, today, c)
        if key == "paradise-lc":
            result["attempt"] = cache[u]["attempt"]
            evidence = pruned_withdrawals.pop(u, None) or withdrawal_evidence(cache[u])
            if soup is None:
                result.update(evidence)
            else:
                result["verified_ns"] = verified_ns
                if isinstance(c, str):
                    result["source_id"] = fields["Property ID"]
                    if evidence.get("superseded_ref") == result["source_id"]:
                        result["withdrawn_since"] = evidence["withdrawn_since"]
        if key == "ghg-lc" and isinstance(c, str):
            ref = str(GHG_RECORDS[u]["id"])
            if c == "gone (404)":
                result.update(rest_id=ref, attempt=cache[u]["attempt"])
            else:
                result["source_id"] = ref
        cache[u] = result
    if rep["blocked"]:
        status["listed"] = None  # partial refresh cannot establish that old listings disappeared
    # Capture direct misses before reconciliation filters pending occupants or
    # marks a missing replacement for retry. Neither makes the old URL usable.
    if key in ("ghg-lc", "paradise-lc"):
        status["missing"] = {u for u, _ in urls if cache.get(u, {}).get("why") in ("gone (404)", "missing replacement")}
    if key == "ghg-lc":
        urls = reconcile_ghg(urls, withdrawn, saved_ids, cache, status, today)
    elif key == "paradise-lc":
        urls = reconcile_paradise(urls, cache, status)
    status["removed"].update(status.get("missing", ()))
    if status["listed"] is not None:          # listings that left a checked, whole enumeration
        for u in set(cache) - status["listed"]:
            if url_country(key, u) not in want: continue
            old = cache.pop(u)
            if key == "paradise-lc" and (evidence := withdrawal_evidence(old)):
                pruned_withdrawals[u] = evidence
    out = []
    for u, _ in urls:
        e = cache.get(u)
        if e is None: continue
        if "c" in e:
            if key == "ghg-lc" and str(e["c"].get("id")) != str(GHG_RECORDS[u]["id"]):
                continue
            out.append(e["c"])
            if u not in todo: rep["from_cache"] += 1
        elif "why" in e:
            rep["skipped"][e["why"]] += 1
            rep["examples"].setdefault(e["why"], u)
            if e["why"] in REMOVALS: status["removed"].add(u)
    rep["parsed"] = len(out)
    rep["http"] = {str(k): v for k, v in sorted(f.stats.items(), key=str)}
    rep["skipped"] = dict(rep["skipped"])
    log(f"  {name}: {rep['enumerated']} URLs, {rep['fetched']} fetched, {rep['from_cache']} cached, "
        f"{len(out)} rows, skipped {rep['skipped']}, {rep['errors']} errors, HTTP {rep['http']}")
    return out, rep, status

# ---------------------------------------------------------------- shard upsert
def merge(rows, fresh, today):
    """Upsert this script's rows into `rows` (the loaded countries' rows) in place.
    fresh[key] = {"rows", "listed", "removed"}. Rows of other sources are never changed or removed; a new row
    that duplicates one of theirs (or another portal's) is not added. Returns {key: Counter(added, updated,
    removed, duplicate)}."""
    # Remove confirmed withdrawals first. A sold row cannot win a duplicate comparison.
    out = {key: Counter() for key in fresh}
    for key, st in fresh.items():
        rb = rb_of(key)
        held = {r["u"]: r for r in rows if rb0(r) == rb}
        listed, removed = st.get("listed"), set(st.get("removed") or ())
        if listed is not None and len(listed) < KEEP_SHARE * len(held): listed = None
        incoming = {r["u"]: r.get("source_id") for r in st["rows"]}
        by_id = {str(ref): u for u, ref in incoming.items() if ref}
        withdrawn = st.get("withdrawn_ids", set())
        # Plan moves against the original rows so a reused slug (even a swap) cannot
        # give one property's score, dates or enrichment to a different property.
        moves, drop = {}, set()
        counts = Counter(str(row["source_id"]) for row in held.values() if row.get("source_id"))
        for u, row in held.items():
            ref = str(row.get("source_id") or "")
            target = by_id.get(ref)
            if target and counts[ref] == 1:
                if target != u:
                    moves[u] = target
            elif ref in withdrawn or (ref and incoming.get(u) and str(incoming[u]) != ref):
                drop.add(u)
            elif u not in incoming and (u in removed or (listed is not None and u not in listed)):
                drop.add(u)
        # A legacy row at the destination may lack an ID. Prefer the known match.
        drop.update(target for target in moves.values() if target in held and target not in moves)
        if drop:
            rows[:] = [r for r in rows if not (rb0(r) == rb and r["u"] in drop)]
            out[key]["removed"] += len(drop)
        for old, target in moves.items():
            held[old]["u"] = target

    # Include inventory from partial or single-portal runs when deciding whether a match is unique.
    current = {(rb_of(k), r["u"]): r for k, st in fresh.items() for r in st["rows"]}
    if not current: return out
    compare = {(rb0(r), r["u"]): r for r in rows}
    compare.update(current)
    ordered = sorted(((rb, r) for (rb, _), r in compare.items()), key=lambda pair: SOURCES_ORDER.get(pair[0], -1))
    duplicates = cross_duplicates(ordered)
    for key, st in fresh.items():
        rb, n = rb_of(key), out[key]
        held = {r["u"]: r for r in rows if rb0(r) == rb}
        taken = {r["u"] for r in rows if rb0(r) != rb}
        drop = set()
        for item in st["rows"]:
            old = held.get(item["u"])
            winner = duplicates.get((rb, item["u"]))
            # A stored match can prevent an insert, but only a current winner can remove an existing row.
            if winner and (old is None or winner in current):
                if old is not None: drop.add(item["u"])
                n["duplicate"] += 1
                continue
            if old is None:
                if item["u"] in taken:
                    n["duplicate"] += 1; continue
                rows.append(item); held[item["u"]] = item; n["added"] += 1
                continue
            new = dict(item, first_seen=old.get("first_seen") or today)
            moved = (old.get("lat"), old.get("lon")) != (new["lat"], new["lon"])
            # Keep scores and enrichment from other jobs; drop location-derived fields when the pin moved.
            excluded = set()
            if key in ("paradise-lc", "ghg-lc"):
                excluded.update(("m2", "living_m2", "plot_m2", "ac"))
                if not new.get("m2") or new["m2"] != old.get("m2") or new["usd"] != old.get("usd"):
                    excluded.add("upm")
            new.update({k: v for k, v in old.items()
                        if k not in new and k not in excluded and not (moved and k in CARRY)})
            for k in ("rb", "r"):
                if k in old: new[k] = old[k]
            new["perks"] = list(dict.fromkeys((old.get("perks") or []) + item["perks"]))
            if {k: v for k, v in new.items() if k != "last_seen"} != {k: v for k, v in old.items() if k != "last_seen"}:
                n["updated"] += 1
            old.clear(); old.update(new)
        if drop:
            rows[:] = [r for r in rows if not (rb0(r) == rb and r["u"] in drop)]
            n["removed"] += len(drop)
    return out


SOURCES_ORDER = {rb_of(k): i for i, k in enumerate(SOURCES)}


def upsert(path, fresh, countries, today):
    """Lock, load only these countries' shards, merge, enrich distances and save them back."""
    with edit_listings(path, sorted(countries), create=True) as rows:
        return merge(rows, fresh, today)

# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--countries", default=",".join(COUNTRIES), help="codes or names: " + ", ".join(
        f"{k}={v}" for k, v in COUNTRIES.items()))
    ap.add_argument("--portals", help="comma-separated: " + ", ".join(SOURCES))
    ap.add_argument("--limit", type=int, default=0, help="only the first N listing URLs per portal (a partial run)")
    ap.add_argument("--max-new", type=int, default=MAX_NEW, help="detail pages to fetch per portal per run")
    ap.add_argument("--max-minutes", type=float, help="total run budget including publication")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print; no cache, nothing written")
    ap.add_argument("--out", help="also write {report, rows} JSON here")
    ap.add_argument("--listings", default=PATH)
    ap.add_argument("--cache", default=CACHE)
    a = ap.parse_args(argv)
    names = {**COUNTRIES, **{norm(v): v for v in COUNTRIES.values()}, "saint lucia": "St. Lucia"}
    asked = [c.strip() for c in a.countries.split(",") if c.strip()]
    if not asked or any(c.lower() not in names and norm(c) not in names for c in asked): ap.error("unknown country")
    want = {names.get(c.lower()) or names[norm(c)] for c in asked}
    portals = [k.strip() for k in a.portals.split(",") if k.strip()] if a.portals else list(SOURCES)
    if set(portals) - SOURCES.keys(): ap.error("unknown portal: " + ", ".join(sorted(set(portals) - SOURCES.keys())))
    if a.limit < 0 or a.max_new < 0: ap.error("negative page limit")
    if a.max_minutes is not None and not 0 < a.max_minutes * 60 < math.inf:
        ap.error("invalid run budget")
    with run_budget(a.max_minutes, reserve=2 if a.dry_run else 20) as (_, deadline):
        return run(a, want, portals, deadline)


def write_json(path, value, **options):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix=".caribpac-") as scratch:
        staged = os.path.join(scratch, "pending.json")
        with open(staged, "w") as fh:
            json.dump(value, fh, ensure_ascii=False, **options)
        os.replace(staged, path)


def run(a, want, portals, deadline):
    today = datetime.date.today().isoformat()
    cache = {}
    if not a.dry_run:
        try:
            with open(a.cache) as fh: cache = json.load(fh)
        except (OSError, ValueError):
            cache = {}
    cands, reports, status = [], {}, {}
    for key in SOURCES:
        if key not in portals or not want & set(SOURCES[key][0]): continue
        if deadline is not None and time.monotonic() >= deadline:
            log(f"  {SOURCES[key][1]}: not reached, crawl budget exhausted"); continue
        f = Fetcher()
        f.deadline = deadline
        pages = cache.setdefault(key, {})
        prior = None
        if not a.dry_run and key in ("ghg-lc", "paradise-lc"):
            prior = ListingHistory(a.listings, "St. Lucia", rb_of(key), cache, key)
        pruned = cache.setdefault("_paradise_withdrawals", {}) if prior and key == "paradise-lc" else None
        got, reports[key], status[key] = scrape(key, f, pages, want, a.limit, a.max_new, today,
                                                prior.ids if prior else None, pruned_withdrawals=pruned)
        history = {}
        if prior:
            st = status[key]
            retired = st.get("missing", set()) | st.get("displaced", set())
            history = prior.reconcile(retired, st.get("withdrawn_ids", {}), listed=st["listed"])
        if pruned and status[key]["listed"] is not None:
            # A replacement can be missing from both the index and page cache.
            # Keep the original withdrawal date until its history is resolved.
            live = {e["c"].get("id") for e in pages.values() if "c" in e}
            for url, evidence in list(pruned.items()):
                ref = evidence["superseded_ref"]
                if ref not in live and ref not in history:
                    del pruned[url]
        for candidate in got:
            row = to_row(key, candidate, today)
            row.update(history.get(row.get("source_id"), {}))
            cands.append((key, candidate.get("id"), row))
    kept, dropped = dedupe(cands)
    if dropped: log(f"  dropped {len(dropped)} cross-portal duplicates")
    for key, report in reports.items():
        counts = Counter(r["cf"] for k, r in kept if k == key)
        report["rows"] = sum(counts.values())
        report["by_country"] = dict(counts)
    if a.out:
        write_json(a.out, {"generated": today, "report": reports, "rows": [r for _, r in kept]}, indent=1)
    ok = [k for k, rep in reports.items() if not rep["blocked"] or rep["fetched"] or rep["parsed"]]
    by_cf = Counter(r["cf"] for _, r in kept)
    log("caribbean-pacific-islands: " + ", ".join(f"{cf} {n}" for cf, n in sorted(by_cf.items())) +
        f" rows from {len(ok)}/{len(reports)} portals")
    if a.dry_run:
        for key, r in kept[:3] + kept[3:][-3:]:
            log("   ", json.dumps({k: r.get(k) for k in ("cf", "tp", "t", "a", "rg", "usd", "cur", "m2", "beds",
                                                       "lat", "lon", "loc_approx", "u")}, ensure_ascii=False))
        log("caribbean-pacific-islands: dry run, nothing merged")
        return 0 if ok else 1
    # A host block stops further requests, but does not invalidate earlier explicit withdrawals.
    fresh = {k: {**st, "rows": []} for k, st in status.items() if k in ok or st["removed"] or st.get("withdrawn_ids")}
    if not fresh:
        return 1
    # Recheck cross-portal ambiguity with stored rows before applying any duplicate removals.
    unique, repeated = unique_listings(cands)
    for key, r in unique: fresh[key]["rows"].append(r)
    for key, r in repeated: fresh[key]["removed"].add(r["u"])
    try:
        redact_cached_contacts(cache)
        write_json(a.cache, cache, separators=(",", ":"))
        touched = {cf for k in fresh for cf in SOURCES[k][0] if cf in want}
        with publication(shards.store_for(a.listings)):
            merged = upsert(a.listings, fresh, touched, today)
    except (OSError, ValueError, RuntimeError, shards.StaleInventory) as e:
        log(f"caribbean-pacific-islands: {e.__class__.__name__}: {e} while publishing {a.listings}")
        return 1
    log("caribbean-pacific-islands: merged " + "; ".join(f"{SOURCES[k][1]} {dict(n)}" for k, n in merged.items()))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
