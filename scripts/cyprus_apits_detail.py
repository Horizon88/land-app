"""Built and plot m² for A Place in the Sun Cyprus rows, read from each listing's detail page.

The search cards carry the price, pin and bedrooms but no floor area, so Cyprus homes could only be
compared per bedroom. Each detail page has a "Property Details" list:

    <li>Bedrooms: 4</li> <li>Plot size: 267 m<span>2</span></li> <li>Habitable space: 195 m<span>2</span></li>

"Habitable space" is the built (covered) area and "Plot size" the lot. When the list has no
habitable space, a sentence in the full description that names the covered / internal / built /
living area ("The internal covered area is 195 sq.m") is used instead, marked area_src "desc": a figure
for one part of the home (basement, a floor, veranda, roof garden...) is skipped, and conflicting
whole-home figures leave the area unset unless exactly one is labelled total.

Results are cached by reference in data/apits_cy_detail.json (public listing facts only), so a run
can stop at any point (--max-minutes, --limit, Ctrl-C) and the next one resumes where it left off.
cyprus_apits.py applies the cache when it rebuilds the rows, so the areas survive every crawl.
Pages load one at a time with --delay seconds between them (default 1). A 403 or 429 stops the run
at once (what was read so far is kept), is recorded in data/apits_cy_blocked.json and exits 3; while
that record is under 12 hours old (cyprus_apits.py writes it too) no page is requested at all. Three
pages in a row that are not a listing (a challenge or error page) also stop the run. Nothing here
tries to get past a block.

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
PARSER = 4                  # bump when parse() changes: description areas and homes without a built area from an
                            # older parser are re-read
MAX_BAD = 3                 # consecutive non-listing pages before stopping
SAVE_EVERY = 25
BUILT = (15, 5000)          # plausible m² ranges; anything outside is ignored
PLOT = (20, 5_000_000)
clock = time.monotonic      # patched by the tests
sleep = time.sleep

NUM = r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"     # never the tail of "134,50"
UNIT = r"\s*(?:m²|m2|m\s*<span>\s*2\s*</span>|sq\.?\s*m(?:etres|eters)?\b|sqm\b|square\s+met(?:re|er)s?)"
DESC_BUILT = re.compile(
    r"\b(?:internal(?:\s+covered)?|covered(?:\s+internal)?|built|build|living|habitable|indoor)\s+"
    r"(?:living\s+)?(?:area|space|size)\s*(?:is|of|:|-|totals?|measures?|amounts?\s+to)?\s*(?:approx\.?\s*|approximately\s*|about\s*|circa\s*)?"
    + NUM + UNIT, re.I)


# The same with the number first: "185 m² covered area", "101 m² of internal living space".
DESC_BUILT_FIRST = re.compile(
    NUM + UNIT + r"\s+(?:of\s+)?(?P<label>(?:internal(?:\s+covered)?|covered(?:\s+internal)?|built|living|habitable|indoor)\s+"
    r"(?:living\s+)?(?:area|space))\b", re.I)
OWN_VALUE = re.compile(r"\s*(?:[:=\-–]|is\b|of\b)\s*\d", re.I)     # "... Internal area: 183 m²": the next item's label
BARE_VALUE = re.compile(r"\s*\d")                                 # "185 m² covered area 300 m² plot": ambiguous
# A covered-area figure for one part of the home ("Basement covered area: 40 m²", "ground floor
# internal area 90 m²", "40 sq.m basement") is not the home's floor area. PART is read in the two words
# before the label, AFTER right after the unit.
PART = re.compile(
    r"\b(?:basements?|cellars?|ground|first|second|upper|lower|top|floors?|levels?|mezzanine|attic|loft|"
    r"veranda[hs]?|terraces?|balcon(?:y|ies)|patios?|porch|pergola|garages?|carports?|parking|stor(?:e|age)|"
    r"roof|annexe?|guest|studio|pool|uncovered|semi[- ]covered)\b", re.I)
AFTER = re.compile(
    r"\s*[(\[]?\s*(?:of\s+(?:the\s+)?|for\s+the\s+|in\s+the\s+)?(?:(?:un)?covered\s+|private\s+|large\s+)?"
    r"(?:basements?|cellars?|veranda[hs]?|terraces?|balcon(?:y|ies)|patios?|garages?|stor(?:e|age)|roof\s*garden|plot|"
    r"land|garden|annexe?|attic|loft)\b"
    r"(?!\s*(?:size|area|space)?\s*[:=\-–]?\s*\d)", re.I)       # "311 m² Plot Size - 795 m²" is the next item
# Where the area is, named after it in either word order: "40 m² of living space in the basement",
# "covered area: 40 m² (basement)".
INSIDE = re.compile(
    r"\s*[(\[,]?\s*(?:(?:in|on|at|of|within)\s+(?:the\s+)?)?(?:basements?|cellars?|lower\s+ground|"
    r"(?:ground|first|second|upper|lower|top)\s+(?:floor|level)|annexe?|guest\s*(?:house|apartment|suite)|attic|"
    r"loft|studio|mezzanine)\b(?!\s*(?:area|size)?\s*[:=\-–]?\s*\d)", re.I)    # "... Ground Floor - 110 m²" is the next item
WHOLE = re.compile(r"\b(?:internal|living|habitable|indoor)\b", re.I)
TOTAL = re.compile(r"\b(?:total|overall|whole|entire)\b", re.I)


def words_before(text, start, n=2):
    """The last `n` words before `start` in the same list item or clause."""
    # A colon stays inside: "Basement: internal area 40 m²" names the basement.
    head = re.split(r"[.;!?()\[\]|•·,]|\s[-–—]\s|\band\b|\bplus\b|\d", text[max(0, start - 60):start])[-1]
    return " ".join(head.split()[-n:])


def desc_built(text):
    """The home's built m² from description sentences, or None when absent or ambiguous. Several
    whole-home figures resolve to the one labelled internal / living (Cyprus "total covered" areas add
    the covered verandas and garage), else to the one labelled total; otherwise nothing is set."""
    text = text.replace("\u03a4", "T")          # a Greek capital tau typed for "Total"
    seen, ambiguous = [], set()
    for m in DESC_BUILT_FIRST.finditer(text):
        if OWN_VALUE.match(text, m.end()):
            continue
        if BARE_VALUE.match(text, m.end()):
            ambiguous.add(m.start("label"))      # a number on both sides of the label: which one is it?
            continue
        lead = words_before(text, m.start()) + " " + m.group("label")
        if not PART.search(lead) and not INSIDE.match(text, m.end()) and (x := plausible(num(m), BUILT)) is not None:
            seen.append((x, lead))
    for m in DESC_BUILT.finditer(text):
        if m.start() in ambiguous:
            continue
        lead = words_before(text, m.start()) + " " + m.group(0)[:m.group(0).find(m.group(1))]
        if PART.search(lead) or AFTER.match(text, m.end()) or INSIDE.match(text, m.end()):
            continue
        if (x := plausible(num(m), BUILT)) is not None:
            seen.append((x, lead))
    values = {x for x, _ in seen}
    if len(values) <= 1:
        return values.pop() if values else None
    for kind in (WHOLE, TOTAL):
        picked = {x for x, lead in seen if kind.search(lead)}
        if len(picked) == 1:
            return picked.pop()
    return None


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
        built = desc_built(text)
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
        older = (hit is not None and not hit.get("gone") and (r.get("tp") or "land") != "land" and hit.get("v", 1) < PARSER
                 and (not hit.get("built") or hit.get("src") == "desc"))
        if hit is None or older or stale(hit, today, refresh_days):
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
                    cache[ref] = dict(parse(page), at=today, v=PARSER)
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
        cy.mark_blocked(e, who="cyprus_apits_detail")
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
    if (status := cy.blocked_recently()):
        # Blocked earlier (this run's crawl, or within the cooldown): apply the cache, request nothing.
        read, why = 0, f"HTTP {status} within the last {cy.BLOCK_COOLDOWN_HOURS} h, not contacting the site"
    else:
        todo = queue(cy.load(a.out), cache, refs, a.refresh_days)
        print(f"cyprus-apits-detail: {len(todo)} pages to read, {len(cache)} cached", file=sys.stderr)
        deadline = clock() + 60 * a.max_minutes
        read, why = crawl(todo, cache, deadline, a.limit, a.delay, save=lambda c: save_cache(c, a.cache))
    print(f"cyprus-apits-detail: read {read}" + (f", stopped by {why}" if why else ""), file=sys.stderr)
    if not a.no_write:
        with edit_listings(a.out, ["Cyprus"]) as d:
            changed = sum(apply(r, cache) for r in d if cy.owner(r) is not None)
        print(f"cyprus-apits-detail: {changed} rows updated", file=sys.stderr)
    if why and why.startswith("HTTP"):
        sys.exit(cy.BLOCKED_EXIT)
    if why and why not in ("limit", "time budget"):
        sys.exit(2)


if __name__ == "__main__":
    main()
