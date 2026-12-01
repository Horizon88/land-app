"""PropertyHub.in.th — Thai land for sale in the hunt provinces (v3: every page).

Listings live in the page's __NEXT_DATA__ at props.pageProps.resultListings (60 a page). The
?page= parameter is ignored, but path paging works: /en/land-for-sale/<province>/<n>. A slug
PropertyHub doesn't know silently falls back to the all-Thailand feed (zone = None), so each
province is checked against the zone it really returned and skipped if it fell back.

Writes /tmp/propertyhub_th.json (rows for scripts/propertyhub_th_merge.py) and
/tmp/propertyhub_th_health.json ({province: {pages, listings, kept, error}}) so the daily run
can tell a broken scrape from a quiet day.
"""
import json, os, re, subprocess, sys, time, urllib.parse

RELAY = "https://landrelay.flag-theory.workers.dev"
OUT = "/tmp/propertyhub_th.json"
HEALTH = "/tmp/propertyhub_th_health.json"
# Thailand bounding box (each feed is already one province; this only drops bad pins)
S_LAT = (5.5, 20.6); S_LNG = (97.3, 105.7)
MAX_PAGES = 40                     # 2,400 listings a province is far more than any has today

# PropertyHub province slug -> label. Checked Dec 2026: these return their own province; others
# (ko-samui, hua-hin, phang-nga, pak-chong...) fall back to all of Thailand. Samui / Phangan / Tao are
# in Surat Thani, Hua Hin / Pranburi in Prachuap, Khao Yai in Nakhon Ratchasima, Ko Chang in Trat.
PROVINCES = {
    "surat-thani": "Surat Thani", "phuket": "Phuket", "krabi": "Krabi", "phangnga": "Phang Nga",
    "trat": "Trat", "prachaubkirikhan": "Prachuap Khiri Khan", "chiang-mai": "Chiang Mai",
    "chiang-rai": "Chiang Rai", "nakhon-ratchasima": "Nakhon Ratchasima",
    "trang": "Trang", "chumphon": "Chumphon", "ranong": "Ranong", "satun": "Satun",
}
URGENT = re.compile(r"urgent|must sell|price (?:reduced|drop|cut)|reduced price|below market|fire sale|quick sale|"
                    r"ขายด่วน|ด่วน|ลดราคา|ขายถูก|ขาดทุน", re.I)

def via_relay(url, timeout=35):
    api = f"{RELAY}/?url={urllib.parse.quote(url, safe='')}"
    try:
        p = subprocess.run(["curl", "-sk", "--compressed", "-m", str(timeout), api],
                           capture_output=True, timeout=timeout + 5)
        return p.stdout.decode("utf-8", errors="replace")
    except Exception:
        return ""

def next_data_from_html(h):
    m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None

def area_sqm(lh):
    if not isinstance(lh, dict):
        return None
    tw = lh.get("squareWaInTotal") or lh.get("squareWa")
    if tw:
        return round(float(tw) * 4, 1)          # 1 talang wah = 4 m²
    rai = lh.get("rai") or 0; ngan = lh.get("ngan") or 0; wa = lh.get("squareWa") or 0
    total = rai * 1600 + ngan * 400 + wa * 4
    if total >= 40:
        return round(total, 1)
    ls = lh.get("landSize")
    if ls:
        return round(float(ls), 1)
    w, d = lh.get("width"), lh.get("depth")
    if w and d:
        return round(float(w) * float(d), 1)
    return None

def cover(p):
    """coverPicture is /pictures/<yyyymm>/<yyyymmdd>/<id>/<hash>.jpg (the CDN serves <id>.jpg) or, for newer
    ads, /pictures/<yyyymm>/<yyyymmdd>/<id>.jpg."""
    if not p: return ""
    p = re.sub(r"^(/pictures/\d+/\d+/[A-Za-z0-9]+)/.*$", r"\1.jpg", p)
    return "https://bcdn.propertyhub.in.th" + p if p.startswith("/") else p

def extract(listing, province):
    if listing.get("propertyType") != "LAND" or listing.get("postType") not in ("FOR_SALE", "FOR_SALE_TRIAL"):   # TRIAL = a sale ad on a trial package
        return None
    loc = listing.get("location") or {}
    lat, lng = loc.get("lat"), loc.get("lng")
    if lat is None or lng is None:
        return None
    if not (S_LAT[0] <= lat <= S_LAT[1] and S_LNG[0] <= lng <= S_LNG[1]):
        return None                               # outside the hunt area
    sale = ((listing.get("price") or {}).get("forSale") or {})
    thb = sale.get("price")
    if not thb:
        return None
    sqm = area_sqm(listing.get("landAndHouseInformation"))
    if not sqm or sqm < 40:
        return None
    slug = listing.get("slug"); lid = listing.get("id")
    if not slug or not lid:
        return None
    lh = listing.get("landAndHouseInformation") or {}
    rai = round(sqm / 1600, 2)
    return {
        "id": str(lid),
        "url": f"https://www.propertyhub.in.th/en/listings/{slug}---{lid}",
        "title": listing.get("title", "")[:200],
        "province": province,
        "locality": listing.get("address", ""),
        "sqm": sqm,
        "price_thb": int(thb),
        "price_usd": round(int(thb) / 36),
        "lat": round(float(lat), 6), "lng": round(float(lng), 6),
        # coverPicture is /pictures/<yyyymm>/<yyyymmdd>/<id>/<hash>.jpg; the CDN serves <id>.jpg
        "img": cover(listing.get("coverPicture")),
        "first_seen": (listing.get("createdAt") or "")[:10] or None,
        "rai_display": rai,
        "updated": (listing.get("updatedAt") or "")[:10] or None,
        "distress_hits": [f"{w.lower()}+12" for w in dict.fromkeys(URGENT.findall(listing.get("title") or ""))][:2],
        "distress_bonus": 12 if URGENT.search(listing.get("title") or "") else 0,
    }

def page(slug, n):
    url = f"https://www.propertyhub.in.th/en/land-for-sale/{slug}" + (f"/{n}" if n > 1 else "")
    for _ in range(3):
        nd = next_data_from_html(via_relay(url))
        if nd: return nd["props"]["pageProps"]
        time.sleep(3)
    return None

def scrape(slug, label):
    """Every page of one province. Returns (rows, health)."""
    first = page(slug, 1)
    if not first: return [], {"error": "no page data (relay or site down)"}
    zone = (first.get("zone") or {}).get("slug")
    if zone != slug: return [], {"error": f"slug fell back to {zone or 'all of Thailand'}"}
    pg = first.get("pagination") or {}
    pages = min(MAX_PAGES, pg.get("totalPages") or 1)
    rows, seen, missing = [], 0, 0
    for n in range(1, pages + 1):
        pp = first if n == 1 else page(slug, n)
        if not pp: missing += 1; continue
        for L in pp.get("resultListings", []):
            seen += 1
            rec = extract(L, label)
            if rec: rows.append(rec)
        time.sleep(0.3)
    h = {"listed": pg.get("totalCount"), "pages": pages, "seen": seen, "kept": len(rows)}
    if missing: h["error"] = f"{missing} of {pages} pages did not load"
    return rows, h

def main():
    from concurrent.futures import ThreadPoolExecutor
    out, health = {}, {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for (slug, label), (rows, h) in zip(PROVINCES.items(), ex.map(lambda kv: scrape(*kv), PROVINCES.items())):
            health[label] = h
            for r in rows: out[r["id"]] = r
            print(f"  {label:>20}: {h}", file=sys.stderr)
    json.dump(list(out.values()), open(OUT, "w"))
    json.dump(health, open(HEALTH, "w"), indent=1)
    print(f"TOTAL {len(out)} Thai land rows -> {OUT}", file=sys.stderr)

if __name__ == "__main__":
    main()
