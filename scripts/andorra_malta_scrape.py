"""For-sale homes and land in Andorra and Malta from two public agency sites.

python scripts/andorra_malta_scrape.py --limit 15 --max-minutes 2 --dry-run
python scripts/andorra_malta_scrape.py --countries ad,mt --max-minutes 30

Andorra Sotheby's International Realty: sale index -> RealEstateListing JSON-LD,
locality and map coordinates in the detail HTML. Zanzi Homes: residential sale
cards report property size, which may include outdoor space. Use approximate
town centres, keeping Gozo separate from the main island. Skip unknown towns and POA ads.

--limit counts unique ads examined per country, including rejected ads. Alternate
index pages under one deadline. The shared Fetcher respects robots.txt, delays
and blocks. Partial upserts only: no absence, 404 or parse failure prunes a row.
"""
import argparse
import datetime
import math
import re
import time
from collections import Counter
from urllib.parse import urljoin

import requests

if __package__:
    from .listings_update import edit_listings
    from .pacific_tax_haven import Blocked, CARRY, Fetcher, PATH, blurb, for_sale, jsonld, to_usd
    from .view_fields import TOWN_PIN
else:
    from listings_update import edit_listings
    from pacific_tax_haven import Blocked, CARRY, Fetcher, PATH, blurb, for_sale, jsonld, to_usd
    from view_fields import TOWN_PIN

COUNTRIES = {"ad": "Andorra", "mt": "Malta"}
SOURCES = {"ad": "Andorra Sotheby's International Realty", "mt": "Zanzi Homes"}
RB = {"ad": "src:sothebys-ad", "mt": "src:zanzi-mt"}
INDEX = {"ad": "https://www.andorra-sothebysrealty.com/en/sale-properties",
         "mt": "https://www.zanzihomes.com/property-in-malta"}
LINK = {"ad": re.compile(r"https://www\.andorra-sothebysrealty\.com/en/[^/?#]+/(\d+)"),
        "mt": re.compile(r"https://www\.zanzihomes\.com/property-detail/(\d+)/[a-z0-9-]+")}
BOX = {"ad": (42.42, 42.66, 1.40, 1.80), "mt": (35.79, 36.10, 14.17, 14.59)}
PARISHES = {
    "Andorra la Vella": ("Santa Coloma", "La Margineda"),
    "Canillo": ("El Tarter", "El Forn", "Soldeu", "Incles", "Ransol", "Meritxell", "Prats", "Els Plans"),
    "Encamp": ("Pas de la Casa", "El Pas de la Casa", "Vila", "Les Bons"),
    "Escaldes-Engordany": ("Escaldes", "Les Escaldes", "Engordany", "Engolasters", "Els Vilars"),
    "La Massana": ("Anyós", "Arinsal", "Erts", "L'Aldosa de la Massana", "Pal", "Sispony", "Xixerella"),
    "Ordino": ("La Cortinada", "Arans", "Llorts", "El Serrat", "Ansalonga", "Sornàs", "Segudet"),
    "Sant Julià de Lòria": ("Aixirivall", "Auvinyà", "Bixessarri", "Fontaneda", "Juberri", "Nagol"),
}
PARISH = {town.casefold(): p for p, towns in PARISHES.items() for town in (p, *towns)}

# Zanzi's locality spellings. Never fall back to a country-wide or agency pin.
TOWNS = {
    "Attard": (35.89, 14.442), "Bahar ic-Caghaq": (35.937, 14.454), "Bahrija": (35.895, 14.349),
    "Balzan": (35.898, 14.453), "Bidnija": (35.927, 14.398), "Birgu": (35.888, 14.523),
    "Birkirkara": (35.896, 14.463), "Birguma": (35.918, 14.45), "Birzebbuga": (35.825, 14.528),
    "Bormla": (35.882, 14.522), "Bugibba": (35.951, 14.414), "Burmarrad": (35.936, 14.415),
    "Dingli": (35.861, 14.383), "Fgura": (35.871, 14.523), "Floriana": (35.894, 14.506),
    "Gharghur": (35.924, 14.454), "Ghaxaq": (35.848, 14.517), "Gudja": (35.849, 14.502),
    "Gwardamanga": (35.892, 14.489), "Gzira": (35.905, 14.495), "Hamrun": (35.885, 14.488),
    "Iklin": (35.904, 14.454), "Imtarfa": (35.887, 14.396), "Isla": (35.887, 14.516),
    "Kalkara": (35.889, 14.532), "Kappara": (35.907, 14.481), "Kirkop": (35.842, 14.485),
    "Lija": (35.901, 14.447), "Luqa": (35.858, 14.489), "Madliena": (35.932, 14.466),
    "Manikata": (35.94, 14.353), "Marsa": (35.88, 14.495), "Marsaskala": (35.862, 14.562),
    "Marsaxlokk": (35.842, 14.543), "Mdina": (35.886, 14.403), "Mellieha": (35.958, 14.362),
    "Mgarr": (35.92, 14.367), "Mosta": (35.91, 14.426), "Mqabba": (35.845, 14.466),
    "Mriehel": (35.889, 14.46), "Msida": (35.898, 14.489), "Naxxar": (35.914, 14.443),
    "Paceville": (35.923, 14.489), "Paola": (35.873, 14.507), "Pembroke": (35.927, 14.477),
    "Pieta": (35.894, 14.494), "Qawra": (35.952, 14.422), "Qormi": (35.877, 14.472),
    "Qrendi": (35.834, 14.458), "Rabat": (35.882, 14.399), "Safi": (35.833, 14.485),
    "San Gwann": (35.91, 14.477), "Santa Lucia": (35.861, 14.504), "Santa Venera": (35.89, 14.477),
    "Siggiewi": (35.855, 14.438), "Sliema": (35.912, 14.503), "St. Julians": (35.918, 14.49),
    "St. Paul's Bay": (35.948, 14.402), "Swatar": (35.898, 14.475), "Swieqi": (35.921, 14.48),
    "Ta' Xbiex": (35.9, 14.496), "Ta' l-ibragg": (35.923, 14.47), "Tarxien": (35.866, 14.512),
    "Tigne": (35.907, 14.513), "Valletta": (35.899, 14.514), "Wardija": (35.94, 14.386),
    "Xemxija": (35.948, 14.382), "Xghajra": (35.885, 14.548), "Zabbar": (35.874, 14.536),
    "Zebbug": (35.872, 14.441), "Zejtun": (35.855, 14.533), "Zurrieq": (35.831, 14.475),
    "Gozo - Fontana": (36.037, 14.236), "Gozo - Ghajnsielem": (36.026, 14.286),
    "Gozo - Gharb": (36.06, 14.207), "Gozo - Ghasri": (36.058, 14.227),
    "Gozo - Kercem": (36.041, 14.229), "Gozo - Marsalforn": (36.072, 14.259),
    "Gozo - Munxar": (36.03, 14.234), "Gozo - Nadur": (36.038, 14.295),
    "Gozo - Qala": (36.036, 14.31), "Gozo - Rabat (Victoria)": (36.044, 14.24),
    "Gozo - San Lawrenz": (36.055, 14.204), "Gozo - Sannat": (36.025, 14.244),
    "Gozo - Xaghra": (36.05, 14.264), "Gozo - Xewkija": (36.032, 14.258),
    "Gozo - Xlendi": (36.03, 14.216), "Gozo - Zebbug": (36.072, 14.235),
}

MT_TYPES = {label: tp for tp, labels in {
    "land": ("land", "plot", "field", "site", "agricultural land", "development land"),
    "house": ("house", "town house", "townhouse", "terraced house", "house of character", "bungalow",
              "farmhouse", "palazzino", "palazzo"),
    "villa": ("villa", "detached villa", "semi-detached villa"),
    "apartment": ("apartment", "penthouse", "duplex", "maisonette", "studio", "flat"),
}.items() for label in labels}
# First property noun wins: a plot with permission for a villa is still land.
AD_TYPE = re.compile(r"\b(?:(?P<land>plot|land|parcel)|(?P<villa>villa)|"
                     r"(?P<house>house|townhouse|chalet|home|borda)|"
                     r"(?P<apartment>apartment|flat|penthouse|studio|duplex|loft))s?\b", re.I)
EXCLUDE = re.compile(r"\b(?:reserved|under offer|sale agreed|let agreed|commercial|hotel|office|"
                     r"industrial|warehouse|premises|apartment building|shop|POA|POR|price on request)\b", re.I)


def text(node):
    return " ".join(node.stripped_strings) if node else ""


def listing(code, url, title, tp, town, region, point, eur, area, beds, image, desc=""):
    """Both agencies quote whole euros. Use the shared December EUR/USD rate."""
    if not tp or not town or not point or not isinstance(eur, (int, float)) or not 0 < eur < 500_000_000:
        return None
    usd = to_usd((eur, "EUR"))
    south, north, west, east = BOX[code]
    lat, lon = point
    if not (10_000 <= usd <= 500_000_000 and south <= lat <= north and west <= lon <= east):
        return None
    row = dict(cf=COUNTRIES[code], rg=region[:40], a=town[:40], tp=tp, t=tp, usd=usd, cur="EUR",
               lp=str(round(eur)), lat=round(lat, 5), lon=round(lon, 5), loc_approx=True,
               u=url, name=title[:140], desc=blurb(desc), perks=[], r=50, rb=RB[code], source=SOURCES[code],
               imgs=[image] if isinstance(image, str) and image.startswith("https://") else [],
               beds=beds if tp != "land" and type(beds) is int and 0 < beds < 50 else None)
    if code == "mt":
        row["loc_src"] = TOWN_PIN
    if isinstance(area, (int, float)) and 0 < area < (1e9 if tp == "land" else 1e5):
        size = round(area, 1)
        if tp == "land":
            row.update(m2=size, plot_m2=size, ac=round(area / 4046.86, 3))
        elif code == "mt":
            # Comparisons fall back to m2 when living_m2 is absent.
            row["property_m2"] = size
        else:
            row.update(m2=size, living_m2=size)
    elif tp == "land":
        return None
    return row


def andorra(soup, url, price):
    """Use only this listing's offer, never the agent address or related ads."""
    ad = jsonld(soup, "RealEstateListing")
    if ad.get("url") != url or str(ad.get("identifier")) != url.rsplit("/", 1)[-1]:
        raise ValueError("missing or mismatched RealEstateListing")
    title, offer = ad["name"], ad["offers"]
    location, _, label = text(soup.select_one(".descri-text h1 + p")).partition("|")
    if (ad["address"].get("addressCountry") != "AD" or not location.startswith("Andorra - ")
            or offer.get("priceCurrency") != "EUR" or offer.get("availability") != "https://schema.org/InStock"
            or offer.get("price") != price or not for_sale(status=[title, label])
            or EXCLUDE.search(title) or EXCLUDE.search(label)):
        return None
    locality = location.removeprefix("Andorra - ").strip()
    town = re.sub(r"^(.+) \((El|La|Els|Les)\)$", r"\2 \1", locality)
    kind = AD_TYPE.search(label) or AD_TYPE.search(title)
    if not kind:
        return None
    # The server renders the map's JSON props in an escaped inline script.
    pins = set()
    for script in soup.find_all("script", src=False):
        body = (script.string or "").replace(r'\"', '"')
        pins.update(re.findall(r'\{\s*"lat":\s*(-?\d+(?:\.\d+)?),\s*"lng":\s*(-?\d+(?:\.\d+)?)\s*\}', body))
    if len(pins) != 1:
        return None
    point = tuple(map(float, pins.pop()))
    size = ad.get("floorSize") or {}
    area = size.get("value") if size.get("unitCode") == "MTK" else None
    return listing("ad", url, title, kind.lastgroup, town, PARISH.get(town.casefold(), town), point,
                   price, area, ad.get("numberOfRooms"), ad.get("image"), ad.get("description"))


def andorra_card(card, url, fetch):
    # Reserved ads can still say InStock with a €1 placeholder in JSON-LD.
    ask = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)\s*€", text(card.select_one(".list-item__price")))
    if not ask:
        return None
    detail = fetch.get(url)
    return andorra(detail, url, int(ask[1].replace(".", ""))) if detail else None


def malta(card, url):
    label = text(card.select_one(".apart-name"))
    town = text(card.select_one(".info .city"))
    price = re.fullmatch(r"€\s*(\d{1,3}(?:,\d{3})+|\d+)", text(card.select_one(".info .price")))
    if not price or not for_sale(status=[text(card)]) or EXCLUDE.search(text(card)):
        return None
    size = re.fullmatch(r"((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*sqm", text(card.select_one(".hide-info-prop span")), re.I)
    beds = re.search(r"\b(\d+)\s+Bedrooms?\b", text(card.select_one(".flat-info")), re.I)
    image = card.select_one(".img-holder img[data-original]")
    # Keep the locality as the comparison region. Distinguish identically named towns on Gozo.
    return listing("mt", url, f"{label} in {town}", MT_TYPES.get(label.lower()), town, town, TOWNS.get(town),
                   int(price[1].replace(",", "")), float(size[1].replace(",", "")) if size else None,
                   int(beds[1]) if beds else None, image["data-original"] if image else None)


def page_url(code, page):
    return INDEX[code] if page == 1 else f"{INDEX[code]}?page={page}"


def parse_index(code, page, soup):
    if soup is None:
        raise ValueError("missing index")
    if code == "ad":
        canonical = soup.select_one('link[rel="canonical"]')
        if not canonical or canonical.get("href") != INDEX[code]:
            raise ValueError("unexpected sale index")
        cards, selector = soup.select(".list-item"), ".list-item__title a[href]"
    else:
        if "for sale in malta" not in text(soup.h1).lower():
            raise ValueError("unexpected sale index")
        cards, selector = soup.select(".properties-item"), ".info .city[href]"
    ads = {}
    for card in cards:
        link = card.select_one(selector)
        if not link:
            continue
        url = urljoin(INDEX[code], link["href"])
        match = LINK[code].fullmatch(url)
        if match:
            ads.setdefault(match[1], (url, card))
    if not ads:
        raise ValueError("no listing links")
    more = any(urljoin(INDEX[code], a["href"]) == page_url(code, page + 1) for a in soup.select("a[href]"))
    return ads, more


def crawl(codes, limit, fetch):
    pages = dict.fromkeys(codes, 1)
    seen = {code: set() for code in codes}
    found, errors = [], Counter()
    while pages:
        for code, page in list(pages.items()):
            try:
                ads, more = parse_index(code, page, fetch.get(page_url(code, page)))
                if not ads.keys() - seen[code]:
                    raise ValueError("repeated page")
                before = len(found)
                for ref, (url, card) in ads.items():
                    if ref in seen[code]:
                        continue
                    seen[code].add(ref)
                    try:
                        row = andorra_card(card, url, fetch) if code == "ad" else malta(card, url)
                    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, requests.RequestException) as exc:
                        errors[code] += 1
                        print(f"{url}: {exc}", flush=True)
                        row = None
                    if row:
                        found.append(row)
                    if len(seen[code]) == limit:
                        more = False
                        break
                print(f"{code} page {page}: {len(found) - before} kept, {len(seen[code])} examined so far", flush=True)
                if more:
                    pages[code] += 1
                else:
                    del pages[code]
            except (Blocked, requests.RequestException, ValueError) as exc:
                if isinstance(exc, Blocked) and str(exc) == "crawl budget exhausted":
                    print("Crawl deadline reached")
                    return found, errors
                errors[code] += 1
                print(f"{code} page {page} stopped: {exc}", flush=True)
                del pages[code]
    return found, errors


def ad_key(row):
    url = row.get("u") or ""
    for code, pattern in LINK.items():
        match = pattern.fullmatch(url)
        if match:
            return code, match[1]
    return None


def merge(rows, fresh, today=None):
    """Update only our own source IDs. Never remove absent rows, even on a full run."""
    today = today or datetime.date.today().isoformat()
    held = {ad_key(r): r for r in rows}
    added = updated = 0
    for row in fresh:
        key = ad_key(row)
        if not key or row.get("cf") != COUNTRIES[key[0]] or row.get("rb") != RB[key[0]]:
            continue
        old = held.get(key)
        item = dict(row, last_seen=today)
        if old is None:
            item["first_seen"] = today
            rows.append(item)
            held[key] = item
            added += 1
            continue
        if old.get("cf") != row["cf"] or (old.get("rb") or "").split("+")[0] != row["rb"]:
            continue
        item["first_seen"] = old.get("first_seen") or today
        moved = (old.get("lat"), old.get("lon")) != (row["lat"], row["lon"])
        changed_type = old.get("tp") != row["tp"]
        skip = {"loc_src"}
        if changed_type or row["tp"] == "land":
            skip.update(("beds", "living_m2", "property_m2"))
        # Earlier Zanzi imports used Property Size as living area, even for the same home.
        if changed_type or (key[0] == "mt" and row["tp"] != "land"):
            skip.update(("living_m2", "m2", "plot_m2", "ac", "area_est", "upm"))
        elif old.get("usd") != row["usd"] or ("m2" in row and old.get("m2") != row["m2"]):
            skip.add("upm")
        for k, v in old.items():
            if k in skip or (moved and k in CARRY):
                continue
            if k in ("r", "rb", "perks") or (k in ("imgs", "beds", "desc") and not item.get(k)):
                item[k] = v
            elif k not in item:
                item[k] = v
        if old != item:
            old.clear()
            old.update(item)
            updated += 1
    return added, updated


def upsert(path, fresh):
    with edit_listings(path, sorted({r["cf"] for r in fresh}), create=True) as rows:
        return merge(rows, fresh)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--countries", default="ad,mt", help="comma-separated codes or names")
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--limit", type=int, help="maximum unique ads examined per country")
    ap.add_argument("--dry-run", action="store_true", help="print without merging")
    ap.add_argument("--out", default=PATH, help="listings.json of a shard store or a plain JSON array")
    args = ap.parse_args(argv)
    aliases = {v.lower(): k for k, v in COUNTRIES.items()}
    codes = list(dict.fromkeys(aliases.get(k.strip(), k.strip()) for k in args.countries.lower().split(",")))
    if set(codes) - COUNTRIES.keys():
        ap.error("choose ad (Andorra) and/or mt (Malta)")
    if not 0 < args.max_minutes * 60 < math.inf or (args.limit is not None and args.limit < 1):
        ap.error("budgets must be positive and finite")
    fetch = Fetcher()
    fetch.deadline = time.monotonic() + args.max_minutes * 60
    fresh, errors = crawl(codes, args.limit, fetch)
    print("HTTP statuses:", dict(fetch.stats), "errors:", dict(errors))
    for code in codes:
        group = [r for r in fresh if r["cf"] == COUNTRIES[code]]
        print(COUNTRIES[code], len(group), dict(Counter(r["tp"] for r in group)))
        for r in group[:2]:
            print(r["rg"], r["a"], r["usd"], "USD", r["u"])
    if fresh and not args.dry_run:
        print("added, updated:", upsert(args.out, fresh))
    return int(bool(errors) or not fresh)


if __name__ == "__main__":
    raise SystemExit(main())
