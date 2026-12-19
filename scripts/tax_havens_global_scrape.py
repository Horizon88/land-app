"""Paged for-sale cards from InfoCasas, Daft and EE24. No detail requests.

python scripts/tax_havens_global_scrape.py --country py,uy,ie,bg,me --max-minutes 30 --limit 500 --dry-run

Limit is per country (default unlimited). Pages rotate between countries under
one crawl deadline. Use --start-page to continue a long crawl. All runs are
partial upserts. No pruning, ranking, distance jobs or daily scheduling.

A country that fails (block, rate limit, bad page) is reported and skipped; the
rest are still upserted and the exit code is 0. Exit 1 only when no country
produced rows, or with --strict when any country failed or came back empty.
"""
import argparse
import datetime
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin

import requests

if __package__:
    from . import shards
    from .listings_update import locked_listings
    from .pacific_tax_haven import Blocked, CARRY, Fetcher, PATH, to_usd
else:
    import shards
    from listings_update import locked_listings
    from pacific_tax_haven import Blocked, CARRY, Fetcher, PATH, to_usd

# Country, portal, search base, bounds (south, north, west, east).
SOURCES = {
    "py": ("Paraguay", "InfoCasas", "https://www.infocasas.com.py/venta/terrenos", (-27.7, -19, -62.7, -54)),
    "uy": ("Uruguay", "InfoCasas", "https://www.infocasas.com.uy/venta/terrenos", (-35.1, -30, -58.6, -53)),
    "ie": ("Ireland", "Daft", "https://www.daft.ie/property-for-sale/ireland", (51.3, 55.5, -10.7, -5.9)),
    "bg": ("Bulgaria", "EE24", "https://ee24.com/bulgaria/", (41.2, 44.3, 22.3, 28.7)),
    "me": ("Montenegro", "EE24", "https://ee24.com/montenegro/", (41.8, 43.6, 18.4, 20.4)),
}

# EE24 cards give towns, not property coordinates. Match whole town slugs
# only. Never substitute the map's regional markers for unknown towns.
TOWNS = {
    "bg": {
        "sunny-beach": (42.695, 27.71), "nesebar": (42.66, 27.72),
        "sveti-vlas": (42.713, 27.76), "ravda": (42.645, 27.68),
        "kosharitsa": (42.745, 27.695), "aheloy": (42.65, 27.65),
        "burgas": (42.5, 27.47), "varna": (43.21, 27.91),
        "sofia": (42.697, 23.32), "bansko": (41.838, 23.49),
        "razlog": (41.89, 23.47), "borovets": (42.266, 23.606),
        "pamporovo": (41.65, 24.69), "pomorie": (42.56, 27.64),
        "sozopol": (42.42, 27.69), "balchik": (43.41, 28.16),
        "plovdiv": (42.14, 24.75), "obzor": (42.82, 27.88),
    },
    "me": {
        "dobra-voda": (42.035, 19.146), "muo": (42.43, 18.758),
        "donja-lastva": (42.447, 18.687), "petrovac": (42.206, 18.943),
        "becici": (42.281, 18.87), "bar": (42.098, 19.094),
        "tivat": (42.43, 18.7), "sveti-stefan": (42.256, 18.895),
        "budva": (42.285, 18.84), "herceg-novi": (42.453, 18.537),
        "kotor": (42.425, 18.77), "przno": (42.268, 18.894),
        "zabljak": (43.155, 19.12), "kolasin": (42.825, 19.52),
        "ulcinj": (41.93, 19.21), "podgorica": (42.43, 19.26),
        "rafailovici": (42.28, 18.881), "dobrota": (42.45, 18.768),
        "sutomore": (42.14, 19.05), "igalo": (42.46, 18.51),
    },
}


def page_url(code, page):
    base = SOURCES[code][2]
    return base if page == 1 else base + ("/pagina" if code in ("py", "uy") else "?page=") + str(page)


def row(code, path, title, town, region, kind, area, lat, lon, amount, cur, image, beds=None, usd=None):
    country, source, base, (south, north, west, east) = SOURCES[code]
    area, lat, lon, amount = map(float, (area, lat, lon, amount))
    usd = round(float(usd)) if usd is not None else to_usd((amount, cur))
    if not (south <= lat <= north and west <= lon <= east and 0 < amount < math.inf
            and usd > 0 and 0 < area < math.inf and title and town):
        return
    if not re.fullmatch(r"/[\w-]+(?:/[\w-]+)*/\d+/?", path):
        return
    url = urljoin(base, path)
    result = dict(cf=country, rg=region[:40], a=town[:40], tp=kind, t=kind, beds=beds,
                  usd=usd, cur=cur, lp=str(round(amount)), lat=round(lat, 5), lon=round(lon, 5),
                  u=url, name=title[:140], desc="", imgs=[image] if image and image.startswith("https://") else [],
                  perks=[], r=50, rb=f"src:{source.lower()}-{code}", source=source,
                  loc_approx=code in TOWNS, m2=area)
    if kind == "land":
        result.update(plot_m2=area, ac=round(area / 4046.86, 3))
    else:
        result["living_m2"] = area
    return result


def infocasas(code, p):
    if (p["country_id"] != {"py": 2, "uy": 1}[code] or p["operation_type"]["name"] != "Venta"
            or p["typeID"] != 3 or not p["active"] or p["sold"] or p.get("deleted")
            or p["price"]["hidePrice"] or p.get("hidePrice") or float(p["m2Terrain"]) < 10):
        return
    cur = {"U$S": "USD", "Gs.": "PYG", "$": "UYU"}[p["currency"]]
    if not p["price_amount_usd"] or not p["link"].endswith(f'/{p["id"]}'):
        return
    places = p["locations"]
    region = places["state"][0]["name"]
    town = (places.get("neighbourhood") or places.get("city") or places["state"])[0]["name"]
    return row(code, p["link"], p["title"], town, region, "land", p["m2Terrain"],
               p["latitude"], p["longitude"], p["price"]["amount"], cur, p.get("img"), usd=p["price_amount_usd"])


def daft(code, card):
    p = card["listing"]
    if (p["state"] != "PUBLISHED" or "For Sale" not in p["saleType"] or not p["isInRepublicOfIreland"]
            or p["floorArea"]["unit"] != "METRES_SQUARED" or not re.fullmatch(r"€[\d,]+", p["price"])):
        return
    kind = {"House": "house", "Apartment": "apartment"}[p["sections"][2]]
    lon, lat = p["point"]["coordinates"]
    beds = re.fullmatch(r"(\d+) Bed", p.get("numBedrooms") or "")
    images = (p.get("media") or {}).get("images") or [{}]
    address = p["title"].split(", ")
    county = next((s for s in address if s.startswith("Co. ")), "")
    return row(code, p["seoFriendlyPath"], p["title"], address[-3] if len(address) >= 3 else address[0],
               county, kind, p["floorArea"]["value"], lat, lon, p["price"][1:].replace(",", ""),
               "EUR", images[0].get("size720x480"), int(beds[1]) if beds else None)


def ee24(code, card):
    path = card["href"]
    parts = path.strip("/").split("/")
    if len(parts) < 4 or parts[0] != SOURCES[code][0].lower() or parts[-1] != card["data-listing-id"]:
        return
    kind = {"houses": "house", "apartments": "apartment", "land": "land"}[parts[-2]]
    if code == "bg" and len(parts) == 4 and parts[-3] in ("burgas", "varna", "sofia", "plovdiv"):
        return  # a province alone is ambiguous
    lat, lon = TOWNS[code][parts[-3]]
    price = card.select_one(".text-price-card").get_text(strip=True)
    if not re.fullmatch(r"€[\d,]+", price):
        return
    place = card.select_one("h3 + p").get_text(strip=True).split(", ")
    facts = card.select_one("h3 + p + p").get_text(" ", strip=True)
    area = re.search(r"([\d,]+(?:\.\d+)?)\s*m²", facts)
    beds = re.search(r"(\d+) beds?\b", facts)
    img = card.find("img")
    if area:
        return row(code, path, card.h3.get_text(strip=True), place[0], place[1] if len(place) > 2 else "",
                   kind, area[1].replace(",", ""), lat, lon, price[1:].replace(",", ""), "EUR",
                   img.get("src") if img else None, int(beds[1]) if beds else None)


def parse(code, page, soup):
    if code in TOWNS:
        if soup.select_one('link[rel="canonical"]')["href"] != page_url(code, page):
            raise ValueError("unexpected EE24 page")
        cards = soup.select("a[data-listing-id]")
        more = bool(soup.select_one('link[rel="next"]'))
        convert = ee24
    else:
        props = json.loads(soup.select_one("#__NEXT_DATA__").string)["props"]["pageProps"]
        if code == "ie":
            cards, paging, convert = props["listings"], props["paging"], daft
            more = page < paging["totalPages"]
        else:
            search = props["fetchResult"]["searchFast"]
            cards, paging, convert = search["data"], search["paginatorInfo"], infocasas
            more = paging["hasMorePages"]
        if paging["currentPage"] != page:
            raise ValueError("unexpected search page")
    if not cards:
        raise ValueError("no listing cards")
    rows = []
    for card in cards:
        try:
            item = convert(code, card)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
            continue  # e.g. price on request, unknown town, missing floor area
        if item:
            rows.append(item)
    return rows, more, len(cards)


def upsert(path, fresh):
    """Read only after crawling. Refuse to overwrite a concurrent edit."""
    with locked_listings(path) as check_unchanged:
        return _upsert_locked(path, fresh, check_unchanged)


def _upsert_locked(path, fresh, check_unchanged):
    rows = shards.read_json(path)
    if not isinstance(rows, list):
        raise ValueError("expected a listings array")
    index = {r.get("u"): r for r in rows}
    today = datetime.date.today().isoformat()
    added = updated = 0
    for incoming in fresh:
        item = incoming.copy()
        old = index.get(item["u"])
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[item["u"]] = item
            added += 1
        elif old.get("cf") == item["cf"] and (old.get("rb") or "").split("+")[0] == item["rb"]:
            item["first_seen"] = old.get("first_seen") or today
            if (old.get("lat"), old.get("lon")) == (item["lat"], item["lon"]):
                item.update({k: old[k] for k in CARRY if k in old})
                for key in ("rb", "r", "perks", "desc"):
                    if key in old:
                        item[key] = old[key]
            if item != old:
                old.clear()
                old.update(item)
                updated += 1
    if added or updated:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
        try:
            tmp.write_text(json.dumps(rows, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf8")
            tmp.chmod(path.stat().st_mode if path.exists() else 0o644)
            check_unchanged()
            shards.replace_file(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return added, updated


class TimedFetcher(Fetcher):
    def __init__(self, deadline):
        super().__init__()
        self.deadline = deadline

    def _wait(self, host, gap):
        if self.last.get(host, 0) + gap - time.time() >= self.deadline - time.monotonic():
            raise TimeoutError
        super()._wait(host, gap)
        self.timeout = min(20, self.deadline - time.monotonic())
        if self.timeout <= 0:
            raise TimeoutError


def crawl(codes, start, limit, fetch):
    """Rows per country, and why each failed country stopped early. A country that
    fails (HTTP 403/429, bad page) keeps its earlier pages and the others carry on."""
    pages = dict.fromkeys(codes, start)
    seen = {code: {} for code in codes}
    failures = {}
    empty_pages = dict.fromkeys(codes, 0)
    while pages:
        for code, page in list(pages.items()):
            try:
                soup = fetch.get(page_url(code, page))
                rows, more, count = parse(code, page, soup)
            except TimeoutError:
                print("Crawl deadline reached")
                return seen, failures
            except (Blocked, requests.RequestException, ValueError, KeyError, AttributeError, TypeError, IndexError) as exc:
                if isinstance(exc, Blocked) and str(exc) == "crawl budget exhausted":
                    print("Crawl deadline reached")
                    return seen, failures
                failures[code] = f"page {page}: {exc or type(exc).__name__}"
                print(f"{code} page {page} stopped: {exc}", flush=True)
                del pages[code]
                continue
            found = seen[code]
            previous = len(found)
            for item in rows:
                found[item["u"]] = item
                if len(found) == limit:
                    break
            print(f"{code} page {page}: {count} cards, {len(found)-previous} new, {len(found)} unique", flush=True)
            empty_pages[code] = 0 if rows else empty_pages[code] + 1
            if empty_pages[code] >= 10 or (rows and len(found) == previous):
                print(f"{code} stopped: stalled pagination or no usable cards")
                failures[code] = f"page {page}: stalled pagination or no usable cards"
                del pages[code]
            elif not more or len(found) == limit:
                del pages[code]
            else:
                pages[code] += 1
    return seen, failures


def exit_code(codes, found, failures, strict=False):
    """0 when any country produced rows, so one blocked portal can't discard the
    others' upsert. 1 when nothing usable came back, or with strict on any gap."""
    healthy = [code for code in codes if found[code]]
    if not healthy:
        return 1
    return int(strict and (bool(failures) or len(healthy) < len(codes)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--country", default=",".join(SOURCES), help="country name or code, comma-separated")
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique rows per country")
    ap.add_argument("--start-page", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any country failed or found nothing")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="existing listings JSON array")
    args = ap.parse_args()
    aliases = {v[0].lower(): k for k, v in SOURCES.items()}
    codes = [aliases.get(k.strip(), k.strip()) for k in args.country.lower().split(",")]
    if set(codes) - SOURCES.keys():
        ap.error("choose from " + ", ".join(SOURCES))
    if not 0 < args.max_minutes < math.inf or args.start_page < 1 or (args.limit is not None and args.limit < 1):
        ap.error("bounds must be positive and finite")
    fetch = TimedFetcher(time.monotonic() + 60 * args.max_minutes)
    found, failures = crawl(codes, args.start_page, args.limit, fetch)
    for code, items in found.items():
        print(code, len(items), next(iter(items), "no usable listings"))
    if not args.dry_run and any(found.values()):
        print("added, updated:", upsert(args.out, (r for items in found.values() for r in items.values())))
    healthy = [code for code in codes if found[code]]
    print("ok:", ",".join(healthy) or "none")
    for code, reason in failures.items():
        print(f"failed: {code} ({SOURCES[code][1]} {SOURCES[code][0]}) {reason}"
              + (f", kept {len(found[code])} rows" if found[code] else ""))
    return exit_code(codes, found, failures, args.strict)

if __name__ == "__main__":
    raise SystemExit(main())
