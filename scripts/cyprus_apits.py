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
import html, os, re, subprocess, sys, time

if __package__:
    from .listings_update import edit_listings
    from .view_fields import VIEW_CARRY
else:
    from listings_update import edit_listings
    from view_fields import VIEW_CARRY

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
CARRY = VIEW_CARRY + ("v", "first_seen", "price_drops", "total_drop_pct",
                      "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = ("Cyprus: EU citizens buy freely. Non-EU buyers need permission from the District Officer (routine for one home: "
           "one house or apartment, or land up to about 4,000 m2 for a home); transfer fees 3-8% (halved when no VAT is paid), "
           "VAT 19% on new builds (5% for a first home), no annual property tax since 2017.")

class Blocked(Exception):
    pass

def get(url):
    for i in range(3):
        p = subprocess.run(["curl", "-s", "-L", "-m", "60", "-A", "Mozilla/5.0", "-w", "\n%{http_code}", url], capture_output=True, text=True)
        out, _, status = p.stdout.rpartition("\n")
        if status in ("403", "429"): raise Blocked(status)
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
    out, refs = [], set()
    for c in page.split('itemtype="http://schema.org/Residence"')[1:]:
        c = c[:c.find("</li>")] if "</li>" in c else c
        ref = re.search(r'data-reference="(AP\d+)"', c)
        name = re.search(r'itemprop="name"[^>]*content="([^"]*)"', c)
        if not ref or not name or not text(name.group(1)):
            raise ValueError("missing reference or property type")
        refs.add(ref.group(1))
        if keep and not keep.match(re.sub(r"^\d+ Bed ", "", name.group(1))):
            continue
        href = re.search(r'href="(/property/details/[^"]+)"', c)
        lat, lon = re.search(r'data-latitude="(-?\d+\.\d+)"', c), re.search(r'data-longitude="(-?\d+\.\d+)"', c)
        eur = re.search(r"\[€([\d,]+)\]", c)
        if not (href and lat and lon and eur):
            raise ValueError("incomplete property card")
        beds = re.search(r"(\d+)\s*Bed", name.group(1))
        t = text(c)
        loc = re.search(r"itemprop='addressLocality' content=\"([^\"]*)\"", c) or re.search(r'itemprop="addressLocality" content="([^"]*)"', c)
        parts = [x.strip() for x in html.unescape(loc.group(1)).split(",")] if loc else []     # "Cyprus, Paphos, Konia"
        desc = re.search(r"(?:Apartment|Villa|House|Bungalow|Townhouse|Detached|Property|Land|Plot)\s+(.*?)\s+£[\d,]+", t)
        size = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(?:m²|m2|sq\.? ?m\b|sqm|square met)", desc.group(1) if desc else "", re.I)
        imgs = list(dict.fromkeys(u.split("?")[0] for u in re.findall(r'(?:src|data-src)="(https://www\.aplaceinthesun\.com/property/media/images/[^"]+)"', c)))
        imgs = [re.sub(r"_5(?=[-.])", "_1", u) for u in imgs]       # _5 = 400 px thumbnail, _1 = full size
        out.append({"ref": ref.group(1), "u": BASE + href.group(1), "lat": float(lat.group(1)), "lon": float(lon.group(1)),
                    "eur": int(eur.group(1).replace(",", "")), "name": text(name.group(1)), "tp": tp, "t": kind or tp,
                    "plot_m2": float(size.group(1).replace(",", "")) if tp == "land" and size else None,
                    "beds": int(beds.group(1)) if beds else None, "region": parts[1] if len(parts) > 1 else "Cyprus",
                    "town": parts[2] if len(parts) > 2 else "", "desc": desc.group(1)[:600] if desc else "", "imgs": imgs[:10]})
    if not refs or refs != set(re.findall(r'data-reference="(AP\d+)"', page)):
        raise ValueError("unrecognized property cards")
    return out, refs

def owner(r):
    if (r.get("rb") or "").split("+")[0] != SRC: return None
    return OWNER.get((r.get("tp"), r.get("t")), "other")

def main(max_pages=MAX_PAGES):
    searches = {}
    for slug, (path, tp, t, keep) in TYPES.items():
        seen, staged = set(), {}
        try:
            for n in range(1, max_pages + 1):
                page = get(f"{BASE}{path}/propperpage/90/page/{n}")
                if page is None: raise ValueError("page failed")
                if not page: break
                got, refs = cards(page, tp, t, keep)
                if refs <= seen: break
                seen.update(refs)
                for c in got:
                    staged.setdefault(c["ref"], c)
                time.sleep(1)
            else:
                raise ValueError("page limit reached")
        except Blocked as e:
            print(f"cyprus-apits: HTTP {e}, stopping without merging", file=sys.stderr)
            sys.exit(2)
        except ValueError as e:
            print(f"  {slug}: {e}, keeping old rows", file=sys.stderr)
            continue
        searches[slug] = staged
        print(f"  {slug}: {n} pages, {len(staged)} listings", file=sys.stderr)

    with edit_listings(PATH) as d:
        old = {r["u"]: r for r in d if owner(r) is not None}
        held = {slug: sum(owner(r) == slug for r in old.values()) for slug in TYPES}
        # A floor failure reserves that search's old references too. Recompute
        # ownership before judging any subsequent search.
        while True:
            protected = [r for r in old.values() if owner(r) not in searches]
            urls = {r["u"] for r in protected}
            reserved = {m[1].upper() for u in urls if (m := re.search(r"/details/(ap\d+)/", u, re.I))}
            rows = {}
            for slug, staged in searches.items():
                before = len(rows)
                for ref, c in staged.items():
                    if ref not in reserved and c["u"] not in urls:
                        rows.setdefault(ref, c)
                got = len(rows) - before
                if held[slug] >= 10 and got < held[slug] * 0.8:
                    print(f"  {slug}: {got} scraped vs {held[slug]} held, keeping old rows", file=sys.stderr)
                    break
            else:
                break
            del searches[slug]
        if not rows:
            print("cyprus-apits: no healthy results, keeping old rows", file=sys.stderr)
            sys.exit(2)
        out = to_rows(rows, old)
        d[:] = [r for r in d if owner(r) is None] + protected + out
    print(f"cyprus-apits: {len(out)} merged, {len(protected)} kept from failed searches "
          f"({sum(held.values())} before)", file=sys.stderr)
    if len(searches) < len(TYPES): sys.exit(2)

def to_rows(rows, old):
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
    return out

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else MAX_PAGES)
