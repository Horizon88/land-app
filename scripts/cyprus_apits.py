"""Cyprus houses and villas for sale from A Place in the Sun (aplaceinthesun.com) -> listings.json.

The big Cyprus portals (Bazaraki, home.cy, BuySellCyprus, Spitogatos, Kyero, Properstar) block us;
A Place in the Sun serves plain HTML, 90 listings a page, and every card carries the map position
(data-latitude / data-longitude), the price in euros, the bedrooms, photos and a short description.

Pages /property/cyprus/{villa,houses}/propperpage/90/page/<n> until a page brings nothing new.
Rows get rb "src:apits-cy" (a re-run replaces them), cf "Cyprus", the usual coast / ski distances
(scripts/global_distances.py), and are merged only if the scrape found at least 80% of the rows
already held (a blocked or partial scrape keeps yesterday's rows instead of wiping them).

Usage: python3 scripts/cyprus_apits.py [max_pages_per_type]
"""
import html, json, os, re, subprocess, sys, time

if __package__:
    from .view_fields import VIEW_CARRY
else:
    from view_fields import VIEW_CARRY

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
BASE = "https://www.aplaceinthesun.com"
SRC = "src:apits-cy"
EUR_USD = 1.08
TYPES = {"villa": "villa", "houses": "house"}
# measured fields kept from yesterday's row when the pin hasn't moved (viewshed, history, codes, scores)
CARRY = VIEW_CARRY + ("v", "first_seen", "price_drops", "total_drop_pct",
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

def cards(page, tp):
    out = []
    for c in page.split('itemtype="http://schema.org/Residence"')[1:]:
        c = c[:c.find("</li>")] if "</li>" in c else c
        ref = re.search(r'data-reference="(AP\d+)"', c)
        href = re.search(r'href="(/property/details/[^"]+)"', c)
        lat, lon = re.search(r'data-latitude="(-?\d+\.\d+)"', c), re.search(r'data-longitude="(-?\d+\.\d+)"', c)
        eur = re.search(r"\[€([\d,]+)\]", c)
        if not (ref and href and lat and lon and eur): continue
        name = re.search(r'itemprop="name"[^>]*content="([^"]*)"', c)
        beds = re.search(r"(\d+)\s*Bed", name.group(1) if name else "")
        t = text(c)
        loc = re.search(r"itemprop='addressLocality' content=\"([^\"]*)\"", c) or re.search(r'itemprop="addressLocality" content="([^"]*)"', c)
        parts = [x.strip() for x in html.unescape(loc.group(1)).split(",")] if loc else []     # "Cyprus, Paphos, Konia"
        desc = re.search(r"(?:Apartment|Villa|House|Bungalow|Townhouse|Detached|Property)\s+(.*?)\s+£[\d,]+", t)
        imgs = list(dict.fromkeys(u.split("?")[0] for u in re.findall(r'(?:src|data-src)="(https://www\.aplaceinthesun\.com/property/media/images/[^"]+)"', c)))
        imgs = [re.sub(r"_5(?=[-.])", "_1", u) for u in imgs]       # _5 = 400 px thumbnail, _1 = full size
        out.append({"ref": ref.group(1), "u": BASE + href.group(1), "lat": float(lat.group(1)), "lon": float(lon.group(1)),
                    "eur": int(eur.group(1).replace(",", "")), "name": text(name.group(1)) if name else "", "tp": tp,
                    "beds": int(beds.group(1)) if beds else None, "region": parts[1] if len(parts) > 1 else "Cyprus",
                    "town": parts[2] if len(parts) > 2 else "", "desc": desc.group(1)[:600] if desc else "", "imgs": imgs[:10]})
    return out

def main(max_pages):
    rows, health = {}, {}
    for slug, tp in TYPES.items():
        pages = failed = 0; ended = False
        seen = set()
        for n in range(1, max_pages + 1):
            p = get(f"{BASE}/property/cyprus/{slug}/propperpage/90/page/{n}")
            if p is None: failed += 1; break
            pages += 1
            if not p: ended = True; break
            got = cards(p, tp)
            if not got: failed += 1; break
            refs = {c["ref"] for c in got}
            if refs <= seen: ended = True; break
            seen.update(refs)
            for c in got:
                rows.setdefault(c["ref"], c)
            time.sleep(1)
        if not ended and not failed: failed += 1     # stopped by the page limit, so the list is incomplete
        health[slug] = {"pages": pages, "failed": failed, "reached_end": ended}
        print(f"  {slug}: {pages} pages, {sum(1 for r in rows.values() if r['tp'] == tp)} listings" + (" (a page failed)" if failed else ""), file=sys.stderr)
    d = json.load(open(PATH))
    held = sum(1 for r in d if (r.get("rb") or "").split("+")[0] == SRC)
    if any(h["failed"] for h in health.values()) or len(rows) < max(10, held * 0.8):
        print(f"cyprus-apits: {len(rows)} scraped vs {held} held, or a page failed: kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    old = {r["u"]: r for r in d if (r.get("rb") or "").split("+")[0] == SRC}
    d = [r for r in d if (r.get("rb") or "").split("+")[0] != SRC]
    today = time.strftime("%Y-%m-%d"); out = []
    for c in rows.values():
        usd = int(c["eur"] * EUR_USD)
        row = {"cf": "Cyprus", "rg": c["region"][:40], "a": c["town"][:40], "tp": c["tp"], "t": c["tp"], "beds": c["beds"],
                    "usd": usd, "cur": "EUR", "lp": str(c["eur"]), "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
                    "u": c["u"], "name": c["name"] + (f", {c['town']}" if c["town"] else ""), "desc": c["desc"], "imgs": c["imgs"],
                    "perks": [], "r": 50, "rb": SRC, "source": "A Place in the Sun", "foreign_note": FOREIGN,
                    "first_seen": today}
        prev = old.get(c["u"])
        if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
            for k in CARRY:
                if k in prev: row[k] = prev[k]
        elif prev:
            row["first_seen"] = prev.get("first_seen") or today      # moved pin: keep the date, re-measure the view
        out.append(row)
    json.dump(d + out, open(PATH, "w"), separators=(",", ":"), ensure_ascii=False)
    print(f"cyprus-apits: {len(out)} Cyprus houses and villas merged ({held} before)", file=sys.stderr)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH], check=True)

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)
