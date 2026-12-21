"""SuperCasas.com for-sale ads (Dominican Republic land, fincas, villas, houses, apartments).

python scripts/dominican_republic_scrape.py --max-minutes 30 --limit 500 --dry-run
python scripts/dominican_republic_scrape.py --types land,farm,villa --max-minutes 60

SuperCasas is the country's largest portal. Its search pages (/buscar/) are closed
to robots, so ads are listed from the open sitemap (m.supercasas.com/sitemap.xml,
about 23k ads) and read one detail page each: canonical URL (venta / alquiler),
sale price in US$ or RD$, location "city > sector", building and plot area,
bedrooms and photos. Ads carry no coordinates, so every row gets an approximate
town pin from Nominatim (town_geocode's cache and per-run lookup budget);
an ad that cannot be pinned is left for a later run.

Work order: the chosen types in --types order; within a type, ads not in the
shard yet (newest first), then known ads not refreshed for --refresh-days
(oldest first). Rentals, removed and unusable ads are remembered for SKIP_DAYS
in a local, gitignored skip list so later runs do not spend requests on them.

Limit is the total across types (default unlimited). All runs are partial
upserts of the Dominican Republic shard only: no pruning, ranking or scheduling.
"""
import argparse
import datetime
import html
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path

import requests

if __package__:
    from . import shards
    from .scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, Disallowed, PATH, ROOT, sitemap
    from .tax_havens_global_scrape import TimedFetcher
    from .town_geocode import Geocoder
    from .view_fields import TOWN_PIN
else:
    import shards
    from scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, Disallowed, PATH, ROOT, sitemap
    from tax_havens_global_scrape import TimedFetcher
    from town_geocode import Geocoder
    from view_fields import TOWN_PIN

SITE = "https://www.supercasas.com"
SITEMAP = "https://m.supercasas.com/sitemap.xml"
CF = "Dominican Republic"
SRC = "src:supercasas-do"
SKIP_PATH = os.path.join(ROOT, "data", "supercasas_do_skip.json")
SKIP_DAYS, REFRESH_DAYS = 30, 7
# Search type -> (sitemap slug prefixes, tp, t). Offices, shops, warehouses and buildings are skipped.
TYPES = {"land": (("solares", "terreno"), "land", "land"), "farm": (("fincas",), "land", "farm"),
         "villa": (("villas",), "villa", "villa"), "house": (("casas",), "house", "house"),
         "townhouse": (("townhouse",), "house", "townhouse"),
         "penthouse": (("penthouse",), "apartment", "penthouse"),
         "apartment": (("apartamentos", "aparta-estudio"), "apartment", "apartment")}
PREFIX = {p: kind for kind, (prefixes, _, _) in TYPES.items() for p in prefixes}
# Rough USD per unit, mid-December 2026. Ads price in US$ or RD$; a few in euros.
FX = {"USD": 1.0, "DOP": 1 / 63.5, "EUR": 1.08}
CURRENCY = {"US$": "USD", "RD$": "DOP", "€": "EUR", "EUR": "EUR"}
MIN_USD = 10_000
PER_M2_BELOW = 1_000   # a land ask under this (USD) is a price per m2
# SuperCasas city labels Nominatim does not know -> the name it does
CITY_ALIAS = {"santo domingo centro": "Santo Domingo"}
MAX_PHOTOS = 6

AD = re.compile(r"https://m\.supercasas\.com/((aparta-estudio|[a-z]+)-[a-z0-9-]+)/(\d+)/")
CANONICAL = re.compile(r'<link rel="canonical" href="([^"]+)"')
CANONICAL_AD = re.compile(re.escape(SITE) + r"/((aparta-estudio|[a-z]+)-(venta-y-alquiler|venta|alquiler)-[a-z0-9-]+)/(\d+)/")
STORED = re.compile(re.escape(SITE) + r"/[a-z0-9-]+/(\d+)/")
NUMBER = re.compile(r"<b>#(\d+)</b>")
TITLE = re.compile(r'<div id="detail-ad-header">\s*<h2>(.*?)</h2>', re.S)
SALE = re.compile(r"<div><span>Venta:</span>\s*([^<]+?)\s*</div>")
MONEY = re.compile(r"(US\$|RD\$|€|EUR)\s*([\d,]+(?:\.\d+)?)")
LOCATION = re.compile(r"Localizaci(?:&oacute;|ó)n:</label></td>\s*<td[^>]*>(.*?)</td>", re.S)
AREA = r"{}:</label></td>\s*<td>\s*([\d,]+(?:\.\d+)?)\s*Mt2"
BUILT = re.compile(AREA.format("Construcci(?:&oacute;|ó)n"))
PLOT = re.compile(AREA.format("Terreno"))
BEDS = re.compile(r"<span>(\d+) habitaci")
PHOTO = re.compile(r"https://img\.supercasas\.com/AdsPhotos/(?:1024x768|800x600)/\d+/\d+\.jpg")
NOTES = re.compile(r"<h3>Observaciones:</h3>\s*<p>(.*?)</p>", re.S)


def ad_url(path, ad_id):
    return f"{SITE}/{path}/{ad_id}/"


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def number(s):
    return float(s.replace(",", ""))


def to_usd(amount, cur):
    return round(float(amount) * FX[cur])


def ads(data):
    """Sitemap -> [(kind, id, detail URL)] for the ad types we keep, one entry per id."""
    out = {}
    for loc, _ in sitemap(data):
        m = AD.fullmatch(loc)
        kind = m and PREFIX.get(m[2])
        if kind:
            out.setdefault(int(m[3]), (kind, int(m[3]), ad_url(m[1], m[3])))
    return list(out.values())


def plan(found, kinds, known, skip, today, refresh_days=REFRESH_DAYS):
    """Order the sitemap ads to fetch: per type, new ads newest first, then stale known ads oldest first."""
    day = datetime.date.fromisoformat(today)
    def recent(date, days):
        try:
            return (day - datetime.date.fromisoformat(date)).days < days
        except (TypeError, ValueError):
            return False
    queue = []
    for kind in kinds:
        mine = [a for a in found if a[0] == kind and not recent((skip.get(str(a[1])) or {}).get("date"), SKIP_DAYS)]
        new = sorted((a for a in mine if a[1] not in known), key=lambda a: -a[1])
        stale = [a for a in mine if a[1] in known and not recent(known[a[1]], refresh_days)]
        queue += new + sorted(stale, key=lambda a: (known[a[1]] or "", a[1]))
    return queue


def parse(body, ad_id):
    """Detail page -> raw ad fields, or None for an ad that is not for sale. Raises ValueError on a bad page."""
    canonical = CANONICAL.search(body)
    m = canonical and CANONICAL_AD.fullmatch(html.unescape(canonical[1]))
    if not m or int(m[4]) != ad_id or ad_id not in {int(n) for n in NUMBER.findall(body)}:
        raise ValueError("unexpected detail page")
    if m[3] == "alquiler":
        return None
    sale = SALE.search(body)
    if not sale:
        return None   # "venta y alquiler" with only a rent price
    money = MONEY.fullmatch(sale[1].strip())
    if not money:
        raise ValueError(f"unreadable price {sale[1]!r}")
    location = LOCATION.search(body)
    if not location:
        raise ValueError("no location")
    city, _, sector = (part.strip() for part in text(location[1]).partition(">"))
    built, plot, beds = BUILT.search(body), PLOT.search(body), BEDS.search(body)
    title, notes = TITLE.search(body), NOTES.search(body)
    return dict(u=html.unescape(canonical[1]), prefix=m[2], cur=CURRENCY[money[1]], amount=number(money[2]),
                city=city, sector=sector, built=number(built[1]) if built else 0.0,
                plot=number(plot[1]) if plot else 0.0, beds=int(beds[1]) if beds else None,
                name=text(title[1]) if title else "", desc=text(notes[1])[:600] if notes else "",
                imgs=list(dict.fromkeys(PHOTO.findall(body)))[:MAX_PHOTOS])


def row(kind, ad):
    """Raw ad -> listing row without coordinates, or None when it is unusable."""
    _, tp, t = TYPES[kind]
    if PREFIX.get(ad["prefix"]) != kind or not 0 < ad["amount"] < math.inf:
        return None
    built = ad["built"] if 0 < ad["built"] < math.inf else None
    plot = ad["plot"] if 0 < ad["plot"] < math.inf else None
    lp = str(round(ad["amount"]))
    if tp == "land":
        # Many land ads put the plot size in the building field; land without any size is no use for comps.
        plot = plot or built
        if not plot:
            return None
        if to_usd(ad["amount"], ad["cur"]) < PER_M2_BELOW:
            lp = f"{ad['amount']:g}/m2"   # asked per square metre ("US$ 85" for 26,500 m2)
            ad = dict(ad, amount=ad["amount"] * plot)
    usd = to_usd(ad["amount"], ad["cur"])
    m2 = plot if tp == "land" else built or plot
    if not MIN_USD <= usd < math.inf or not ad["city"]:
        return None
    result = dict(cf=CF, rg=ad["city"].split(",")[0].strip()[:40], a=(ad["sector"] or ad["city"])[:40],
                  tp=tp, t=t, beds=ad["beds"] if tp != "land" else None, usd=usd, cur=ad["cur"],
                  lp=lp, u=ad["u"], name=ad["name"][:140], desc=ad["desc"],
                  imgs=ad["imgs"], perks=[], r=50, rb=SRC, source="SuperCasas", m2=round(m2, 1) if m2 else None)
    if plot:
        result.update(plot_m2=round(plot, 1), ac=round(plot / 4046.86, 3))
    if built and tp != "land":
        result["living_m2"] = round(built, 1)
    return result


def queries(city, sector):
    """Nominatim queries, most precise first: 'sector, city part', then the first city part on its own.
    SuperCasas cities can be lists ('Bávaro, Punta Cana y la Altagracía'); the last part is often a province."""
    parts = [p.strip() for p in re.split(r",|\sy\s", city) if p.strip()]
    parts = [CITY_ALIAS.get(p.lower(), p) for p in parts]
    out = [f"{sector}, {p}" for p in parts[:2]] if sector and sector != city else []
    return list(dict.fromkeys(q + ", Dominican Republic" for q in out + parts[:1]))


def locate(geo, item, city):
    """Set an approximate town pin on a row from the ad's full city label. -> True when pinned."""
    if geo is None:
        return False
    sector = item["a"] if item["a"] != city[:40] else ""
    for query in queries(city, sector):
        hit = geo.lookup(query, CF)
        if hit:
            item.update(lat=round(hit[0], 5), lon=round(hit[1], 5), loc_approx=True, loc_src=TOWN_PIN)
            return True
    return False


def crawl(queue, limit, fetch, geo, today, deadline=None):
    """Fetch detail pages in queue order. Returns {url: row}, {id: skip entry}, failed URLs and whether blocked."""
    found, skipped, failures, unpinned, fetched, blocked = {}, {}, [], 0, 0, False
    for kind, ad_id, url in queue:
        if limit is not None and len(found) >= limit:
            break
        try:
            with interrupt_at(deadline):
                data = fetch.get_bytes(url)
            if data is None:
                skipped[str(ad_id)] = dict(why="gone", date=today)
                continue
            ad = parse(data.decode("utf-8", "replace"), ad_id)
            if ad:
                ad["u"] = url   # the sitemap form: unlike the canonical, it survives a venta -> venta y alquiler edit
        except (TimeoutError, BudgetExpired):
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
            blocked = True
            print(f"{url} stopped: {exc}")
            break   # the host blocks every later request, too
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            failures.append(url)
            print(f"{url} stopped: {exc}")
            continue
        fetched += 1
        item = row(kind, ad) if ad else None
        if item is None:
            skipped[str(ad_id)] = dict(why="not for sale" if ad is None else "unusable", date=today)
        else:
            try:
                with interrupt_at(deadline):
                    pinned = locate(geo, item, ad["city"])
            except BudgetExpired:
                print("Crawl deadline reached during geocoding")
                break
            if pinned:
                item["last_seen"] = today
                found[item["u"]] = item
            else:
                unpinned += 1
        if fetched % 25 == 0:
            print(f"{fetched} ads read, {len(found)} rows, {len(skipped)} skipped, {unpinned} unpinned", flush=True)
    print(f"{fetched} ads read, {len(found)} rows, {len(skipped)} skipped, {unpinned} unpinned, "
          f"{len(failures)} failed")
    return found, skipped, failures, blocked


def merge(rows, fresh, today=None):
    """Upsert SuperCasas rows into the Dominican Republic rows in place. Returns (added, updated)."""
    today = today or datetime.date.today().isoformat()
    def ad_key(r):   # an ad keeps its id when its sector (and so its URL slug) is edited
        m = STORED.fullmatch(r.get("u") or "")
        return m[1] if m else r.get("u")
    index = {ad_key(r): r for r in rows}
    added = updated = 0
    for incoming in fresh:
        item = incoming.copy()
        old = index.get(ad_key(item))
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            index[ad_key(item)] = item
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


def known_ads(path):
    """{ad id: last_seen} for this source's rows in the Dominican Republic shard. Read only, no lock held after."""
    path = Path(path)
    store = shards.store_for(path)
    if store is not None:
        with store.locked():
            rows = store.load({CF}) if store.source() is not None else []
    else:
        rows = shards.read_json(path, default=[])
    out = {}
    for r in rows:
        m = STORED.fullmatch(r.get("u") or "")
        if m and r.get("cf") == CF and (r.get("rb") or "").split("+")[0] == SRC:
            out[int(m[1])] = r.get("last_seen")
    return out


def load_skip(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_skip(path, skip, today):
    """Write the skip list, dropping entries older than SKIP_DAYS."""
    day = datetime.date.fromisoformat(today)
    def fresh(entry):
        try:
            return (day - datetime.date.fromisoformat(entry["date"])).days < SKIP_DAYS
        except (KeyError, TypeError, ValueError):
            return False
    keep = {k: v for k, v in skip.items() if fresh(v)}
    parent = Path(path).parent
    if not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(keep, f, indent=0, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def upsert(path, fresh):
    """Lock, load only the Dominican Republic shard, merge, enrich distances and save it back."""
    with edit_listings(path, [CF], create=True) as rows:
        return merge(rows, fresh)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated, in priority order: " + ", ".join(TYPES))
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum rows across all types")
    ap.add_argument("--geocode-lookups", type=int, default=300, help="uncached Nominatim lookups per run")
    ap.add_argument("--refresh-days", type=int, default=REFRESH_DAYS, help="re-read known ads older than this")
    ap.add_argument("--dry-run", action="store_true", help="crawl and print, write nothing (the geocode cache excepted)")
    ap.add_argument("--out", type=Path, default=Path(PATH), help="listings path (a shard store's listings.json or a JSON array)")
    ap.add_argument("--skip-file", default=SKIP_PATH, help="local list of rentals and unusable ads")
    args = ap.parse_args()
    kinds = list(dict.fromkeys(k.strip() for k in args.types.lower().split(",") if k.strip()))
    if not kinds or set(kinds) - TYPES.keys():
        ap.error("choose from " + ", ".join(TYPES))
    if (not 0 < args.max_minutes < math.inf or (args.limit is not None and args.limit < 1)
            or args.geocode_lookups < 0 or args.refresh_days < 0):
        ap.error("bounds must be positive and finite")
    with run_budget(args.max_minutes, reserve=2 if args.dry_run else 20) as (_, deadline):
        return run(args, kinds, deadline)


def run(args, kinds, deadline):
    today = datetime.date.today().isoformat()
    fetch = TimedFetcher(deadline)
    geo = Geocoder(lookups=args.geocode_lookups, deadline=deadline, clock=time.monotonic, log=print)
    try:
        with interrupt_at(deadline):
            listed = ads(fetch.get_bytes(SITEMAP))
    except BudgetExpired:
        print(f"{SITEMAP} stopped: crawl deadline reached")
        return 1
    except (TimeoutError, Blocked, requests.RequestException, ValueError) as exc:
        print(f"{SITEMAP} stopped: {exc}")
        return 1
    skip = load_skip(args.skip_file)
    queue = plan(listed, kinds, known_ads(args.out), skip, today, args.refresh_days)
    print(f"{len(listed)} ads in the sitemap, {len(queue)} to read")
    try:
        found, skipped, failures, blocked = crawl(queue, args.limit, fetch, geo, today, deadline)
    finally:
        geo.save()
    print("HTTP statuses:", dict(fetch.stats), f"geocode requests: {geo.requests}")
    for item in list(found.values())[:3]:
        print(json.dumps({k: item.get(k) for k in ("tp", "rg", "a", "usd", "m2", "lat", "lon", "u")}, ensure_ascii=False))
    if not args.dry_run:
        save_skip(args.skip_file, {**skip, **skipped}, today)
        with publication(shards.store_for(args.out)):
            if found:
                print("added, updated:", upsert(args.out, list(found.values())))
    # A short run may see only rentals, removed ads or towns awaiting a pin.
    # Keep a real block or an unsuccessful crawl with detail errors visible.
    return int(blocked or (bool(failures) and not found))


if __name__ == "__main__":
    raise SystemExit(main())
