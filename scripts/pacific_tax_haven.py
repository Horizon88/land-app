"""Tax-advantaged Pacific listings from open agency sites -> listings.json.

Sources (plain HTML, enumerated from their sitemaps or index pages, checked Dec 2026):
  pa  casasolution.com (Panama; Chiriqui-heavy)  sitemap_index -> aios-listings-sitemap*.xml
  ni  remax-nicaragua.com                          sitemap.xml -> /nicaragua/<town>/<slug>-<id>
  vu  firstnationalvanuatu.com (Port Vila)         googlesitemap.xml + /, /buy links (robots: 10 s crawl delay)
  vu  ljhooker.vu                                  Buying.aspx?Page=n -> Listing.aspx?Id=...
  fj  professionalsfiji.com                        wp-sitemap-realestate-sales-1.xml; if detail pages keep
                                                   timing out, the /search/ result cards instead
Not used: realtor.com (robots.txt disallows generic crawlers) and the landrelay worker.

Politeness: one UA naming the project, robots.txt honoured (urllib.robotparser), at least 1.5 s
between requests to a host (or the robots Crawl-delay if longer), 30 s timeouts, at most 2
retries on timeouts / 5xx. A 403, 429 or challenge page skips the rest of that source.

Only for-sale listings: rentals, sold and under-contract listings are skipped, as are commercial
property (offices, shops, hotels, businesses). Coordinates come from the page's map link when it
has one (RE/MAX, Professionals Fiji); otherwise from TOWNS below, a hand-made table of town /
suburb / province centres, and the row is marked loc_approx. Prices are converted with FX below.
Panama and Nicaragua rows carry coast_side ("Pacific" / "Caribbean" / "Interior") from the
province or department; all are kept.

Rows get rb "src:pacific-<source>" and replace only that source's rows. A source that finds no
rows (blocked, down, or a markup change) keeps its old rows, and so does one that finds fewer
than half of the rows it held. Measured fields are carried over from the old row as in
italy_homes.py. foreign_note is per country; clean_listings.py moves it to docs/foreign_notes.json.

Each run fetches at most --max-new detail pages per source that are not in the cache
(data/pacific_tax_haven_cache.json, keyed by URL and sitemap lastmod; pages without a lastmod are
refetched after REFRESH_DAYS), so the first full crawl is spread over several hourly runs.

Usage: python3 scripts/pacific_tax_haven.py [--countries pa,ni,vu,fj] [--max-per-source N]
                                            [--max-new N] [--dry-run] [--out PATH]
"""
import argparse, html, json, os, re, subprocess, sys, time, unicodedata
import urllib.robotparser
from collections import Counter
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
CACHE = os.path.join(ROOT, "data", "pacific_tax_haven_cache.json")
UA = "Mozilla/5.0 (compatible; land-app research; +https://horizon88.github.io/land-app)"
TIMEOUT, RETRIES, MIN_GAP, REFRESH_DAYS, MAX_NEW, KEEP_SHARE = 30, 2, 1.5, 14, 60, 0.5
# USD per unit, mid-market mid-December 2026 (VUV ~120/USD, FJD ~2.3/USD), rounded.
FX = {"USD": 1.0, "VUV": 1 / 120, "FJD": 0.43, "AUD": 0.64, "NZD": 0.57, "EUR": 1.08}
CARRY = ("view_deg", "view_near_km", "elev_m", "prom_m", "view_score", "v", "price_drops", "total_drop_pct",
         "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = {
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
FRICTION = {"Panama": 0, "Nicaragua": -10, "Vanuatu": -20, "Fiji": -20}
# Lat/lon bounds used to reject a bad map pin (Fiji crosses the antimeridian).
BOX = {"Panama": (7.0, 9.7, -83.1, -77.1), "Nicaragua": (10.7, 15.1, -87.7, -82.6),
       "Vanuatu": (-20.3, -13.0, 166.5, 170.3), "Fiji": (-21.1, -12.4, 176.0, -178.0)}
PA_CARIBBEAN, NI_CARIBBEAN = {"bocas del toro", "colon", "guna yala", "kuna yala"}, \
    {"raccn", "raccs", "costa caribe norte", "costa caribe sur", "atlantico norte", "atlantico sur", "rio san juan",
     "zelaya", "corn island", "bluefields", "puerto cabezas", "bilwi", "san juan de nicaragua"}
NI_PACIFIC = {"rivas", "managua", "granada", "leon", "chinandega", "carazo", "masaya", "san juan del sur", "tola"}

# Approximate centres (lat, lon) for towns, suburbs and provinces, most specific first when matched.
TOWNS = {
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

# emails, international numbers (+679 ...) and local ones (6611-6049), but not year ranges (2019-2020)
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\+\s?\d[\d\s().-]{6,}\d|"
                     r"\b(?!(?:19|20)\d\d[.-](?:19|20)\d\d\b)\d{3,4}[.-]\d{4}\b")

def blurb(s, n=600):
    """Description text without the sentences that carry an email address or phone number (agent contacts)."""
    s = " ".join(html.unescape(s or "").split())
    return " ".join(x for x in re.split(r"(?<=[.!?])\s+", s) if not CONTACT.search(x))[:n]

# ---------------------------------------------------------------- parsing helpers
NOT_IN_WORD = r"(?<![a-z])"     # codes can follow the number without a space: '$333,000FJD'
CURRENCIES = ((rf"FJ\$|{NOT_IN_WORD}FJD\b", "FJD"), (rf"{NOT_IN_WORD}VUV\b|{NOT_IN_WORD}VT\b|\bvatu\b", "VUV"), (rf"{NOT_IN_WORD}AUD\b|A\$", "AUD"),
              (rf"{NOT_IN_WORD}NZD\b|NZ\$", "NZD"), (rf"{NOT_IN_WORD}EUR\b|€", "EUR"), (rf"{NOT_IN_WORD}USD\b|US\$", "USD"), (r"\$", None))

def parse_price(s, dollar="USD"):
    """'$711,000' / 'Offers above VUV 27,000,000' / '$375,000 FJD' / 'FJ$1.2m' -> (amount, currency) or None.
    A bare "$" is the site's own dollar (USD in Panama / Nicaragua, FJD on a Fiji site); dollar=None rejects it."""
    s = " ".join(html.unescape(s or "").replace("\xa0", " ").split())
    cur = next((c or dollar for pat, c in CURRENCIES if re.search(pat, s, re.I)), None)
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(million|mil|m|k)(?![a-z\d²]))?", s, re.I)
    if not cur or not m: return None
    n = float(m[1].replace(",", "")) * {"million": 1e6, "mil": 1e6, "m": 1e6, "k": 1e3}.get((m[2] or "").lower(), 1)
    return (n, cur) if n > 0 else None

def to_usd(price): return int(round(price[0] * FX[price[1]]))

UNITS = [(r"sq\.?\s*f(?:ee)?t\.?|ft²|ft2|square\s+f(?:ee|oo)t", 0.09290304),
         (r"sq\.?\s*vr?s?\.?|varas?(?:\s+cuadradas?)?|v²", 0.698737),
         (r"m²|m2\b|m\s*2\b|sqm\b|sq\.?\s*m(?:t|tr|eters?|etres?)?\b\.?|square\s+met(?:er|re)s?|metros?(?:\s+cuadrados?)?", 1),
         (r"hectares?\b|ha\b", 10000), (r"acres?\b|ac\b", 4046.86), (r"manzanas?\b|mz\b", 7025.6)]
AREA = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:" + "|".join(f"({u})" for u, _ in UNITS) + ")", re.I)

def area_m2(s):
    """'1,521 sqm' / '191,984.92 Sq Ft.' / '4.74 Hectares' / '30.68 Acres' / '2.5 manzanas' -> m² (first match)."""
    m = AREA.search(html.unescape(s or "").replace("\xa0", " "))
    if not m: return None
    n = float(m[1].replace(",", "")) * next(f for g, (_, f) in zip(m.groups()[1:], UNITS) if g)
    return round(n, 1) if n < 100 else int(round(n))

NOT_FOR_SALE = re.compile(r"\b(sold|under contract|for rent|rent|rents|rentals?|rented|leased|for lease|"
                          r"alquiler|alquila|per month|monthly)\b|/\s*month", re.I)
# Titles are looser ("house for sale with vacation rentals"), so only the explicit phrases count there.
NOT_FOR_SALE_TITLE = re.compile(r"\b(sold|under contract|for rent|for lease|alquiler|se alquila|per month)\b|"
                                r"/\s*month|^\W*rental\b", re.I)

def for_sale(status=(), titles=()):
    """False for rentals and sold / under-contract listings. Status / type fields are matched broadly, titles
    only on explicit phrases; descriptions are never checked ('sold unfurnished' is fine there)."""
    return not (any(NOT_FOR_SALE.search(s or "") for s in status) or
                any(NOT_FOR_SALE_TITLE.search(s or "") for s in titles))

COMMERCIAL = re.compile(r"commercial|office|retail|showroom|business|industrial|warehouse|medical|hotel|hostel|"
                        r"restaurant|\bshops?\b|bodega|\blocal\b|resort|motel", re.I)
# Titles mention shops and resorts nearby, so only these words mark a commercial listing there.
COMMERCIAL_TITLE = re.compile(r"\b(commercial|office|retail|showroom|industrial|warehouse|hotel|hostel|motel|"
                              r"restaurant|business for sale)\b", re.I)
KINDS = (("apartment", r"apartment|condo|penthouse|\bunits?\b|\bflat\b|studio|apartamento"),
         ("house", r"house|home|casa|cottage|chalet|bungalow|cabin|townhouse|duplex|residence"),
         ("villa", r"\bvillas?\b"),
         ("land", r"\bland|\blots?\b|plots?\b|acreage|vacant|rural|farms?\b|fincas?|terreno|hectares?|\bblock\b|"
                  r"horticulture|development site|island|estate lot|manzanas?"))

def classify(kind, title=""):
    """(tp, t) from the site's property type, else the title; None for commercial or unknown."""
    for s, commercial in ((kind, COMMERCIAL), (title, COMMERCIAL_TITLE)):
        if not s: continue
        if commercial.search(s): return None
        for tp, pat in KINDS:
            if re.search(pat, s, re.I): return tp, tp
    return None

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

def side(cf, *places):
    if cf not in ("Panama", "Nicaragua"): return None
    n = " " + " | ".join(norm(p) for p in places if p) + " "
    if cf == "Panama": return "Caribbean" if any(k in n for k in PA_CARIBBEAN) else "Pacific"
    if any(k in n for k in NI_CARIBBEAN): return "Caribbean"
    return "Pacific" if any(k in n for k in NI_PACIFIC) else "Interior"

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
    c["side"] = side(cf, *c.get("places", ()))
    c.pop("places", None)
    if c["tp"] == "land" and c.get("beds"): c["tp"], c["t"] = "house", "land + house"
    return c

# ---------------------------------------------------------------- HTTP
class Blocked(Exception): pass
class Disallowed(Blocked): pass     # robots.txt: skip that URL; during enumeration it skips the source

CHALLENGE = re.compile(r"cf-chl|challenge-platform|Just a moment\.\.\.|Attention Required!|captcha", re.I)

class Fetcher:
    """requests with robots.txt, a per-host gap, retries and block detection. stats counts HTTP statuses."""
    def __init__(self, timeout=TIMEOUT):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
        self.timeout, self.robots, self.last, self.stats = timeout, {}, {}, Counter()

    def _wait(self, host, gap):
        dt = self.last.get(host, 0) + gap - time.time()
        if dt > 0: time.sleep(dt)
        self.last[host] = time.time()

    def _robots(self, url):
        p = urlparse(url)
        host = p.netloc
        if host not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            self._wait(host, MIN_GAP)
            try:
                r = self.s.get(f"{p.scheme}://{host}/robots.txt", timeout=self.timeout)
            except requests.RequestException as e:
                raise Blocked(f"robots.txt unreachable: {e.__class__.__name__}")
            if r.status_code in (401, 403, 429): raise Blocked(f"robots.txt HTTP {r.status_code}")
            # Blank lines would end a group early (firstnationalvanuatu.com has one right after
            # "User-agent: *", which makes robotparser drop its Disallow and Crawl-delay lines).
            rp.parse([l for l in r.text.splitlines() if l.strip()] if r.status_code == 200 else [])
            delay = rp.crawl_delay(UA) if r.status_code == 200 else None
            self.robots[host] = (rp, max(MIN_GAP, float(delay or 0)))
        return self.robots[host]

    def get(self, url):
        """Parsed page, or None for a 404/410. Raises Blocked or requests.RequestException."""
        rp, gap = self._robots(url)
        if not rp.can_fetch(UA, url): raise Disallowed(f"robots.txt disallows {urlparse(url).path}")
        host = urlparse(url).netloc
        for i in range(RETRIES + 1):
            self._wait(host, gap if i == 0 else gap + 5 * i)
            try:
                r = self.s.get(url, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as e:
                self.stats[e.__class__.__name__] += 1
                if i == RETRIES: raise
                continue
            self.stats[r.status_code] += 1
            if r.status_code in (403, 429) or (r.status_code == 503 and CHALLENGE.search(r.text[:5000])):
                raise Blocked(f"HTTP {r.status_code} on {url}")
            if r.status_code in (404, 410): return None
            if r.status_code >= 500 and i < RETRIES: continue
            r.raise_for_status()
            if CHALLENGE.search(r.text[:3000]) and "<title>Just a moment" in r.text[:3000]:
                raise Blocked(f"challenge page on {url}")
            return BeautifulSoup(r.content, "html.parser")

def sitemap(soup):
    """[(loc, lastmod)] from a urlset."""
    return [(text(u.find("loc")), text(u.find("lastmod")) or None) for u in soup.find_all("url") if u.find("loc")]

# ---------------------------------------------------------------- Panama: Casa Solution
def casa_urls(f):
    idx = f.get("https://casasolution.com/sitemap_index.xml")
    maps = [text(l) for l in idx.find_all("loc") if "aios-listings-sitemap" in text(l)] if idx else []
    if not maps: raise ValueError("no aios-listings sitemaps in the index")
    out = []
    for m in maps:
        out += [(u, lm) for u, lm in sitemap(f.get(m)) if "/listings/" in u]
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
    if not kind: return "commercial or unknown type"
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
                     desc=blurb(ld.get("description")),
                     imgs=imgs[:10], places=(addr, title, prov))

# ---------------------------------------------------------------- Nicaragua: RE/MAX
def remax_urls(f):
    return [(u, lm) for u, lm in sitemap(f.get("https://www.remax-nicaragua.com/sitemap.xml"))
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
    if not for_sale((f.get("Contract type"),), (title,)) or "InStock" not in (offer.get("availability") or "InStock"):
        return "not for sale"
    kind = classify(f.get("Property type"), title)
    if not kind: return "commercial or unknown type"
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
    sm = f.get(FN + "/googlesitemap.xml")
    for u, lm in sitemap(sm) if sm else []:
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
    if not kind: return "commercial or unknown type"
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

def ljh_urls(f):
    urls = {}
    for n in range(1, 21):
        p = f.get(f"{LJH}/Buying.aspx" + (f"?Page={n}" if n > 1 else ""))
        new = [u for u in dict.fromkeys(urljoin(LJH, a["href"]) for a in p.select('a[href*="Listing.aspx?Id="]'))
               if u not in urls] if p else []
        if not new: break
        urls.update(dict.fromkeys(new))
    return list(urls.items())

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
    kind = classify(info.get("Property Type") or info.get("Category"), f"{headline} {name}") or \
        (classify("", desc[:300]) if not COMMERCIAL.search(f"{headline} {name}") else None)
    if not kind: return "commercial or unknown type"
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
    return [(u, lm) for u, lm in sitemap(f.get(PF + "/wp-sitemap-realestate-sales-1.xml"))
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
    if not kind: return "commercial or unknown type"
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
        if not kind:
            out.append((url, "commercial or unknown type")); continue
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
SOURCES = {   # key: (country code, country, rb, display name, enumerate, parse detail page)
    "casasolution": ("pa", "Panama", "src:pacific-casasolution", "Casa Solution", casa_urls, casa_page),
    "remax-ni": ("ni", "Nicaragua", "src:pacific-remax-ni", "RE/MAX Nicaragua", remax_urls, remax_page),
    "fn-vanuatu": ("vu", "Vanuatu", "src:pacific-fn-vanuatu", "First National Vanuatu", fn_urls, fn_page),
    "ljhooker-vu": ("vu", "Vanuatu", "src:pacific-ljhooker-vu", "LJ Hooker Vanuatu", ljh_urls, ljh_page),
    "pros-fiji": ("fj", "Fiji", "src:pacific-pros-fiji", "Professionals Fiji", pf_urls, pf_page),
}

def stale(entry, lastmod, today):
    if lastmod: return entry.get("lm") != lastmod
    return (time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(entry["at"], "%Y-%m-%d"))) > REFRESH_DAYS * 86400

def entry(lastmod, today, c):
    return {"lm": lastmod, "at": today, **({"c": c} if isinstance(c, dict) else {"why": c or "no price or location"})}

def scrape(key, f, cache, max_per_source, max_new, today):
    """-> (candidates, report). cache[url] = {"lm", "at", "c" | "why"} is updated in place."""
    cc, cf, rb, name, urls_fn, page_fn = SOURCES[key]
    rep = {"source": name, "country": cf, "enumerated": 0, "fetched": 0, "parsed": 0, "from_cache": 0,
           "skipped": Counter(), "errors": 0, "blocked": None, "mode": "detail"}
    f.stats = Counter()
    try:
        urls = urls_fn(f)
    except Blocked as e:
        rep["blocked"] = str(e); log(f"  {name}: skipped, {e}")
        return [], rep
    except (requests.RequestException, ValueError, TypeError, AttributeError) as e:
        rep["blocked"] = f"enumeration failed: {e.__class__.__name__}: {e}"; log(f"  {name}: {rep['blocked']}")
        return [], rep
    if max_per_source: urls = urls[:max_per_source]
    rep["enumerated"] = len(urls)
    todo = [u for u, lm in urls if u not in cache or stale(cache[u], lm, today)]
    todo = set(sorted(todo, key=lambda u: u in cache)[:max_new])     # new URLs before stale ones
    lastmods, fails = dict(urls), 0
    for u, lm in urls:
        if u not in todo or rep["mode"] != "detail": continue
        try:
            soup = f.get(u)
        except Disallowed:
            cache[u] = entry(lm, today, "robots.txt disallows")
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
            rep["errors"] += 1; log(f"  {name}: {u}: parse error {e.__class__.__name__}: {e}")
            continue
        cache[u] = entry(lm, today, c)
    if rep["mode"] == "search fallback":
        try:
            for u, c in pf_search(f, max_per_source).items():
                if u in lastmods: cache[u] = entry(lastmods[u], today, c)
        except (Blocked, requests.RequestException, ValueError) as e:
            rep["blocked"] = f"search fallback failed: {e}"; log(f"  {name}: {rep['blocked']}")
    if not max_per_source and not rep["blocked"]:          # listings that left the sitemap
        for u in set(cache) - set(lastmods): del cache[u]
    out = []
    for u, _ in urls:
        e = cache.get(u)
        if e is None: continue
        if e["at"] != today or u not in todo: rep["from_cache"] += 1
        if "c" in e: out.append(e["c"])
        else: rep["skipped"][e["why"]] += 1
    rep["parsed"] = len(out)
    rep["http"] = {str(k): v for k, v in sorted(f.stats.items(), key=str)}
    rep["skipped"] = dict(rep["skipped"])
    log(f"  {name}: {rep['enumerated']} URLs, {rep['fetched']} fetched, {rep['from_cache']} cached, "
        f"{len(out)} rows, skipped {rep['skipped']}, {rep['errors']} errors, HTTP {rep['http']}")
    return out, rep

def dedupe(cands):
    """[(key, candidate)] -> same list without repeats: within a source by listing id, across sources on
    (type, price rounded to USD 1,000, area to 3 significant figures, town). Earlier entries win.
    Same-priced identical lots of one development at one agency are separate listings, so the second
    key only applies across sources."""
    seen_id, seen_kv, out = set(), {}, []
    for key, c in cands:
        a = (key, str(c["id"]))
        m2 = c.get("plot_m2") if c["tp"] == "land" else c.get("living_m2") or c.get("plot_m2")
        b = (c["tp"], round(c["usd"], -3), float(f"{m2 or 0:.3g}"), norm(c.get("town")))
        if a in seen_id or seen_kv.get(b, key) != key: continue
        seen_id.add(a); seen_kv.setdefault(b, key); out.append((key, c))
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
    if c.get("side"): row["coast_side"] = c["side"]
    return row

def merge(path, fresh, today):
    """Replace each source's rows with its fresh rows; keep the old ones when it found none (or < KEEP_SHARE)."""
    with open(path) as fh:
        d = json.load(fh)
    rb0 = lambda r: (r.get("rb") or "").split("+")[0]
    merged = {}
    for key, (_, cf, rb, name, _, _) in SOURCES.items():
        if key not in fresh: continue
        rows, held = fresh[key], [r for r in d if rb0(r) == rb]
        if not rows or len(rows) < KEEP_SHARE * len(held):
            log(f"  {name}: {len(rows)} rows vs {len(held)} held - kept the old rows")
            continue
        old = {r["u"]: r for r in held}
        d = [r for r in d if rb0(r) != rb]
        for row in rows:
            prev = old.get(row["u"])
            if not prev: continue
            row["first_seen"] = prev.get("first_seen") or today
            if prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
                for k in CARRY:
                    if k in prev: row[k] = prev[k]
        d += rows
        merged[key] = (len(rows), len(held))
    with open(path + ".tmp", "w") as fh:
        json.dump(d, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(path + ".tmp", path)
    return merged

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--countries", default="pa,ni,vu,fj")
    ap.add_argument("--max-per-source", type=int, default=0, help="only the first N listing URLs per source")
    ap.add_argument("--max-new", type=int, default=MAX_NEW, help="detail pages to fetch per source per run")
    ap.add_argument("--dry-run", action="store_true", help="don't touch listings.json or the cache")
    ap.add_argument("--out", help="also write {report, rows} JSON here")
    ap.add_argument("--listings", default=PATH)
    ap.add_argument("--cache", default=CACHE)
    a = ap.parse_args(argv)
    want = {c.strip() for c in a.countries.split(",") if c.strip()}
    today = time.strftime("%Y-%m-%d")
    try:
        with open(a.cache) as fh: cache = {} if a.dry_run else json.load(fh)
    except (OSError, ValueError):
        cache = {}
    cands, reports = [], {}
    for key, (cc, *_rest) in SOURCES.items():
        if cc not in want: continue
        f = Fetcher()
        got, reports[key] = scrape(key, f, cache.setdefault(key, {}), a.max_per_source,
                                   a.max_per_source or a.max_new, today)
        cands += [(key, c) for c in got]
    kept = dedupe(cands)
    if len(kept) < len(cands): log(f"  dropped {len(cands) - len(kept)} duplicate listings")
    fresh = {k: [] for k in reports}
    for key, c in kept: fresh[key].append(to_row(key, c, today))
    for key, rows in fresh.items(): reports[key]["rows"] = len(rows)
    if a.out:
        with open(a.out, "w") as fh:
            json.dump({"generated": today, "report": reports, "rows": [r for rows in fresh.values() for r in rows]},
                      fh, indent=1, ensure_ascii=False)
    if a.dry_run:
        log(f"pacific-tax-haven: dry run, {sum(map(len, fresh.values()))} rows, nothing merged")
        return reports
    os.makedirs(os.path.dirname(a.cache), exist_ok=True)
    with open(a.cache + ".tmp", "w") as fh:
        json.dump(cache, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(a.cache + ".tmp", a.cache)
    merged = merge(a.listings, fresh, today)
    log("pacific-tax-haven: merged " + (", ".join(f"{SOURCES[k][3]} {n} ({h} before)" for k, (n, h) in merged.items())
                                       or "nothing"))
    if merged:
        rc = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), a.listings]).returncode
        if rc: log(f"pacific-tax-haven: global_distances.py exited {rc}")
    return reports

if __name__ == "__main__":
    main()
