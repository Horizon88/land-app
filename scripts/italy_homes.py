"""Italian ski-town and coastal houses, chalets and building plots from Gate-away -> listings.json.

Read the public town searches and follow priced residential cards to their map links.
Some towns have no stock or only POA listings. Skip apartments, commercial property
and generic/agricultural land; a card from another town aborts the run (exit 2).
The same property can be listed under two ids: keep the lowest id per pin, euro ask, type,
living area, plot and beds (many pins are an approximate town pin, so the pin alone is not enough).
A "Building plot" is the advertiser's classification, not verified planning permission.

Replace only src:italy-homes rows. As in cyprus_apits.py, exit 2 and keep the old
rows on incomplete pagination, a failed page or < max(10, 80% of held) rows.
A detail page that has disappeared (404) is skipped, as in georgia_ski.py.
Timeouts, 5xx and truncated pages are retried 3 times, as in cyprus_apits.py.

Usage: python3 scripts/italy_homes.py [max_pages_per_town]
"""
import json, os, re, subprocess, sys, time

import requests
from bs4 import BeautifulSoup

if __package__:
    from .view_fields import VIEW_CARRY
else:
    from view_fields import VIEW_CARRY

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
BASE = "https://www.gate-away.com"
SRC = "src:italy-homes"
EUR_USD = 1.08
# Municipalities include Val Gardena, Alta Badia, Madonna di Campiglio (Pinzolo),
# Val di Fassa and Breuil-Cervinia (Valtournenche). Keep currently empty searches.
TOWNS = {
    "properties/veneto/belluno": "cortina-d-ampezzo san-vito-di-cadore auronzo-di-cadore livinallongo-del-col-di-lana",
    "properties/trentino-south-tyrol/bolzano": "ortisei selva-di-val-gardena santa-cristina-valgardena kastelruth badia corvara-in-badia",
    "properties/trentino-south-tyrol/trento": "pinzolo canazei campitello-di-fassa san-giovanni-di-fassa moena peio vermiglio mezzana spiazzo",
    "properties/lombardy/sondrio": "livigno bormio valdisotto valdidentro",
    "properties/valle-d-aosta/aoste": "courmayeur valtournenche",
    "properties/valle-d-aosta/aosta": "torgnon chamois",
    "properties/piedmont/turin": "sestriere cesana-torinese sauze-d-oulx",
    "properties/liguria/imperia": "cipressa",
    "properties/tuscany/livorno": "marciana-marina",
    "properties/sardinia/sassari": "stintino",
    "lands/sardinia/gallura-north-east-sardinia": "budoni",
    "properties/puglia/lecce": "castro",
    "properties/sicily/trapani": "san-vito-lo-capo",
}
HOMES = {"house", "detached house", "semi-detached house", "terraced house", "top-to-bottom house",
         "villa", "chalet", "country house", "farmhouse", "cottage", "maso", "townhouse"}
CARRY = VIEW_CARRY + ("v", "first_seen", "price_drops", "total_drop_pct",
                      "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = ("Italy: non-EU buyers should check reciprocity and residency rules with a notary. "
           "Confirm local planning permission and any primary-residence restrictions before buying.")

def get(url, detail=False):
    for i in range(3):
        time.sleep(2 if i == 0 else 5 * i)
        try:
            r = requests.get(url, timeout=60)
        except (requests.Timeout, requests.ConnectionError):
            if i == 2: raise
            continue
        if detail and r.status_code == 404: return None
        if r.status_code >= 500 and i < 2: continue
        r.raise_for_status()
        if r.status_code == 200 and r.content.rstrip().lower().endswith(b"</html>"):
            return BeautifulSoup(r.content, "html.parser", from_encoding="utf-8")
    raise ValueError(f"incomplete page: {url}")

def text(node):
    return " ".join(node.stripped_strings) if node else ""

def cards(page, town):
    out = {}
    for card in page.select(".property-card--result"):
        title = text(card.select_one(".property-card__title"))
        price = text(card.select_one(".property-card__price"))
        link = card.select_one('a[href*="/id/"]')
        if not link or not price or " in " not in title:
            raise ValueError("incomplete property card")
        path = link["href"]
        match = re.fullmatch(r"/properties/[^/]+/[^/]+/([^/]+)/id/(\d+)", path)
        if not match or match[1] != town:
            raise ValueError(f"unexpected town or link: {path}")
        kind, city = title.split(" in ", 1)
        if "POA" in price or kind.lower() not in HOMES | {"building plot"}: continue
        out[match[2]] = (BASE + path, city)
    return out

def sqm(value):
    m = re.fullmatch(r"([\d,.]+)\s*(m²|ha)", value or "")
    if m: return round(float(m[1].replace(",", "")) * (10000 if m[2] == "ha" else 1), 2)

def listing(page, url, city, region):
    fields = {text(k): text(k.find_next_sibling(class_="list-group-item__content"))
              for k in page.select(".list-group-item__label")}
    kind = fields.get("Property Type", "").lower()
    price = text(page.select_one(".single-property__price"))
    # A localized primary price can have the original euro ask in parentheses.
    eur = re.search(r"([\d,]+)\s*€", price)
    satellite = page.select_one('a[href^="https://www.google.com/maps/@"]')
    pin = re.search(r"@([\d.]+),([\d.]+),", satellite["href"]) if satellite else None
    if "POA" in price: return None
    if not eur or not pin or not kind:
        raise ValueError(f"missing euro price, map or type: {url}")
    lat, lon = float(pin[1]), float(pin[2])
    if not (35.4 <= lat <= 47.2 and 6.5 <= lon <= 18.6):
        raise ValueError(f"unexpected coordinates: {url}")
    land = kind == "building plot"
    if not land and kind not in HOMES: return None
    area, plot = sqm(fields.get("Living area")), sqm(fields.get("Land") or fields.get("Garden"))
    beds = fields.get("Bedrooms", "")
    desc = text(page.select_one("#collapseDescription"))
    # Some parking-only offers are filed as houses.
    if not land and not beds and re.search(r"for sale [^.!?]{0,40}(?:garage|parking) spaces?", desc, re.I):
        return None
    imgs = list(dict.fromkeys(i["src"] for i in page.select('img[src*=".gate-away.com/properties2/"]')))
    return {"u": url, "lat": lat, "lon": lon, "eur": int(eur[1].replace(",", "")),
            "name": f"{kind.capitalize()} in {city}", "tp": "land" if land else "house",
            "t": "land" if land else kind, "beds": int(beds) if beds.isdigit() else None,
            "region": region, "town": city, "desc": desc[:600],
            "imgs": imgs[:10], "approx": bool(page.select_one('[id^="divMapAlert"]')),
            "living_m2": None if land else area, "plot_m2": (plot or area) if land else plot}

def scrape(prefix, town, max_pages, rows):
    url = f"{BASE}/{prefix}/{town}"
    items, count = {}, 0
    for n in range(1, max_pages + 1):
        page = get(url if n == 1 else f"{url}?pag={n}")
        if n == 1 and text(page.select_one("h1.no-results__title")) == "Your search returned no results": return 1
        total = int(text(page.select_one(".property-search-sorting__number")).replace(",", ""))
        results = page.select(".property-card--result")
        if not results: raise ValueError("no result cards")
        count += len(results)
        items.update(cards(page, town))
        next_page = page.select_one('link[rel="next"]')
        if not next_page:
            if count < total: raise ValueError(f"only {count} of {total} results")
            break
        if not next_page.get("href", "").endswith(f"?pag={n + 1}"):
            raise ValueError("unexpected pagination")
    else:
        raise ValueError("page limit reached")
    region = prefix.split("/")[1].replace("-", " ").title()
    for ref, (link, city) in items.items():
        if ref in rows: continue
        page = get(link, detail=True)
        if page is None: continue
        c = listing(page, link, city, region)
        if c: rows[ref] = c
    return n

def dedupe(rows):
    """Drop cross-listings: same pin (4 dp), euro ask, type, living area, plot and beds.
    Many pins are an approximate town pin shared by unrelated listings, hence the extra fields."""
    seen, out = set(), {}
    for ref in sorted(rows, key=int):
        c = rows[ref]
        key = (round(c["lat"], 4), round(c["lon"], 4), c["eur"], c["t"], c["living_m2"], c["plot_m2"], c["beds"])
        if key in seen: continue
        seen.add(key)
        out[ref] = c
    return out

def main(max_pages):
    rows, health = {}, {}
    for prefix, towns in TOWNS.items():
        for town in towns.split():
            before = len(rows)
            try:
                pages = scrape(prefix, town, max_pages, rows)
            except (requests.RequestException, ValueError) as e:
                print(f"  {town}: {e}", file=sys.stderr)
                health[town] = {"failed": 1, "reached_end": False}
                break
            health[town] = {"pages": pages, "failed": 0, "reached_end": True}
            print(f"  {town}: {pages} pages, {len(rows) - before} listings", file=sys.stderr)
        if any(h["failed"] for h in health.values()): break
    scraped = len(rows)
    rows = dedupe(rows)
    if scraped > len(rows): print(f"  dropped {scraped - len(rows)} duplicate listings", file=sys.stderr)

    with open(PATH) as f:
        d = json.load(f)
    held = sum(1 for r in d if (r.get("rb") or "").split("+")[0] == SRC)
    if any(h["failed"] for h in health.values()) or len(rows) < max(10, held * 0.8):
        print(f"italy-homes: {len(rows)} scraped vs {held} held, or a page failed: kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    old = {r["u"]: r for r in d if (r.get("rb") or "").split("+")[0] == SRC}
    d = [r for r in d if (r.get("rb") or "").split("+")[0] != SRC]
    today = time.strftime("%Y-%m-%d"); out = []
    for c in rows.values():
        usd = int(c["eur"] * EUR_USD)
        row = {"cf": "Italy", "rg": c["region"][:40], "a": c["town"][:40], "tp": c["tp"], "t": c["t"], "beds": c["beds"],
               "usd": usd, "cur": "EUR", "lp": str(c["eur"]), "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
               "u": c["u"], "name": c["name"], "desc": c["desc"], "imgs": c["imgs"],
               "perks": [], "r": 50, "rb": SRC, "source": "Gate-away.com", "foreign_note": FOREIGN,
               "first_seen": today, "loc_approx": c["approx"]}
        m2 = c["plot_m2"] if c["tp"] == "land" else c["living_m2"]
        if m2: row["m2"] = m2
        if c["living_m2"]: row["living_m2"] = c["living_m2"]
        if c["plot_m2"]: row["plot_m2"] = c["plot_m2"]; row["ac"] = round(c["plot_m2"] / 4046.86, 3)
        prev = old.get(c["u"])
        if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
            for k in CARRY:
                if k in prev: row[k] = prev[k]
        elif prev:
            row["first_seen"] = prev.get("first_seen") or today
        out.append(row)
    with open(PATH + ".tmp", "w") as f:
        json.dump(d + out, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(PATH + ".tmp", PATH)
    print(f"italy-homes: {len(out)} Italian homes and building plots merged ({held} before)", file=sys.stderr)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH], check=True)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)
