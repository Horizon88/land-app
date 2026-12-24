"""Georgia (the country) houses, cottages, villas and plots from geplace.ge -> listings.json.

Source (as of Dec 2026): geplace.ge (geplace.com 301-redirects there), plain HTML with JSON-LD.
FEEDS are the country-wide /en/houses and /en/land searches (Batumi / Adjara and Guria coast,
Kobuleti, Tbilisi outskirts, Kakheti, ...) plus the ski-town pages /en/{gudauri,bakuriani,goderdzi,stepantsminda}. Each feed is
paginated (?page=N, 24 per page) until the unique cards reach the advertised count in the page's
CollectionPage description; fewer is a failure. Directory cards count toward that total but are
not detail URLs. Details have JSON-LD (price, photos, usually a pin) and a "Land status" field,
kept because foreigners cannot own agricultural land. If geo is absent, check the listing's own
map marker (the "markers" list of the page's map). Skip a (0, 0) placeholder or keep the held row.
Every row shows its status in the app: warn "🚜 agricultural, foreigners can't own", perk
"✅ non-agricultural land", or warn "land status unknown, check the registry".
A held row whose card (ItemList offer) still shows the same price and currency is reused without
reading its detail page again. Rows are matched by listing path, so rows held under the old
geplace.com host are kept (moved to the geplace.ge URL) instead of being dropped and re-read.

Ski rows: within 15 km of a lift base (20 km for the Svaneti resorts) in the region "GE" entries
of scripts/ski_resorts.json (Gudauri, Bakuriani, Mestia, Goderdzi): rb "src:georgia-ski-geplace",
v "mountain", rg the resort area. Every other row: rb "src:georgia-geplace" (kept out of the ski
hunt, which keys on the "src:georgia-ski" prefix), rg a coarse area from AREAS.
A complete run replaces both; the JamesEdition "src:je-alpine-georgia" rows are never touched.

Not used: korter.ge is excluded by owner decision (it sits behind a Cloudflare challenge, and we
don't route it through the relay's headless browser); myhome.ge and ss.ge are Cloudflare-blocked
and not called; sivrce.ge loads its listings client-side; geplace has no Mestia listings.
Apartments, hotels and other commercial buildings are skipped.
Villas are stored as tp "house" with t "villa" (clean_listings.py takes a house's acres from plot_m2).

Guards: exit 2 and keep the old rows if any search page failed to load or parse or fell short of
its advertised count, a detail page had no listing data, more than max(3, 2%) of attempted details
did not load, or failed loads and placeholder pins together exceed max(3, 2%) of checked listings
(attempted details plus unchanged cards). Also stop if a price is in an unknown currency, a complete crawl found
fewer than 80% of the rows already held, or the scrape found no rows at all. A detail page that 404s is only
skipped. Budget stops and tolerated transient detail errors upsert by URL, keeping unseen rows.
If time runs out during pagination, unchanged cards on validated pages still count as checked.
Reserve up to 20 seconds (at most a third of the budget) for Georgia-only enrichment and
publication. Unchanged, fully enriched rows skip enrichment and shard writes,
but a stale compatibility mirror is still repaired.

--limit N stops after N detail-page reads and merges like a budget stop (for a bounded smoke test).

Usage: python3 scripts/georgia_ski.py [--max-minutes 2.5] [--limit N]
"""
import argparse, html, json, math, os, re, subprocess, sys, time
from urllib.parse import urlsplit

if __package__:
    from .listings_update import edit_listings
    from .scrape_budget import publication, run_budget
    from .view_fields import VIEW_CARRY
    from . import shards
else:
    from listings_update import edit_listings
    from scrape_budget import publication, run_budget
    from view_fields import VIEW_CARRY
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
SITE = "https://geplace.ge"   # geplace.com has 301-redirected here since Dec 2026
FX = {"USD": 1.0, "EUR": 1.08, "GEL": 0.37}
# Country-wide house and land feeds (Batumi / Adjara and Guria coast, Kobuleti, Tbilisi outskirts,
# Kakheti, ...), then the ski-town pages, which repeat some of them (read once).
GEPLACE_TOWNS = ("gudauri", "bakuriani", "goderdzi", "stepantsminda")
FEEDS = ("houses", "land") + GEPLACE_TOWNS
PAGE_SIZE = 24
DEFAULT_MINUTES = 2.5  # leave 30 seconds of headroom in the hourly runner
REQUEST_TIMEOUT = 10
CONNECT_TIMEOUT = 4
CURL_TIMEOUT = 28  # CURLE_OPERATION_TIMEDOUT
SKI = "src:georgia-ski"         # rows near a lift (the Georgia ski hunt keys on this prefix)
COUNTRY = "src:georgia-geplace"  # every other geplace house / plot in Georgia
# (name, lat, lon, radius km) for rg on rows away from the lifts; the first match wins.
AREAS = [("Batumi / Adjara coast", 41.62, 41.64, 25), ("Kobuleti", 41.82, 41.78, 15),
         ("Guria coast", 41.95, 41.76, 20), ("Tbilisi area", 41.72, 44.79, 40), ("Kutaisi area", 42.27, 42.70, 30),
         ("Kakheti", 41.75, 45.70, 60), ("Borjomi", 41.84, 43.39, 20), ("Kazbegi / Stepantsminda", 42.66, 44.64, 25),
         ("Svaneti", 43.05, 42.73, 40), ("Mtskheta-Mtianeti", 42.20, 44.70, 50)]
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

def timeout_status(headers, fallback="000"):
    # With -L the last header block may still be an intermediate response.
    # Keep final errors even when curl stalls partway through their body.
    parts = re.split(r"^HTTP/[\d.]+ (\d{3})\b", headers, flags=re.MULTILINE)
    status = parts[-2] if len(parts) > 1 else fallback
    last = parts[-1]
    if status.startswith("1"):
        return "000"
    if status.startswith("3") and re.search(r"(?im)^location:[ \t]*\S", last) and re.search(r"\n\r?\n", last):
        return "000"
    return status

def curl(url, timeout=REQUEST_TIMEOUT):
    cmd = ["curl", "-q", "-s", "-L", "--connect-timeout", str(min(CONNECT_TIMEOUT, timeout)),
           "-m", str(timeout), "-A", UA, "-H", "Accept-Language: en-US,en;q=0.9",
           "-D", "/dev/stderr", "-w", "\n%{http_code}", url]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # The watchdog can kill curl before -w runs. -D streams headers as they
        # arrive, including redirects. Keep partial stdout for challenge detection
        # even if the watchdog interrupted a multibyte character.
        status = timeout_status((exc.stderr or b"").decode("latin-1"))
        body = (exc.stdout or b"").decode("utf-8", errors="replace")
        return status, body, None
    body, _, status = p.stdout.rpartition("\n")
    if p.returncode == CURL_TIMEOUT:
        status = timeout_status(p.stderr or "", status)
    return status, body, p.returncode

def canon(u):
    """A geplace URL on the current host (rows and cards from geplace.com map to the same listing)."""
    return re.sub(r"^https?://(?:www\.)?geplace\.(?:com|ge)(?=/|$)", SITE, u or "")

def text(s): return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())

# ---------------------------------------------------------------- geplace.ge
def jsonld(page):
    out = []
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try: j = json.loads(m.group(1))
        except ValueError: continue
        out += j.get("@graph", [j]) if isinstance(j, dict) else j
    return out

def map_pin(page, url):
    """Read only the matching pin from the map markers embedded in a Next.js script: the map's
    "markers" prop (current pages) or the older inline `var inlineMarkers = [...]`."""
    path = urlsplit(url).path
    for script in re.findall(r'<script>self\.__next_f\.push\((.*?)\)</script>', page, re.S):
        if "inlineMarkers" not in script and "markers" not in script: continue
        try:
            _, frame = json.loads(script)
        except (ValueError, TypeError):
            continue
        if not isinstance(frame, str): continue
        for m in re.finditer(r'var inlineMarkers = |"markers":', frame):
            try: markers, _ = json.JSONDecoder().raw_decode(frame, m.end())
            except ValueError: continue
            if not isinstance(markers, list): continue
            for marker in markers:
                if isinstance(marker, dict) and marker.get("href") == path:
                    return float(marker["lat"]), float(marker["lon"])
    raise ValueError("no matching map marker")

class Blocked(Exception):
    pass

class BudgetSpent(Exception):
    pass

def geplace_get(url, deadline):
    for attempt, delay in enumerate((1, 5)):
        # Pace requests and allow one retry after backoff. Never give curl a zero (unlimited) timeout.
        if time.monotonic() + delay + 1 >= deadline:
            if attempt: return None  # an earlier request failed and cannot be retried
            raise BudgetSpent
        time.sleep(delay)
        started = time.monotonic()
        left = deadline - started
        if left < 1:
            if attempt: return None
            raise BudgetSpent
        timeout = min(REQUEST_TIMEOUT, int(left))
        status, body, exit_code = curl(url, timeout=timeout)
        if status in ("403", "429"): raise Blocked(f"{status} on {url}")
        if "cf-chl-" in body or "/cdn-cgi/challenge-platform/" in body:
            raise Blocked(f"{status} Cloudflare challenge on {url}")
        if exit_code is None:
            reason = f"request timed out (HTTP {status})"
        elif exit_code:
            reason = f"curl exit {exit_code} (HTTP {status})"
        elif status == "200" and "application/ld+json" in body: return body
        elif status == "404": return ""
        else:
            reason = "missing JSON-LD" if status == "200" else f"HTTP {status}"
        print(f"  geplace: {url}: {reason} (attempt {attempt + 1})", file=sys.stderr)
        # A shorter connection timeout or a known HTTP error is still a failed request.
        if (exit_code in (None, CURL_TIMEOUT) and status in ("000", "200")
                and timeout < REQUEST_TIMEOUT and time.monotonic() >= started + timeout):
            if attempt: return None  # a retry timeout cannot erase the earlier failure
            raise BudgetSpent
    return None

def classify(name, desc):
    n = name.lower()
    if re.search(r"apartment|flat\b|studio|aparthotel|penthouse", n): return None
    if re.search(r"hotel|guest ?house|casino|restaurant|commercial", n): return None
    if re.search(r"house project", n): return "land"
    if re.search(r"villa", n): return "villa"     # stored as tp "house", t "villa"
    if re.search(r"cottage|house|chalet|home|townhouse|duplex|triplex|mansion", n): return "house"
    if re.search(r"\b(?:land|plot)\b.*\bbuildings?\b", n): return "land"   # a plot with an old building on it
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

def area(lat, lon):
    """Coarse area name for a row that is not near a ski lift."""
    return next((name for name, a, b, r in AREAS if km(lat, lon, a, b) <= r), "Georgia")

def geplace(health, held, deadline, limit=None):
    """Candidates from every FEED, paginated to the advertised count. A held row (url -> row) whose card
    still shows the same price is reused as is, without reading its detail page again. After `limit`
    detail reads the crawl stops as if the budget were spent. Return candidates, whether the
    crawl stopped early, and whether a detail failed transiently."""
    if limit == 0: return [], True, False
    stopped_early, reads, transient = False, 0, False
    out, seen = [], set()       # a URL listed under two feeds is read once
    missed = unpinned = unchanged = 0
    for feed in FEEDS:
        items, failed, pages, advertised = set(), 0, 0, None
        pending, cached = [], []
        skipped = kept = 0
        n = 1
        while True:
            page_url = f"{SITE}/en/{feed}" + (f"?page={n}" if n > 1 else "")
            try:
                p = geplace_get(page_url, deadline)
            except BudgetSpent:
                # Earlier pages already verified cached prices and currencies.
                # Only new or changed cards still need an unread detail page.
                pending = []
                print(f"  geplace: crawl budget spent at {page_url}", file=sys.stderr)
                stopped_early = True
                break
            if p == "":
                print(f"  geplace: {page_url}: HTTP 404", file=sys.stderr)
            if not p: failed += 1; break
            pages += 1
            graph = jsonld(p)
            coll = next((g for g in graph if g.get("@type") == "CollectionPage"), None)
            lst = next((g for g in graph if g.get("@type") == "ItemList"), None)
            if not coll: failed += 1; break
            m = re.search(r"(?<![\d,])(\d+(?:,\d{3})*)\s+(?:propert(?:y|ies)|houses?|land plots?|listings?)\b", coll.get("description") or "")
            if not m: failed += 1; break
            count = int(m.group(1).replace(",", ""))
            if advertised is None: advertised = count
            if count != advertised: failed += 1; break
            new = 0
            for it in (lst or {}).get("itemListElement") or []:
                if not it.get("url") or not (it.get("item") or {}).get("name"):
                    failed += 1
                    break
                u = canon(it["url"])
                if u in items: continue
                items.add(u)
                new += 1
                # Directory cards count toward the feed total but have no detail page.
                if not re.fullmatch(re.escape(SITE) + r"/en/[^/?#]+/[0-9]+/?", u):
                    skipped += 1
                    continue
                if u in seen: continue
                seen.add(u)
                item = it["item"]
                tp = classify(item["name"], item.get("description") or "")
                if not tp: skipped += 1; continue
                prev, card = held.get(u), item.get("offers") or {}
                if prev: prev = {**prev, "u": u}
                if prev and card.get("price") and prev.get("lp") == str(int(card["price"])) \
                        and prev.get("cur") == (card.get("priceCurrency") or "").upper():
                    cached.append({"reuse": prev})
                else:
                    pending.append((u, tp, prev))
            if failed: break
            # A smoke run needs only the pages containing its N uncached details.
            if limit is not None and reads + len(pending) >= limit and len(items) <= advertised:
                pending = pending[:limit - reads]
                stopped_early = True
                break
            # A page past the end serves the last page again.
            if not new or len(items) >= advertised or n > advertised // PAGE_SIZE + 2: break
            n += 1
        if not stopped_early and len(items) != advertised: failed = 1
        if failed:
            print(f"  geplace: failed to load or validate {feed} page {n}", file=sys.stderr)
            pending, cached = [], []
        unchanged += len(cached)
        out.extend(cached)
        for url, tp, prev in pending:
            try:
                p = geplace_get(url, deadline)
            except BudgetSpent:
                stopped_early = True
                break
            reads += 1
            if p == "": skipped += 1; print(f"  geplace: {url} is gone (404), skipped", file=sys.stderr); continue
            if p is None:           # transient: keep the held row; too many of these fail the run
                transient = True
                missed += 1
                if prev: out.append({"reuse": prev})
                print(f"  geplace: {url} did not load" + (", kept the held row" if prev else ""), file=sys.stderr)
                continue
            listing = next((g for g in jsonld(p) if g.get("@type") == "RealEstateListing"), None)
            if not listing: failed += 1; print(f"  geplace: no listing data on {url}", file=sys.stderr); break
            geo, offer = listing.get("geo") or {}, listing.get("offers") or {}
            try:
                lat, lon = (float(geo["latitude"]), float(geo["longitude"])) if geo else map_pin(p, url)
                price = float(offer["price"])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 < price < math.inf
                        and offer.get("priceCurrency") and listing.get("name")):
                    raise ValueError
            except (KeyError, TypeError, ValueError, OverflowError):
                failed += 1
                print(f"  geplace: incomplete listing on {url}", file=sys.stderr)
                break
            if (lat, lon) == (0, 0):
                if offer["priceCurrency"].upper() not in FX:
                    failed += 1
                    print(f"  geplace: unknown currency on {url}", file=sys.stderr)
                    break
                unpinned += 1
                if prev: out.append({"reuse": prev})
                print(f"  geplace: {url} has no pin" + (", kept the held row" if prev else ""), file=sys.stderr)
                continue
            t = " | ".join(text(x) for x in re.split(r"<[^>]+>", re.sub(r"<script.*?</script>|<style.*?</style>", "", p, flags=re.S)) if text(x))
            field = lambda k: (re.search(rf"\| {k} \| ([^|]+)", t) or [None, None])[1]
            d = re.search(r"\| Description \| (.*?) \| (?:Amenities|Request|Listing number)", t)
            desc = d.group(1) if d else text(listing.get("description"))
            area_m2 = sqm(field("Total area"))
            living = sqm(field("Living area")) or area_m2
            plot = sqm(field("Land area"))
            size_first = r"(\d[\d,. ]*)\s*(?:sq\.?\s*m|m²|m2|sqm)\.?\s*(?:land )?(?:plot|land)"
            size_after = r"(?:land|plot)(?: plot)?(?: area| size)?(?: of| is)?\s*(\d[\d,. ]*)\s*(?:sq\.?\s*m|m²|m2|sqm)"
            m = re.search(size_first, listing.get("name") or "", re.I) or re.search(size_after, listing.get("name") or "", re.I) \
                or re.search(size_after, desc, re.I) or re.search(size_first, desc, re.I)
            if m and not plot:
                try: plot = float(m.group(1).replace(",", "").replace(" ", "").rstrip("."))
                except ValueError: plot = None
            if tp == "land": plot = plot or area_m2
            rooms = re.search(r"(\d+)", field("Bedrooms") or field("Rooms") or "")
            out.append({"src": "geplace", "u": url, "lat": lat, "lon": lon,
                        "price": price, "cur": offer["priceCurrency"].upper(),
                        "tp": "land" if tp == "land" else "house",
                        "kind": tp, "living_m2": living if tp != "land" else None, "plot_m2": plot,
                        "beds": int(rooms.group(1)) if rooms else None, "name": text(listing.get("name")),
                        "a": ((listing.get("address") or {}).get("addressLocality") or "")[:40],
                        "town": re.sub(r"-\d+$", "", url.split("/")[4]).replace("-", " ").title() if url.count("/") >= 5 else "",
                        "imgs": [u for u in listing.get("image") or [] if isinstance(u, str)][:10], "desc": desc[:600],
                        "land_status": (field("Land status") or "").strip() or None})
            kept += 1
        health[f"geplace/{feed}"] = {"pages": pages, "failed": failed, "listings": len(items), "advertised": advertised}
        print(f"  geplace {feed}: {len(items)} of {advertised} listings over {pages} pages, {kept} houses / plots read, "
              f"{len(cached)} unchanged, {skipped} skipped" + (" (FAILED)" if failed else ""), file=sys.stderr)
        if failed or stopped_early: break
    # A valid listing with a placeholder pin is a coverage gap. Unchanged cards
    # count toward coverage, but must never dilute failures to fetch details.
    checked = reads + unchanged
    failed = missed > max(3, reads // 50) or missed + unpinned > max(3, checked // 50)
    health["geplace/details"] = {"failed": int(failed), "missed": missed, "unpinned": unpinned}
    return out, stopped_early, transient

# ---------------------------------------------------------------- merge
def agricultural(c):
    """True when the site says the land is agricultural (the "Land status" field, else the description)."""
    st = c.get("land_status") or ""
    if st: return bool(re.search(r"agricult", st, re.I)) and not re.search(r"non[- ]?agricult", st, re.I)
    return bool(re.search(r"(?:land |plot )?status (?:is )?agricultural|\bagricultural (?:land|plot|status|purpose)", c.get("desc") or "", re.I)) \
        and not re.search(r"non[- ]?agricultural", c.get("desc") or "", re.I)

def mine(r):
    rb = (r.get("rb") or "").split("+")[0]
    return rb.startswith(SKI) or rb == COUNTRY

def distances_complete(row):
    """Match global_distances.py: null distances are valid outside the reporting cutoffs."""
    if row.get("lat") is None or row.get("lon", row.get("lng")) is None:
        return True
    if "coast_km" not in row or "ski_km" not in row:
        return False
    return row["ski_km"] is None or bool(row.get("ski_r") and row.get("ski_lifts"))

def main(budget_minutes=DEFAULT_MINUTES, limit=None):
    with run_budget(budget_minutes) as (_, deadline):
        return run(deadline, limit)

def run(deadline, limit):
    health = {}
    store = shards.store_for(PATH)
    countries = {"Georgia"} if store else None
    rows = store.load(countries) if store else shards.read_json(PATH)
    old = {canon(r["u"]): r for r in rows if mine(r)}
    try:
        raw, stopped_early, transient = geplace(health, old, deadline, limit)
    except Blocked as e:
        print(f"georgia: HTTP {e}, stopping without merging", file=sys.stderr)
        sys.exit(2)
    reused = [c["reuse"] for c in raw if "reuse" in c]
    raw = [c for c in raw if "reuse" not in c]
    odd = [c for c in raw if c["cur"] not in FX]
    if odd:     # an unknown currency is a parse failure, never read as USD
        health["currency"] = {"failed": len(odd)}
        print(f"  unknown currency on {len(odd)} rows: {sorted({c['cur'] for c in odd})}", file=sys.stderr)
        raw = [c for c in raw if c["cur"] in FX]
    ski = 0
    for c in raw:
        res, dist = nearest_resort(c["lat"], c["lon"])
        c["resort"], c["base_km"] = (res, dist) if dist <= res.get("max_km", 15) else (None, None)
        ski += c["resort"] is not None
    print(f"georgia: {len(raw)} read, {ski} within 15 km (Svaneti 20 km) of a lift base, {len(reused)} unchanged",
          file=sys.stderr)
    held = len(old)
    total = len(raw) + len(reused)
    if any(h["failed"] for h in health.values()) or not total or (not stopped_early and total < held * 0.8):
        bad = [k for k, h in health.items() if h["failed"]]
        print(f"georgia: {total} scraped vs {held} held" + (f", failed: {', '.join(bad)}" if bad else "")
              + ": kept the old rows, did not merge", file=sys.stderr)
        sys.exit(2)
    today = time.strftime("%Y-%m-%d"); out = list(reused)
    for c in raw:
        usd = int(c["price"] * FX[c["cur"]])
        agri = agricultural(c)
        stated = bool(c.get("land_status")) or agri
        warn = [AGRI] if agri else [] if stated else [UNKNOWN]
        perks = [NON_AGRI] if stated and not agri else []
        m2 = c["plot_m2"] if c["tp"] == "land" else c["living_m2"]
        row = {"cf": "Georgia", "rg": c["resort"]["area"] if c["resort"] else area(c["lat"], c["lon"]),
               "a": c["a"] or c["town"], "tp": c["tp"], "t": c["kind"],
               "beds": c["beds"], "usd": usd, "cur": c["cur"], "lp": str(int(c["price"])),
               "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "u": c["u"], "name": c["name"][:180], "desc": c["desc"],
               "imgs": c["imgs"], "perks": perks, "r": 50, "rb": f"{SKI}-{c['src']}" if c["resort"] else COUNTRY,
               "source": "geplace.com", "foreign_friction": -40 if agri else 0, "foreign_note": FOREIGN, "first_seen": today}
        if c["resort"]:
            row.update({"v": "mountain", "base_km": round(c["base_km"], 2), "base_r": c["resort"]["name"],
                        "ski_km": round(c["base_km"], 2), "ski_r": c["resort"]["name"]})
        if m2: row["m2"] = m2
        if c["tp"] != "land" and c.get("living_m2"): row["living_m2"] = c["living_m2"]
        if c.get("plot_m2"): row["plot_m2"] = c["plot_m2"]; row["ac"] = round(c["plot_m2"] / 4046.86, 3)
        if c.get("land_status"): row["land_status"] = c["land_status"]
        if agri: row["ag_land"] = True
        if warn: row["warn"] = warn
        prev = old.get(c["u"])
        if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"] and prev.get("rb") == row["rb"]:
            for k in CARRY:
                if k in prev: row[k] = prev[k]
        elif prev:
            row["first_seen"] = prev.get("first_seen") or today      # moved pin: keep the date, re-measure the view
        out.append(row)
    # A transient miss preserves unseen rows only after the coverage check passes.
    if stopped_early or transient:
        updated = {r["u"] for r in out}
        out.extend({**r, "u": u} for u, r in old.items() if u not in updated)
        print(f"georgia: upsert only (budget, --limit or transient error), kept {len(out) - total} other held rows", file=sys.stderr)
    if {r["u"]: r for r in out} == old and all(distances_complete(r) for r in out):
        print("georgia: rows unchanged, skipping enrichment and shard writes", file=sys.stderr)
        if store and shards.mirror_enabled():
            # Wait under the deadline. Only mirror repair on publication exit is protected.
            with store.locked(), publication(store):
                pass
        return
    with edit_listings(PATH, countries=countries, publish=publication(store)) as d:
        if {canon(r["u"]): r for r in d if mine(r)} != old:
            print("georgia: source changed during crawl, keeping current rows", file=sys.stderr)
            sys.exit(2)
        d[:] = [r for r in d if not mine(r)] + out
    by = {}
    for r in out:
        k = ((r.get("rb") or "").split("+")[0], r.get("rg"))
        by[k] = by.get(k, 0) + 1
    print(f"georgia: {len(out)} Georgia houses / plots merged ({held} before): "
          + ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(by.items(), key=str)), file=sys.stderr)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--budget-minutes", "--max-minutes", type=float, default=DEFAULT_MINUTES)
    parser.add_argument("--limit", type=int, help="stop after this many detail-page reads (merges like a budget stop)")
    args = parser.parse_args()
    if not math.isfinite(args.budget_minutes) or args.budget_minutes <= 0:
        parser.error("--budget-minutes must be finite and positive")
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must not be negative")

    try:
        main(args.budget_minutes, args.limit)
    except shards.StaleInventory as exc:
        sys.exit(f"georgia: {exc}")
