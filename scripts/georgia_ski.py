"""Georgia (the country) ski-resort houses, chalets and plots -> listings.json.

Resorts: Gudauri (with Kudebi / Sadzele / Kobi), Bakuriani (Didveli, Kokhta-Mitarbi, Crystal),
Mestia (Hatsvali, Tetnuldi) and Goderdzi. Their lift-bottom stations (measured from OpenSkiMap)
are the region "GE" entries in scripts/ski_resorts.json; a listing is kept only within 15 km of one
(20 km for the Svaneti resorts, Mestia town sits ~8 km from Hatsvali), and rg is the resort area.

Source (as of Dec 2026): geplace.com /en/{gudauri,bakuriani,goderdzi,stepantsminda}, plain HTML.
The location page has a JSON-LD ItemList; each house / plot detail page has JSON-LD (pin, price,
photos) and a "Land status" field, kept because foreigners cannot own agricultural land. Every row
shows its status in the app: warn "🚜 agricultural, foreigners can't own", perk "✅ non-agricultural
land", or warn "land status unknown, check the registry".
Not used: korter.ge is excluded by owner decision (it sits behind a Cloudflare challenge, and we
don't route it through the relay's headless browser); myhome.ge and ss.ge are Cloudflare-blocked
and not called; sivrce.ge loads its listings client-side; geplace has no Mestia listings.
Apartments, hotels and other commercial buildings are skipped.
Villas are stored as tp "house" with t "villa" (clean_listings.py takes a house's acres from plot_m2).

Rows get rb "src:georgia-ski-geplace" (a re-run replaces only rows whose rb starts with
"src:georgia-ski"; the JamesEdition "src:je-alpine-georgia" rows are never touched), cf "Georgia",
and the usual coast / ski distances (scripts/global_distances.py).

Guards: exit 2 and keep the old rows if any page failed to load or parse (a geplace detail page
that 404s is only skipped), a price is in an unknown currency, or the scrape found fewer than 80% of
the georgia-ski rows already held (with 14 held, 12 are needed), or it found no rows at all (the
only floor; a first run with 0 held needs 1 row). Nothing is written on a partial scrape; the file
is replaced atomically.

Usage: python3 scripts/georgia_ski.py
"""
import html, json, math, os, re, subprocess, sys, time

if __package__:
    from .view_fields import VIEW_CARRY
else:
    from view_fields import VIEW_CARRY

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
SRC = "src:georgia-ski"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
FX = {"USD": 1.0, "EUR": 1.08, "GEL": 0.37}
GEPLACE_TOWNS = ("gudauri", "bakuriani", "goderdzi", "stepantsminda")
with open(os.path.join(ROOT, "scripts", "ski_resorts.json")) as f:
    RESORTS = [r for r in json.load(f) if r.get("region") == "GE"]
# measured fields kept from yesterday's row when the pin hasn't moved (viewshed, history, codes, scores)
CARRY = VIEW_CARRY + ("v", "first_seen", "price_drops", "total_drop_pct",
                      "distress", "distress_breakdown", "code", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = ("Georgia: foreigners can buy houses, apartments and non-agricultural land freely, in their own name. "
           "Agricultural land: foreigners cannot own it (constitution, 2017; only a Georgian citizen or company). "
           "Property worth USD 150,000+ qualifies for a residence permit. Transfer is a cheap registry fee; "
           "property tax up to 1% only above a household income threshold.")
AGRI = "🚜 agricultural, foreigners can't own"
NON_AGRI = "✅ non-agricultural land"
UNKNOWN = "land status unknown, check the registry"

def km(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def nearest_resort(lat, lon):
    r = min(RESORTS, key=lambda s: km(lat, lon, s["lat"], s["lon"]))
    return r, km(lat, lon, r["lat"], r["lon"])

def curl(url, timeout=60):
    p = subprocess.run(["curl", "-s", "-L", "-m", str(timeout), "-A", UA, "-H", "Accept-Language: en-US,en;q=0.9",
                        "-w", "\n%{http_code}", url], capture_output=True, text=True, errors="replace")
    body, _, status = p.stdout.rpartition("\n")
    return (status if p.returncode == 0 else "000"), body

def text(s): return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

# ---------------------------------------------------------------- geplace.com
def jsonld(page):
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try: j = json.loads(m.group(1))
        except ValueError: continue
        out += j.get("@graph", [j]) if isinstance(j, dict) else j
    return out

def geplace_get(url):
    for i in range(3):
        status, body = curl(url)
        if status == "200" and "application/ld+json" in body: return body
        if status == "404": return ""
        time.sleep(5 * (i + 1))
    return None

def classify(name, desc):
    n = name.lower()
    if re.search(r"apartment|flat\b|studio|aparthotel|penthouse", n): return None
    if re.search(r"hotel|guest ?house|casino|restaurant|commercial", n): return None
    if re.search(r"house project", n): return "land"
    if re.search(r"villa", n): return "villa"     # stored as tp "house", t "villa"
    if re.search(r"cottage|house|chalet|home|townhouse|duplex|triplex", n): return "house"
    if re.search(r"buildings?\b|business|complex", n): return None
    if re.search(r"plot|land", n): return "land"
    if re.search(r"cottage|house|chalet", desc[:200].lower()): return "house"
    return None

def sqm(v):
    """'300 м²' / '0.5 ha' -> m², None for an empty or unknown unit."""
    m = re.match(r"\s*([\d][\d,. ]*)\s*(м²|m²|m2|sq\.? ?m|sqm|кв\.? ?м|ha|га|sotka|сот\w*)?", v or "", re.I)
    if not m or not m.group(2): return None
    try: n = float(m.group(1).replace(",", "").replace(" ", "").rstrip("."))
    except ValueError: return None
    u = m.group(2).lower()
    return n * (10000 if u in ("ha", "га") else 100 if u.startswith(("sot", "сот")) else 1)

def geplace(health):
    out, done = [], set()       # a URL listed under two towns is read once
    for town in GEPLACE_TOWNS:
        items, failed, pages, advertised = {}, 0, 0, None
        for n in range(1, 6):
            p = geplace_get(f"https://geplace.com/en/{town}" + (f"?page={n}" if n > 1 else ""))
            if p is None or (p == "" and n == 1): failed += 1; break
            pages += 1
            if not p: break
            graph = jsonld(p)
            coll = next((g for g in graph if g.get("@type") == "CollectionPage"), None)
            lst = next((g for g in graph if g.get("@type") == "ItemList"), None)
            if not coll: failed += 1; break
            m = re.search(r"(\d+) propert", coll.get("description") or "")
            advertised = int(m.group(1)) if m else 0
            new = 0
            for it in (lst or {}).get("itemListElement") or []:
                if it.get("url") and it["url"] not in items: items[it["url"]] = it.get("item") or {}; new += 1
            if not new or len(items) >= advertised: break
            time.sleep(2)
        if not failed and len(items) < (advertised or 0): failed += 1
        kept = skipped = 0
        for url, it in items.items():
            if failed: break
            if url in done: continue
            done.add(url)
            tp = classify(it.get("name") or "", it.get("description") or "")
            if not tp: skipped += 1; continue
            time.sleep(2)
            p = geplace_get(url)
            if p == "": skipped += 1; print(f"  geplace: {url} is gone (404), skipped", file=sys.stderr); continue
            listing = next((g for g in jsonld(p or "") if g.get("@type") == "RealEstateListing"), None)
            if not listing: failed += 1; print(f"  geplace: no listing data on {url}", file=sys.stderr); break
            geo, offer = listing.get("geo") or {}, listing.get("offers") or {}
            if geo.get("latitude") is None or not offer.get("price"): skipped += 1; continue
            t = " | ".join(text(x) for x in re.split(r"<[^>]+>", re.sub(r"<script.*?</script>|<style.*?</style>", "", p, flags=re.S)) if text(x))
            field = lambda k: (re.search(rf"\| {k} \| ([^|]+)", t) or [None, None])[1]
            d = re.search(r"\| Description \| (.*?) \| (?:Amenities|Request|Listing number)", t)
            desc = d.group(1) if d else text(listing.get("description"))
            area = sqm(field("Total area"))
            living = sqm(field("Living area")) or area
            plot = sqm(field("Land area"))
            size_first = r"(\d[\d,. ]*)\s*(?:sq\.?\s*m|m²|m2|sqm)\.?\s*(?:land )?(?:plot|land)"
            size_after = r"(?:land|plot)(?: plot)?(?: area| size)?(?: of| is)?\s*(\d[\d,. ]*)\s*(?:sq\.?\s*m|m²|m2|sqm)"
            m = re.search(size_first, listing.get("name") or "", re.I) or re.search(size_after, listing.get("name") or "", re.I) \
                or re.search(size_after, desc, re.I) or re.search(size_first, desc, re.I)
            if m and not plot:
                try: plot = float(m.group(1).replace(",", "").replace(" ", "").rstrip("."))
                except ValueError: plot = None
            if tp == "land": plot = plot or area
            rooms = re.search(r"(\d+)", field("Bedrooms") or field("Rooms") or "")
            out.append({"src": "geplace", "u": url, "lat": float(geo["latitude"]), "lon": float(geo["longitude"]),
                        "price": float(offer["price"]), "cur": (offer.get("priceCurrency") or "USD").upper(),
                        "tp": "land" if tp == "land" else "house",
                        "kind": tp, "living_m2": living if tp != "land" else None, "plot_m2": plot,
                        "beds": int(rooms.group(1)) if rooms else None, "name": text(listing.get("name")),
                        "a": ((listing.get("address") or {}).get("addressLocality") or "")[:40], "town": town.title(),
                        "imgs": [u for u in listing.get("image") or [] if isinstance(u, str)][:10], "desc": desc[:600],
                        "land_status": (field("Land status") or "").strip() or None})
            kept += 1
        health[f"geplace/{town}"] = {"pages": pages, "failed": failed, "listings": len(items), "advertised": advertised}
        print(f"  geplace {town}: {len(items)} of {advertised} listings, {kept} houses / plots read, {skipped} skipped"
              + (" (FAILED)" if failed else ""), file=sys.stderr)
    return out

# ---------------------------------------------------------------- merge
def agricultural(c):
    """True when the site says the land is agricultural (the "Land status" field, else the description)."""
    st = c.get("land_status") or ""
    if st: return bool(re.search(r"agricult", st, re.I)) and not re.search(r"non[- ]?agricult", st, re.I)
    return bool(re.search(r"(?:land |plot )?status (?:is )?agricultural|\bagricultural (?:land|plot|status|purpose)", c.get("desc") or "", re.I)) \
        and not re.search(r"non[- ]?agricultural", c.get("desc") or "", re.I)

def main():
    health = {}
    raw = geplace(health)
    odd = [c for c in raw if c["cur"] not in FX]
    if odd:     # an unknown currency is a parse failure, never read as USD
        health["currency"] = {"failed": len(odd)}
        print(f"  unknown currency on {len(odd)} rows: {sorted({c['cur'] for c in odd})}", file=sys.stderr)
        raw = [c for c in raw if c["cur"] in FX]
    far = 0; rows = []
    for c in raw:
        res, dist = nearest_resort(c["lat"], c["lon"])
        if dist > res.get("max_km", 15): far += 1; continue
        c["resort"], c["base_km"] = res, dist
        rows.append(c)
    print(f"georgia-ski: {len(raw)} read, {far} more than 15 km (Svaneti 20 km) from a lift base, {len(rows)} kept", file=sys.stderr)
    d = json.load(open(PATH))
    mine = lambda r: (r.get("rb") or "").split("+")[0].startswith(SRC)
    held = sum(1 for r in d if mine(r))
    if any(h["failed"] for h in health.values()) or not rows or len(rows) < held * 0.8:
        bad = [k for k, h in health.items() if h["failed"]]
        print(f"georgia-ski: {len(rows)} scraped vs {held} held" + (f", failed: {', '.join(bad)}" if bad else "")
              + ": kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    old = {r["u"]: r for r in d if mine(r)}
    d = [r for r in d if not mine(r)]
    today = time.strftime("%Y-%m-%d"); out = []
    for c in rows:
        usd = int(c["price"] * FX[c["cur"]])
        agri = agricultural(c)
        stated = bool(c.get("land_status")) or agri
        warn = [AGRI] if agri else [] if stated else [UNKNOWN]
        perks = [NON_AGRI] if stated and not agri else []
        m2 = c["plot_m2"] if c["tp"] == "land" else c["living_m2"]
        row = {"cf": "Georgia", "rg": c["resort"]["area"], "a": c["a"] or c["town"], "tp": c["tp"], "t": c["kind"],
               "beds": c["beds"], "usd": usd, "cur": c["cur"], "lp": str(int(c["price"])),
               "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "u": c["u"], "name": c["name"][:180], "desc": c["desc"],
               "imgs": c["imgs"], "perks": perks, "r": 50, "rb": f"{SRC}-{c['src']}", "v": "mountain",
               "source": "geplace.com",
               "base_km": round(c["base_km"], 2), "base_r": c["resort"]["name"],
               "ski_km": round(c["base_km"], 2), "ski_r": c["resort"]["name"],
               "foreign_friction": -40 if agri else 0, "foreign_note": FOREIGN, "first_seen": today}
        if m2: row["m2"] = m2
        if c["tp"] != "land" and c.get("living_m2"): row["living_m2"] = c["living_m2"]
        if c.get("plot_m2"): row["plot_m2"] = c["plot_m2"]; row["ac"] = round(c["plot_m2"] / 4046.86, 3)
        if c.get("land_status"): row["land_status"] = c["land_status"]
        if agri: row["ag_land"] = True
        if warn: row["warn"] = warn
        prev = old.get(c["u"])
        if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
            for k in CARRY:
                if k in prev: row[k] = prev[k]
        elif prev:
            row["first_seen"] = prev.get("first_seen") or today      # moved pin: keep the date, re-measure the view
        out.append(row)
    with open(PATH + ".tmp", "w") as f:
        json.dump(d + out, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(PATH + ".tmp", PATH)
    by = {}
    for r in out: by[(r["rb"], r["rg"])] = by.get((r["rb"], r["rg"]), 0) + 1
    print(f"georgia-ski: {len(out)} Georgia ski houses / plots merged ({held} before): "
          + ", ".join(f"{k[0].split('-')[-1]} {k[1]} {v}" for k, v in sorted(by.items())), file=sys.stderr)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH], check=True)

if __name__ == "__main__":
    main()
