"""FazWaz Southern Thailand — land listings with distress detection.

www.fazwaz.com (and fazwaz.co.th) answers a datacenter IP with a Cloudflare
challenge, including the relay's plain fetch and /graphql. The relay's headless
browser (?render=1) solves that challenge and returns the server-rendered search
page. Each page's JSON-LD ItemList already has url, price (THB), size (m²),
coordinates and locality, so detail pages are not fetched (each render is
several seconds, and the relay's browser budget is about 10 minutes a day).

Three pages per province (30 listings a page, the same depth as the old HTML
scraper). Phuket alone lists ~1,000 plots; raising the cap spends the render
budget the daily routine also uses to open candidate listings.

Writes /tmp/fazwaz_south.json and /tmp/fazwaz_south_health.json.
"""
import json, os, re, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor

RELAY = "https://landrelay.flag-theory.workers.dev"
OUT = "/tmp/fazwaz_south.json"
HEALTH = "/tmp/fazwaz_south_health.json"
MAX_PAGES = 3
USD_PER_THB = 1 / 36.0

# Each place is (label, [slugs to try], lat, lng). FazWaz dropped the old top-level
# island slugs (koh-samui, phang-nga, koh-lanta all 404). Islands now sit under the
# province: surat-thani/ko-samui (536 plots), krabi/ko-lanta (49). The first slug
# that is not a 404 is used.
PROVINCES = [
    ("Phuket",      ["phuket"],                    7.90,  98.36),
    ("Krabi",       ["krabi"],                     8.06,  98.92),
    ("Phang Nga",   ["phangnga", "khao-lak", "phang-nga"], 8.45, 98.53),
    ("Surat Thani", ["surat-thani"],               9.13,  99.33),
    ("Trang",       ["trang"],                     7.56,  99.62),
    ("Songkhla",    ["songkhla"],                  7.20, 100.60),
    ("Ranong",      ["ranong"],                    9.97,  98.63),
    ("Chumphon",    ["chumphon"],                 10.50,  99.18),
    ("Nakhon Si Thammarat", ["nakhon-si-thammarat"], 8.43, 99.96),
    ("Pattani",     ["pattani"],                   6.87, 101.25),
    ("Satun",       ["satun"],                     6.62, 100.07),
    ("Koh Samui",   ["surat-thani/ko-samui", "surat-thani/koh-samui"], 9.51, 100.02),
    ("Koh Phangan", ["surat-thani/ko-phangan", "surat-thani/koh-phangan"], 9.75, 100.03),
    ("Koh Lanta",   ["krabi/ko-lanta", "krabi/koh-lanta"], 7.63, 99.08),
    ("Koh Yao",     ["krabi/ko-yao", "phangnga/ko-yao", "phang-nga/ko-yao"], 8.02, 98.60),
]

DISTRESS_PATS = [
    (r'\burgent(?:ly)?\b', 'urgent+15'),
    (r'\b(?:quick|fast)\s*sale\b', 'quick-sale+15'),
    (r'\bmust\s*sell\b', 'must-sell+18'),
    (r'\bmotivated\s*seller\b', 'motivated+18'),
    (r'\bforced\s*sale\b', 'forced-sale+30'),
    (r'\bdistressed?\b', 'distressed+25'),
    (r'\bprice\s*(?:drop|reduc|slash|cut)', 'price-drop+20'),
    (r'\breduced\s*(?:price|from|to)', 'reduced+15'),
    (r'\bforeclosure\b', 'foreclosure+30'),
    (r'\bbank[- ]owned\b', 'bank-owned+30'),
    (r'\bnpa\b', 'npa+25'),
    (r'\bnpl\b', 'npl+25'),
    (r'\bbelow\s*market\b', 'below-market+15'),
    (r'\bdesperate\b', 'desperate+20'),
    (r'\bcash\s*only\b', 'cash-only+10'),
    (r'\brelocation\b', 'relocation+10'),
    (r'\bdivorce\b', 'divorce+15'),
    (r'\bestate\s*sale\b', 'estate-sale+15'),
    (r'\bfire\s*sale\b', 'fire-sale+25'),
    (r'\bliquidation\b', 'liquidation+25'),
    (r'ขายด่วน|ลดราคา|ขายถูก', 'thai-urgent+12'),
]

def render(url, wait=5000, timeout=45):
    """Return HTML from the relay's browser, or '' if it is still a challenge page."""
    import subprocess
    api = f"{RELAY}/?render=1&wait={wait}&url={urllib.parse.quote(url, safe='')}"
    try:
        p = subprocess.run(["curl", "-skL", "--compressed", "-m", str(timeout), api],
                           capture_output=True, timeout=timeout + 8)
        body = p.stdout.decode("utf-8", "replace")
    except Exception:
        return ""
    if not body or len(body) < 200:
        return ""
    if body.startswith("Relay error") or "Rate limit exceeded" in body[:400]:
        return ""
    if "Just a moment" in body[:4000] or "cf-browser-verification" in body[:4000]:
        return ""
    if "Establishing a secure connection" in body[:2500]:
        return ""
    return body

def parse_list(html):
    """(items, numberOfItems, found_itemlist) from the search page's JSON-LD."""
    items, total = [], None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            data = json.loads(m.group(1))
        except Exception:
            continue
        graph = data.get("@graph") if isinstance(data, dict) else None
        nodes = graph if isinstance(graph, list) else [data]
        for g in nodes:
            if not isinstance(g, dict) or g.get("@type") != "ItemList":
                continue
            total = g.get("numberOfItems")
            for el in g.get("itemListElement") or []:
                item = el.get("item") if isinstance(el, dict) else None
                if isinstance(item, dict) and item.get("url"):
                    items.append(item)
            return items, total, True
    return items, total, False

def distress_of(text):
    hits, bonus = [], 0
    low = (text or "").lower()
    for pat, tag in DISTRESS_PATS:
        if re.search(pat, low, re.I):
            hits.append(tag)
            bonus += int(tag.rsplit("+", 1)[1])
    return hits, min(bonus, 60)

def to_row(item, province, lat0, lng0):
    url = item.get("url") or ""
    m = re.search(r"-u(\d+)$", url.split("?")[0])
    if not m:
        return None
    offers = item.get("offers") or {}
    try:
        price = float(str(offers.get("price")).replace(",", ""))
    except (TypeError, ValueError):
        return None
    cur = (offers.get("priceCurrency") or "THB").upper()
    if cur == "THB":
        price_thb, price_usd = int(price), round(price * USD_PER_THB)
    elif cur == "USD":
        price_usd, price_thb = int(price), int(round(price / USD_PER_THB))
    else:
        return None
    size = item.get("floorSize") or {}
    try:
        sqm = float(size.get("value"))
    except (TypeError, ValueError):
        sqm = None
    if not sqm or sqm < 40:
        return None
    geo = item.get("geo") or {}
    try:
        lat, lng = float(geo.get("latitude")), float(geo.get("longitude"))
        real = 5 < lat < 21 and 95 < lng < 106
    except (TypeError, ValueError):
        lat = lng = None
        real = False
    if not real:
        lat, lng = lat0, lng0
    addr = item.get("address") or {}
    img = item.get("image") or ""
    if isinstance(img, list):
        img = img[0] if img else ""
    if isinstance(img, dict):
        img = img.get("url") or ""
    name = re.sub(r"\s+", " ", item.get("name") or "").strip()
    desc = item.get("description") or ""
    hits, bonus = distress_of(f"{name} {desc}")
    return {
        "url": url.split("?")[0],
        "id": m.group(1),
        "title": name[:160],
        "province": province,
        "locality": (addr.get("addressLocality") or "")[:40],
        "price_thb": price_thb,
        "price_usd": price_usd,
        "sqm": sqm,
        "lat": lat, "lng": lng,
        "coord_real": real,
        "img": img if isinstance(img, str) else "",
        "distress_hits": hits,
        "distress_bonus": bonus,
    }

def fetch_page(slug, page):
    """(items, total, error). error is '404', a failure string, or None."""
    url = f"https://www.fazwaz.com/land-for-sale/thailand/{slug}"
    if page > 1:
        url += f"?page={page}"
    html = ""
    for i, wait in enumerate((5000, 8000, 8000)):
        html = render(url, wait=wait)
        if html and ("404 | FazWaz" in html[:3000] or "<title>404" in html[:3000]):
            return [], None, "404"
        items, total, found = parse_list(html) if html else ([], None, False)
        if found:
            return items, total, None
        time.sleep(12 if i else 3)   # a 429 from the relay's browser clears if we wait
    return None, None, "no page (Cloudflare challenge or relay render down)"

def _absorb(rows, seen, items, province, lat0, lng0):
    new = 0
    for item in items or []:
        rec = to_row(item, province, lat0, lng0)
        if not rec or rec["id"] in seen:
            continue
        seen.add(rec["id"])
        rows.append(rec)
        new += 1
    return new

def scrape_province(name, slugs, lat0, lng0):
    rows, seen, listed, pages, err, slug, fetched = [], set(), None, 0, None, None, set()
    tried = []                       # (slug, outcome) for every candidate URL, for the diagnosis
    for candidate in slugs:
        items, total, error = fetch_page(candidate, 1)
        if error:
            tried.append((candidate, error))
            continue
        slug = candidate
        listed = total
        pages = 1
        fetched.update(i["url"] for i in items)
        _absorb(rows, seen, items, name, lat0, lng0)
        err = None
        break
    if not slug:
        h = {"listed": 0, "pages": 0, "kept": 0, "real_coord": 0, "slugs": slugs}
        said = ", then ".join(f"{c}: {'404' if e == '404' else 'relay failed'}" for c, e in tried)
        if tried and all(e == "404" for _, e in tried):
            # FazWaz retired the region: say so, but don't freeze the healthy regions over it.
            # Fix its slugs in PROVINCES (or drop it) when this shows up in the report.
            h["dead_region"] = True
            h["note"] = "every region URL was a 404: " + said
        else:
            # a relay failure is a failed region: the merge would read its held rows as sold
            h["error"] = "no page (Cloudflare challenge or relay render down): " + (said or "no region URLs")
        return rows, h
    for page in range(2, MAX_PAGES + 1):
        if listed is not None and len(rows) >= listed:
            break
        items, total, error = fetch_page(slug, page)
        pages = page
        if error:
            err = f"p{page}: {error}"
            break
        if listed is None:
            listed = total
        before = len(fetched)
        fetched.update(i["url"] for i in items)
        new = _absorb(rows, seen, items, name, lat0, lng0)
        if len(fetched) == before and listed and before < listed:
            # an empty or repeated page before the advertised count is a bad render, not the end
            err = f"p{page}: {'empty' if not items else 'repeated'} page after {before} of {listed}"
            break
        if not items or len(items) < 20 or new == 0:
            break
        time.sleep(0.5)
    h = {"listed": listed, "pages": pages, "kept": len(rows), "slug": slug,
         "real_coord": sum(1 for r in rows if r.get("coord_real"))}
    # a dead last page is fine once we already hold the count the first page advertised
    if err and listed and len(rows) >= 0.9 * listed:
        err = None
    if not err and len(fetched) >= 10 and not rows:
        err = f"parsed {len(fetched)} listings but kept none (page layout changed?)"
    if err:
        h["error"] = err
    return rows, h

def main():
    only = set(sys.argv[1:])
    out, health = {}, {}
    if only and os.path.exists(OUT):
        for r in json.load(open(OUT)):
            if r.get("province") not in only:
                out[r["id"]] = r
        if os.path.exists(HEALTH):
            health = {k: v for k, v in json.load(open(HEALTH)).items() if k not in only}
    specs = [p for p in PROVINCES if not only or p[0] in only]
    # one render at a time: two at once trips the relay's browser rate limit
    with ThreadPoolExecutor(max_workers=1) as ex:
        for (name, slugs, lat0, lng0), (rows, h) in zip(specs, ex.map(lambda s: scrape_province(*s), specs)):
            health[name] = h
            for r in rows:
                out[r["id"]] = r
            print(f"  {name:>22}: {h}", file=sys.stderr, flush=True)
    json.dump(list(out.values()), open(OUT, "w"), ensure_ascii=False)
    json.dump(health, open(HEALTH, "w"), indent=1, ensure_ascii=False)
    print(f"TOTAL {len(out)} FazWaz south rows -> {OUT}", file=sys.stderr)

if __name__ == "__main__":
    main()
