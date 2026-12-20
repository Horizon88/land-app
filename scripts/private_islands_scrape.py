"""Whole private islands offered for sale. Run with --dry-run to report without writing.

python scripts/private_islands_scrape.py --dry-run --limit 30
Use --country Maldives to restrict detail requests to a country. Without a limit,
visit every discovered sale detail. Missing pages never prune inventory.
An explicit block stops the affected source for this run. No proxies or browsers.
"""
import argparse
from collections import Counter
from datetime import date
import re
import sys
import unicodedata
from urllib.parse import unquote, urljoin, urlsplit

import requests

if __package__:
    from .country_stats import FX_USD
    from . import pacific_tax_haven as pacific, shards
else:
    from country_stats import FX_USD
    import pacific_tax_haven as pacific
    import shards

PIO = "https://www.privateislandsonline.com"
VLADI = "https://www.vladi-private-islands.de"
SALE = VLADI + "/en/islands-for-sale/"
ALL = SALE + "list-of-all-islands"
DETAIL = SALE + "for-sale/"
SOURCES = {PIO: "Private Islands Online", VLADI: "Vladi Private Islands"}
REGIONS = {"asia-middle-east", "south-pacific", "united-states", "canada", "central-america",
           "caribbean", "south-america", "europe", "africa"}


class Fetcher(pacific.Fetcher):
    """Reuse per-host delays, manual redirects and stop-on-block handling."""

    def __init__(self):
        super().__init__()
        self.s.trust_env = False  # ignore proxy environment variables

    def _get(self, url, host):
        p = urlsplit(url)
        # Check every hop. robotparser treats '*' literally and a leading Allow: /
        # masks narrower disallows. No listing or regional page needs parameters.
        path = unquote(p.path)
        if (f"{p.scheme}://{host}" not in SOURCES or p.query or "cHash" in path
                or path.startswith(("/typo3/", "/typo3conf/"))):
            raise pacific.Disallowed(f"out of scope: {url}")
        if url.rstrip("/") == PIO:  # removed PIO listings redirect to the 1.6 MB homepage
            return None
        rp, _ = self._robots(url)
        for entry in rp.entries + ([rp.default_entry] if rp.default_entry else []):
            if entry.applies_to(pacific.UA):
                for rule in entry.rulelines:
                    pattern = re.escape(unquote(rule.path)).replace(r"\*", ".*")
                    if pattern.endswith(r"\$"):
                        pattern = pattern[:-2] + "$"
                    if not rule.allowance and re.match(pattern, path):
                        raise pacific.Disallowed(f"robots.txt disallows {url}")
                break
        return super()._get(url, host)


def parts(url):
    if url.startswith(DETAIL):
        return url[len(DETAIL):].strip("/").split("/")
    return urlsplit(url).path.strip("/").split("/")


def listing(url):
    p = urlsplit(url)
    if p.query or p.fragment or "cHash" in url:
        return False
    path = parts(url)
    if url.startswith(DETAIL):
        return len(path) == 3
    return url.startswith(PIO + "/") and path[0] in REGIONS and len(path) in (3, 4)


def discover(origin, fetch):
    if origin == PIO:
        for url, _ in pacific.sitemap(fetch.get_bytes(PIO + "/sitemap.xml")):
            if listing(url):
                yield url
        return
    pages = [ALL]
    for page in pages:
        soup = fetch.get(page)
        if not soup:
            continue
        for link in soup.select("a[href]"):
            url = urljoin(page, link["href"]).rstrip("/")
            if listing(url) and url.startswith(DETAIL):
                yield url
            elif page == ALL and url.startswith(SALE) and url not in pages:
                if re.fullmatch(r"[a-z-]+(?:/central)?", url[len(SALE):]):
                    pages.append(url)


COUNTRIES = {
    "srilanka": "Sri Lanka", "united-arab-emirates": "UAE", "scotland": "United Kingdom",
    "frenchpolynesia": "French Polynesia", "newzealand": "New Zealand",
    "turksandcaicos": "Turks and Caicos", "usvirginislands": "US Virgin Islands",
    "st-vincent-and-the-grenadines": "Saint Vincent and the Grenadines",
    "tobago": "Trinidad and Tobago", "falklands": "Falkland Islands",
}
FX = {**FX_USD, **pacific.FX}
NUMBER = r"\d+(?:[ ,.']\d{3})*(?:[.,]\d{1,2})?"
AREA = re.compile(rf"({NUMBER})\s*(acres?|ha|hectares?|m²|sq\.?\s*m|m2)\b", re.I)
INACTIVE = re.compile(r"\b(sold|off[ -](?:the[ -])?market|historical[ -]vault|for rent|rental|withdrawn)\b", re.I)
PART = re.compile(r"\b(parcels?|peninsula|chalet|apartments?|lots?|propert(?:y|ies)|villa|vineyard)\b", re.I)
ISLAND = re.compile(r"\b(islands?|isle|caye?s?|keys?|isla|isola|ilha|motu)\b", re.I)


def whole_island(name, desc):
    """Vladi mixes islands with mainland estates, villas and individual building lots."""
    if PART.search(name) or re.match(r"Islands in the ", name, re.I):
        return False
    if re.search(r"\b(this parcel|peninsula of|island-like|coastal freehold [\d.]+ acre site)\b", desc, re.I):
        return False
    return bool(ISLAND.search(name) or re.search(
        r"\b(private island|own island|island for sale|entire island|whole island)\b", desc, re.I))


def country(url):
    region, place = parts(url)[:2]
    if region in ("usa", "united-states"):
        return "USA"
    if region.startswith("canada"):
        return "Canada"
    return COUNTRIES.get(place, place.replace("-", " ").title())


def text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def number(raw):
    raw = re.sub(r"[ ']", "", raw)
    if re.search(r"[.,]\d{1,2}$", raw):
        raw, decimals = re.split(r"[.,](?=\d{1,2}$)", raw)
        return float(re.sub("[.,]", "", raw) + "." + decimals)
    return float(re.sub("[.,]", "", raw))


def price(raw):
    raw = " ".join(raw.upper().split()).replace("€", "EUR ").replace("US$", "USD ")
    match = re.search(rf"\b([A-Z]{{3}})\s*\$?\s*({NUMBER})", raw)
    if not match or re.search(r"\b(?:POA|ON REQUEST|UPON REQUEST)\b", raw):
        return None, None, None
    cur, amount = match[1], number(match[2])
    if not amount:
        return None, None, None
    return cur, str(round(amount)), round(amount * FX[cur]) if cur in FX else None


def acreage(size):
    # A package may explicitly total multiple islands ("5.31 acres + 1.24 acres").
    if "+" in size:
        pieces = [acreage(piece) for piece in size.split("+")]
        if all(pieces):
            return round(sum(pieces), 4)
    match = AREA.search(size)
    if not match:
        return None
    value, unit = number(match[1]), match[2].lower()
    if unit.startswith("acre"):
        return value
    return round(value * (10000 if unit.startswith("h") else 1) / 4046.86, 4)


def photos(soup, url, selector):
    images = []
    for img in soup.select(selector):
        src = img.get("data-src") or img.get("src")
        if src and urlsplit(urljoin(url, src)).scheme in ("http", "https"):
            images.append(urljoin(url, src))
    meta = soup.select_one('meta[property="og:image"][content]')
    if not images and meta:
        images.append(urljoin(url, meta["content"]))
    return list(dict.fromkeys(images))[:6]


def parse(soup, url):
    if not listing(url) or not soup:
        return None
    title = text(soup.title)
    if "islands for sale worldwide" in title.lower() or INACTIVE.search(title):
        return None
    if url.startswith(PIO):
        origin = PIO
        name = text(soup.select_one("h1.hero-title"))
        box = soup.select_one(".infobox")
        if not box:
            return None
        status = text(box.select_one(".infobox-feature-status_status b:last-child"))
        kind = text(box.select_one(".infobox-features_feature.island"))
        if status.lower() not in ("available", "under contract") or (kind and kind.lower() != "private island"):
            return None
        size = text(box.select_one(".infobox-feature-status_feature")).replace("Acreage:", "") + " acres"
        select = box.select_one("[data-listing-currency]")
        currency = select["data-listing-currency"] if select else text(box.select_one("option[selected]"))
        ask = currency + " " + text(box.select_one(".infobox_price"))
        features = text(box.select_one(".infobox-features"))
        if not kind and "private island" not in features.lower():
            return None
        location = [text(a) for a in soup.select(".hero-location--list a", limit=2)]
        region = location[-1] if location else ""
        area = location[0] if location else ""
        desc = text(soup.select_one(".island-details-description")) or text(box.select_one(".infobox-description"))
        gallery = ".island-details-hero img, .island-details-gallery img"
    else:
        origin = VLADI
        name = text(soup.select_one(".singlehead h1"))
        facts = {}
        for li in soup.select(".islandfacts > li"):
            label = text(li.select_one(".label")).rstrip(":").lower()
            facts[label] = text(li.select_one(".selected") or li.select_one(".value"))
        if not facts:
            return None
        size, ask = facts.get("size", ""), facts.get("price", "")
        status = " ".join([facts.get("status", ""), ask, text(soup.select_one(".singlehead .status"))])
        if INACTIVE.search(status):
            return None
        # Vladi normally gives no separate status for its active sale inventory.
        status = "Under Contract" if re.search("under contract|sale pending", status, re.I) else "Available"
        features = " ".join(facts.values())
        region, area = facts.get("region", ""), facts.get("location", "")
        desc = " ".join(text(p) for p in soup.select(".islanddetails h1, .islanddetails p")).strip()
        if not whole_island(name, desc):
            return None
        gallery = ".gallery-slider img"
    if not name or INACTIVE.search(name):
        return None
    tenure = re.search(r"\b(freehold|leasehold)\b", features + " " + desc, re.I)
    development = re.search(r"\b(partially developed|non[ -]developed|undeveloped|developed|resort / business)\b",
                            features if origin == PIO else features + " " + desc, re.I)
    cur, lp, usd = price(ask)
    if cur and usd is None and origin == VLADI:
        # Use the portal's own USD quote for currencies outside the repo tables.
        for quote in soup.select(".islandfacts .calculator li"):
            if text(quote).startswith("USD "):
                usd = price(text(quote))[2]
                break
    ac = acreage(size)
    m2 = round(ac * 4046.86, 1) if ac else None
    return dict(cf=country(url), rg=region, a=area, name=name, u=url, source=SOURCES[origin],
                tp="land", t="land", beds=None, ac=ac, m2=m2, plot_m2=m2, lat=None, lon=None,
                cur=cur, lp=lp, usd=usd, status=status.title(), desc=desc[:1200],
                imgs=photos(soup, url, gallery), perks=[tenure[0].title()] if tenure else [],
                development=development[0].title() if development else None,
                r=50, rb="src:pio" if origin == PIO else "src:vladi")


def key(row):
    name = unicodedata.normalize("NFKD", row["name"].casefold())
    return row["cf"], "".join(c for c in name if c.isalnum())


def dedupe(rows):
    """Keep distinct same-source URLs. Collapse obvious cross-portal matches only."""
    owners = {}
    for row in rows:
        if owners.setdefault(key(row), row["source"]) == row["source"]:
            yield row


def upsert(fresh, store=shards.STORE):
    """Merge under the store lock, preserving enrichment and all unrelated rows."""
    countries = {row["cf"] for row in fresh}
    if not countries:
        return 0
    with store.locked():
        if store.source() != "shards":
            raise shards.StaleInventory("expected a current shard manifest")
        before = store.fingerprint()
        rows = store.load(countries)
        by_url = {row.get("u"): row for row in rows}
        known = {key(row): row["source"] for row in rows if row.get("source") in SOURCES.values()}
        changed = set()
        for row in fresh:
            old = by_url.get(row["u"])
            if old is None:
                if known.get(key(row), row["source"]) != row["source"]:
                    continue
                old = {"first_seen": date.today().isoformat()}
                rows.append(old)
                by_url[row["u"]] = old
            elif old.get("source") != row["source"]:
                continue
            update = dict(row)
            for field in ("lat", "lon", "r", "rb"):
                if field in old:
                    update.pop(field, None)
            update["perks"] = row["perks"] + [
                p for p in old.get("perks", []) if p not in ("Freehold", "Leasehold") and p not in row["perks"]]
            if old != {**old, **update}:
                old.update(update)
                known[key(row)] = row["source"]
                changed.add(row["cf"])
        if changed:
            if store.fingerprint() != before:
                raise shards.StaleInventory("inventory changed during private island merge")
            store.save([row for row in rows if row["cf"] in changed], changed, refresh_mirror=False)
        return len(changed)


def crawl(origin, limit, countries):
    fetch = Fetcher()
    rows = []
    urls = {}
    checked = 0
    try:
        urls = dict.fromkeys(discover(origin, fetch))
        # Old PIO links frequently redirect to the worldwide index.
        candidates = reversed(urls) if origin == PIO else iter(urls)
        for url in candidates:
            if countries and country(url) not in countries:
                continue
            if limit and checked >= limit:
                break
            checked += 1
            if checked % 50 == 0:
                print(f"{origin}: checking detail {checked}, retained {len(rows)}", file=sys.stderr)
            try:
                row = parse(fetch.get(url), url)
            except (pacific.Disallowed, requests.RequestException) as exc:
                print(url, exc, file=sys.stderr)
                continue
            if row:
                rows.append(row)
    except (pacific.Blocked, requests.RequestException, ValueError) as exc:
        print(f"{origin} stopped: {exc}", file=sys.stderr)
    print(f"{SOURCES[origin]}: discovered {len(urls)}, checked {checked}, retained {len(rows)}, "
          f"HTTP {dict(fetch.stats)}", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, help="maximum detail pages per source")
    parser.add_argument("--country", action="append", help="exact cf name, repeatable")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    rows = [row for origin in (VLADI, PIO) for row in crawl(origin, args.limit, args.country)]
    fresh = list(dedupe(rows))
    counts = Counter(row["cf"] for row in fresh)
    available = Counter(row["cf"] for row in fresh if row["status"] == "Available")
    for cf, count in sorted(counts.items()):
        print(f"{cf}: {count}, Available {available[cf]}")
    print(f"Total: {len(fresh)}, Available {sum(available.values())}")
    if not args.dry_run:
        # Let existing URL ownership decide which portal to refresh on a duplicate.
        print(f"Updated {upsert(rows)} countries")


if __name__ == "__main__":
    main()
