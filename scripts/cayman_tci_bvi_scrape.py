"""For-sale land and homes in the Cayman Islands, Turks and Caicos and BVI.

Reads public 7th Heaven archive pages + JSON-LD and RE/MAX Caribbean's
sitemap + listing JSON. Rotate through markets and portals so a short crawl
can sample all three. Only publish priced, sized, in-bounds listings.
The time budget covers crawling. Enrichment and the locked upsert follow it.
No pruning, including when a portal blocks, changes shape or times out.

Example: cayman_tci_bvi_scrape.py --limit 12 --max-minutes 2 --out /tmp/sample.json
"""
import argparse
import datetime
import html
import math
import re
import sys
import time
from collections import Counter
from pathlib import Path

import requests

if __package__:
    from . import caribbean_pacific_islands as islands
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, PATH, UNITS, blurb, sitemap
    from .tax_havens_global_scrape import TimedFetcher
    from .view_fields import VIEW_CARRY, carry_verified_view
else:
    import caribbean_pacific_islands as islands
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, PATH, UNITS, blurb, sitemap
    from tax_havens_global_scrape import TimedFetcher
    from view_fields import VIEW_CARRY, carry_verified_view

KY, TC, VG = "Cayman Islands", "Turks and Caicos", "British Virgin Islands"
SLUG = {KY: "cayman-islands", TC: "turks-and-caicos", VG: "bvi"}
BOX = {KY: (19.2, 19.8, -81.5, -79.6), TC: (21.0, 22.0, -72.6, -71.0), VG: (18.3, 18.8, -64.9, -64.2)}
SOURCES = {"7thheaven": "7th Heaven Properties", "remax": "RE/MAX Caribbean Islands"}
PREFIX = "src:ky-tc-vg-"
FX = {"USD": 1, "KYD": 1.20}  # official fixed peg, USD per KYD
POA = re.compile(r"\bp\.?o\.?a\b|(?:price|pricing) (?:on|upon|by) (?:request|application)|"
                 r"(?:call|contact|enquire).*?for price", re.I)
RMC_URL = re.compile(re.escape(islands.RMC) + r"/([a-z-]+)/[^/?#]+/[^/?#]+-(\d{9,})")
RMC_COUNTRY = {SLUG[KY]: KY, SLUG[TC]: TC, "british-virgin-islands": VG}
COUNTRY_NAMES = {KY: (KY,), TC: (TC, "Turks and Caicos Islands"), VG: (VG, "BVI")}


def number(value):
    s = str(value).strip()
    if re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", s):
        n = float(s.replace(",", ""))
        if math.isfinite(n):
            return n


def convert_area(value, unit):
    """Require one positive quantity and an exact unit, even for separate RE/MAX fields."""
    value = str(value).strip()
    fraction = re.fullmatch(r"(\d+)/(\d+)", value)
    if fraction:
        numerator, denominator = map(float, fraction.groups())
        if not denominator:
            return None
        n = numerator / denominator
    else:
        n = number("0" + value if value.startswith(".") else value)
    if not n or n <= 0 or not isinstance(unit, str):
        return None
    for pattern, factor in UNITS:
        if re.fullmatch(pattern, unit.strip(), re.I):
            size = n * factor
            if math.isfinite(size):
                return round(size, 1) if size < 100 else round(size)


def area_m2(text):
    """7th Heaven specifications are complete measurements, not free-form descriptions."""
    match = re.fullmatch(r"(\d+/\d+|[\d,.]+)\s*([a-z].*)", html.unescape(text or "").strip(), re.I)
    if match:
        return convert_area(*match.groups())


def row(source, cf, url, title, kind, amount, currency, lat, lon, *, town="", region="", beds=None,
        living=None, plot=None, built=None, total=None, imgs=(), desc=""):
    """m2 is the denominator for USD/m². Never substitute site area for floor space."""
    title = " ".join(html.unescape(title or "").split()).strip(" -")
    if not title or POA.search(title) or islands.gone((), (title,)) or islands.GONE.search(title):
        return None
    amount, lat, lon = number(amount), number(lat), number(lon)
    south, north, west, east = BOX[cf]
    if lat is None or lon is None or not (south <= lat <= north and west <= lon <= east):
        return None
    if not amount or currency not in FX or not 5_000 <= amount * FX[currency] <= 500_000_000:
        return None
    tp = islands.classify(kind, title)
    if tp not in ("land", "villa", "house", "apartment"):
        return None
    if tp == "land":
        plot = plot or total  # 7th Heaven labels residential land "Total area"
        living = built = beds = None
        size = plot
    else:
        if tp == "apartment":
            plot = None  # RE/MAX Cayman sometimes puts unit square footage under Lot size
        size = living or built
        if not size or not 10 <= size < 100_000:
            return None
    if not size or (plot and not 0 < plot < 1e9):
        return None
    label = islands.label(tp, title, kind, plot)
    result = dict(cf=cf, rg=(region or town or "")[:40], a=(town or "")[:40],
                  name=title[:140], tp=tp, t=label, m2=size, usd=round(amount * FX[currency]),
                  cur=currency, lp=str(round(amount)), lat=round(lat, 5), lon=round(lon, 5),
                  source=SOURCES[source], rb=PREFIX + source, u=url, r=50,
                  imgs=islands._imgs(imgs, url), desc=blurb(desc),
                  perks=["🏖 beachfront"] if label.startswith("beachfront") else [])
    if plot:
        result.update(plot_m2=plot, ac=round(plot / 4046.86, 3))
    if living:
        result["living_m2"] = living
    if built:
        result["built_m2"] = built
    if tp != "land" and total:
        # Unqualified total can include grounds or terraces. Preserve the label.
        result["total_m2"] = total
    beds = number(beds)
    if beds and beds.is_integer() and 0 < beds < 100:
        result["beds"] = int(beds)
    return result


def archive(cf):
    return f"{islands.SH}/real-estate/{SLUG[cf]}/"


def seven_urls(fetch, cf):
    """Only follow the next numbered page of this country's archive, once."""
    base = archive(cf)
    detail = re.compile(re.escape(base) + r"[^/?#]+/")
    seen = set()
    url = base
    for page in range(1, 101):
        soup = fetch.get(url)
        if not soup or not soup.select_one("body.post-type-archive-property"):
            raise ValueError(f"missing archive: {url}")
        before = len(seen)
        for a in soup.select(".property--preview a[href]"):
            u = a["href"]
            if detail.fullmatch(u) and u not in seen:
                seen.add(u)
                yield u
        if len(seen) == before:
            raise ValueError(f"empty or repeated archive: {url}")
        link = soup.select_one("a.next.page-numbers[href]")
        if not link:
            return
        url = f"{base}page/{page + 1}/"
        if link["href"] != url:
            raise ValueError(f"unexpected pagination after {page} in {cf}")
    raise ValueError(f"archive page cap in {cf}")


def seven_page(soup, cf, url):
    if not soup.select_one("body.single-property"):
        return None
    graph = list(islands.ld_nodes(soup))
    prop = next((n for n in graph if n.get("@id") == url + "#property" and "Product" in islands._types(n)), {})
    offer = next((n for n in graph if n.get("@id") == url + "#offer" and "Offer" in islands._types(n)), {})
    if (not prop or (offer.get("availability") or "").split("/")[-1] != "InStock"
            or not (offer.get("businessFunction") or "").endswith("#Sell")
            or (offer.get("itemOffered") or {}).get("@id") != prop["@id"]):
        return None
    address, geo = prop.get("address") or {}, prop.get("geo") or {}
    country = html.unescape(address.get("addressCountry") or "").replace("&", "and")
    if country not in COUNTRY_NAMES[cf]:
        return None
    cats = prop.get("category") or []
    if isinstance(cats, str):
        cats = [cats]
    if any(islands.SH_COMMERCIAL.search(c) for c in cats):
        return None
    kind = " ".join(islands._types(prop) + cats)
    if not islands.for_sale((kind,)):
        return None
    spec = {}
    for li in soup.select(".list__item"):
        key = islands.soup_text(li.select_one(".list__item__label")).lower()
        spec.setdefault(key, islands.soup_text(li.select_one(".list__item__value")))
    labels = " ".join(islands.soup_text(n) for n in soup.select(
        ".property__labels, .property__status, .property__flag, .property__sticker"))
    if islands.gone((labels,)) or POA.search(labels + " " + spec.get("price", "")):
        return None
    imgs = prop.get("image") or []
    return row("7thheaven", cf, url, prop.get("name"), kind, offer.get("price"), offer.get("priceCurrency"),
               geo.get("latitude"), geo.get("longitude"), town=address.get("addressLocality"),
               beds=prop.get("numberOfBedrooms") or spec.get("bedrooms"),
               living=area_m2(spec.get("internal area") or spec.get("living area")),
               plot=area_m2(spec.get("land area") or spec.get("lot size") or spec.get("plot size")),
               total=area_m2(spec.get("total area")), imgs=[imgs] if isinstance(imgs, str) else imgs,
               desc=prop.get("description"))


def remax_urls(fetch, cf, index):
    if not index:
        index.update({country: {} for country in SLUG})
        urls = sitemap(fetch.get_bytes(islands.RMC + "/sitemap.xml"))
        for u, _ in urls:
            match = RMC_URL.fullmatch(u)
            if match and match[1] in RMC_COUNTRY:
                index[RMC_COUNTRY[match[1]]].setdefault(match[2], u)
    yield from index[cf].values()


def remax_page(soup, cf, url):
    info = islands._rmc_info(soup)
    match = RMC_URL.fullmatch(url)
    if (not match or RMC_COUNTRY.get(match[1]) != cf or info.get("country") != cf
            or info.get("listingkey") != match[2] or info.get("Contracttype") != "Sale"
            or (info.get("STATUS") or "").split(":")[0] != "Active"
            or info.get("listpriceprivateyn") is not False
            or "commercial" in (info.get("mostprobableuse") or "").lower()):
        return None
    kind = info.get("propertytype")
    if kind not in ("Apartment/Condo", "Lot/Land", "House/Villa", "Townhouse"):
        return None
    # This combined category says nothing about whether a house is a villa.
    if kind == "House/Villa":
        kind = "House"
    unit = info.get("constructionsizeunit")
    photos = [a["href"] for a in soup.select('a[data-fancybox="gallery"][href]')]
    return row("remax", cf, url, info.get("listingtitle_en"), kind, info.get("listprice"),
               info.get("CurrencyListPrice"), info.get("latitude"), info.get("longitude"),
               town=info.get("location"), region=info.get("StateDepProv"), beds=info.get("bedroomstotal"),
               plot=convert_area(info.get("lotsizearea"), info.get("lotsizeUnit")),
               living=convert_area(info.get("constructionsizeliving"), unit),
               built=convert_area(info.get("constructionsize"), unit),
               imgs=photos or [info.get("mainPhoto")], desc=info.get("PublicRemarks_enNoHTML"))


def crawl(fetch, countries, sources, limit=None):
    """A blocked host stops all its streams. A deadline stops both portals."""
    index, streams, stopped = {}, {}, set()
    for cf in countries:
        for source in sources:
            streams[source, cf] = (seven_urls(fetch, cf) if source == "7thheaven"
                                   else remax_urls(fetch, cf, index))
    found, failures = {}, []
    while streams:
        for key, urls in list(streams.items()):
            source, cf = key
            if source in stopped:
                del streams[key]
                continue
            try:
                url = next(urls, None)
                if url is None:
                    del streams[key]
                    continue
                soup = fetch.get(url)
                if soup is None:  # 404 or 410
                    continue
                parse = seven_page if source == "7thheaven" else remax_page
                item = parse(soup, cf, url)
            except (TimeoutError, Blocked) as exc:
                if isinstance(exc, TimeoutError) or "budget exhausted" in str(exc):
                    print("Crawl deadline reached", file=sys.stderr)
                    return list(found.values()), failures
                failures.append(f"{source} stopped: {exc}")
                stopped.add(source)
                continue
            except (requests.RequestException, ValueError, AttributeError, KeyError, TypeError, OverflowError) as exc:
                failures.append(f"{source} {cf} stopped: {exc}")
                del streams[key]
                continue
            if item:
                found.setdefault(url, item)
                if len(found) == limit:
                    return list(found.values()), failures
    return list(found.values()), failures


def remax_key(row):
    """Only our own country-verified RE/MAX URLs have a stable listing key."""
    if islands.rb0(row) == PREFIX + "remax":
        match = RMC_URL.fullmatch(row.get("u") or "")
        if match and match[1] in RMC_COUNTRY and RMC_COUNTRY[match[1]] == row.get("cf"):
            return row["cf"], match[2]


def merge(rows, fresh, today):
    """Refresh owned URLs or renamed RE/MAX listings. Absence never implies removal."""
    held = {r.get("u"): r for r in rows}
    by_key = {key: r for r in rows if (key := remax_key(r))}
    added = updated = 0
    for incoming in fresh:
        item = dict(incoming, first_seen=today, last_seen=today)
        key = remax_key(item)
        # An occupied URL takes precedence so we cannot overwrite another source's row.
        old = held.get(item["u"]) or by_key.get(key)
        if old is None:
            held[item["u"]] = item
            if key:
                by_key[key] = item
            rows.append(item)
            added += 1
            continue
        if old.get("cf") != item["cf"] or islands.rb0(old) != item["rb"]:
            continue
        item["first_seen"] = old.get("first_seen") or today
        # Never backfill absent source fields (beds, plot, floor space, photos)
        # or carry over a previous property's scores after a type change.
        carry = ["code"]
        if old.get("tp") == item["tp"]:
            carry.extend(("price_drops", "total_drop_pct"))
            if (old.get("lat"), old.get("lon")) == (item["lat"], item["lon"]):
                carry.extend(VIEW_CARRY + ("v", "rb"))
                if (old.get("usd"), old.get("m2")) == (item["usd"], item["m2"]):
                    carry.append("r")
        item.update({k: old[k] for k in carry if k in old})
        carry_verified_view(item, old)
        if old != item:
            if old["u"] != item["u"]:
                del held[old["u"]]
                held[item["u"]] = old
            old.clear()
            old.update(item)
            updated += 1
    return added, updated


def upsert(path, fresh):
    if not fresh:
        return 0, 0
    with edit_listings(path, {r["cf"] for r in fresh}, create=True) as rows:
        return merge(rows, fresh, datetime.date.today().isoformat())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-minutes", type=float, default=45, help="total crawl time across both portals")
    ap.add_argument("--limit", type=int, help="maximum unique priced listings across all markets")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="inventory path or separate JSON array")
    ap.add_argument("--dry-run", action="store_true", help="read portals without writing inventory")
    args = ap.parse_args(argv)
    if not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit <= 0):
        ap.error("--max-minutes and --limit must be positive and finite")
    fetch = TimedFetcher(time.monotonic() + 60 * args.max_minutes)
    try:
        fresh, failures = crawl(fetch, SLUG, SOURCES, args.limit)
    finally:
        fetch.s.close()
    for failure in failures:
        print(failure, file=sys.stderr)
    print("Priced rows:", dict(Counter((r["cf"], r["source"]) for r in fresh)), "HTTP:", dict(fetch.stats))
    if not fresh:
        print("No usable listings, inventory unchanged", file=sys.stderr)
        return 1
    if not args.dry_run:
        added, updated = upsert(args.out, fresh)
        print(f"Added {added}, updated {updated}")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
