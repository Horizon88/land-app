"""Index Oglasi (index.hr) for-sale searches: Croatian land, houses, villas and holiday homes. No detail requests.

python scripts/croatia_scrape.py --replay-cache   # offline, uses the current shards and top_picks.json

Replay consumes old generated prices once. Index cards supply title, summaryLine,
priceM2 and priceTo. The cache retains only the title and the original rate in
the generated note. Without a stated rate we require €10 < rate < €500, exclude
multiples of €50, and check the total against same-settlement asks. Sparse
markets and genuine round rates without evidence can lose their price until
a future scrape supplies evidence. POA rows stay in the inventory.

python scripts/croatia_scrape.py --max-minutes 30 --limit 2000 --dry-run
python scripts/croatia_scrape.py --types land,house --max-minutes 90 --geocode 300

Each search page has a React Router data twin (pretraga.data, a turbo-stream payload) that
carries 24 ads with the EUR price, area, county / municipality / settlement names and,
for most ads, coordinates. Searches are sorted newest first and page to the end (a page
past the last is a 404), so one search per type covers the whole category.

Pins: the portal's own coordinates (loc_approx unless the seller marked them precise);
else the median pin of other ads in the same settlement; else a Nominatim town pin
(town_geocode.py, cached, --geocode lookups per run); else the median pin of ads in the
same municipality. Rows that still have no pin keep an existing row's pin or are skipped.

Rows are deduplicated by URL, and agency reposts of one property (same type, place, price
and area) are folded into the newest ad. Limit is the total across types (default
unlimited). All runs are partial upserts of the Croatia shard only: no pruning.
"""
import argparse
import datetime
import json
import math
import re
import statistics
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import requests

if __package__:
    from . import shards
    from .land_classes import land_use
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, Disallowed, PATH
    from .tax_havens_global_scrape import TimedFetcher
    from .town_geocode import Geocoder
    from .view_fields import TOWN_PIN
else:
    import shards
    from land_classes import land_use
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, Disallowed, PATH
    from tax_havens_global_scrape import TimedFetcher
    from town_geocode import Geocoder
    from view_fields import TOWN_PIN

SITE = "https://www.index.hr/oglasi"
CF = "Croatia"
SRC = "src:index-hr"
PER_PAGE = 24
# Search type -> index.hr category route. Apartments are opt-in.
TYPES = {"land": "prodaja-zemljista", "house": "prodaja-kuca", "holiday": "prodaja-nekretnina-za-odmor",
         "apartment": "prodaja-stanova"}
DEFAULT_TYPES = ("land", "house", "holiday")
EUR_USD = 1.08   # rough, mid-December 2026; Croatia has used the euro since 2023
BOX = (42.3, 46.6, 13.4, 19.5)   # south, north, west, east
MIN_USD = 10_000
UNIT_ASK = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:€|eura?|eu)?\s*(?:/|\bpo\b)\s*m[²2]\b", re.I)
INFERRED = re.compile(r"Asking €([\d.]+)/m² \(total from the plot area\)")
STALL_PAGES = 5   # pages in a row without a new ad end a search

# turbo-stream (React Router single fetch) constants
SPECIAL = {-1: None, -2: math.nan, -3: -math.inf, -4: -0.0, -5: None, -6: math.inf, -7: None}
AD_PATH = re.compile(r"/nekretnine/([a-z-]+)/oglas/[a-z0-9-]+/(\d+)")
IMAGE = re.compile(r"[0-9a-f-]{36}/[0-9a-f-]{36}\.(?:jpe?g|png|webp)")
VILLA = re.compile(r"\bvill?[aeiu]\b", re.I)
APARTMENT = re.compile(r"\b(?:apartman\w*|stan(?:a|ovi|ova)?|studio|garsonijer\w*)\b", re.I)
HOUSE = re.compile(r"\b(?:kuć\w*|kuc\w*|vikendic\w*)\b", re.I)
M2 = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?\s*(?:m2|m²|㎡|kvadrat)", re.I)
HA = re.compile(r"(\d+(?:,\d+)?)\s*ha\b", re.I)


def search_url(kind, page=1):
    category = TYPES[kind]
    query = {"module": "nekretnine", "category": category, "sortOption": 4}
    if page > 1:
        query["page"] = page
    return f"{SITE}/nekretnine/{category}/pretraga.data?searchQuery=" + quote(json.dumps(query, separators=(",", ":")))


def to_usd(eur):
    return round(float(eur) * EUR_USD)


def unflatten(text):
    """The first turbo-stream chunk -> plain Python value (promises and other typed values -> None)."""
    try:
        flat = json.loads(text.split("\n", 1)[0])
    except ValueError:
        raise ValueError("not a turbo-stream payload")
    if not isinstance(flat, list) or not flat:
        raise ValueError("not a turbo-stream payload")
    done = {}

    def value(i):
        if type(i) is not int:
            raise ValueError("bad turbo-stream reference")
        if i < 0:
            return SPECIAL.get(i)
        if i in done:
            return done[i]
        v = flat[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str):
                done[i] = v[1] if v[0] == "D" and len(v) > 1 else None   # dates stay epoch numbers
                return done[i]
            done[i] = out = []
            out.extend(value(x) for x in v)
        elif isinstance(v, dict):
            done[i] = out = {}
            for k, x in v.items():
                if not (k.startswith("_") and k[1:].isdigit()):
                    raise ValueError("bad turbo-stream key")
                out[flat[int(k[1:])]] = value(x)
        else:
            done[i] = out = v
        return out

    try:
        return value(0)
    except (IndexError, RecursionError, TypeError):
        raise ValueError("bad turbo-stream payload")


def parse_area(ad, land):
    """Area in m², or None. Land ads often type '2.943' (Croatian thousands) and the site stores 2.94."""
    try:
        area = float((ad.get("summary") or {}).get("area"))
    except (TypeError, ValueError):
        area = None
    if area is not None and not 0 < area < math.inf:
        area = None
    title = ad.get("title") or ""
    if land and (area is None or area < 20):
        found = [int(re.sub(r"\D", "", m)) for m in M2.findall(title)]
        found += [round(float(m.replace(",", ".")) * 10_000) for m in HA.findall(title)]
        found = [x for x in found if x >= 20]
        area = max(found) if found else None
    if area is None or area < (20 if land else 10) or area > 10_000_000:
        return None
    return round(area, 1)


def kind_of(kind, title):
    """-> (tp, t) from the search type and, for houses and holiday homes, the title."""
    if kind == "land":
        return "land", "land"
    if kind == "apartment":
        return "apartment", "apartment"
    if VILLA.search(title):
        return "villa", "villa"
    if kind == "holiday" and APARTMENT.search(title) and not HOUSE.search(title):
        return "apartment", "apartment"
    return "house", "house"


def local_asks(rows):
    """Independent Index totals only. Never use generated unit asks to confirm one another."""
    asks = defaultdict(list)
    for r in rows:
        if (r.get("cf") == CF and r.get("tp") == "land" and (r.get("rb") or "").split("+")[0] == SRC
                and r.get("rg") and r.get("a") and r.get("plot_m2") and r.get("usd")
                and not (r.get("poa") or r.get("area_est") or r.get("price_suspect")
                         or (r.get("desc") or "").startswith("Asking €"))):
            asks[r["rg"], r.get("city"), r["a"]].append((r["u"], r["plot_m2"], r["usd"]))
    return asks


def supported_total(eur, area, peers, url):
    """Require five distinct, similarly sized plots in the settlement, within 2x of the median total."""
    totals = {usd for u, size, usd in peers if u != url and area / 2 <= size <= area * 2}
    if len(totals) < 5:
        return False
    mid = statistics.median(totals)
    return mid / 2 <= to_usd(eur * area) <= mid * 2


def land_price(eur, area, ad, peers=(), url=None):
    """Match a stated rate first. Only consider a bare rate with local support."""
    text = f"{ad.get('title') or ''} {ad.get('summaryLine') or ''}"
    if re.search(r"\b(?:cijena\b\s*:?\s*na\s+upit|price on request)\b", text, re.I):
        return None, ""
    if to_usd(eur) >= MIN_USD:
        return eur, ""  # a full ticket often also quotes a rate
    rates = {float(v.replace(",", ".")) for v in UNIT_ASK.findall(text)}
    unit = ad.get("priceM2")
    if area and eur > 0 and (rates == {eur} or (not rates and unit is not None and float(unit) == eur)):
        return eur * area, f"Asking €{eur:g}/m²"
    # No rate evidence. Exclude round placeholders, ranges, conflicting rates
    # and negotiable asks. priceTo is a range endpoint, never a plot total.
    if (area and 10 < eur < 500 and eur % 50 != 0 and not rates and unit is None
            and ad.get("priceTo") is None and not re.search(r"fiksna cijena\s*:\s*ne\b", text, re.I)
            and supported_total(eur, area, peers, url)):
        return eur * area, f"Asking €{eur:g}/m² (inferred from local asks)"
    return (None if eur <= 1000 else eur), ""


def reprice_cached(rows):
    """Replay legacy notes once. The cache has titles but no summaryLine or priceTo.
    The old scraper required a missing priceM2. Neither generated currency amount
    is independent evidence. Unconfirmed asks stay unpriced until revisited.
    """
    asks = local_asks(rows)
    replayed = 0
    for item in rows:
        if (item.get("cf") != CF or item.get("tp") != "land"
                or (item.get("rb") or "").split("+")[0] != SRC):
            continue
        match = INFERRED.fullmatch(item.get("desc") or "")
        if not match:
            continue
        replayed += 1
        rate, area = float(match[1]), item["plot_m2"]
        if item["lp"] != str(round(rate * area)):
            # Old merges retained the note even after a later price update.
            item["desc"] = ""
            continue
        peers = asks.get((item["rg"], item.get("city"), item["a"]), ())
        price, item["desc"] = land_price(rate, area, {"title": item["name"]}, peers, item["u"])
        if price is None:
            item.update(poa=True, usd=None, lp=None, upm=None)
    return replayed


def replay_cache(path, dry_run=False):
    """Rebuild Croatia without changing another country's ranks or preview entries."""
    if __package__:
        from . import rank_listings
    else:
        import rank_listings
    store = shards.store_for(path)
    if store is None or store.source() != "shards":
        raise ValueError("--replay-cache requires a current shard store")
    with store.locked():
        version = shards.version(path)
        rows = store.load([CF])
        preview = shards.read_json(store.docs / "top_picks.json")
    before = [r.get("usd") for r in rows]
    replayed = reprice_cached(rows)
    cleared = sum(p is not None and r.get("usd") is None for p, r in zip(before, rows))
    print(f"{len(rows)} Croatian rows, {replayed} legacy notes, {cleared} prices cleared, {len(rows) - cleared} unchanged")
    if dry_run or not replayed:
        return
    rank_listings.flag_cheap(rows)
    # Reuse Croatia's slots in feed order. A vacated slot must not promote
    # a different market's listing during a single-country repair.
    other = sum(r.get("cf") != CF for r in preview["rows"])
    fresh = rank_listings.prepare_feeds(rows, limit=rank_listings.PREVIEW_MAX - other)
    slots = iter(fresh["rows"])
    updated = [next(slots, None) if r.get("cf") == CF else r for r in preview["rows"]]
    preview["rows"] = [r for r in updated if r is not None] + list(slots)
    rank_listings.publish_shards(store, rows, preview, version, countries=[CF])


def row(kind, ad, asks=None):
    """One ad -> listing row (lat/lon may be None), or None when it is unusable."""
    match = AD_PATH.fullmatch(ad["url"])
    if not match or match[1] != TYPES[kind] or match[2] != str(ad["code"]):
        return None
    if (ad.get("countryName") or "").upper() != "HRVATSKA" or ad.get("rentPriceType") is not None:
        return None
    eur = float(ad["price"])
    if not 0 <= eur < math.inf or (eur == 0 and kind != "land"):
        return None
    title = re.sub(r"\s+", " ", ad.get("title") or "").strip()
    tp, t = kind_of(kind, title)
    area = parse_area(ad, tp == "land")
    county = str(ad.get("countyName") or "").strip()
    city = str(ad.get("cityName") or "").strip()
    settlement = str(ad.get("settlementName") or "").strip() or city
    note = ""
    if tp == "land":
        peers = (asks or {}).get((county[:40], city[:40], settlement[:40]), ())
        eur, note = land_price(eur, area, ad, peers, SITE + ad["url"])
    usd = to_usd(eur) if eur is not None else None
    if usd is not None and not MIN_USD <= usd < 500_000_000:
        return None
    lat, lon = ad.get("latitude"), ad.get("longitude")
    south, north, west, east = BOX
    if not (type(lat) in (int, float) and type(lon) in (int, float) and south <= lat <= north and west <= lon <= east):
        lat = lon = None
    rooms = (ad.get("summary") or {}).get("numberOfRooms")
    images = [img for img in ad.get("images") or [] if isinstance(img, str) and IMAGE.fullmatch(img)]
    result = dict(cf=CF, rg=county[:40], a=settlement[:40], city=city[:40], tp=tp, t=t,
                  beds=None,   # "3-sobni" counts rooms with the living room, not bedrooms
                  usd=usd, cur="EUR", lp=str(round(eur)) if eur is not None else None,
                  lat=None if lat is None else round(lat, 5), lon=None if lon is None else round(lon, 5),
                  u=SITE + ad["url"], name=title[:140], desc=note,
                  imgs=[f"{SITE}/api/image/direct/{images[0]}"] if images else [],
                  perks=[], r=50, rb=SRC, source="Index Oglasi",
                  loc_approx=lat is None or not ad.get("isPreciseLocation"))
    if tp == "land":
        summary = ad.get("summary") or {}
        # Tip zemljišta is more specific than the card's intended use. In
        # particular, "Ostalo" occurs on both building and agricultural plots.
        label = summary.get("landType") or ad.get("landType") or summary.get("landUse")
        if isinstance(label, dict):
            label = label.get("name")
        specific = land_use({"land_type": label}) if isinstance(label, str) else None
        if specific:
            result["land_type"] = specific
        elif not land_use(result):
            # Numeric landUse 1 (Komercijalno) and 2 (Stambeno) are also
            # printed in summaryLine. Keep just the class when the title is silent.
            use = land_use({"land_use": ad.get("summaryLine")})
            if use or summary.get("landUse") in (1, 2):
                result["land_type"] = use or "building"
        result["land_class"] = land_use(result) or "unknown"
    if usd is None:
        result.update(poa=True, upm=None)
    if type(rooms) is int and 0 < rooms < 50:
        result["rooms"] = rooms
    if area:
        result["m2"] = area
        if tp == "land":
            result.update(plot_m2=area, ac=round(area / 4046.86, 3))
        else:
            result["living_m2"] = area
    return result


def parse(kind, page, body, asks=None):
    """Rows, whether a next page exists, and the raw ad count."""
    data = unflatten(body)
    try:
        route = data["routes/seo-page"]["data"]
        search = route["data"]
        listing = search["listing"]
        ads = listing["ads"]
    except (KeyError, TypeError):
        raise ValueError("unexpected search payload")
    if route.get("kind") != "listing" or search.get("categoryRoute") != TYPES[kind] or listing.get("page") != page:
        raise ValueError("unexpected search page")
    if not isinstance(ads, list) or not ads:
        raise ValueError("no listing cards")
    rows = []
    for ad in ads:
        try:
            item = row(kind, ad, asks)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue   # e.g. no price or a malformed URL
        if item:
            rows.append(item)
    return rows, listing.get("nextPage") == page + 1, len(ads)


def crawl(kinds, limit, fetch, max_pages=None, asks=None):
    """Every page of each type's search, in type order. Returns {url: row} and failed search URLs."""
    found, failures, fetched = {}, [], 0
    for kind in kinds:
        page, stalled = 1, 0
        while True:
            url = search_url(kind, page)
            try:
                data = fetch.get_bytes(url)
                if data is None:
                    print(f"{kind} p{page}: HTTP 404, end of results")
                    break
                rows, more, count = parse(kind, page, data.decode("utf-8", "replace"), asks)
            except TimeoutError:
                print("Crawl deadline reached")
                return found, failures
            except Disallowed as exc:
                failures.append(url)
                print(f"{url} stopped: {exc}")
                break
            except Blocked as exc:
                if "budget" not in str(exc):
                    failures.append(url)
                    print(f"{url} stopped: {exc}")
                else:
                    print("Crawl deadline reached")
                return found, failures   # a blocked host blocks every later request, too
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                failures.append(url)
                print(f"{url} stopped: {exc}")
                break
            fetched += 1
            previous = len(found)
            for item in rows:
                found.setdefault(item["u"], item)
                if len(found) == limit:
                    break
            stalled = 0 if len(found) > previous or not rows else stalled + 1
            print(f"{kind} p{page}: {count} cards, {len(found) - previous} new, {len(found)} unique", flush=True)
            if len(found) == limit:
                print(f"{fetched} pages, {len(found)} unique rows, {len(failures)} failed searches")
                return found, failures
            if stalled >= STALL_PAGES:
                failures.append(url)
                print(f"{kind} stopped: stalled pagination")
                break
            if not more or (max_pages and page >= max_pages):
                break
            page += 1
    print(f"{fetched} pages, {len(found)} unique rows, {len(failures)} failed searches")
    return found, failures


def dedupe(rows):
    """Fold agency reposts (same type, place, price and area) into the first, newest ad."""
    seen, out = set(), []
    for item in rows:
        key = item.get("m2") and item["usd"] and (item["tp"], item["rg"], item["city"], item["a"], item["usd"], item["m2"])
        if key and key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _median(points):
    return round(statistics.median(p[0] for p in points), 5), round(statistics.median(p[1] for p in points), 5)


def pin(rows, geocoder=None):
    """Give rows without coordinates an approximate pin in place. Returns {source: count}."""
    by_settlement, by_city = defaultdict(list), defaultdict(list)
    for item in rows:
        if item["lat"] is not None:
            by_settlement[item["rg"], item["city"], item["a"]].append((item["lat"], item["lon"]))
            by_city[item["rg"], item["city"]].append((item["lat"], item["lon"]))
    counts = defaultdict(int)
    for item in rows:
        if item["lat"] is not None:
            continue
        point, how = None, None
        if by_settlement.get((item["rg"], item["city"], item["a"])):
            point, how = _median(by_settlement[item["rg"], item["city"], item["a"]]), "settlement"
        if point is None and geocoder is not None:
            for query in dict.fromkeys(q.strip(", ") for q in (f"{item['a']}, {item['city']}", item["city"])):
                point = geocoder.lookup(query, CF) if query else None
                if point:
                    how = "geocode"
                    break
        if point is None and by_city.get((item["rg"], item["city"])):
            point, how = _median(by_city[item["rg"], item["city"]]), "municipality"
        if point is None:
            counts["none"] += 1
            continue
        item["lat"], item["lon"] = round(point[0], 5), round(point[1], 5)
        item["loc_approx"], item["loc_src"] = True, TOWN_PIN
        counts[how] += 1
    return dict(counts)


def merge(rows, fresh, today=None):
    """Upsert Index Oglasi rows into the Croatia rows in place. Returns (added, updated, skipped)."""
    today = today or datetime.date.today().isoformat()
    index = {r.get("u"): r for r in rows}
    added = updated = skipped = 0
    for incoming in fresh:
        item = incoming.copy()
        old = index.get(item["u"])
        if old is not None and (old.get("cf") != CF or (old.get("rb") or "").split("+")[0] != SRC):
            continue   # someone else's row
        if old and old.get("loc_src") == "listing_photos_orthophoto" and item.get("loc_approx"):
            item.update({k: old[k] for k in ("lat", "lon", "loc_approx", "loc_src")})
        if item["lat"] is None:
            if old is None or old.get("lat") is None:
                skipped += 1
                continue
            # no pin this run: keep the one the row already has
            item.update({k: old[k] for k in ("lat", "lon", "loc_approx", "loc_src") if k in old})
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[item["u"]] = item
            added += 1
            continue
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (item["lat"], item["lon"])
        # Keep scores and enrichment from other jobs; drop location-derived fields when the pin moved,
        # and a town-pin marker once the portal gives coordinates.
        item.update({k: v for k, v in old.items()
                     if k not in item and k != "loc_src" and not (moved and k in CARRY)})
        if item["tp"] == "land":
            item["land_class"] = land_use(item) or "unknown"
        price_changed = incoming.get("poa") != old.get("poa")
        if price_changed or item.get("land_class") != old.get("land_class"):
            for key in ("distressed", "comp", "bench", "rank_score", "rank_tier", "rank_reasons"):
                item.pop(key, None)
            if price_changed and item["usd"] is not None:
                item.pop("poa", None)
                item.pop("upm", None)
        if old.get("desc") and not old["desc"].startswith("Asking €"):
            item["desc"] = old["desc"]
        for key in ("rb", "r", "perks"):
            if key in old:
                item[key] = old[key]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated, skipped


def upsert(path, fresh):
    """Lock, load only the Croatia shard, merge, enrich distances and save it back."""
    with edit_listings(path, [CF]) as rows:
        return merge(rows, fresh)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replay-cache", action="store_true", help="reprice cached land and rerank offline")
    ap.add_argument("--types", default=",".join(DEFAULT_TYPES), help="comma-separated: " + ", ".join(TYPES))
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique rows across all types")
    ap.add_argument("--max-pages", type=int, help="maximum search pages per type (newest first)")
    ap.add_argument("--geocode", type=int, default=200, help="Nominatim lookups for ads without a pin (0: none)")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print, write nothing")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path (a shard store's listings.json or a JSON array)")
    args = ap.parse_args()
    if args.replay_cache:
        replay_cache(args.out, args.dry_run)
        return 0
    kinds = [k.strip() for k in args.types.lower().split(",") if k.strip()]
    if not kinds or set(kinds) - TYPES.keys():
        ap.error("choose from " + ", ".join(TYPES))
    if (not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1)
            or (args.max_pages is not None and args.max_pages < 1) or args.geocode < 0):
        ap.error("bounds must be positive and finite")
    deadline = time.monotonic() + 60 * args.max_minutes
    # Keep part of the budget for town pins (Nominatim allows about one lookup a second).
    reserve = min(12 * args.max_minutes, 1.2 * args.geocode)
    fetch = TimedFetcher(deadline - reserve)
    store = shards.store_for(args.out)
    asks = local_asks(store.load([CF])) if "land" in kinds and store and store.source() else {}
    found, failures = crawl(list(dict.fromkeys(kinds)), args.limit, fetch, args.max_pages, asks)
    print("HTTP statuses:", dict(fetch.stats))
    fresh = dedupe(list(found.values()))
    print(f"{len(found) - len(fresh)} reposts folded")
    geocoder = Geocoder(lookups=args.geocode, deadline=time.time() + max(0, deadline - time.monotonic()),
                        log=print) if args.geocode else None
    print("pins added:", pin(fresh, geocoder))
    if geocoder:
        geocoder.save()
    for item in fresh[:3]:
        print(json.dumps({k: item.get(k) for k in ("tp", "rg", "a", "usd", "m2", "lat", "lon", "u")}, ensure_ascii=False))
    if not args.dry_run and fresh:
        print("added, updated, skipped (no pin):", upsert(args.out, fresh))
    return int(bool(failures) or not fresh)


if __name__ == "__main__":
    raise SystemExit(main())
