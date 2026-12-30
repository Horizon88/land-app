"""Redfin: US oceanfront and ski-town land + homes.

Same gis-csv export as redfin_ma_scrape.py (open, accepts a polygon, 350 rows per
query, tiles split when they hit the cap), run over a list of coastal and ski
regions. Pulls vacant land and homes (single-family, condo, townhouse).
Emits /tmp/redfin_us.json for redfin_us_merge.py: {"rows": [...], "complete_regions": [...],
"failed_regions": [...]}. A region is complete only when every fetch for it
succeeded (curl finished, the CSV has the expected columns, including the
size column for its kind, and whole rows) and
no tile was still at the cap after the deepest split; the merge replaces held
rows for complete regions only. Exits 2 when any region is incomplete.

Usage: python3 scripts/redfin_us_scrape.py [region-substring ...]
"""
import csv, io, json, subprocess, sys, time, urllib.parse
from collections import Counter

RELAY = "https://landrelay.flag-theory.workers.dev"
OUT = "/tmp/redfin_us.json"
CAP = 350
MAX_DEPTH = 4       # a region splits into at most 4^4 = 256 tiles
KINDS = [("5", "land"), ("1,2,3", "house")]
# The size column each kind is scored on: the merge drops a row without it, so an
# export lacking the column must fail the tile rather than complete the region.
SIZE_COLUMN = {"land": "LOT SIZE", "house": "SQUARE FEET"}

# name, kind (coast/ski), bbox (west, south, east, north)
REGIONS = [
    # --- ski towns
    ("Park City UT", "ski", (-111.60, 40.58, -111.40, 40.72)),
    ("Ogden Valley UT (Powder Mtn/Snowbasin)", "ski", (-111.95, 41.20, -111.70, 41.40)),
    ("Jackson Hole WY", "ski", (-110.95, 43.40, -110.70, 43.65)),
    ("Sun Valley-Ketchum ID", "ski", (-114.45, 43.60, -114.25, 43.76)),
    ("Big Sky MT", "ski", (-111.45, 45.20, -111.20, 45.32)),
    ("Whitefish MT", "ski", (-114.45, 48.33, -114.25, 48.53)),
    ("Vail-Beaver Creek CO", "ski", (-106.65, 39.58, -106.25, 39.67)),
    ("Aspen-Snowmass CO", "ski", (-107.00, 39.15, -106.75, 39.25)),
    ("Breckenridge-Keystone CO", "ski", (-106.15, 39.45, -105.90, 39.65)),
    ("Steamboat Springs CO", "ski", (-106.90, 40.40, -106.75, 40.55)),
    ("Telluride CO", "ski", (-107.95, 37.88, -107.75, 37.98)),
    ("Crested Butte CO", "ski", (-107.05, 38.82, -106.90, 38.93)),
    ("Taos Ski Valley NM", "ski", (-105.60, 36.48, -105.40, 36.62)),
    ("Lake Tahoe-Truckee CA/NV", "ski", (-120.30, 38.90, -119.90, 39.35)),
    ("Mammoth Lakes CA", "ski", (-119.10, 37.60, -118.90, 37.70)),
    ("Stowe VT", "ski", (-72.80, 44.42, -72.62, 44.55)),
    ("Killington-Okemo VT", "ski", (-72.85, 43.55, -72.65, 43.72)),
    ("Mad River Valley VT", "ski", (-72.95, 44.10, -72.75, 44.22)),
    ("North Conway NH", "ski", (-71.25, 43.95, -71.05, 44.12)),
    ("Bend-Mt Bachelor OR", "ski", (-121.45, 43.95, -121.20, 44.12)),
    ("Mt Hood OR", "ski", (-121.85, 45.25, -121.65, 45.35)),
    ("Sandpoint ID", "ski", (-116.65, 48.20, -116.45, 48.40)),
    # --- ocean
    ("Midcoast Maine", "coast", (-69.80, 43.75, -68.95, 44.30)),
    ("Mount Desert Island ME", "coast", (-68.45, 44.20, -68.15, 44.45)),
    ("Outer Cape Cod MA", "coast", (-70.10, 41.65, -69.90, 42.08)),
    ("Martha's Vineyard MA", "coast", (-70.85, 41.30, -70.45, 41.50)),
    ("Narragansett Bay RI", "coast", (-71.45, 41.43, -71.10, 41.78)),
    ("North Fork NY", "coast", (-72.60, 40.95, -72.20, 41.15)),
    ("Outer Banks NC", "coast", (-75.85, 35.20, -75.45, 36.30)),
    ("Charleston islands SC", "coast", (-80.15, 32.55, -79.70, 32.85)),
    ("Hilton Head SC", "coast", (-80.85, 32.10, -80.65, 32.25)),
    ("Emerald Coast-30A FL", "coast", (-86.55, 30.28, -85.95, 30.42)),
    ("Orange Beach AL", "coast", (-87.80, 30.20, -87.50, 30.30)),
    ("Florida Keys", "coast", (-81.85, 24.50, -80.30, 25.20)),
    ("Oregon North Coast", "coast", (-124.10, 44.90, -123.90, 45.95)),
    ("San Juan Islands WA", "coast", (-123.25, 48.40, -122.75, 48.75)),
    ("Big Sur-Carmel CA", "coast", (-121.95, 36.20, -121.70, 36.60)),
    ("Kona-Kohala HI", "coast", (-156.10, 19.40, -155.80, 20.10)),
    ("Maui west+south HI", "coast", (-156.70, 20.55, -156.25, 21.05)),
    ("Kauai north shore HI", "coast", (-159.60, 22.10, -159.30, 22.25)),
]

# Columns every export row needs; a URL column is checked separately.
REQUIRED = ("PRICE", "LATITUDE", "LONGITUDE", "PROPERTY TYPE")

def relay(url, timeout=40):
    """Response body, or "" unless curl completed the transfer (a cut-off body is a failure)."""
    try:
        p = subprocess.run(["curl", "-sk", "--fail", "--compressed", "-m", str(timeout),
                            f"{RELAY}/?url={urllib.parse.quote(url, safe='')}"],
                           capture_output=True, text=True, timeout=timeout + 5)
    except Exception:
        return ""
    return p.stdout if p.returncode == 0 else ""

def parse(body, required=REQUIRED):
    """Rows of a well-formed export, or None when the schema or any row is broken."""
    lines = [l for l in body.splitlines() if l and not l.startswith('"In accordance')]
    if not lines or not lines[0].startswith("SALE TYPE"):
        return None
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    cols = reader.fieldnames or []
    if not all(c in cols for c in required) or not any(c.startswith("URL") for c in cols):
        return None
    rows = list(reader)
    # DictReader fills a short (truncated) row with None and files extra fields under None.
    if any(None in r or None in r.values() for r in rows):
        return None
    return rows

def poly(w, s, e, n):
    return f"{w} {s},{e} {s},{e} {n},{w} {n},{w} {s}"

def pull(uipt, box, required=REQUIRED):
    url = ("https://www.redfin.com/stingray/api/gis-csv?al=1&num_homes=350"
           "&ord=redfin-recommended-asc&page_number=1&sf=1,2,3,5,6,7&status=9"
           f"&uipt={uipt}&v=8&poly={urllib.parse.quote(poly(*box))}")
    for attempt in range(2):
        rows = parse(relay(url), required)
        if rows is not None:
            return rows
        time.sleep(2)
    return None   # fetch failed: not the same as an empty result


def pull_tiled(uipt, box, depth=0, required=REQUIRED):
    """Rows for the box, and whether every fetch succeeded."""
    rows = pull(uipt, box, required)
    time.sleep(0.4)
    if rows is None:
        return [], False
    if len(rows) >= CAP - 5 and depth >= MAX_DEPTH:
        # not split further: every split is another relayed request; say so instead of truncating silently
        print(f"    tile {box} still has {len(rows)} rows (cap {CAP}) at depth {depth}: truncated", file=sys.stderr)
        return rows, False   # still at the export cap: listings may be missing
    if len(rows) >= CAP - 5:
        w, s, e, n = box; mx = (w + e) / 2; my = (s + n) / 2
        out, ok = [], True
        for sub in [(w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)]:
            got, sub_ok = pull_tiled(uipt, sub, depth + 1, required)
            out += got; ok = ok and sub_ok
        return out, ok
    return rows, True

def num(x):
    try: return float(str(x).replace(",", "").replace("$", ""))
    except Exception: return None

def main(only):
    out, complete, failed = {}, [], []
    for name, rkind, box in REGIONS:
        if only and not any(o.lower() in name.lower() for o in only): continue
        got, region_ok = Counter(), True
        for uipt, kind in KINDS:
            rows, ok = pull_tiled(uipt, box, required=REQUIRED + (SIZE_COLUMN[kind],))
            region_ok = region_ok and ok
            for r in rows:
                url = next((v for k, v in r.items() if k and k.startswith("URL")), None)
                price = num(r.get("PRICE")); lat = num(r.get("LATITUDE")); lng = num(r.get("LONGITUDE"))
                ptype = (r.get("PROPERTY TYPE") or "").strip()
                if not url: continue
                if kind == "land" and "land" not in ptype.lower(): continue
                if url.startswith("/"): url = "https://www.redfin.com" + url
                # A blank price or pin still proves the listing is live: emit it (the merge keeps
                # the stored copy) so it is never treated as delisted. A complete copy wins.
                blank = not (price and lat and lng)
                if url in out and (blank or not out[url].get("blank")): continue
                lot = num(r.get("LOT SIZE"))
                out[url] = {
                    "url": url, "kind": kind, "region": name, "region_kind": rkind,
                    "price_usd": int(price) if price else None,
                    "sqft_lot": lot, "acres": round(lot / 43560, 3) if lot else None,
                    "sqft_living": num(r.get("SQUARE FEET")), "beds": num(r.get("BEDS")), "baths": num(r.get("BATHS")),
                    "year": num(r.get("YEAR BUILT")), "hoa": num(r.get("HOA/MONTH")), "lat": lat, "lng": lng,
                    "address": (r.get("ADDRESS") or "").strip(), "city": (r.get("CITY") or "").strip(),
                    "state": (r.get("STATE OR PROVINCE") or "").strip(), "dom": num(r.get("DAYS ON MARKET")),
                    "ptype": ptype,
                }
                if blank: out[url]["blank"] = True
                else: got[kind] += 1
        (complete if region_ok else failed).append(name)
        print(f"  {name}: {dict(got)}" + ("" if region_ok else " INCOMPLETE"), file=sys.stderr)
        with open(OUT, "w") as f:
            json.dump({"rows": list(out.values()), "complete_regions": complete, "failed_regions": failed}, f)
    print(f"TOTAL {len(out)} rows {dict(Counter(r['kind'] for r in out.values()))} -> {OUT}", file=sys.stderr)
    if failed:
        print(f"incomplete crawl for {len(failed)} regions, their held rows are kept: {', '.join(failed)}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
