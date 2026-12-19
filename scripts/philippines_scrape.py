"""Philippine land, farms, coastal lots and homes from public FazWaz.ph sale searches.

python scripts/philippines_scrape.py --max-minutes 1 --limit 100 --dry-run
python scripts/philippines_scrape.py --types land --max-minutes 30

Search pages include 30 JSON-LD offers, with local titles and municipal names
on the matching HTML cards. Large searches split by region, province and city
to reach beyond the 25-page cap. Unsplittable searches can still be truncated.
House and villa searches overlap. --types selects searches, --limit counts
unique units across them. All runs are partial upserts, never deletions.
"""
import argparse
import datetime
import html
import json
import math
import re
import time
from collections import Counter, deque
from pathlib import Path

import requests
from bs4 import BeautifulSoup

if __package__:
    from .country_stats import FX_USD
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, Disallowed, PATH
    from .tax_havens_global_scrape import TimedFetcher
    from .view_fields import VIEW_CARRY
else:
    from country_stats import FX_USD
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, Disallowed, PATH
    from tax_havens_global_scrape import TimedFetcher
    from view_fields import VIEW_CARRY

SITE = "https://www.fazwaz.ph"
CF, SRC = "Philippines", "src:fazwaz-ph"
TYPES = ("land", "house", "villa")
PER_PAGE, MAX_PAGES = 30, 25
UNIT = re.compile(re.escape(SITE) + r"/property-sales/(?:\d+-bedroom-|studio-)?"
                  r"(land|house|townhouse|villa)-for-sale-[a-z0-9-]+-u(\d+)")
FARM = re.compile(r"\b(?:farms?|farmland|farmhouse|agricultural|agri|plantation|orchard)\b", re.I)
BEACH = re.compile(r"\b(?:beach[ -]?front|ocean[ -]?front|sea[ -]?front)\b", re.I)
COAST = re.compile(r"\b(?:beach|coastal|seaside|shoreline|beachside)\b", re.I)


def page_url(base, page):
    return base if page == 1 else f"{base}?page={page}"


def children(soup, base):
    """Follow only advertised, same-search locations, then bedroom filters at large leaves."""
    links = dict.fromkeys(a["href"] for a in soup.find_all("a", href=True))
    location = re.compile(re.escape(base) + r"/(?!near-)[a-z0-9-]+")
    places = [url for url in links if location.fullmatch(url)]
    if places or "/land-for-sale/" in base or "-bedroom-" in base:
        return places
    bedroom = re.compile(re.escape(SITE) + r"/\d+-bedroom-" + re.escape(base[len(SITE) + 1:]))
    return [url for url in links if bedroom.fullmatch(url)]


def item_list(soup):
    for script in soup.find_all("script", type="application/ld+json"):
        raw = (script.string or "").strip()
        try:
            data = json.loads(html.unescape(raw) if raw.startswith("{&quot;") else raw)
        except ValueError:
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
        if isinstance(nodes, list):
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "ItemList":
                    return node
    raise ValueError("missing ItemList")


def row(element, cards):
    item = element["item"]
    if item["@type"] == "Offer":
        offer, unit = item, item["itemOffered"]
    else:
        offer, unit = item["offers"], item
    url = unit["url"]
    match = UNIT.fullmatch(url)
    if (not match or offer.get("url", url) != url or offer.get("@type") != "Offer"
            or offer.get("availability") != "https://schema.org/InStock"):
        return None
    kind, uid = match.groups()
    address, geo, size = unit["address"], unit["geo"], unit["floorSize"]
    lat, lon = float(geo["latitude"]), float(geo["longitude"])
    area = float(size["value"])
    amount, cur = float(offer["price"]), offer["priceCurrency"]
    # The visible price can be localized (e.g. THB). Use the original offer currency.
    usd = round(amount * FX_USD[cur])
    province = (address.get("addressLocality") or "").strip()
    region = (address.get("addressRegion") or "").strip()
    if (address.get("addressCountry") != "PH" or not (province or region)
            or not (4.5 <= lat <= 21.3 and 116.7 <= lon <= 127)
            or size.get("unitCode") != "MTK" or not 1 <= area < math.inf
            or not 1000 <= usd <= 500_000_000):
        return None

    card = cards.get("fz-card-" + uid)
    title = card.find(class_="s2-pname") if card else None
    where = card.find(class_="s2-where") if card else None
    town = where.get_text(strip=True).split(",")[0] if where else ""
    headline = title.get_text(" ", strip=True) if title else ""
    name = headline or unit.get("description") or unit.get("name") or ""
    if not name.strip():
        return None
    features = [tag.get_text(strip=True) for tag in card.find_all(class_="s2-pill-features")] if card else []
    # The villa search relabels ordinary houses as villas in its generated JSON-LD.
    if kind == "house" and re.search(r"\bvilla\b", headline, re.I):
        kind = "villa"
    tp = "house" if kind == "townhouse" else kind
    if tp == "land" and FARM.search(headline):
        kind = "farm"
    beds = unit.get("numberOfRooms")
    image = unit.get("image") or ""
    result = dict(cf=CF, rg=(province or region)[:40], a=(town or province or region)[:40],
                  tp=tp, t=kind, beds=beds if tp != "land" and type(beds) is int and beds >= 0 else None,
                  usd=usd, cur=cur, lp=str(round(amount)), lat=round(lat, 5), lon=round(lon, 5),
                  u=url, name=name.strip()[:140], desc="", r=50, rb=SRC, perks=[], source="FazWaz",
                  imgs=[image] if image.startswith(("https://img.fazwaz.com/", "https://cdn.fazwaz.com/")) else [],
                  loc_approx=True, m2=round(area, 1))
    if tp == "land":
        result.update(plot_m2=result["m2"], ac=round(area / 4046.86, 3))
    else:
        result["living_m2"] = result["m2"]
    signals = " ".join([headline, *features])
    if BEACH.search(signals):
        result["v"] = "beachfront"
    elif COAST.search(signals):
        result["v"] = "coastal"
    return result


def parse(base, page, body):
    soup = BeautifulSoup(body, "html.parser")
    canonical = soup.find("link", rel="canonical")
    if not canonical or canonical.get("href") != page_url(base, page):
        raise ValueError("unexpected search page")
    listing = item_list(soup)
    total = int(listing["numberOfItems"])
    elements = listing["itemListElement"]
    if not isinstance(elements, list) or not elements or total < 1:
        raise ValueError("empty or invalid search")
    if not isinstance(elements[0], dict) or elements[0].get("position") != (page - 1) * PER_PAGE + 1:
        raise ValueError("unexpected page position")
    cards = {a["id"]: a for a in soup.find_all("article", id=True)}
    rows = []
    for element in elements:
        try:
            result = row(element, cards)
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
            continue  # incomplete card, unsupported currency, price on request, etc.
        if result:
            rows.append(result)
    if not rows and len(elements) >= PER_PAGE:
        raise ValueError("no usable listings on a full page")
    split = children(soup, base) if page == 1 and total > PER_PAGE * MAX_PAGES else []
    more = soup.find("link", rel="next", href=page_url(base, page + 1)) is not None
    return rows, len(elements), split, more


def unit_id(url):
    return url.rsplit("-u", 1)[-1]


def crawl(kinds, limit, fetch):
    """Breadth first so a bounded run samples different searches and provinces."""
    queue = deque((f"{SITE}/{kind}-for-sale/philippines", 1) for kind in kinds)
    found, failures = {}, []
    while queue:
        base, page = queue.popleft()
        url = page_url(base, page)
        try:
            data = fetch.get_bytes(url)
            if data is None:
                raise ValueError("HTTP 404/410")
            rows, count, split, more = parse(base, page, data.decode("utf-8", "replace"))
        except TimeoutError:
            print("Crawl deadline reached")
            break
        except Disallowed as exc:
            failures.append(url)
            print(f"{url} skipped: {exc}")
            continue
        except Blocked as exc:
            if "budget" in str(exc):
                print("Crawl deadline reached")
            else:
                failures.append(url)
                print(f"{url} stopped: {exc}")
            break
        except (requests.RequestException, ValueError, KeyError, TypeError, OverflowError) as exc:
            failures.append(url)
            print(f"{url} stopped: {exc}")
            continue
        for item in rows:
            found.setdefault(unit_id(item["u"]), item)
            if len(found) == limit:
                break
        print(f"{url}: {len(rows)}/{count} valid, {len(found)} unique", flush=True)
        if len(found) == limit:
            break
        if split:
            queue.extend((child, 1) for child in split)
        elif more and page < MAX_PAGES:
            queue.append((base, page + 1))
    return found, failures


def merge(rows, fresh, today=None):
    """Refresh this source by stable FazWaz unit ID even when a slug changes."""
    today = today or datetime.date.today().isoformat()
    index = {unit_id(r["u"]): r for r in rows if UNIT.fullmatch(r.get("u") or "")}
    added = updated = 0
    for incoming in fresh:
        uid = unit_id(incoming["u"])
        old = index.get(uid)
        if old is None:
            item = dict(incoming, first_seen=today)
            rows.append(item)
            index[uid] = item
            added += 1
            continue
        if old.get("cf") != CF or (old.get("rb") or "").split("+")[0] != SRC:
            continue
        item = old.copy()
        # A reclassified unit must not carry its former floor area as land or vice versa.
        if (old.get("tp") == "land") != (incoming["tp"] == "land"):
            for key in ("plot_m2", "living_m2", "ac"):
                item.pop(key, None)
        if item.get("v") in ("beachfront", "coastal"):
            item.pop("v")  # recompute these claims from the current card
        if (old.get("lat"), old.get("lon")) != (incoming["lat"], incoming["lon"]):
            for key in VIEW_CARRY + ("coast_km", "ski_km", "ski_r", "ski_lifts", "v"):
                item.pop(key, None)
        item.update(incoming)
        item["first_seen"] = old.get("first_seen") or today
        for key in ("r", "rb", "perks", "desc"):
            if key in old:
                item[key] = old[key]
        if not incoming.get("imgs") and old.get("imgs"):
            item["imgs"] = old["imgs"]
        if item != old:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated


def upsert(path, fresh):
    with edit_listings(path, [CF]) as rows:
        return merge(rows, fresh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated searches: land,house,villa")
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique listings across all searches")
    ap.add_argument("--dry-run", action="store_true", help="report counts without publishing")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="shard store's listings.json or existing JSON array")
    args = ap.parse_args(argv)
    kinds = list(dict.fromkeys(k.strip() for k in args.types.lower().split(",")))
    if set(kinds) - set(TYPES):
        ap.error("choose from " + ", ".join(TYPES))
    if not 0 < args.max_minutes * 60 < math.inf or (args.limit is not None and args.limit < 1):
        ap.error("bounds must be positive and finite")
    fetch = TimedFetcher(time.monotonic() + 60 * args.max_minutes)
    found, failures = crawl(kinds, args.limit, fetch)
    print("HTTP statuses:", dict(fetch.stats), "failed searches:", len(failures))
    print("Unique listings:", len(found), dict(Counter(r["t"] for r in found.values())))
    print("Coastal signals:", dict(Counter(r["v"] for r in found.values() if r.get("v"))))
    if found and not args.dry_run:
        print("added, updated:", upsert(args.out, found.values()))
    return int(bool(failures) or not found)


if __name__ == "__main__":
    raise SystemExit(main())
