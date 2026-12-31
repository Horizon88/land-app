"""Built and plot m² for A Place in the Sun Cyprus rows, read from each listing's detail page.

The search cards carry the price, pin and bedrooms but no floor area, so Cyprus homes could only be
compared per bedroom. Each detail page has a "Property Details" list:

    <li>Bedrooms: 4</li> <li>Plot size: 267 m<span>2</span></li> <li>Habitable space: 195 m<span>2</span></li>

"Habitable space" is the built (covered) area and "Plot size" the lot. When the list has no
habitable space, a sentence in the full description that names the covered / internal / built /
living area ("The internal covered area is 195 sq.m") is used instead, marked area_src "desc".

Results are cached by reference in data/apits_cy_detail.json (public listing facts only), so a run
can stop at any point (--max-minutes, --limit, Ctrl-C) and the next one resumes where it left off.
cyprus_apits.py applies the cache when it rebuilds the rows, so the areas survive every crawl.
Pages load one at a time with --delay seconds between them (default 1). A 403 or 429 stops the run
at once (what was read so far is kept); so do three pages in a row that are not a listing (a
challenge or error page). Nothing here tries to get past a block.

Rows get, when the page states them:
  homes  living_m2 = m2 = built area; plot_m2 = lot (kept for reference, never used as the floor area)
  land   m2 = plot_m2 = lot, ac
A home with a lot but no built area keeps no m2, so it is never priced per lot m² as if it were floor area.

Usage: python3 scripts/cyprus_apits_detail.py [--max-minutes M] [--limit N] [--delay S]
                                              [--refs AP1,AP2] [--refresh-days D] [--no-write] [--out PATH]
"""
import argparse, html, json, os, re, sys, time

if __package__:
    from . import cyprus_apits as cy
    from .listings_update import edit_listings
else:
    import cyprus_apits as cy
    from listings_update import edit_listings

CACHE = cy.DETAILS
MAX_MINUTES = 9
DELAY = 1.0
REFRESH_DAYS = 180          # re-read a cached page after this long
MAX_BAD = 3                 # consecutive non-listing pages before stopping
SAVE_EVERY = 25
BUILT = (15, 5000)          # plausible m² ranges; anything outside is ignored
PLOT = (20, 5_000_000)
clock = time.monotonic      # patched by the tests
sleep = time.sleep

NUM = r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
UNIT = r"\s*(?:m²|m2|m\s*<span>\s*2\s*</span>|sq\.?\s*m(?:etres|eters)?\b|sqm\b|square\s+met(?:re|er)s?)"
DESC_BUILT = re.compile(
    r"\b(?:internal(?:\s+covered)?|covered(?:\s+internal)?|built|build|living|habitable|indoor)\s+"
    r"(?:living\s+)?(?:area|space|size)\s*(?:is|of|:|-|totals?|measures?|amounts?\s+to)?\s*(?:approx\.?\s*|approximately\s*|about\s*|circa\s*)?"
    + NUM + UNIT, re.I)


def num(m, i=1):
    whole, frac = m.group(i), m.group(i + 1)
    return float(whole.replace(",", "") + ("." + frac if frac else ""))


def plausible(x, bounds):
    return x if x is not None and bounds[0] <= x <= bounds[1] else None


def parse(page):
    """{"built", "plot", "src"} from a detail page; ValueError when the page has no details list."""
    ul = re.search(r'<ul class="details[^"]*">(.*?)</ul>', page, re.S)
    if not ul or "apits_property_details" not in page:
        raise ValueError("no property details")
    fields = {}
    for li in re.findall(r"<li>(.*?)</li>", ul.group(1), re.S):
        label, _, value = li.partition(":")
        m = re.match(r"\s*" + NUM + UNIT, value, re.I)
        if m:
            fields[label.strip().casefold()] = num(m)
    built = plausible(fields.get("habitable space") or fields.get("built area") or fields.get("covered area")
                      or fields.get("internal area") or fields.get("living area"), BUILT)
    plot = plausible(fields.get("plot size") or fields.get("plot area") or fields.get("land size"), PLOT)
    src = "details" if built else None
    if not built:
        body = page[page.find("Full Description"):] if "Full Description" in page else ""
        text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body[:40000])).split())
        m = DESC_BUILT.search(text)
        built = plausible(num(m) if m else None, BUILT)
        src = "desc" if built else None
    return {"built": built, "plot": plot, "src": src}


def load_cache(path=CACHE):
    return cy.load_details(path)


def save_cache(cache, path=CACHE):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(dict(sorted(cache.items())), f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    os.replace(tmp, path)


apply = cy.apply_detail


def stale(hit, today, days):
    try:
        return (time.mktime(time.strptime(today, "%Y-%m-%d")) - time.mktime(time.strptime(hit["at"], "%Y-%m-%d"))) > days * 86400
    except (KeyError, TypeError, ValueError):
        return True


def queue(rows, cache, refs=None, refresh_days=REFRESH_DAYS, today=None):
    """apits-cy rows to read, best first: asked-for refs, then wide water views, then the rest."""
    today = today or time.strftime("%Y-%m-%d")
    out = []
    for r in rows:
        ref = cy.ref_of(r.get("u"))
        if not ref or cy.owner(r) is None:
            continue
        if refs is not None:
            if ref in refs: out.append(r)
            continue
        hit = cache.get(ref)
        if hit is None or stale(hit, today, refresh_days):
            out.append(r)
    def rank(r):
        view = r.get("view_deg") or 0
        return (-(view >= 90), -view, cy.ref_of(r["u"]))
    return sorted(out, key=rank)


def crawl(rows, cache, deadline=None, limit=None, delay=DELAY, save=None, get=None):
    """Read detail pages into `cache`. Returns (read, why_stopped or None)."""
    get = get or cy.get
    today = time.strftime("%Y-%m-%d")
    read = bad = 0
    why = None
    try:
        for i, r in enumerate(rows):
            if limit is not None and read >= limit:
                why = "limit"; break
            if deadline is not None and clock() >= deadline:
                why = "time budget"; break
            ref = cy.ref_of(r["u"])
            page = get(r["u"].split("?")[0], deadline)
            if page == "":
                cache[ref] = {"gone": True, "at": today}
                bad = 0
            elif page is None:
                bad += 1
            else:
                try:
                    cache[ref] = dict(parse(page), at=today)
                    bad = 0
                except ValueError:
                    bad += 1
            read += 1
            if bad >= MAX_BAD:
                why = f"{bad} pages in a row were not listings"; break
            if save and read % SAVE_EVERY == 0:
                save(cache)
            if i + 1 < len(rows) and (deadline is None or clock() + delay + 5 < deadline):
                sleep(delay)
    except cy.Budget:
        why = "time budget"
    except cy.Blocked as e:
        why = f"HTTP {e}"
    if save:
        save(cache)
    return read, why


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-minutes", type=float, default=MAX_MINUTES)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--delay", type=float, default=DELAY, help="seconds between pages")
    ap.add_argument("--refs", help="comma-separated references to (re)read, e.g. AP4121660")
    ap.add_argument("--refresh-days", type=float, default=REFRESH_DAYS)
    ap.add_argument("--no-write", action="store_true", help="update the cache only, leave the listings alone")
    ap.add_argument("--out", default=cy.PATH)
    ap.add_argument("--cache", default=CACHE)
    a = ap.parse_args(argv)
    if a.max_minutes <= 0 or a.delay < .5 or (a.limit is not None and a.limit < 1):
        ap.error("--max-minutes and --limit must be positive, --delay at least 0.5")
    refs = {x.strip().upper() for x in a.refs.split(",") if x.strip()} if a.refs else None
    cache = load_cache(a.cache)
    todo = queue(cy.load(a.out), cache, refs, a.refresh_days)
    print(f"cyprus-apits-detail: {len(todo)} pages to read, {len(cache)} cached", file=sys.stderr)
    deadline = clock() + 60 * a.max_minutes
    read, why = crawl(todo, cache, deadline, a.limit, a.delay, save=lambda c: save_cache(c, a.cache))
    print(f"cyprus-apits-detail: read {read}" + (f", stopped by {why}" if why else ""), file=sys.stderr)
    if not a.no_write:
        with edit_listings(a.out, ["Cyprus"]) as d:
            changed = sum(apply(r, cache) for r in d if cy.owner(r) is not None)
        print(f"cyprus-apits-detail: {changed} rows updated", file=sys.stderr)
    if why and why != "limit" and why != "time budget":
        sys.exit(2)


if __name__ == "__main__":
    main()
