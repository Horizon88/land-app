"""FazWaz.ae for-sale search pages (UAE land, villas, townhouses, apartments). No detail requests.

python scripts/uae_scrape.py --max-minutes 30 --limit 2000 --dry-run
python scripts/uae_scrape.py --types land,villa --max-minutes 60

Every search page carries a schema.org ItemList (AED price, coordinates, floor
or plot area, emirate and community), so one request yields 30 rows. A search
stops at page 25 (750 results), so a larger search is split into the location
links it shows one level down (country -> emirate -> community), and a leaf
community that is still too large into its 1-5 bedroom searches. The page 1
rows of a split search are kept; listings without a community can be missed.

Limit is the total across types (default unlimited). All runs are partial
upserts of the UAE shard only: no pruning, ranking or scheduling.
"""
import argparse
import datetime
import html
import json
import math
import re
import time
from collections import deque
from pathlib import Path

import requests

if __package__:
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, Disallowed, PATH
    from .tax_havens_global_scrape import TimedFetcher
else:
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, Disallowed, PATH
    from tax_havens_global_scrape import TimedFetcher

SITE = "https://www.fazwaz.ae"
COUNTRY = "united-arab-emirates"
CF = "UAE"
SRC = "src:fazwaz-ae"
PER_PAGE, MAX_PAGES = 30, 25
CAP = PER_PAGE * MAX_PAGES
# Search type -> (tp, t). "house" and "condo" searches overlap these, commercial types are skipped.
TYPES = {"land": ("land", "land"), "villa": ("villa", "villa"), "townhouse": ("house", "townhouse"),
         "penthouse": ("apartment", "penthouse"), "apartment": ("apartment", "apartment")}
BEDROOMS = range(1, 6)
AED_USD = 1 / 3.6725   # pegged since 1997
# Most listings price in AED; a few owners list in their own currency. Rough USD per unit, mid-December 2026.
FX = {"AED": AED_USD, "USD": 1.0, "EUR": 1.08, "GBP": 1.27, "INR": 0.0118, "PKR": 0.0036,
      "PHP": 0.0175, "MXN": 0.054, "THB": 0.029, "SAR": 1 / 3.75, "CNY": 0.14, "RUB": 0.011}
BOX = (22.5, 26.5, 51.0, 56.5)   # south, north, west, east
MIN_USD = 10_000

LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)"')
NEXT = re.compile(r'<link rel="next" href="([^"]+)"')
UNIT = re.compile(re.escape(SITE) + r"/property-sales/[a-z0-9-]+-u\d+")


def search_url(prefix, path, page=1):
    return f"{SITE}/{prefix}/{path}" + (f"?page={page}" if page > 1 else "")


def to_usd(amount, cur):
    return round(float(amount) * FX[cur])


def item_list(body):
    """The ItemList node of a search page's JSON-LD graph."""
    for block in LD.findall(body):
        data = json.loads(html.unescape(block) if "&quot;" in block else block)
        for node in data.get("@graph", [data]) if isinstance(data, dict) else data:
            if isinstance(node, dict) and node.get("@type") == "ItemList":
                return node
    raise ValueError("no ItemList")


def children(body, prefix, path):
    """Location searches one level below this one, or its bedroom searches at a leaf."""
    found = re.findall(re.escape(f'href="{SITE}/{prefix}/{path}/') + r'([a-z0-9-]+)"', body)
    kids = [(prefix, f"{path}/{seg}") for seg in dict.fromkeys(found)]
    if not kids and "bedroom" not in prefix and prefix != "land-for-sale":
        kids = [(f"{n}-bedroom-{prefix}", path) for n in BEDROOMS]
        kids = [(p, sub) for p, sub in kids if 'href="%s"' % search_url(p, sub) in body]
    return kids


def row(kind, element):
    """One ItemList element -> listing row, or None when it is unusable."""
    item = element["item"]
    if item["@type"] == "Offer":
        offer, thing = item, item["itemOffered"]
    else:
        offer, thing = item["offers"], item
    url = thing["url"]
    if not UNIT.fullmatch(url) or offer.get("url", url) != url or offer.get("availability") != "https://schema.org/InStock":
        return None
    amount, cur = float(offer["price"]), offer["priceCurrency"]
    if not 0 < amount < math.inf:
        return None
    usd = to_usd(amount, cur)
    geo, place, size = thing["geo"], thing["address"], thing["floorSize"]
    lat, lon = float(geo["latitude"]), float(geo["longitude"])
    area = float(size["value"])
    south, north, west, east = BOX
    if (place.get("addressCountry") != "AE" or size.get("unitCode") != "MTK" or not 0 < area < math.inf
            or not (south <= lat <= north and west <= lon <= east) or not MIN_USD <= usd < math.inf):
        return None
    tp, t = TYPES[kind]
    beds = thing.get("numberOfRooms")
    image = thing.get("image") or ""
    result = dict(cf=CF, rg=str(place.get("addressRegion") or "")[:40], a=str(place.get("addressLocality") or "")[:40],
                  tp=tp, t=t, beds=beds if type(beds) is int and beds >= 0 else None,
                  usd=usd, cur=cur, lp=str(round(amount)), lat=round(lat, 5), lon=round(lon, 5),
                  u=url, name=str(thing.get("description") or thing.get("name") or "")[:140], desc="",
                  imgs=[image] if image.startswith("https://cdn.fazwaz.com/") else [],
                  perks=[], r=50, rb=SRC, source="FazWaz", loc_approx=False, m2=round(area, 1))
    if tp == "land":
        result.update(plot_m2=result["m2"], ac=round(area / 4046.86, 3))
    else:
        result["living_m2"] = result["m2"]
    return result


def parse(kind, prefix, path, page, body):
    """Rows, total results, whether a next page exists, and the raw element count."""
    canonical = CANONICAL.search(body)
    if not canonical or html.unescape(canonical[1]) != search_url(prefix, path, page):
        raise ValueError("unexpected search page")
    listing = item_list(body)
    elements = listing.get("itemListElement") or []
    if not elements:
        raise ValueError("no listing cards")
    if elements[0].get("position") != (page - 1) * PER_PAGE + 1:
        raise ValueError("unexpected page position")
    rows = []
    for element in elements:
        try:
            item = row(kind, element)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue  # e.g. price on request, missing coordinates or size
        if item:
            rows.append(item)
    return rows, int(listing["numberOfItems"]), bool(NEXT.search(body)), len(elements)


def crawl(kinds, limit, fetch):
    """Depth-first over search trees, in type order. Returns {url: row} and failed search URLs."""
    found, failures, fetched = {}, [], 0
    queue = deque((kind, f"{kind}-for-sale", COUNTRY, 1) for kind in kinds)
    while queue:
        kind, prefix, path, page = queue.popleft()
        url = search_url(prefix, path, page)
        try:
            data = fetch.get_bytes(url)
            if data is None:
                raise ValueError("HTTP 404")
            body = data.decode("utf-8", "replace")
            rows, total, more, count = parse(kind, prefix, path, page, body)
        except TimeoutError:
            print("Crawl deadline reached")
            break
        except Disallowed as exc:
            failures.append(url)
            print(f"{url} stopped: {exc}")
            continue
        except Blocked as exc:
            if "budget" in str(exc):
                print("Crawl deadline reached")
                break
            failures.append(url)
            print(f"{url} stopped: {exc}")
            break  # the host blocks every later request, too
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            failures.append(url)
            print(f"{url} stopped: {exc}")
            continue
        fetched += 1
        previous = len(found)
        for item in rows:
            found.setdefault(item["u"], item)
            if len(found) == limit:
                break
        split = page == 1 and total > CAP and children(body, prefix, path)
        print(f"{prefix}/{path} p{page}: {count} cards of {total}, {len(found) - previous} new, "
              f"{len(found)} unique" + (f", split into {len(split)}" if split else ""), flush=True)
        if len(found) == limit:
            break
        if split:
            queue.extendleft((kind, p, sub, 1) for p, sub in reversed(split))   # depth-first: one type at a time
        elif more and page < MAX_PAGES:
            queue.appendleft((kind, prefix, path, page + 1))   # finish a search before the next one
    print(f"{fetched} pages, {len(found)} unique rows, {len(failures)} failed searches")
    return found, failures


def merge(rows, fresh, today=None):
    """Upsert FazWaz.ae rows into the UAE rows in place. Returns (added, updated)."""
    today = today or datetime.date.today().isoformat()
    index = {r.get("u"): r for r in rows}
    added = updated = 0
    for incoming in fresh:
        item = incoming.copy()
        old = index.get(item["u"])
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[item["u"]] = item
            added += 1
            continue
        if old.get("cf") != CF or (old.get("rb") or "").split("+")[0] != SRC:
            continue  # someone else's row
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (item["lat"], item["lon"])
        # Keep scores and enrichment from other jobs; drop location-derived fields when the pin moved.
        item.update({k: v for k, v in old.items() if k not in item and not (moved and k in CARRY)})
        for key in ("rb", "r", "perks", "desc"):
            if key in old:
                item[key] = old[key]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated


def upsert(path, fresh):
    """Lock, load only the UAE shard, merge, enrich distances and save it back."""
    with edit_listings(path, [CF]) as rows:
        return merge(rows, fresh)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated: " + ", ".join(TYPES))
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique rows across all types")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print, write nothing")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path (a shard store's listings.json or a JSON array)")
    args = ap.parse_args()
    kinds = [k.strip() for k in args.types.lower().split(",") if k.strip()]
    if not kinds or set(kinds) - TYPES.keys():
        ap.error("choose from " + ", ".join(TYPES))
    if not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1):
        ap.error("bounds must be positive and finite")
    fetch = TimedFetcher(time.monotonic() + 60 * args.max_minutes)
    found, failures = crawl(kinds, args.limit, fetch)
    print("HTTP statuses:", dict(fetch.stats))
    for item in list(found.values())[:3]:
        print(json.dumps({k: item[k] for k in ("tp", "rg", "a", "usd", "m2", "lat", "lon", "u")}, ensure_ascii=False))
    if not args.dry_run and found:
        print("added, updated:", upsert(args.out, list(found.values())))
    return int(bool(failures) or not found)


if __name__ == "__main__":
    raise SystemExit(main())
