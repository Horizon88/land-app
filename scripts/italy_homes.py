"""Italian alpine and coastal houses, chalets, farmhouses and plots from Gate-away -> listings.json.

Coverage is province-wide: every province in PROVINCES (alpine/ski and coastal provinces). A
province page lists its towns with listing counts; each town search is paginated to the end
and one detail page per priced residential card gives the euro ask, type and Google Maps pin.
Apartments, commercial property, POA and agricultural land are skipped. "Building plot" and
"Land" are the advertiser's classification, not verified planning permission.

Why towns and not province pages: Gate-away's default "Most Relevant" order has unstable ties,
so deep province pagination repeats some cards and never shows others. Town searches are small
(usually one page), though ties can still repeat a card across town pages.

Health is per town (the third path part after /properties/region/province):
  - complete (full pages, no repeated IDs, advertised count covered): replace the town's rows;
  - overlap (all expected pages and cards, but some IDs repeated across pages): upsert only,
    keeping unseen rows. Every page must contribute new IDs and pagination must end normally;
  - unstable (pagination wrapped back to page 1, or the drifting count outran the page limit):
    upsert the cards seen, keeping unseen rows. Gate-away does this to busy towns (Turin's count
    swings 75-176 between pages) and to towns whose results shrink mid-crawl;
  - unreachable detail: upsert readable listings and keep unseen rows;
  - incomplete (short or stalled search, --max-pages limit or unreadable details): upsert only and fail;
  - failed (a search page failed to load or parse): the town's old rows are kept unchanged.
A province whose complete towns return < 80% of the rows held there (10+ held) is downgraded to
upsert only. A 403/429 stops the run. A budget stop, page overlap or a few unstable towns are
healthy; more than max(2, 10% of towns that reached page 2) unstable towns means pagination broke.
Exit 2 for failures, incomplete towns, too many unstable towns, province downgrades or unexplained
empty runs. A network outage or crawl deadline alone is a clean stop, even before the first town.
Only a fully read detail 404 is skipped. Network errors, 5xx and truncated pages get up to 3 attempts.
Unreachable provinces and town searches are skipped, preserving their previous rows.
A held row whose card still shows the same euro ask is reused without fetching its detail
page again, so re-runs are cheap.

Alpine sweep (--sweep-minutes M): before the rotation, read Gate-away's type indexes
/lands/<region> and /farmhouses/<region> for the alpine regions (a few pages each), keep building
plots, land and rustici/farmhouses/chalets in the alpine provinces (ALPINE_PROVINCES), and upsert
them: the sweep never deletes a row. The rotation needs days to revisit every alpine town, so this
picks up new plots and tear-downs daily for a few dozen requests. Its minutes count against
--budget-minutes, so the run as a whole takes no longer.

Cross-listings: the same property can be listed under two ids; keep the lowest id per pin (4 dp),
euro ask, type, living area, plot and beds (many pins are an approximate town pin).

Run time: a full crawl (~66 provinces) takes many hours on first run. Bound it with
  --max-searches N     crawl at most N provinces
  --budget-minutes M   bound the entire run, reserving time to publish
Either limit rotates through the provinces. A budget stop saves the unfinished town for the
next run. If that town alone exhausts another run, keep its old rows and move on next time.
Unbounded crawls ignore the cursor. Use --cursor PATH for a separate rotation.

Data refreshes must commit docs/shards/cursors/gateaway.json with the inventory, even when
only the cursor changed. Use `git add -A -- docs/shards` before checking the staged diff.
Only public province and town slugs go there. The subdirectory keeps this file out of the
shard store's top-level JSON cleanup.

Usage: python3 scripts/italy_homes.py [--max-searches N] [--budget-minutes M] [--sweep-minutes M]
                                     [--sweep-pages N] [--cursor PATH] [max_pages]
(max_pages is a diagnostic per-town page limit; hitting it marks the town incomplete.)
"""
import argparse, json, math, os, re, subprocess, sys, tempfile, time
from bisect import bisect_left
from collections import defaultdict
from enum import Enum, auto
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from urllib3 import exceptions as http_errors

if __package__:
    from .pacific_tax_haven import CHALLENGE
    from .scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from .listings_update import edit_listings
    from .view_fields import VIEW_CARRY
    from . import shards
else:
    from pacific_tax_haven import CHALLENGE
    from scrape_budget import BudgetExpired, interrupt_at, publication, run_budget
    from listings_update import edit_listings
    from view_fields import VIEW_CARRY
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
BASE = "https://www.gate-away.com"
SRC = "src:italy-homes"
EUR_USD = 1.08
PAGE_SIZE = 12
# Alpine/ski provinces (Valle d'Aosta, Piedmont and Lombardy alps, Trentino-Alto Adige, Belluno,
# Friuli alps, Abruzzo ski) and coastal provinces (Liguria, Tuscan coast, Sardinia, Sicily, Puglia,
# Calabria, Campania, Marche, Abruzzo coast). Slugs as on gate-away.com/properties/{region}.
PROVINCES = {
    "valle-d-aosta": "aosta",
    "piedmont": "turin cuneo biella vercelli verbano-cusio-ossola novara",
    "lombardy": "sondrio bergamo brescia como lecco varese",
    "trentino-south-tyrol": "bolzano trento",
    "veneto": "belluno",
    "friuli-venezia-giulia": "udine pordenone",
    "abruzzo": "l-aquila chieti pescara teramo",
    "liguria": "genoa imperia la-spezia savona",
    "tuscany": "grosseto livorno lucca massa-carrara pisa",
    "sardinia": "cagliari gallura-north-east-sardinia medio-campidano nuoro ogliastra oristano sassari sulcis-iglesiente",
    "sicily": "agrigento caltanissetta catania messina palermo ragusa syracuse trapani",
    "puglia": "bari barletta-andria-trani brindisi foggia lecce taranto",
    "calabria": "catanzaro cosenza crotone reggio-calabria vibo-valentia",
    "campania": "caserta naples salerno",
    "marche": "ancona ascoli-piceno fermo macerata pesaro-and-urbino",
}
SEARCHES = [f"properties/{region}/{p}" for region, names in PROVINCES.items() for p in names.split()]
CURSOR = Path(ROOT) / "docs" / "shards" / "cursors" / "gateaway.json"
LAND = {"building plot", "land"}
HOMES = {"house", "detached house", "semi-detached house", "terraced house", "top-to-bottom house",
         "villa", "chalet", "country house", "farmhouse", "cottage", "maso", "townhouse", "rustico",
         "historic house", "masseria", "trullo", "trulli", "lamia", "dammuso", "baglio",
         "farm", "barn", "ruin", "stone house", "baita"}
# Alpine sweep: type index -> kinds kept (agricultural land is not buildable, so it stays out).
SWEEPS = {"lands": LAND, "farmhouses": {"rustico", "farmhouse", "country house", "maso", "farm", "barn",
                                        "ruin", "stone house", "baita", "chalet", "cottage"}}
SWEEP_REGIONS = ("valle-d-aosta", "piedmont", "lombardy", "trentino-south-tyrol", "veneto", "friuli-venezia-giulia")
# Aosta Valley, Via Lattea/Monte Rosa/Ossola/Cuneo alps, Valtellina/Bergamo/Brescia/lakes alps,
# Dolomites (Bolzano, Trento, Belluno) and the Friulian alps.
ALPINE_PROVINCES = {"aosta", "turin", "cuneo", "biella", "vercelli", "verbano-cusio-ossola", "sondrio",
                    "bergamo", "brescia", "como", "lecco", "bolzano", "trento", "belluno",
                    "udine", "pordenone"}
SWEEP_PAGES = 6
RENOVATE = re.compile(r"\b(?:to (?:be )?(?:renovate|restore|refurbish)d?|in need of (?:renovation|restoration)|"
                      r"renovation project|ruin|rudere|da ristrutturare|tear[- ]?down)\b", re.I)
CARRY = VIEW_CARRY + ("v", "first_seen", "price_drops", "total_drop_pct",
                      "distress", "distress_breakdown", "code", "warn", "coast_km", "ski_km", "ski_r", "ski_lifts")
FOREIGN = ("Italy: non-EU buyers should check reciprocity and residency rules with a notary. "
           "Confirm local planning permission and any primary-residence restrictions before buying.")
SESSION = requests.Session()
CONNECT_TIMEOUT, READ_TIMEOUT = 4, 10
DELAYS = (2, 5, 10)
NETWORK_ERRORS = (requests.Timeout, requests.ConnectionError)
CHALLENGE_BYTES = 10000

class Blocked(Exception):
    """403/429 or a challenge page: stop the whole run instead of hammering the site."""

class HTTPDeadline(BudgetExpired):
    """The crawl expired while checking an HTTP error page for a challenge."""
    def __init__(self, response):
        super().__init__(f"HTTP {response.status_code} on {response.url}")
        self.status = response.status_code

def body_chunks(response):
    # iter_content(n) can wait for all n bytes on a fixed-length response.
    # urllib3's read1 returns available decoded bytes without filling a block.
    read1 = getattr(response.raw, "read1", None)
    if read1 is None:
        # Buffered responses and older transports without read1.
        yield from response.iter_content(chunk_size=1 if response.raw is not None else CHALLENGE_BYTES)
        return
    try:
        while chunk := read1(1024, decode_content=True):
            yield chunk
    except (http_errors.ReadTimeoutError, http_errors.SSLError) as exc:
        raise requests.ConnectionError(exc) from exc
    except http_errors.HTTPError as exc:
        raise requests.RequestException(exc) from exc

def read_body(response):
    # Keep the prefix across reads so a split challenge is recognized before
    # the next read. A 404 must reach EOF before it can retire a listing.
    body = bytearray()
    error = response.status_code >= 400
    for chunk in body_chunks(response):
        if len(body) < CHALLENGE_BYTES:
            body.extend(chunk)
            if CHALLENGE.search(body[:CHALLENGE_BYTES].decode("utf-8", "ignore")):
                raise Blocked(f"challenge page on {response.url}")
            if error and response.status_code != 404 and len(body) >= CHALLENGE_BYTES:
                break
        elif not error:
            body.extend(chunk)
    return bytes(body)

def request_page(url, deadline):
    # Socket timeouts alone don't bound DNS, redirects or a trickling response.
    now = time.monotonic()
    end = now + CONNECT_TIMEOUT + READ_TIMEOUT
    if deadline is not None:
        end = min(end, deadline)
    remaining = end - now
    if remaining <= 0:
        raise BudgetExpired
    timeout = (min(CONNECT_TIMEOUT, remaining), min(READ_TIMEOUT, remaining))
    try:
        # Check headers before buffering a potentially stalled body. Keep the
        # body read under the same deadline and close even on an early block.
        with interrupt_at(end), SESSION.get(url, timeout=timeout, stream=True) as r:
            if r.status_code in (403, 429):
                raise Blocked(f"{r.status_code} on {url}")
            try:
                return r, read_body(r)
            except (requests.RequestException, BudgetExpired) as exc:
                # Preserve the HTTP status but distinguish a failed read
                # from a successfully received empty body.
                if not 400 <= r.status_code < 600:
                    raise
                if isinstance(exc, BudgetExpired) and end == deadline:
                    raise HTTPDeadline(r) from exc
                return r, None
    except BudgetExpired:
        if end == deadline:
            raise
        raise requests.Timeout(f"request deadline reached on {url}") from None

def get(url, detail=False, deadline=None):
    for attempt, delay in enumerate(DELAYS, 1):
        # Preserve the crawl delay even at the end of the budget. Skip the
        # attempt if the delay cannot fit, and check again after sleeping.
        if deadline is not None and time.monotonic() + delay >= deadline:
            raise BudgetExpired
        with interrupt_at(deadline):
            time.sleep(delay)
        try:
            r, body = request_page(url, deadline)
        except HTTPDeadline as exc:
            # Only terminal failures count against a budget stop.
            if (detail and exc.status == 404) or (exc.status >= 500 and attempt < len(DELAYS)):
                raise BudgetExpired from exc
            raise
        except NETWORK_ERRORS:
            if attempt == len(DELAYS): raise
            continue
        if detail and r.status_code == 404 and body is not None: return None
        if r.status_code >= 500 and attempt < len(DELAYS): continue
        r.raise_for_status()
        if r.status_code == 200 and body.rstrip().lower().endswith(b"</html>"):
            return BeautifulSoup(body, "html.parser", from_encoding="utf-8")
    raise ValueError(f"incomplete page: {url}")

def text(node):
    return " ".join(node.stripped_strings) if node else ""

def number(page):
    return int(text(page.select_one(".property-search-sorting__number")).replace(",", ""))

def no_results(page):
    return text(page.select_one("h1.no-results__title")) == "Your search returned no results"

def owner(row):
    """The town search a src:italy-homes row belongs to (properties/region/province/town)."""
    if (row.get("rb") or "").split("+")[0] != SRC: return None
    return "/".join(row["u"].split("/")[3:7])

def province_towns(prefix, deadline=None):
    """Town search paths in a province with their sidebar counts; the counts must cover the total."""
    page = get(f"{BASE}/{prefix}", deadline=deadline)
    if no_results(page): return {}
    towns = {}
    for a in page.select(f'a[href^="/{prefix}/"]'):
        m = re.search(r"\(([\d,]+)\)", text(a))
        if "/id/" not in a["href"] and m and a["href"].count("/") == 4:
            towns[a["href"][1:]] = int(m[1].replace(",", ""))
    if sum(towns.values()) < number(page):
        raise ValueError(f"town list covers {sum(towns.values())} of {number(page)} listings")
    return towns

def cards(page, town, seen):
    out = {}
    for card in page.select(".property-card--result"):
        title = text(card.select_one(".property-card__title"))
        price = text(card.select_one(".property-card__price"))
        link = card.select_one('a[href*="/id/"]')
        if not link or not price or " in " not in title:
            raise ValueError("incomplete property card")
        match = re.fullmatch(r"/(properties/[^/]+/[^/]+/[^/]+)/id/(\d+)", link["href"])
        if not match or match[1] != town:
            raise ValueError(f"unexpected town or link: {link['href']}")
        seen.add(match[2])
        kind, city = title.split(" in ", 1)
        if "POA" in price or kind.lower() not in HOMES | LAND: continue
        eur = re.search(r"([\d,]+)\s*€", price)
        out[match[2]] = (BASE + link["href"], city, int(eur[1].replace(",", "")) if eur else None)
    return out

class Coverage(Enum):
    COMPLETE = auto()
    OVERLAP = auto()
    UNSTABLE = auto()
    UNREACHABLE_DETAIL = auto()
    INCOMPLETE = auto()

def town_cards(town, max_pages, deadline, mark_failed):
    """Return a town's cards, coverage and number of search pages fetched."""
    url, items, seen = f"{BASE}/{town}", {}, set()
    page = get(url, deadline=deadline)
    if no_results(page): return {}, Coverage.COMPLETE, 1
    advertised = current = number(page)
    limit = -(-advertised // PAGE_SIZE) + 1        # a page past the end serves page 1 again
    if max_pages: limit = min(max_pages, limit)
    full_pages = True
    short_page = False
    repeated = False
    for n in range(1, limit + 1):
        if n > 1:
            page = get(f"{url}?pag={n}", deadline=deadline)
            current = number(page)
        before = len(seen)
        page_ids = set()
        items.update(cards(page, town, page_ids))
        if not seen.isdisjoint(page_ids): repeated = True
        seen.update(page_ids)
        expected = min(PAGE_SIZE, current - (n - 1) * PAGE_SIZE)
        if len(page_ids) != expected or len(seen) == before: full_pages = False
        nxt = page.select_one('link[rel="next"]')
        if not nxt: break
        href = nxt.get("href", "")
        # Gate-away serves page 1 (next = 2) when the requested page no longer exists, either
        # because the results shrank or because a busy town's count drifts between pages.
        if n > 1 and href == f"{url}?pag=2" and page_ids:
            if short_page: break
            return unstable(town, items, seen, n, f"page {n} reset to page 1 (count {advertised} -> {current})")
        if len(seen) == before: break
        if not href.endswith(f"?pag={n + 1}"): raise ValueError("unexpected pagination")
        # A reset can have a different layout, but cannot excuse earlier missing cards.
        if len(page_ids) < expected:
            short_page = True
            mark_failed()
    else:
        # Only growth that actually requires another page explains an overrun.
        if limit != max_pages and not short_page and current > limit * PAGE_SIZE:
            return unstable(town, items, seen, n, f"count {advertised} -> {current} outran {limit} pages")
    # A growing count can mask repeated IDs even when we reach page 1's total.
    finished = full_pages and not nxt and n * PAGE_SIZE >= current
    if finished and not repeated and len(seen) >= max(advertised, current):
        return items, Coverage.COMPLETE, n
    overlap = finished and repeated
    if not overlap:
        mark_failed()
    print(f"  {town}: {len(seen)}/{current} unique cards "
          f"({'page overlap' if overlap else 'incomplete search'}), upsert only", file=sys.stderr)
    return items, Coverage.OVERLAP if overlap else Coverage.INCOMPLETE, n

def unstable(town, items, seen, pages, why):
    print(f"  {town}: {why}, {len(seen)} unique cards, upsert only", file=sys.stderr)
    return items, Coverage.UNSTABLE, pages

def sqm(value):
    m = re.fullmatch(r"([\d,.]+)\s*(m²|ha)", value or "")
    if m: return round(float(m[1].replace(",", "")) * (10000 if m[2] == "ha" else 1), 2)

def listing(page, url, city, region):
    fields = {text(k): text(k.find_next_sibling(class_="list-group-item__content"))
              for k in page.select(".list-group-item__label")}
    kind = fields.get("Property Type", "").lower()
    price = text(page.select_one(".single-property__price"))
    # A localized primary price can have the original euro ask in parentheses.
    eur = re.search(r"([\d,]+)\s*€", price)
    satellite = page.select_one('a[href^="https://www.google.com/maps/@"]')
    pin = re.search(r"@([\d.]+),([\d.]+),", satellite["href"]) if satellite else None
    if "POA" in price: return None
    if not eur or not pin or not kind:
        raise ValueError(f"missing euro price, map or type: {url}")
    lat, lon = float(pin[1]), float(pin[2])
    if not (35.4 <= lat <= 47.2 and 6.5 <= lon <= 18.6):
        raise ValueError(f"unexpected coordinates: {url}")
    land = kind in LAND
    if not land and kind not in HOMES: return None
    area, plot = sqm(fields.get("Living area")), sqm(fields.get("Land") or fields.get("Garden"))
    beds = fields.get("Bedrooms", "")
    desc = text(page.select_one("#collapseDescription"))
    # Some parking-only offers are filed as houses.
    if not land and not beds and re.search(r"for sale [^.!?]{0,40}(?:garage|parking) spaces?", desc, re.I):
        return None
    imgs = list(dict.fromkeys(i["src"] for i in page.select('img[src*=".gate-away.com/properties2/"]')))
    return {"u": url, "lat": lat, "lon": lon, "eur": int(eur[1].replace(",", "")),
            "name": f"{kind.capitalize()} in {city}", "tp": "land" if land else "house",
            "t": "land" if land else kind, "beds": int(beds) if beds.isdigit() else None,
            "region": region, "town": city, "desc": desc[:600],
            "imgs": imgs[:10], "approx": bool(page.select_one('[id^="divMapAlert"]')),
            "living_m2": None if land else area, "plot_m2": (plot or area) if land else plot}

def to_row(c, prev, today):
    row = {"cf": "Italy", "rg": c["region"][:40], "a": c["town"][:40], "tp": c["tp"], "t": c["t"], "beds": c["beds"],
           "usd": int(c["eur"] * EUR_USD), "cur": "EUR", "lp": str(c["eur"]), "lat": round(c["lat"], 5),
           "lon": round(c["lon"], 5), "u": c["u"], "name": c["name"], "desc": c["desc"], "imgs": c["imgs"],
           "perks": [], "r": 50, "rb": SRC, "source": "Gate-away.com", "foreign_note": FOREIGN,
           "first_seen": today, "loc_approx": c["approx"]}
    if c["tp"] != "land" and RENOVATE.search(c["desc"] or ""):
        row["perks"] = ["to renovate"]
    m2 = c["plot_m2"] if c["tp"] == "land" else c["living_m2"]
    if m2: row["m2"] = m2
    if c["living_m2"]: row["living_m2"] = c["living_m2"]
    if c["plot_m2"]: row["plot_m2"] = c["plot_m2"]; row["ac"] = round(c["plot_m2"] / 4046.86, 3)
    if prev and prev.get("lat") == row["lat"] and prev.get("lon") == row["lon"]:
        for k in CARRY:
            if k in prev: row[k] = prev[k]
    elif prev:
        row["first_seen"] = prev.get("first_seen") or today
    return row

def scrape_town(town, held, max_pages, today, deadline, mark_failed):
    """Rows, coverage and page count for one town search. held: url -> old row."""
    items, coverage, pages = town_cards(town, max_pages, deadline, mark_failed)
    region = town.split("/")[1].replace("-", " ").title()
    rows, bad = [], 0
    for ref, (link, city, eur) in items.items():
        prev = held.get(link)
        if prev and eur is not None and prev.get("lp") == str(eur):
            rows.append(prev); continue
        try:
            page = get(link, detail=True, deadline=deadline)
            if page is None: continue
            c = listing(page, link, city, region)
        except NETWORK_ERRORS as e:
            print(f"    skipping {link}: {e}", file=sys.stderr)
            if coverage is Coverage.COMPLETE:
                coverage = Coverage.UNREACHABLE_DETAIL
            continue
        except (requests.RequestException, ValueError) as e:
            mark_failed()
            print(f"    {e}", file=sys.stderr)
            bad += 1
            if bad > max(2, len(items) // 10): raise
            coverage = Coverage.INCOMPLETE
            continue
        if c: rows.append(to_row(c, prev, today))
    return rows, coverage, pages

def sweep_cards(page, region, kinds):
    """Cards of a type index: {id: (url, town path, city, euro ask)}. Others' regions and provinces are skipped."""
    out = {}
    for card in page.select(".property-card--result"):
        title = text(card.select_one(".property-card__title"))
        price = text(card.select_one(".property-card__price"))
        link = card.select_one('a[href*="/id/"]')
        match = re.fullmatch(r"/(properties/([^/]+)/([^/]+)/[^/]+)/id/(\d+)", link["href"] if link else "")
        if not match or " in " not in title or "POA" in price:
            continue
        kind, city = title.split(" in ", 1)
        if (match[2] != region or match[3] not in ALPINE_PROVINCES
                or match[3] not in PROVINCES[region].split() or kind.lower() not in kinds):
            continue
        eur = re.search(r"([\d,]+)\s*€", price)
        out[match[4]] = (BASE + match[0], match[1], city, int(eur[1].replace(",", "")) if eur else None)
    return out

def sweep(held, today, deadline, pages=SWEEP_PAGES):
    """Alpine plots and rustici from the type indexes -> {url: row}. Upsert only; raises Blocked."""
    rows, details = {}, 0
    for index, kinds in SWEEPS.items():
        for region in SWEEP_REGIONS:
            url, seen = f"{BASE}/{index}/{region}", set()
            for n in range(1, pages + 1):
                if time.monotonic() >= deadline:
                    print(f"  sweep: time budget spent at {index}/{region}", file=sys.stderr)
                    return rows
                try:
                    page = get(f"{url}?pag={n}" if n > 1 else url, deadline=deadline)
                except BudgetExpired:
                    return rows
                except (requests.RequestException, ValueError) as e:
                    print(f"  sweep {index}/{region}: {e}", file=sys.stderr); break
                found = sweep_cards(page, region, kinds)
                ids = page_ids(page) - seen
                seen |= ids
                for ref, (link, _, city, eur) in found.items():
                    if time.monotonic() >= deadline: return rows
                    if ref not in ids or link in rows: continue
                    prev = held.get(link)
                    if prev and eur is not None and prev.get("lp") == str(eur):
                        rows[link] = prev; continue
                    details += 1
                    try:
                        detail = get(link, detail=True, deadline=deadline)
                        c = detail and listing(detail, link, city, region.replace("-", " ").title())
                    except BudgetExpired:
                        return rows
                    except (requests.RequestException, ValueError) as e:
                        print(f"    sweep {link}: {e}", file=sys.stderr); continue
                    if c: rows[link] = to_row(c, prev, today)
                nxt = page.select_one('link[rel="next"]')
                # Stop at the end, on a wrap back to page 1, or when a page shows nothing new.
                if not ids or not nxt or not nxt.get("href", "").endswith(f"?pag={n + 1}"): break
    print(f"  sweep: {len(rows)} alpine plots and rustici ({details} detail pages)", file=sys.stderr)
    return rows

def page_ids(page):
    return {a["href"].rsplit("/", 1)[1] for a in page.select('.property-card--result a[href*="/id/"]')}

def dedupe(rows):
    """Drop cross-listings: same pin (4 dp), euro ask, type, living area, plot and beds; keep the lowest id.
    Many pins are an approximate town pin shared by unrelated listings, hence the extra fields."""
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: int(r["u"].rsplit("/", 1)[1])):
        key = (round(r["lat"], 4), round(r["lon"], 4), r.get("lp"), r.get("t"), r.get("living_m2"), r.get("plot_m2"), r.get("beds"))
        if key in seen: continue
        seen.add(key)
        out.append(r)
    return out

def read_cursor(cursor):
    """Return the province index and optional town path. Accept legacy --cursor integers."""
    try:
        state = json.loads(cursor.read_text())
        if type(state) is int:
            return state % len(SEARCHES), None
        prefix = state["province"]
        town = state.get("town")
        if town is not None and not re.fullmatch(r"[a-z0-9-]+", town):
            raise ValueError("invalid town slug")
        return SEARCHES.index(prefix), f"{prefix}/{town}" if town else None
    except FileNotFoundError:
        pass
    except (ValueError, TypeError, KeyError):
        print("italy-homes: invalid cursor, restarting rotation", file=sys.stderr)
    return 0, None


def write_cursor(cursor, i, town=None):
    state = {"province": SEARCHES[i % len(SEARCHES)]}
    if town:
        slug = town.rsplit("/", 1)[-1]
        if re.fullmatch(r"[a-z0-9-]+", slug):
            state["town"] = slug
    cursor.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cursor.parent, prefix=".cursor-") as scratch:
        tmp = Path(scratch) / "pending"
        tmp.write_text(json.dumps(state) + "\n")
        tmp.replace(cursor)

def main(max_pages=None, max_searches=None, budget_minutes=None, cursor=CURSOR, sweep_minutes=None,
         sweep_pages=SWEEP_PAGES):
    with run_budget(budget_minutes) as (started, deadline):
        return run(max_pages, max_searches, cursor, sweep_minutes, sweep_pages, started, deadline)


def run(max_pages, max_searches, cursor, sweep_minutes, sweep_pages, started, deadline):
    today = time.strftime("%Y-%m-%d")
    store = shards.store_for(PATH)
    countries = {"Italy"} if store else None
    d = store.load(countries) if store else shards.read_json(PATH)
    held = defaultdict(dict)
    for r in d:
        if owner(r): held[owner(r)][r["u"]] = r
    rotate = max_searches is not None or deadline is not None
    start, resume = read_cursor(cursor) if rotate else (0, None)
    count = len(SEARCHES) if max_searches is None else min(max_searches, len(SEARCHES))
    order = [(start + k) % len(SEARCHES) for k in range(count)]

    results = {}  # town -> (rows, complete)
    swept = {}    # url -> row, upsert only
    failed = stop = skipped = False

    # A deadline can discard the unfinished town's rows, but its known
    # failures must survive even when scrape_town never returns.
    def mark_failed():
        nonlocal failed
        failed = True

    def save_progress(exc, i, town=None):
        if isinstance(exc, HTTPDeadline):
            print(f"  {exc}", file=sys.stderr)
            mark_failed()
        print(f"  time budget spent, resuming at {town or SEARCHES[i % len(SEARCHES)]}", file=sys.stderr)
        if rotate: write_cursor(cursor, i, town)

    if sweep_minutes:
        sweep_deadline = started + sweep_minutes * 60
        if deadline is not None:
            sweep_deadline = min(sweep_deadline, deadline)
        try:
            swept = sweep({u: r for town in held.values() for u, r in town.items()}, today,
                          sweep_deadline, sweep_pages)
        except Blocked as e:
            print(f"  sweep: {e}, stopping", file=sys.stderr); failed = stop = True
    paginated = unsteady = 0
    for i in order:
        if stop: break
        prefix = SEARCHES[i]
        started_province = False
        try:
            # Include parsing and local work between requests in the crawl budget.
            with interrupt_at(deadline):
                started_province = True
                # Pre-advance so a crash cannot pin the rotation. A clean timeout
                # below restores the exact position, even during province lookup.
                if rotate: write_cursor(cursor, i + 1)
                towns = province_towns(prefix, deadline)
                towns = sorted(set(towns) | {t for t in held if t.startswith(prefix + "/")})
                if i == start and resume:
                    # A sidebar may gain or lose towns between runs.
                    towns = towns[bisect_left(towns, resume):]
        except BudgetExpired as exc:
            if started_province:
                save_progress(exc, i, resume if i == start else None)
            stop = True
            break
        except Blocked as e:
            print(f"  {prefix}: {e}, stopping", file=sys.stderr); failed = True; break
        except NETWORK_ERRORS as e:
            print(f"  skipping {prefix}: {e}", file=sys.stderr)
            skipped = True
            continue
        except (requests.RequestException, ValueError) as e:
            print(f"  {prefix}: {e}", file=sys.stderr); failed = True; continue
        done = []
        for pos, town in enumerate(towns):
            entered = False
            try:
                with interrupt_at(deadline):
                    entered = True
                    rows, coverage, pages = scrape_town(town, held[town], max_pages, today, deadline, mark_failed)
                if coverage is Coverage.UNREACHABLE_DETAIL and not rows:
                    skipped = True
                    continue
                results[town] = (rows, coverage is Coverage.COMPLETE)
                if pages > 1: paginated += 1
                if coverage is Coverage.UNSTABLE: unsteady += 1
                done.append(town)
            except BudgetExpired as exc:
                if entered and town == resume:
                    # One oversized town must not starve the rest of the province.
                    if pos + 1 < len(towns):
                        save_progress(exc, i, towns[pos + 1])
                    else:
                        save_progress(exc, i + 1)
                else:
                    save_progress(exc, i, town)
                stop = True; break
            except Blocked as e:
                print(f"  {town}: {e}, stopping", file=sys.stderr); failed = stop = True; break
            except NETWORK_ERRORS as e:
                print(f"  skipping {town}: {e}", file=sys.stderr)
                skipped = True
            except (requests.RequestException, ValueError) as e:
                print(f"  {town}: {e}", file=sys.stderr); failed = True
        whole = [t for t in done if results[t][1]]
        fresh, had = sum(len(results[t][0]) for t in whole), sum(len(held[t]) for t in whole)
        if had >= 10 and fresh < had * 0.8:
            print(f"  {prefix}: {fresh} scraped vs {had} held, upsert only", file=sys.stderr)
            for t in whole: results[t] = (results[t][0], False)
            failed = True
        print(f"  {prefix}: {len(done)}/{len(towns)} towns, {len(whole)} complete, "
              f"{sum(len(results[t][0]) for t in done)} listings", file=sys.stderr)
        if stop: break

    if not results and not swept:
        print("italy-homes: nothing scraped, kept the old rows", file=sys.stderr)
        if not failed and (skipped or stop):
            return
        sys.exit(2)
    if unsteady > max(2, paginated // 10):
        print(f"italy-homes: {unsteady} of {paginated} paginated towns had unstable pagination", file=sys.stderr)
        failed = True
    # Only fresh candidates compete for the lowest ID. A matching approximate
    # pin cannot displace a row from a failed, unvisited or incomplete town.
    complete_towns = {town for town, (_, complete) in results.items() if complete}
    new = {r["u"]: r for rows, _ in results.values() for r in rows}
    # A complete crawl supersedes the earlier index, including URLs it dropped.
    for u, r in swept.items():
        if owner(r) not in complete_towns:
            new.setdefault(u, r)
    fresh = dedupe(new.values())
    fresh_urls = {r["u"] for r in fresh}
    with publication(store), edit_listings(PATH, countries) as d:
        held_n = sum(1 for r in d if owner(r))
        protected = []
        for r in d:
            town = owner(r)
            if town and r["u"] not in fresh_urls and town not in complete_towns:
                protected.append(r)
        rows = protected + fresh
        d[:] = [r for r in d if not owner(r)] + rows
    print(f"italy-homes: {len(rows)} Italian homes and plots held ({held_n} before; {len(results)} towns "
          f"crawled, {len(complete_towns)} complete)", file=sys.stderr)
    if failed: sys.exit(2)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("max_pages", nargs="?", type=int)
    parser.add_argument("--max-searches", type=int)
    parser.add_argument("--budget-minutes", "--max-minutes", type=float)
    parser.add_argument("--cursor", type=Path, default=CURSOR)
    parser.add_argument("--sweep-minutes", type=float, help="alpine plot/rustico sweep first (within the budget)")
    parser.add_argument("--sweep-pages", type=int, default=SWEEP_PAGES)
    args = parser.parse_args()
    limits = (args.max_pages, args.max_searches, args.budget_minutes, args.sweep_minutes, args.sweep_pages)
    if any(n is not None and not 0 < n < math.inf for n in limits):
        parser.error("limits must be positive and finite")
    main(args.max_pages, args.max_searches, args.budget_minutes, args.cursor, args.sweep_minutes, args.sweep_pages)
