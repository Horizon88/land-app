"""willhaben.at — Austria alpine land scrape (for ski-in/ski-out hunting).

willhaben (Austria's dominant classifieds) embeds land ads in __NEXT_DATA__
at props.pageProps.searchResult.advertSummaryList.advertSummary (30/page,
paginate ?page=N). Each ad's `attributes` carry PRICE (€), ESTATE_SIZE (m²),
COORDINATES (lat,lng — no geocoding needed!), LOCATION/STATE/DISTRICT, and a
SEO_URL. We scrape the five alpine states; the merge keeps only listings near
a ski resort and flags ski-in/ski-out. Emits /tmp/willhaben.json.
"""
import json, re, subprocess, sys, time
from scrape_output import begin, publish, refuse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
OUT = "/tmp/willhaben.json"
ALPINE = ["tirol", "salzburg", "vorarlberg", "kaernten", "steiermark"]
ALL_STATES = ALPINE + ["wien", "niederoesterreich", "oberoesterreich", "burgenland"]
MAX_PAGES = 400     # runaway guard; land and house searches are read to their rowsFound count
# (category-path, kind, states, page limit) — land everywhere, chalets in the alpine states, and a
# sample of Vienna apartments (22k+ ads; the 80-page limit there is a scope choice, not a site limit)
JOBS = [("grundstuecke", "land", ALL_STATES, MAX_PAGES),
        ("haus-kaufen", "house", ALPINE, MAX_PAGES),
        ("eigentumswohnung", "apartment", ["wien"], 80)]

def curl(url, timeout=30):
    try:
        return subprocess.run(["curl", "-skf", "-m", str(timeout), "-A", UA, url],
                              capture_output=True, text=True, timeout=timeout + 5, check=True).stdout
    except Exception:
        return ""

def page_ads(html):
    m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return [], None
    try:
        sr = json.loads(m.group(1))["props"]["pageProps"]["searchResult"]
        return sr["advertSummaryList"]["advertSummary"], sr.get("rowsFound")
    except Exception:
        return [], None

def gv(ad, name):
    for x in ad.get("attributes", {}).get("attribute", []):
        if x["name"] == name and x.get("values"):
            return x["values"][0]
    return None

def main():
    begin(OUT)
    out = {}
    for cat, kind, states, max_pages in JOBS:
        for state in states:
            got = 0; total = None; ids = set()
            for pg in range(1, max_pages + 1):
                url = f"https://www.willhaben.at/iad/immobilien/{cat}/{state}/" + (f"?page={pg}" if pg > 1 else "")
                ads, count = page_ads(curl(url))
                if not isinstance(ads, list) or not str(count).isdigit():
                    refuse(f"{cat}/{state} page {pg} failed to load or parse")
                if total is None: total = int(count)
                if int(count) != total:
                    refuse(f"{cat}/{state} count changed")
                if not ads and total == 0: break
                if any(not isinstance(ad, dict) or not ad.get("attributes") for ad in ads):
                    refuse(f"{cat}/{state} malformed ad on page {pg}")
                page_ids = {str(ad.get("id") or gv(ad, "ADID") or "") for ad in ads}
                if "" in page_ids or not page_ids - ids:
                    refuse(f"{cat}/{state} stalled at {len(ids)} of {total}")
                fresh = page_ids - ids
                ids |= page_ids
                for ad in ads:
                    lid = str(ad.get("id") or gv(ad, "ADID") or "")
                    if lid in out: continue
                    coords = gv(ad, "COORDINATES")
                    price = gv(ad, "PRICE")
                    seo = gv(ad, "SEO_URL")
                    if not seo: refuse(f"{cat}/{state} missing ad link")
                    if not (coords and price):
                        continue
                    if kind == "land":
                        size = gv(ad, "ESTATE_SIZE") or gv(ad, "PLOT/AREA")
                    else:  # house/apartment: ESTATE_SIZE is living area; FREE_AREA is the plot
                        size = gv(ad, "ESTATE_SIZE/LIVING_AREA") or gv(ad, "ESTATE_SIZE")
                    if not size:
                        continue
                    try:
                        lat, lng = [float(x) for x in coords.split(",")]
                        eur = int(float(price)); sqm = float(size)
                    except (TypeError, ValueError, OverflowError):
                        refuse(f"{cat}/{state} invalid ad values")
                    imgs = gv(ad, "ALL_IMAGE_URLS") or ""
                    plot = gv(ad, "FREE_AREA/FREE_AREA_AREA_TOTAL")
                    out[lid] = {
                        "id": lid, "kind": kind,
                        "url": "https://www.willhaben.at/iad/" + seo.lstrip("/"),
                        "title": (gv(ad, "HEADING") or ad.get("description") or "")[:200],
                        "eur": eur, "sqm": sqm, "lat": lat, "lng": lng,
                        "living_m2": (float(size) if kind != "land" else None),
                        "floor": gv(ad, "FLOOR"),
                        "plot_m2": (float(plot) if plot else None),
                        "rooms": gv(ad, "NUMBER_OF_ROOMS"),
                        "location": gv(ad, "LOCATION") or "", "state": gv(ad, "STATE") or state.title(),
                        "district": gv(ad, "DISTRICT") or "", "postcode": gv(ad, "POSTCODE") or "",
                        "ptype": gv(ad, "PROPERTY_TYPE") or "",
                        "published": (gv(ad, "PUBLISHED_String") or "")[:10],
                        "img": ("https://cache.willhaben.at/mmo/" + imgs.split(";")[0]) if imgs else "",
                    }
                    got += 1
                if not any(lid in out for lid in fresh) or len(ids) > total:
                    refuse(f"{cat}/{state} unexpected page {pg}")
                if len(ids) == total:
                    break
                time.sleep(1.5)
            else:
                # Only Vienna apartments are intentionally sampled by page.
                if kind != "apartment":
                    refuse(f"{cat}/{state} page limit at {len(ids)} of {total}")
            print(f"  {cat}/{state}: +{got} (of {total}); total {len(out)}", file=sys.stderr)
    publish(OUT, list(out.values()))
    from collections import Counter
    print(f"TOTAL {len(out)} willhaben rows ({dict(Counter(r['kind'] for r in out.values()))}) -> {OUT}", file=sys.stderr)

if __name__ == "__main__":
    main()
