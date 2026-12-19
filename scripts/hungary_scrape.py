"""Duna House (dh.hu) for-sale searches: Hungarian houses, villas, building plots and farmland. No detail requests.

python scripts/hungary_scrape.py --max-minutes 2 --limit 300 --dry-run
python scripts/hungary_scrape.py --types land,farm,house --max-minutes 60 --geocode 300

The dh.hu site is a single-page app over a public JSON API (newdhapi03.dh.hu, no robots
rules). POST /api/getProperties with a search path returns 100 ads a page with the HUF
(sometimes EUR) price, area, room count, images and, for most ads, coordinates. Each
search pages to the end (an empty page or the reported total), so one search per type
covers the whole category. Searches mix property types: only houses, plots and
agricultural land are kept, apartments, offices and shops are skipped.

Pins: the portal's coordinates (loc_approx unless the street is shown); else the median
pin of other ads in the same town; else a Nominatim town pin (town_geocode.py, cached,
--geocode lookups per run). Rows that still have no pin keep an existing row's pin or are
skipped.

Rows are keyed by the Duna House reference number. Limit is the total across types
(default unlimited). All runs are partial upserts of the Hungary shard only: no pruning.
"""
import argparse
import datetime
import json
import math
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

import requests

if __package__:
    from .country_stats import FX_USD
    from . import shards
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, CHALLENGE, Disallowed, PATH, RETRIES, UA
    from .tax_havens_global_scrape import TimedFetcher
    from .town_geocode import Geocoder
    from .view_fields import TOWN_PIN
else:
    from country_stats import FX_USD
    import shards
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, CHALLENGE, Disallowed, PATH, RETRIES, UA
    from tax_havens_global_scrape import TimedFetcher
    from town_geocode import Geocoder
    from view_fields import TOWN_PIN

SITE = "https://dh.hu"
API = "https://newdhapi03.dh.hu/api/getProperties"
CF, SRC = "Hungary", "src:dh-hu"
PER_PAGE = 100
MAX_PAGES = 400   # 40,000 ads per search, well above the largest category
# Search type -> dh.hu search path. Each search also returns some ads of other types.
TYPES = {"house": "/elado-ingatlan/haz/-/", "land": "/elado-ingatlan/telek/-/",
         "farm": "/elado-ingatlan/mezogazdasagi/-/"}
# dh.hu property type -> (tp, t). Anything else (Lakás, Ipari, Iroda, ...) is skipped.
KINDS = {"Ház": ("house", "house"), "Telek": ("land", "land"), "Mezőgazdasági": ("land", "farm")}
BOX = (45.7, 48.6, 16.1, 22.9)   # south, north, west, east
MIN_USD = 5_000
REF = re.compile(r"[A-Z]{1,4}\d{4,8}")
ALIAS = re.compile(r"/ingatlan/([A-Z]{1,4}\d{4,8})/elado-[^\s?#]+")
IMAGE = re.compile(r"https://cdn\d*\.fs2\.matrixhu\.com/\S+")
COUNTIES = {
    "bacs-kiskun": "Bács-Kiskun", "baranya": "Baranya", "bekes": "Békés",
    "borsod-abauj-zemplen": "Borsod-Abaúj-Zemplén", "csongrad": "Csongrád-Csanád", "fejer": "Fejér",
    "gyor-moson-sopron": "Győr-Moson-Sopron", "hajdu-bihar": "Hajdú-Bihar", "heves": "Heves",
    "jasz-nagykun-szolnok": "Jász-Nagykun-Szolnok", "komarom-esztergom": "Komárom-Esztergom",
    "nograd": "Nógrád", "pest": "Pest", "somogy": "Somogy", "szabolcs-szatmar-bereg": "Szabolcs-Szatmár-Bereg",
    "tolna": "Tolna", "vas": "Vas", "veszprem": "Veszprém", "zala": "Zala",
}
COUNTY = re.compile(r"/elado-[a-z]+-(?:(" + "|".join(sorted(COUNTIES, key=len, reverse=True)) + r")-megye|(budapest))-")
# Match property nouns and common inflections, excluding "villamos" (tram)
# and "birtokba vehető" (ready for possession).
VILLA = re.compile(r"\b(?:(?:vill|kúri)(?:a|át|ák|ában|ával)|kastély(?:t|ok|ban)?)\b", re.I)
ESTATE = re.compile(r"\b(?:tany(?:a|át|ák|án|ával)|birtok(?:on|ot|kal)?|farm(?:on|ot|mal)?|major(?:ban|t|ral)?)\b", re.I)
# On the water (Balaton, Velence, the Danube, Tisza): "közvetlen vízparti", "vízparti telek", "saját stég".
# Not "a Duna-part közelében" (near the river bank) or "vízparti környezet" (a waterside area).
WATER = re.compile(r"\b(?:közvetlen(?:ül)?\s+(?:a\s+)?(?:vízpart|duna-?part|balaton-?part|tisza-?part|tópart)\w*|"
                   r"vízparti\s+(?:telk|telek|ház|ingatlan|nyaraló|építési|üdülő)\w*|saját\s+(?:stég|vízpart)\w*|stéggel)",
                   re.I)
# "607 m²-es önálló telken", "1 200 nm-es telek": the plot under a house
PLOT_M2 = re.compile(r"(\d{1,3}(?:[ .]\d{3})+|\d+)(?:,\d+)?\s*(?:m2|m²|nm|négyzetméter\w*)(?:-?[eoaö]s)?,?\s+"
                     r"(?:\w+\s+){0,2}?(?:telek(?:kel)?\b|telk\w*)", re.I)
HECTARES = re.compile(r"(\d+(?:[,.]\d+)?)\s*(?:ha|hektár\w*)\b", re.I)
# Agricultural ads sometimes give a building's floor area as the API area ("70 m²-es vendégházzal").
# Then the land size comes from the parcels the text names: "3642 m²-es telekterület",
# "telek ... (összesen 5 723 m²)", "2 469 m² zártkert". A size named for a building never counts.
_M2 = r"(\d{1,3}(?:[ .]\d{3})+|\d+)(?:,\d+)?\s*(?:m2|m²|nm|négyzetméter\w*)"
_LAND = r"(?:telek\w*|telk\w*|birtok\w*|\w*terület\w*|zártkert\w*|szántó\w*|legelő\w*|gyep\w*|kert\b|rét\b)"
# "ház" with its case endings, not the -háza of town names (Kópházán, Orosháza)
_BUILDING = r"(?:\w*ház(?:[^\Waá]\w*|a[tk]\w*)?\b|\w*(?:épület|pince|tároló|garázs|nyaraló|szob|terasz)\w*)"
LAND_AFTER = re.compile(_M2 + r"(?:-?[eoaö]s)?,?\s+(?:\w+\s+){0,2}?" + _LAND, re.I)
LAND_BEFORE = re.compile(r"\b" + _LAND + r"\W+(?:\w+\W+){0,4}?" + _M2
                         + r"(?!(?:-?[eoaö]s)?,?\s+(?:\w+\s+)?" + _BUILDING + ")", re.I)
BUILDING_M2 = re.compile(_M2 + r"(?:-?[eoaö]s)?,?\s+(?:\w+\s+){0,2}?" + _BUILDING, re.I)
MIN_FARM_M2 = 100   # a smaller "agricultural" area is a building, not land
BUILDING_RATIO = 10   # a stated parcel this many times the API area means the API gave a building


class Fetcher(TimedFetcher):
    """TimedFetcher plus form POSTs, with the same robots.txt, pacing, retry and block rules."""

    def post_bytes(self, url, data):
        host = urlparse(url).netloc
        if host in self.blocked:
            raise Blocked(f"{host} blocked earlier: {self.blocked[host]}")
        try:
            return self._post(url, host, data)
        except Disallowed:
            raise
        except Blocked as e:
            self.blocked.setdefault(host, str(e))
            raise

    def _post(self, url, host, data):
        rp, gap = self._robots(url)
        if not rp.can_fetch(UA, url):
            raise Disallowed(f"robots.txt disallows {urlparse(url).path}")
        for i in range(RETRIES + 1):
            self._wait(host, gap if i == 0 else gap + 5 * i)
            try:
                r = self.s.post(url, data=data, timeout=self.timeout, allow_redirects=False)
            except (requests.Timeout, requests.ConnectionError) as e:
                self.stats[e.__class__.__name__] += 1
                if i == RETRIES:
                    raise
                continue
            self.stats[r.status_code] += 1
            if r.status_code in (403, 429):
                raise Blocked(f"HTTP {r.status_code} on {url}")
            if CHALLENGE.search(r.text[:10000]):
                raise Blocked(f"challenge page (HTTP {r.status_code}) on {url}")
            if r.status_code >= 500 and i < RETRIES:
                continue
            if 300 <= r.status_code < 400:
                raise requests.HTTPError(f"unexpected redirect (HTTP {r.status_code})")
            r.raise_for_status()
            return r.content


def to_usd(amount, cur):
    return round(float(amount) * FX_USD[cur])


def _num(text):
    return int(re.sub(r"\D", "", text))


def house_plot(text, title):
    """Plot area in m² for a house, from '607 m²-es telken' or a '5,2 hektáros birtok' title."""
    found = [_num(m) for m in PLOT_M2.findall(text)]
    found += [round(float(m.replace(",", ".")) * 10_000) for m in HECTARES.findall(title)]
    found = [x for x in found if 50 <= x <= 10_000_000]
    return max(found) if found else None


def farm_land(area, text):
    """Land area in m² of an agricultural ad: the API area when it is plausibly land, else the
    largest parcel the ad states. The API area is a building's when the text gives it as one, when
    it is too small to be land, or when a stated parcel is BUILDING_RATIO times larger (unless the
    text states the API area as a parcel too).
    Descriptions also name neighbouring or combined parcels, so a stated size never replaces a
    plausible API area."""
    buildings = {_num(m) for m in BUILDING_M2.findall(text)}
    found = [_num(m) for m in LAND_AFTER.findall(text) + LAND_BEFORE.findall(text)]
    found = [x for x in found if x not in buildings]
    confirmed = area in found
    found += [round(float(m.replace(",", ".")) * 10_000) for m in HECTARES.findall(text)]
    stated = max((x for x in found if 50 <= x <= 10_000_000), default=None)
    if area is not None and area >= MIN_FARM_M2 and area not in buildings and (
            confirmed or not (stated and stated > BUILDING_RATIO * area)):
        return area
    return stated


def unit_price(usd, m2):
    """USD per m², rounded like clean_listings.py so a cleanup leaves it unchanged."""
    raw = usd / m2
    return round(raw, 3 if raw < 1 else (2 if raw < 10 else 1))


def county(alias, city):
    m = COUNTY.search(alias)
    if m:
        return COUNTIES[m[1]] if m[1] else "Budapest"
    return "Budapest" if city.startswith("Budapest") else ""


def clean_title(text):
    text = re.sub(r"\s+", " ", text or "").strip(" -–,.")
    # Many titles are typed in capitals: "HÁROM OTTHON EGY 5,2 HEKTÁROS BIRTOKON!"
    return text[:1] + text[1:].lower() if sum(c.isupper() for c in text) > 0.6 * sum(c.isalpha() for c in text) else text


def row(ad):
    """One ad -> listing row (lat/lon may be None), or None when it is unusable or not a house or plot."""
    kind = KINDS.get(ad.get("propertyTypeName"))
    ref = ad["referenceNumber"]
    match = ALIAS.fullmatch(ad["alias"])
    if (kind is None or not REF.fullmatch(ref) or not match or match[1] != ref
            or ad.get("contractTypeName") != "Eladó" or ad.get("isSold")):
        return None
    tp, t = kind
    # priceNumeric is the HUF display price even when the seller asks for EUR.
    amount, cur = ad.get("combined_targetPrice"), ad.get("combined_targetPriceCurrency_text")
    if amount in (None, "") or not cur:
        amount, cur = ad["priceNumeric"], "HUF"
    amount = float(amount)
    if not 0 < amount < math.inf:
        return None
    usd = to_usd(amount, cur)
    if not MIN_USD <= usd < 500_000_000:
        return None
    try:
        area = float(ad.get("area"))
    except (TypeError, ValueError):
        area = None
    if area is not None and not (1 <= area <= 10_000_000):
        area = None
    city = re.sub(r"\s+", " ", str(ad.get("cityName") or "")).strip()
    if not city:
        return None
    title = clean_title(ad.get("alternativeAddress"))
    text = " ".join([title, ad.get("description") or ""])
    if tp == "house" and VILLA.search(title):
        tp, t = "villa", "villa"
    elif tp == "house" and ESTATE.search(title):
        t = "farm"   # tanya / birtok: a farmhouse or country estate
    lat, lon = ad.get("lat"), ad.get("lng")
    south, north, west, east = BOX
    if not (type(lat) in (int, float) and type(lon) in (int, float) and south <= lat <= north and west <= lon <= east):
        lat = lon = None
    label = {"house": "House", "villa": "Villa", "land": "Farmland" if t == "farm" else "Plot"}[tp]
    rooms = ad.get("rooms")
    images = [img for img in ad.get("images") or [] if isinstance(img, str) and IMAGE.fullmatch(img)]
    result = dict(cf=CF, rg=county(ad["alias"], city)[:40], a=city[:40], tp=tp, t=t,
                  beds=None,   # "szoba" counts the living room too, so rooms are not bedrooms
                  usd=usd, cur=cur, lp=str(round(amount)),
                  lat=None if lat is None else round(lat, 5), lon=None if lon is None else round(lon, 5),
                  u=SITE + ad["alias"], name=(title or f"{label} for sale in {city}")[:140], desc="",
                  imgs=images[:1], perks=[], r=50, rb=SRC, source="Duna House",
                  loc_approx=lat is None or ad.get("hideStreet") != 0)
    if tp != "land" and type(rooms) is int and 0 < rooms < 50:
        result["rooms"] = rooms
    if t == "farm" and tp == "land":
        area = farm_land(area, text)
    if area:
        result["m2"] = round(area, 1)
        result["upm"] = unit_price(usd, result["m2"])
        if tp == "land":
            result.update(plot_m2=result["m2"], ac=round(area / 4046.86, 3))
        else:
            result["living_m2"] = result["m2"]
            plot = house_plot(text, title)
            if plot and plot > area:
                result.update(plot_m2=plot, ac=round(plot / 4046.86, 3))
    if WATER.search(text):
        result["v"] = "waterfront"
    return result


def parse(body):
    """Rows, the reported total and the raw ad count of one API page."""
    try:
        data = json.loads(body)
    except ValueError:
        raise ValueError("not JSON")
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("status") != "success" or not isinstance(result, dict):
        raise ValueError("unexpected API answer")
    ads, total = result.get("items"), result.get("totalItemsPager", result.get("totalItems"))
    if not isinstance(ads, list) or type(total) is not int or total < 0:
        raise ValueError("unexpected API answer")
    rows, broken = [], 0
    for ad in ads:
        try:
            item = row(ad)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            broken += 1   # e.g. no price, a malformed alias or an unknown currency
            continue
        if item:
            rows.append(item)
    if ads and broken == len(ads) and len(ads) >= PER_PAGE:
        raise ValueError("no usable ads on a full page")
    return rows, total, len(ads)


def crawl(kinds, limit, fetch, max_pages=None):
    """Every page of each type's search, round robin so a bounded run samples every type.
    Returns {reference number: row} and the failed search pages."""
    pages = dict.fromkeys(kinds, 1)
    found, failures, fetched = {}, [], 0
    while pages:
        for kind, page in list(pages.items()):
            url = f"{API}?page={page}&perPage={PER_PAGE}"
            label = f"{kind} p{page}"
            try:
                data = fetch.post_bytes(url, {"url": TYPES[kind]})
                if data is None:
                    raise ValueError("HTTP 404/410")
                rows, total, count = parse(data.decode("utf-8", "replace"))
            except TimeoutError:
                print("Crawl deadline reached")
                return found, failures
            except Disallowed as exc:
                failures.append(label)
                print(f"{label} stopped: {exc}")
                return found, failures   # the API host disallows everything else, too
            except Blocked as exc:
                if "budget" in str(exc):
                    print("Crawl deadline reached")
                else:
                    failures.append(label)
                    print(f"{label} stopped: {exc}")
                return found, failures   # a blocked host blocks every later request
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                failures.append(label)
                print(f"{label} stopped: {exc}")
                del pages[kind]
                continue
            fetched += 1
            previous = len(found)
            for item in rows:
                found.setdefault(ref_of(item["u"]), item)
                if len(found) == limit:
                    break
            print(f"{label}: {count} ads, {len(rows)} kept, {len(found) - previous} new, "
                  f"{len(found)} unique of ~{total}", flush=True)
            if len(found) == limit:
                print(f"{fetched} pages, {len(found)} unique rows, {len(failures)} failed pages")
                return found, failures
            if not count or page * PER_PAGE >= total or page >= min(max_pages or MAX_PAGES, MAX_PAGES):
                del pages[kind]
            else:
                pages[kind] = page + 1
    print(f"{fetched} pages, {len(found)} unique rows, {len(failures)} failed pages")
    return found, failures


def _median(points):
    return round(statistics.median(p[0] for p in points), 5), round(statistics.median(p[1] for p in points), 5)


def pin(rows, geocoder=None):
    """Give rows without coordinates an approximate town pin in place. Returns {source: count}."""
    by_town = defaultdict(list)
    for item in rows:
        if item["lat"] is not None:
            by_town[item["rg"], item["a"]].append((item["lat"], item["lon"]))
    counts = Counter()
    for item in rows:
        if item["lat"] is not None:
            continue
        point, how = None, None
        if by_town.get((item["rg"], item["a"])):
            point, how = _median(by_town[item["rg"], item["a"]]), "town"
        if point is None and geocoder is not None:
            query = ", ".join(x for x in (item["a"], item["rg"] and item["rg"] + " vármegye") if x)
            point = geocoder.lookup(query, CF) or (geocoder.lookup(item["a"], CF) if item["rg"] else None)
            how = "geocode"
        if point is None:
            counts["none"] += 1
            continue
        item["lat"], item["lon"] = round(point[0], 5), round(point[1], 5)
        item["loc_approx"], item["loc_src"] = True, TOWN_PIN
        counts[how] += 1
    return dict(counts)


def ref_of(url):
    m = ALIAS.fullmatch(url[len(SITE):]) if url.startswith(SITE + "/") else None
    return m[1] if m else None


def merge(rows, fresh, today=None):
    """Upsert Duna House rows into the Hungary rows in place, by reference number.
    Returns (added, updated, skipped)."""
    today = today or datetime.date.today().isoformat()
    index = {}
    for r in rows:
        ref = ref_of(r.get("u") or "")
        if ref and r.get("cf") == CF and (r.get("rb") or "").split("+")[0] == SRC:
            index[ref] = r
    known = {r.get("u") for r in rows}
    added = updated = skipped = 0
    for incoming in fresh:
        item = incoming.copy()
        old = index.get(ref_of(item["u"]))
        if old is None and item["u"] in known:
            continue   # someone else's row at this URL
        if item["lat"] is None:
            if old is None or old.get("lat") is None:
                skipped += 1
                continue
            # no pin this run: keep the one the row already has
            item.update({k: old[k] for k in ("lat", "lon", "loc_approx", "loc_src") if k in old})
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[ref_of(item["u"])] = item
            known.add(item["u"])
            added += 1
            continue
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (item["lat"], item["lon"])
        # Keep scores and enrichment from other jobs; drop location-derived fields when the pin
        # moved, a town-pin marker once the portal gives coordinates, a plot size or waterfront
        # claim the current ad no longer makes, areas from the other side of a land/home switch, and
        # a unit price the current price and area do not give (row() sets one whenever it can).
        stale = {"loc_src"} | {k for k in ("plot_m2", "ac", "living_m2", "rooms", "m2", "upm") if k not in item}
        if old.get("v") == "waterfront":
            stale.add("v")
        item.update({k: v for k, v in old.items()
                     if k not in item and k not in stale and not (moved and k in CARRY)})
        for key in ("rb", "r", "perks", "desc"):
            if key in old:
                item[key] = old[key]
        if not item.get("imgs") and old.get("imgs"):
            item["imgs"] = old["imgs"]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated, skipped


def upsert(path, fresh):
    """Lock, load only the Hungary shard, merge, enrich distances and save it back.
    A path that is neither a shard store nor an existing file starts as an empty JSON array."""
    path = Path(path)
    if shards.store_for(path) is None:
        try:
            with open(path, "x") as f:
                f.write("[]")
        except FileExistsError:
            pass
    with edit_listings(path, [CF]) as rows:
        return merge(rows, fresh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated: " + ", ".join(TYPES))
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique rows across all types")
    ap.add_argument("--max-pages", type=int, help=f"maximum API pages ({PER_PAGE} ads) per type")
    ap.add_argument("--geocode", type=int, default=200, help="Nominatim lookups for ads without a pin (0: none)")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print, write nothing")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path: a shard store's listings.json, a JSON array, or a new file to start as one")
    args = ap.parse_args(argv)
    kinds = list(dict.fromkeys(k.strip() for k in args.types.lower().split(",") if k.strip()))
    if not kinds or set(kinds) - TYPES.keys():
        ap.error("choose from " + ", ".join(TYPES))
    if (not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1)
            or (args.max_pages is not None and args.max_pages < 1) or args.geocode < 0):
        ap.error("bounds must be positive and finite")
    if not args.dry_run and not args.out.parent.is_dir():
        ap.error(f"--out directory {args.out.parent} does not exist")
    deadline = time.monotonic() + 60 * args.max_minutes
    # Keep part of the budget for town pins (Nominatim allows about one lookup a second).
    reserve = min(12 * args.max_minutes, 1.2 * args.geocode)
    fetch = Fetcher(deadline - reserve)
    found, failures = crawl(kinds, args.limit, fetch, args.max_pages)
    print("HTTP statuses:", dict(fetch.stats))
    fresh = list(found.values())
    geocoder = Geocoder(lookups=args.geocode, deadline=time.time() + max(0, deadline - time.monotonic()),
                        log=print) if args.geocode else None
    print("pins added:", pin(fresh, geocoder))
    if geocoder and not args.dry_run:
        geocoder.save()
    print("Unique listings:", len(fresh), dict(Counter(r["t"] for r in fresh)),
          "waterfront:", sum(r.get("v") == "waterfront" for r in fresh))
    for item in fresh[:3]:
        print(json.dumps({k: item.get(k) for k in ("tp", "t", "rg", "a", "usd", "m2", "plot_m2", "lat", "lon", "u")},
                         ensure_ascii=False))
    if not args.dry_run and fresh:
        print("added, updated, skipped (no pin):", upsert(args.out, fresh))
    return int(bool(failures) or not fresh)


if __name__ == "__main__":
    raise SystemExit(main())
