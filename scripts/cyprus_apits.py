"""Cyprus houses, villas, townhouses and land from A Place in the Sun (aplaceinthesun.com) -> listings.json.

The big Cyprus portals (Bazaraki, home.cy, BuySellCyprus, Spitogatos, Kyero, Properstar) block us;
A Place in the Sun serves plain HTML, 90 listings a page, and every card carries the map position
(data-latitude / data-longitude), the price in euros, the bedrooms, photos and a short description.

Searches (TYPES): /property/cyprus/{villa,houses,townhouse}/propperpage/90/page/<n>, and the
all-types search /property/cyprus/propperpage/90/page/<n> for the "Land" and "Plot" cards (the site
has no land type of its own; its type filter is house/villa, apartment, townhouse, mobile home,
commercial, other). Each search is read until a page brings nothing new or the site's "Page not
found"; MAX_PAGES only guards against a runaway loop (the all-types search is ~135 pages).
A plot's size comes from its blurb ("1,633 m²", "552 sq.m") when it states one.

Rows get rb "src:apits-cy", cf "Cyprus", and the usual coast / ski distances
(scripts/global_distances.py). Health is per search: a search that failed (a page did not load,
had no cards or hit MAX_PAGES) or found < 80% of its rows already held (10+ held) keeps its old
rows; the other searches still replace theirs, and the run exits 2.

Usage: python3 scripts/cyprus_apits.py [max_pages_per_search]
"""
import html, json, os, re, subprocess, sys, time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
BASE = "https://www.aplaceinthesun.com"
SRC = "src:apits-cy"
EUR_USD = 1.08
MAX_PAGES = 400
# search -> (path, tp, t, card names kept or None for all); the first search that lists a card owns it
TYPES = {"villa": ("/property/cyprus/villa", "villa", "villa", None),
         "houses": ("/property/cyprus/houses", "house", "house", None),
         "townhouse": ("/property/cyprus/townhouse", "house", "townhouse", None),
         "land": ("/property/cyprus", "land", "land", re.compile(r"(?:Land|Plot)\b"))}
OWNER = {(tp, t): slug for slug, (_, tp, t, _) in TYPES.items()}
# measured fields kept from yesterday's row when the pin hasn't moved (viewshed, history, codes, scores)
CARRY = ("view_deg", "view_near_km", "elev_m", "prom_m", "view_score", "v", "first_seen", "price_drops", "total_drop_pct",
         "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = ("Cyprus: EU citizens buy freely. Non-EU buyers need permission from the District Officer (routine for one home: "
           "one house or apartment, or land up to about 4,000 m2 for a home); transfer fees 3-8% (halved when no VAT is paid), "
           "VAT 19% on new builds (5% for a first home), no annual property tax since 2017.")

def get(url):
    for i in range(3):
        p = subprocess.run(["curl", "-s", "-L", "-m", "60", "-A", "Mozilla/5.0", "-w", "\n%{http_code}", url], capture_output=True, text=True)
        out, _, status = p.stdout.rpartition("\n")
        # a transfer cut short (curl 18 partial file, 28 timeout) can still hold some cards: only a finished page counts
        if p.returncode == 0 and out.rstrip().endswith("</html>"):
            if status == "200" and "schema.org/Residence" in out:
                return out
            if status in ("200", "404") and "Page not found" in out:
                return ""
        time.sleep(5 * (i + 1))
    return None

def text(s): return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

def cards(page, tp, kind=None, keep=None):
    out = []
    for c in page.split('itemtype="http://schema.org/Residence"')[1:]:
        c = c[:c.find("</li>")] if "</li>" in c else c
        ref = re.search(r'data-reference="(AP\d+)"', c)
        href = re.search(r'href="(/property/details/[^"]+)"', c)
        lat, lon = re.search(r'data-latitude="(-?\d+\.\d+)"', c), re.search(r'data-longitude="(-?\d+\.\d+)"', c)
        eur = re.search(r"\[€([\d,]+)\]", c)
        if not (ref and href and lat and lon and eur): continue
        name = re.search(r'itemprop="name"[^>]*content="([^"]*)"', c)
        if keep and not keep.match(re.sub(r"^\d+ Bed ", "", name.group(1) if name else "")): continue
        beds = re.search(r"(\d+)\s*Bed", name.group(1) if name else "")
        t = text(c)
        loc = re.search(r"itemprop='addressLocality' content=\"([^\"]*)\"", c) or re.search(r'itemprop="addressLocality" content="([^"]*)"', c)
        parts = [x.strip() for x in html.unescape(loc.group(1)).split(",")] if loc else []     # "Cyprus, Paphos, Konia"
        desc = re.search(r"(?:Apartment|Villa|House|Bungalow|Townhouse|Detached|Property|Land|Plot)\s+(.*?)\s+£[\d,]+", t)
        size = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(?:m²|m2|sq\.? ?m\b|sqm|square met)", desc.group(1) if desc else "", re.I)
        imgs = list(dict.fromkeys(u.split("?")[0] for u in re.findall(r'(?:src|data-src)="(https://www\.aplaceinthesun\.com/property/media/images/[^"]+)"', c)))
        imgs = [re.sub(r"_5(?=[-.])", "_1", u) for u in imgs]       # _5 = 400 px thumbnail, _1 = full size
        out.append({"ref": ref.group(1), "u": BASE + href.group(1), "lat": float(lat.group(1)), "lon": float(lon.group(1)),
                    "eur": int(eur.group(1).replace(",", "")), "name": text(name.group(1)) if name else "", "tp": tp, "t": kind or tp,
                    "plot_m2": float(size.group(1).replace(",", "")) if tp == "land" and size else None,
                    "beds": int(beds.group(1)) if beds else None, "region": parts[1] if len(parts) > 1 else "Cyprus",
                    "town": parts[2] if len(parts) > 2 else "", "desc": desc.group(1)[:600] if desc else "", "imgs": imgs[:10]})
    return out

def owner(r):
    if (r.get("rb") or "").split("+")[0] != SRC: return None
    return OWNER.get((r.get("tp"), r.get("t")), "other")

def main(max_pages=MAX_PAGES):
    rows, health = {}, {}
    for slug, (path, tp, t, keep) in TYPES.items():
        pages = failed = 0; ended = False
        seen = set()
        for n in range(1, max_pages + 1):
            p = get(f"{BASE}{path}/propperpage/90/page/{n}")
            if p is None: failed += 1; break
            pages += 1
            if not p: ended = True; break
            if "schema.org/Residence" not in p: failed += 1; break
            got = cards(p, tp, t, keep)
            refs = set(re.findall(r'data-reference="(AP\d+)"', p))
            if not refs: failed += 1; break
            if refs <= seen: ended = True; break
            seen.update(refs)
            for c in got:
                rows.setdefault(c["ref"], dict(c, slug=slug))
            time.sleep(1)
        if not ended and not failed: failed += 1     # stopped by the page limit, so the list is incomplete
        health[slug] = {"pages": pages, "failed": failed, "reached_end": ended}
        print(f"  {slug}: {pages} pages, {sum(1 for r in rows.values() if r['slug'] == slug)} listings"
              + (" (a page failed)" if failed else ""), file=sys.stderr)
    with open(PATH) as f:
        d = json.load(f)
    held = {slug: sum(1 for r in d if owner(r) == slug) for slug in TYPES}
    for slug, h in health.items():
        got = sum(1 for r in rows.values() if r["slug"] == slug)
        if not h["failed"] and got < held[slug] * 0.8 and held[slug] >= 10:
            print(f"  {slug}: {got} scraped vs {held[slug]} held, kept the old rows", file=sys.stderr)
            h["failed"] = 1
    ok = {slug for slug, h in health.items() if not h["failed"]}
    rows = {ref: c for ref, c in rows.items() if c["slug"] in ok}
    if not rows:
        print(f"cyprus-apits: every search failed: kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    new_urls = {c["u"] for c in rows.values()}
    old = {r["u"]: r for r in d if owner(r) is not None}
    d = [r for r in d if owner(r) is None or (owner(r) not in ok and r["u"] not in new_urls)]
    kept = sum(1 for r in d if owner(r) is not None)
    today = time.strftime("%Y-%m-%d"); out = []
    for c in rows.values():
        usd = int(c["eur"] * EUR_USD)
        row = {"cf": "Cyprus", "rg": c["region"][:40], "a": c["town"][:40], "tp": c["tp"], "t": c["t"], "beds": c["beds"],
                    "usd": usd, "cur": "EUR", "lp": str(c["eur"]), "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
                    "u": c["u"], "name": c["name"] + (f", {c['town']}" if c["town"] else ""), "desc": c["desc"], "imgs": c["imgs"],
                    "perks": [], "r": 50, "rb": SRC, "source": "A Place in the Sun", "foreign_note": FOREIGN,
                    "first_seen": today}
        if c["plot_m2"]:
            row.update(m2=c["plot_m2"], plot_m2=c["plot_m2"], ac=round(c["plot_m2"] / 4046.86, 3))
        prev = old.get(c["u"])
        if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
            for k in CARRY:
                if k in prev: row[k] = prev[k]
        elif prev:
            row["first_seen"] = prev.get("first_seen") or today      # moved pin: keep the date, re-measure the view
        out.append(row)
    with open(PATH + ".tmp", "w") as f:
        json.dump(d + out, f, separators=(",", ":"), ensure_ascii=False)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH + ".tmp"], check=True)
    os.replace(PATH + ".tmp", PATH)
    print(f"cyprus-apits: {len(out)} Cyprus houses, villas and plots merged, {kept} kept from failed searches "
          f"({sum(held.values())} before)", file=sys.stderr)
    if len(ok) < len(TYPES): sys.exit(2)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else MAX_PAGES)
