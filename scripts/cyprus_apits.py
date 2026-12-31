"""Cyprus houses, villas, townhouses and land from A Place in the Sun (aplaceinthesun.com) -> listings.json.

The big Cyprus portals (Bazaraki, home.cy, BuySellCyprus, Spitogatos, Kyero, Properstar) block us;
A Place in the Sun serves plain HTML, 90 listings a page, and every card carries the map position
(data-latitude / data-longitude), the price in euros, the bedrooms, photos and a short description.

Searches (TYPES): /property/cyprus/{villa,houses,townhouse}/propperpage/90/page/<n>, and the
all-types search /property/cyprus/propperpage/90/page/<n> for the "Land" and "Plot" cards (the site
has no land type of its own; its type filter is house/villa, apartment, townhouse, mobile home,
commercial, other). Each search is read until a page brings nothing new or the site's "Page not
found" (the all-types search is ~135 pages of ~2 MB each, so a full pass takes 10-15 minutes).
A plot's size comes from its blurb ("1,633 m²", "552 sq.m") when it states one.

Rows get rb "src:apits-cy", cf "Cyprus", the built and plot m² that scripts/cyprus_apits_detail.py
read from the detail pages (its cache, data/apits_cy_detail.json), and the usual coast / ski distances
(scripts/global_distances.py, run over the Cyprus shard only). Health is per search:
  - complete (read to its end): replaces that search's rows, unless it found < 80% of the rows
    already held (10+ held), which downgrades it to upsert only and exits 2;
  - partial (stopped by --max-minutes, --limit or --max-pages): upserts the cards it read and
    keeps every old row it did not see. A time or --limit stop is a healthy hourly outcome
    (exit 0); hitting --max-pages exits 2. Searches never started keep their rows unchanged;
  - failed (a page did not load or had unrecognized cards): keeps its old rows, exits 2.
A 403/429 stops the run without merging, records the block in data/apits_cy_blocked.json and exits 3;
for the next 12 hours this script and cyprus_apits_detail.py make no request at all (exit 3). As a last guard, a merge that would drop more than 20%
of the apits-cy rows held (10+ held) is refused and nothing is written.

Usage: python3 scripts/cyprus_apits.py [--max-minutes M] [--max-pages N] [--limit N]
                                       [--types villa,houses,townhouse,land] [--dry-run] [--out PATH]
       python3 scripts/cyprus_apits.py [max_pages_per_search]      (old positional form)
  --max-minutes M  stop starting requests after M minutes (default 9, inside an hourly
                   runner's 12-minute window; the daily workflow passes a full-pass budget)
"""
import argparse, html, json, math, os, re, subprocess, sys, time

if __package__:
    from . import shards
    from .listings_update import edit_listings
    from .view_fields import VIEW_CARRY
else:
    import shards
    from listings_update import edit_listings
    from view_fields import VIEW_CARRY

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
DETAILS = os.path.join(ROOT, "data", "apits_cy_detail.json")   # written by cyprus_apits_detail.py
BLOCKED = os.path.join(ROOT, "data", "apits_cy_blocked.json")  # last 403/429, shared by both APITS scripts
BLOCK_COOLDOWN_HOURS = 12
BLOCKED_EXIT = 3              # exit status after (or during the cooldown of) a block
BASE = "https://www.aplaceinthesun.com"
SRC = "src:apits-cy"
EUR_USD = 1.08
MAX_PAGES = 400               # runaway guard per search
MAX_MINUTES = 9               # default crawl budget; the merge + enrichment of ~5k rows follows
REQUEST_TIMEOUT = 60          # seconds per page transfer (curl -m), capped by the time left
CONNECT_TIMEOUT = 15
clock = time.monotonic        # patched by the tests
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

class Budget(Exception):
    """The time budget ran out before or during a page."""

def get(url, deadline=None):
    for i in range(3):
        left = math.inf if deadline is None else deadline - clock()
        if left < 5: raise Budget()
        timeout = int(min(REQUEST_TIMEOUT, left))
        # Another APITS crawler may have been blocked since this one started: never send another request.
        if (status := blocked_recently()): raise Blocked(status)
        p = subprocess.run(["curl", "-s", "-L", "--connect-timeout", str(min(CONNECT_TIMEOUT, timeout)), "-m", str(timeout),
                            "-A", "Mozilla/5.0", "-w", "\n%{http_code}", url], capture_output=True)
        # The status comes first, from the raw bytes curl appends: a block is recorded and stops the run
        # however the body is encoded and however much of it arrived (curl 18 / 28 still writes the code).
        raw = p.stdout if isinstance(p.stdout, bytes) else (p.stdout or "").encode("utf-8", "replace")
        body, _, code = raw.rpartition(b"\n")
        status = code.decode("ascii", "replace").strip()
        if status in ("403", "429"):
            mark_blocked(status, who="cyprus_apits.get " + url.split("/property/")[-1].split("/")[0])
            raise Blocked(status)
        out = body.decode("utf-8", "replace")
        # a transfer cut short (curl 18 partial file, 28 timeout) can still hold some cards: only a finished page counts
        if p.returncode == 0 and out.rstrip().endswith("</html>"):
            if status == "200" and "schema.org/Residence" in out:
                return out
            if status in ("200", "404") and "Page not found" in out:
                return ""
        if deadline is not None and clock() + 5 * (i + 1) >= deadline: raise Budget()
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

def ref_of(u):
    m = re.search(r"/details/(ap\d+)/", u or "", re.I)
    return m[1].upper() if m else None

def load_details(path=None):
    """The detail-page area cache: {ref: {"built", "plot", "src", "at"} or {"gone", "at"}}."""
    try:
        with open(path or DETAILS) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def apply_detail(row, details):
    """Set the cached built / plot m² on one apits-cy row. Returns True when a field changed.
    Homes: living_m2 = m2 = built area (area_src), plot_m2 = lot (plot_src). A lot alone never becomes
    the home's m2, so a villa is never priced per lot m² as if it were floor area. Land: m2 = plot_m2 = lot.

    A refreshed page that no longer states an area clears what an earlier read set, together with
    what the cleaner derived from it (upm from m2, ac from the lot): clean_listings.py recomputes
    those only while their source exists, so a stale $/m² or acreage would otherwise stay published."""
    if row.get("cf") != "Cyprus":
        return False
    hit = details.get(ref_of(row.get("u")) or "")
    if not hit or hit.get("gone"):
        return False
    fields = ("m2", "living_m2", "plot_m2", "ac", "upm", "area_src", "plot_src")
    before = {k: row.get(k) for k in fields}
    built, plot = hit.get("built"), hit.get("plot")
    if (row.get("tp") or "land") == "land":
        if plot:
            if row.get("m2") != plot: row.pop("upm", None)
            row.update(m2=plot, plot_m2=plot, ac=round(plot / 4046.86, 3), area_src="details", plot_src="details")
        elif row.get("area_src") or row.get("plot_src"):
            for k in fields: row.pop(k, None)
    else:
        if plot:
            row.update(plot_m2=plot, ac=round(plot / 4046.86, 3), plot_src="details")    # a home's acreage is its lot's
        elif row.get("plot_src"):
            for k in ("plot_m2", "plot_src", "ac"): row.pop(k, None)
        if built:
            if row.get("m2") != built: row.pop("upm", None)
            row.update(living_m2=built, m2=built, area_src=hit.get("src") or "details")
        elif row.get("area_src"):
            for k in ("m2", "living_m2", "area_src", "upm"): row.pop(k, None)
    return any(row.get(k) != v for k, v in before.items())


def blocked_recently(path=None, hours=None, now=None):
    """The status of a 403/429 from aplaceinthesun.com in the last `hours`, else None. get() checks it
    before every request and retry, so one block stops every APITS crawler until the cooldown ends."""
    path, hours = path or BLOCKED, BLOCK_COOLDOWN_HOURS if hours is None else hours
    try:
        with open(path) as f:
            mark = json.load(f)
        age = (now or time.time()) - float(mark["ts"])
    except (FileNotFoundError, KeyError, TypeError, ValueError):
        return None
    return str(mark.get("status")) if 0 <= age < hours * 3600 else None


def mark_blocked(status, path=None, who="cyprus_apits"):
    """Record a block. A record still inside its cooldown is kept as it is, so its expiry never moves."""
    path = path or BLOCKED
    if blocked_recently(path):
        return
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"status": str(status), "ts": int(time.time()), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "by": who}, f)
        f.write("\n")
    os.replace(tmp, path)

def crawl(slugs, max_pages=MAX_PAGES, deadline=None, limit=None):
    """Read each search in order. Returns (complete, partial, failed, capped):
    complete/partial map slug -> {ref: card}; failed and capped are sets of slugs."""
    complete, partial, failed, capped = {}, {}, set(), set()
    total = 0
    for slug in slugs:
        path, tp, t, keep = TYPES[slug]
        seen, staged, why, n = set(), {}, None, 0
        try:
            for n in range(1, max_pages + 1):
                if deadline is not None and clock() >= deadline: raise Budget()
                if limit is not None and total >= limit:
                    why = "limit"; break
                page = get(f"{BASE}{path}/propperpage/90/page/{n}", deadline)
                if page is None: raise ValueError("page failed")
                if not page: break
                got, refs = cards(page, tp, t, keep)
                if refs <= seen: break
                seen.update(refs)
                for c in got:
                    if c["ref"] not in staged:
                        staged[c["ref"]] = c
                        total += 1
                if deadline is None or clock() + 1 < deadline: time.sleep(1)
            else:
                why = "page limit"
        except Blocked as e:
            print(f"cyprus-apits: HTTP {e}, stopping without merging", file=sys.stderr)
            mark_blocked(e)
            sys.exit(BLOCKED_EXIT)
        except Budget:
            why = "time budget"
        except ValueError as e:
            print(f"  {slug}: {e}, keeping old rows", file=sys.stderr)
            failed.add(slug)
            continue
        if why:
            partial[slug] = staged
            if why == "page limit": capped.add(slug)
            print(f"  {slug}: stopped by {why} at page {n}, {len(staged)} listings (upsert only)", file=sys.stderr)
            if why != "page limit": break        # the budget is spent: later searches keep their rows
        else:
            complete[slug] = staged
            print(f"  {slug}: {n} pages, {len(staged)} listings", file=sys.stderr)
    return complete, partial, failed, capped

def merge(d, complete, partial, details=None):
    """New apits-cy rows for inventory `d` (modified in place). Returns (merged, kept, held, downgraded).
    Complete searches replace their rows; partial ones only add and refresh. `details` is the
    detail-page area cache (cyprus_apits_detail.py), applied to every new and kept row."""
    complete, partial = dict(complete), dict(partial)
    old = {r["u"]: r for r in d if owner(r) is not None}
    held = {slug: sum(owner(r) == slug for r in old.values()) for slug in TYPES}
    downgraded = []
    # A floor failure downgrades that search to upsert only, which reserves its old references
    # too. Recompute ownership before judging any subsequent search.
    while True:
        protected = [r for r in old.values() if owner(r) not in complete]
        urls = {r["u"] for r in protected}
        reserved = {ref for r in protected if (ref := ref_of(r["u"]))}
        rows = {}
        for slug, staged in complete.items():
            before = len(rows)
            for ref, c in staged.items():
                if ref not in reserved and c["u"] not in urls:
                    rows.setdefault(ref, c)
            got = len(rows) - before
            if held[slug] >= 10 and got < held[slug] * 0.8:
                print(f"  {slug}: {got} scraped vs {held[slug]} held, upsert only", file=sys.stderr)
                break
        else:
            break
        partial[slug] = complete.pop(slug)
        downgraded.append(slug)
    # Partial searches refresh the rows they own and add new ones; another search's rows stay.
    by_ref = {ref_of(r["u"]): r for r in protected}
    refreshed = set()
    for slug, staged in partial.items():
        for ref, c in staged.items():
            if ref in rows: continue
            prev = by_ref.get(ref) or old.get(c["u"])
            if prev is not None and (prev["u"] not in urls or owner(prev) != slug): continue
            if prev is not None: refreshed.add(prev["u"])
            rows[ref] = c
    kept = [r for r in protected if r["u"] not in refreshed]
    out = to_rows(rows, old, details)
    before, after = len(old), len(kept) + len(out)
    if before >= 10 and after < before * 0.8:
        raise ValueError(f"merge would keep {after} of {before} rows")
    if details:
        for r in kept: apply_detail(r, details)
    d[:] = [r for r in d if owner(r) is None] + kept + out
    return out, kept, held, downgraded

def load(path):
    """Read-only Cyprus rows for a dry run."""
    store = shards.store_for(path)
    rows = store.load({"Cyprus"}) if store else shards.read_json(path)
    return [r for r in rows if r.get("cf") == "Cyprus"]

def main(max_pages=MAX_PAGES, max_minutes=None, limit=None, slugs=None, dry_run=False, path=None):
    path = path or PATH
    if (status := blocked_recently()):
        print(f"cyprus-apits: HTTP {status} within the last {BLOCK_COOLDOWN_HOURS} h, not contacting the site", file=sys.stderr)
        sys.exit(BLOCKED_EXIT)
    deadline = None if max_minutes is None else clock() + 60 * max_minutes
    t0 = clock()
    complete, partial, failed, capped = crawl(list(slugs or TYPES), max_pages, deadline, limit)
    print(f"cyprus-apits: crawl {clock() - t0:.0f}s", file=sys.stderr)
    if not complete and not any(partial.values()):
        print("cyprus-apits: no healthy results, keeping old rows", file=sys.stderr)
        sys.exit(2)
    details = load_details()
    try:
        if dry_run:
            d = load(path)
            out, kept, held, downgraded = merge(d, complete, partial, details)
        else:
            with edit_listings(path, ["Cyprus"]) as d:
                out, kept, held, downgraded = merge(d, complete, partial, details)
    except ValueError as e:
        print(f"cyprus-apits: {e}, keeping old rows", file=sys.stderr)
        sys.exit(2)
    print(f"cyprus-apits: {'would merge' if dry_run else 'merged'} {len(out)}, kept {len(kept)} unseen or from "
          f"failed searches ({sum(held.values())} before)", file=sys.stderr)
    if failed or capped or downgraded: sys.exit(2)

def to_rows(rows, old, details=None):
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
        if details:
            apply_detail(row, details)
        out.append(row)
    return out

def cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="?", type=int, help=argparse.SUPPRESS)      # old positional max_pages
    ap.add_argument("--max-pages", type=int, help=f"pages per search (default {MAX_PAGES})")
    ap.add_argument("--max-minutes", type=float, default=MAX_MINUTES, help=f"crawl budget (default {MAX_MINUTES})")
    ap.add_argument("--limit", type=int, help="stop after this many listings across all searches")
    ap.add_argument("--types", default=",".join(TYPES), help="comma-separated: " + ", ".join(TYPES))
    ap.add_argument("--dry-run", action="store_true", help="crawl and report the merge, write nothing")
    ap.add_argument("--out", default=PATH, help="listings path (a shard store's listings.json or a JSON array)")
    a = ap.parse_args(argv)
    slugs = [x.strip() for x in a.types.split(",") if x.strip()]
    if not slugs or set(slugs) - TYPES.keys(): ap.error("--types: choose from " + ", ".join(TYPES))
    pages = a.max_pages or a.pages or MAX_PAGES
    if pages < 1 or not 0 < a.max_minutes < math.inf or (a.limit is not None and a.limit < 1):
        ap.error("bounds must be positive and finite")
    main(pages, a.max_minutes, a.limit, slugs, a.dry_run, a.out)

if __name__ == "__main__":
    cli()
