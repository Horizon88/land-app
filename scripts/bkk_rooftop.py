"""Bangkok condos for sale, ONLY in buildings with a rooftop / sky pool -> listings.json.

Source: PropertyHub (propertyhub.in.th), read through the relay (direct requests get 403 after a few hits).
  1. Every page of "condo for sale in Bangkok" (60 units a page): unit, project, price, size, floor.
  2. Each project page once: facilities (pool yes / no), location, floors, description.
  3. Projects with a pool: look for rooftop evidence, in English and Thai, in the project description,
     every unit title, and up to 2 unit pages per project (agents list the building features there):
     "rooftop pool", "sky pool", "infinity pool on the 38th floor" (counted when that floor is in the
     top two floors of the building), "สระว่ายน้ำบนดาดฟ้า", "สระว่ายน้ำชั้นดาดฟ้า"...
  4. Units in rooftop-pool buildings become rows: tp "apartment", rb "src:bkk-rooftop",
     rooftop_pool true, pool_evidence (the sentence that proved it).
Pages are cached in data/raw/bkk_rooftop_cache.json.gz, so a daily run only reads new projects / units.
Usage: python3 scripts/bkk_rooftop.py [max_list_pages]
"""
import gzip, html, json, os, re, subprocess, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
if __package__:
    from . import shards
else:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
CACHE = os.path.join(ROOT, "data", "raw", "bkk_rooftop_cache.json.gz")
RELAY = "https://landrelay.flag-theory.workers.dev/?url="
BASE = "https://propertyhub.in.th"
IMG = "https://bcdn.propertyhub.in.th"
SRC = "src:bkk-rooftop"
THB_USD = 1 / 33.0

# up to 3 plain words between "rooftop/sky" and "pool", none of them another facility (sky garden, sky jacuzzi...)
_W = r"(?:[\s\-&]+(?!garden|jacuz|cinema|lounge|bar\b|gym|fitness|terrace|deck|yard|walk|bbq|kitchen|library|park)[A-Za-z'’]+){0,3}?[\s\-]*"
ROOF = re.compile(r"\b(?:roof[\s-]?top|roof|sky(?!\s?line|\s?train|\s?view|\s?walk)|top[\s-]?floor)" + _W + r"(?:infinity\s|lap\s|swimming\s)?pool|"
                  r"\bpool\s+(?:is\s+)?(?:on|at)\s+(?:the\s+)?(?:roof[\s-]?top|roof|top\s+floor)|"
                  r"(?:ดาดฟ้า|ชั้นบนสุด)[^\s,.*•|]{0,10}สระ|สระว่ายน้ำ[^\s,.*•|]{0,8}(?:ดาดฟ้า|ชั้นบนสุด)|สกายพูล", re.I)
FLOOR_POOL = re.compile(r"\bpool\s+(?:is\s+)?(?:on|at)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\s*floor|"
                        r"\b(\d{1,2})(?:st|nd|rd|th)[\s-]floor\s+(?:infinity\s|swimming\s|sky\s)?pool", re.I)

def get(url, tries=3):
    for i in range(tries):
        out = subprocess.run(["curl", "-s", "--max-time", "70", RELAY + urllib.parse.quote(url, safe="")],
                             capture_output=True, text=True).stdout
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', out, re.S)
        if m:
            try: return json.loads(m.group(1))["props"]["pageProps"]
            except Exception: pass
        time.sleep(5 * (i + 1))
    return None

def text(s): return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

def evidence(s, floors):
    """The sentence that shows the pool is on the roof, or None."""
    s = text(s)
    m = ROOF.search(s)
    if m:
        a = max(0, m.start() - 60); return s[a:m.end() + 40].strip()
    for m in FLOOR_POOL.finditer(s):
        f = int(m.group(1) or m.group(2))
        if floors and f >= floors - 1 and f >= 8:
            a = max(0, m.start() - 40); return s[a:m.end() + 30].strip()
    return None

def load_cache():
    try: return json.load(gzip.open(CACHE, "rt"))
    except Exception: return {"pages": {}, "projects": {}, "units": {}}

def save(c):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    tmp = CACHE + ".tmp"                     # write then rename, so a crash never leaves a broken cache
    with gzip.open(tmp, "wt") as f: json.dump(c, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, CACHE)

def unit_row(x):
    pr = ((x.get("price") or {}).get("forSale") or {}).get("price")
    ri = x.get("roomInformation") or {}; p = x.get("project") or {}
    return {"id": x["id"], "slug": x.get("slug"), "title": x.get("title") or "", "pslug": p.get("slug"), "pname": p.get("nameEnglish") or p.get("name"),
            "addr": p.get("address"), "thb": pr, "beds": ri.get("numberOfBed"), "baths": ri.get("numberOfBath"), "sqm": ri.get("roomArea"),
            "floor": ri.get("onFloor"), "cover": x.get("coverPicture"), "updated": x.get("updatedAt")}

def main(max_pages):
    c = load_cache(); today = time.strftime("%Y-%m-%d")
    # 1. list pages (re-read each run: prices and units change). Page 1 tells the page count.
    first = get(f"{BASE}/en/condo-for-sale/bangkok")
    total = ((first or {}).get("listings") or {}).get("pagination", {}).get("totalCount", 0)
    npages = min(max_pages, (total + 59) // 60) if total else 0
    print(f"bkk-rooftop: {total} Bangkok condos for sale, reading {npages} pages", file=sys.stderr)
    units = {}
    def page(i):
        pp = first if i == 1 else get(f"{BASE}/en/condo-for-sale/bangkok?page={i}")
        return [unit_row(x) for x in ((pp or {}).get("listings") or {}).get("listings", []) if x.get("id")] if pp else None
    with ThreadPoolExecutor(max_workers=4) as ex:
        failed_pages = 0
        for i, rows in enumerate(ex.map(page, range(1, npages + 1)), 1):
            if rows is None: failed_pages += 1
            for r in rows or []: units[r["id"]] = r
            if i % 100 == 0: print(f"  page {i}/{npages}: {len(units)} units", file=sys.stderr)
    # 2. project pages (cached for good: facilities rarely change)
    slugs = sorted({u["pslug"] for u in units.values() if u["pslug"]} - set(c["projects"]))
    print(f"bkk-rooftop: {len(units)} units in {len({u['pslug'] for u in units.values()})} projects; {len(slugs)} project pages to read", file=sys.stderr)
    def proj(s):
        pp = get(f"{BASE}/en/condo-for-sale/project-{urllib.parse.quote(s)}")
        p = (pp or {}).get("project")
        if not p: return s, None
        info = p.get("projectInfo") or {}
        try: floors = max(int(x) for x in re.findall(r"\d+", str(info.get("buildingsFloors") or "")))
        except ValueError: floors = None
        pics = [IMG + g["pictureUrl"] for grp in (p.get("pictureByGroup") or {}).values() for g in (grp or []) if g.get("pictureUrl")]
        return s, {"name": p.get("nameEnglish") or p.get("name"), "pool": bool((p.get("facilities") or {}).get("pool")), "floors": floors,
                   "year": info.get("completedYear"), "units": info.get("totalUnits"), "lat": (p.get("location") or {}).get("lat"),
                   "lon": (p.get("location") or {}).get("lng"), "addr": p.get("address"), "desc": text(p.get("description"))[:3000], "pics": pics[:12]}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, (s, v) in enumerate(ex.map(proj, slugs), 1):
            if v: c["projects"][s] = v
            if i % 200 == 0: save(c); print(f"  project {i}/{len(slugs)}", file=sys.stderr)
    save(c)
    # 3. rooftop evidence
    by_proj = {}
    for u in units.values(): by_proj.setdefault(u["pslug"], []).append(u)
    need = []
    for s, us in by_proj.items():
        p = c["projects"].get(s)
        if not p or not p["pool"] or "roof" in p: continue
        ev = evidence(p["desc"], p["floors"]) or next((evidence(u["title"], p["floors"]) for u in us if evidence(u["title"], p["floors"])), None)
        if ev: p["roof"] = ev; p["roof_src"] = "PropertyHub project / unit title"; continue
        # unit pages: agents with long templated posts list building features; try the 2 longest titles
        need.append((s, [u for u in sorted(us, key=lambda u: -len(u["title"]))[:2]]))
    print(f"bkk-rooftop: reading unit pages for {len(need)} pool projects", file=sys.stderr)
    def unit_pages(job):
        """Runs in a worker: reads pages but never touches the cache (the main thread does)."""
        s, us = job; p = c["projects"][s]; got = {}
        for u in us:
            key = u["id"]
            t = c["units"].get(key)
            if key not in c["units"]:
                pp = get(f"{BASE}/en/listings/{urllib.parse.quote(u['slug'] or '')}---{u['id']}")
                t = got[key] = text(((pp or {}).get("listing") or {}).get("detail"))[:4000] if pp else None
            ev = evidence(t or "", p["floors"])
            if ev: return s, ev, got
        return s, None, got
    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, (s, ev, got) in enumerate(ex.map(unit_pages, need), 1):
            c["units"].update(got)
            c["projects"][s]["roof"] = ev or ""
            if ev: c["projects"][s]["roof_src"] = "agent's unit description"
            if i % 200 == 0: save(c); print(f"  unit pages {i}/{len(need)}", file=sys.stderr)
    save(c)
    # 4. rows. Guard first: the merge below replaces every BKK row, so a blocked or partial scrape would
    # read as "everything sold". On 9 Dec 2026 PropertyHub's bot wall did exactly that (0 units -> 4,632 rows
    # wiped). Refuse unless the list was fully read and the unit count is at least 80% of what we hold.
    held = sum(1 for r in shards.read_json(PATH) if r.get("rb", "").split("+")[0] == SRC)
    if not npages or failed_pages or len(units) < held * 0.8:
        print(f"bkk-rooftop: scrape incomplete ({len(units)} units, {failed_pages if npages else 'all'} list pages failed, "
              f"{held} rows held): kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    roofs = {s: p for s, p in c["projects"].items() if p.get("roof")}
    d = [r for r in shards.read_json(PATH) if r.get("rb", "").split("+")[0] != SRC]
    old = {r.get("u"): r for r in shards.read_json(PATH) if r.get("rb", "").split("+")[0] == SRC}
    rows = []
    for u in units.values():
        p = roofs.get(u["pslug"])
        if not p or not u["thb"] or not p.get("lat"): continue
        url = f"{BASE}/en/listings/{u['slug']}---{u['id']}"
        usd = int(u["thb"] * THB_USD); sqm = u["sqm"] if u["sqm"] and 15 <= u["sqm"] <= 1500 else None   # typos like 24,450,000,000 m²
        fl = str(u["floor"] or "")
        hi = p["floors"] and re.match(r"\d+", fl) and int(re.match(r"\d+", fl).group()) >= p["floors"] - 3
        perks = []                                   # the pool proof is shown on its own line (pool_evidence)
        if p.get("floors"): perks.append(f"🏢 {p['floors']}-floor building" + (f", built {p['year']}" if p.get("year") else ""))
        if hi: perks.append(f"🌆 high floor ({fl} of {p['floors']})")
        imgs = ([IMG + u["cover"]] if u.get("cover") else []) + p.get("pics", [])
        rows.append({"cf": "Thailand", "rg": "Bangkok", "a": (p.get("addr") or u.get("addr") or "Bangkok").replace(" Bangkok", "")[:40],
                     "tp": "apartment", "t": "apartment", "beds": u["beds"], "baths": u["baths"], "m2": sqm, "floor": fl or None,
                     "usd": usd, "upm": round(usd / sqm) if sqm else None, "cur": "THB", "lp": str(int(u["thb"])),
                     "lat": round(p["lat"], 5), "lon": round(p["lon"], 5), "u": url, "name": f"{p['name']} · {u['beds'] or '?'} bed {sqm or '?'} m² · floor {fl or '?'}",
                     "desc": u["title"][:300], "imgs": imgs[:12], "perks": perks, "project": p["name"], "rooftop_pool": True,
                     "pool_evidence": p["roof"][:300], "pool_evidence_src": p.get("roof_src"), "building_floors": p.get("floors"),
                     "r": 55 + (10 if hi else 0), "rb": SRC, "source": "PropertyHub",
                     "first_seen": (old.get(url) or {}).get("first_seen") or today,
                     "foreign_note": "Condo: foreigners may own units freehold within the 49% foreign quota (money must arrive from abroad, FET form)."})
    if len(rows) < held * 0.8:      # measure what will actually replace the held rows, not all scraped condos
        print(f"bkk-rooftop: only {len(rows)} rooftop-pool rows built vs {held} held: kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    shards.write_json(PATH, d + rows, separators=(",", ":"), ensure_ascii=False)
    pools = sum(1 for p in c["projects"].values() if p["pool"])
    print(f"bkk-rooftop: {len(roofs)} rooftop-pool buildings of {pools} with a pool; {len(rows)} units for sale in them", file=sys.stderr)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100000)
