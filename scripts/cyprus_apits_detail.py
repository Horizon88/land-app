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
PARSER = 13                 # bump when parse() changes: description areas and homes without a built area from an
                            # older parser are re-read
MAX_BAD = 3                 # consecutive non-listing pages before stopping
SAVE_EVERY = 25
BUILT = (15, 5000)          # plausible m² ranges; anything outside is ignored
PLOT = (20, 5_000_000)
clock = time.monotonic      # patched by the tests
sleep = time.sleep

# Never the tail of another number: "134,50 m²", or "1 795 m²" (a thousands group split by a space).
NUM = r"(?<![\d.,])(?<!\d[ \u00a0\u202f])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
# In "Label: value" fields the value may group thousands with spaces: "Plot size: 1 795 m²".
NUM_FIELD = r"(?<![\d.,])(\d{1,3}(?:[,\u00a0\u202f ]\d{3})+|\d+)(?:\.(\d+))?"
UNIT = r"\s*(?:m²|m2|m\s*<span>\s*2\s*</span>|sq\.?\s*m(?:etres|eters)?\b|sqm\b|square\s+met(?:re|er)s?)"
# Built area from description text. Two readings, both biased to leave the area unset:
#  - "Label: value" items (agents' spec lists): only a whole-home label ("Internal covered area",
#    "Total covered", "Living space") counts, and not when a part of the home is named in the words
#    leading to the label ("Basement - Internal area: 40 m²") or right after the value ("(garage)").
#  - Prose: apart from an exclusion or breakdown after the value, a sentence must name no part of the
#    home ("The basement has an internal area of 40 m²" is skipped), and another field's value
#    ("Plot size: 795 m² Covered area: N/A") is never borrowed.
# Several different figures resolve to the one labelled internal / living (Cyprus "total covered"
# areas add the covered verandas and garage), else to one total; otherwise nothing is set.
LABEL = (r"(?:total\s+)?(?:internal(?:\s+covered)?|covered(?:\s+internal)?|built|living|habitable|indoor)"
         r"(?:\s+living)?\s+(?:area|space|size)s?|total\s+covered(?:\s+areas?)?")
QUALIFIER = r"(?:approx\.?\s*|approximately\s*|about\s*|circa\s*)?"
ITEM = re.compile(r"(?<![A-Za-z])(?P<label>" + LABEL + r")\s*(?:[:=]|[-–—])\s*" + QUALIFIER + NUM_FIELD + UNIT, re.I)
PROSE = re.compile(r"(?<![A-Za-z])(?P<label>" + LABEL + r")\s+(?:is\s+|of\s+|totals?\s+|measures?\s+|amounts?\s+to\s+)?"
                   + QUALIFIER + NUM + UNIT, re.I)
# Number first: "185 m² covered area", "210 m² of internal living space".
PROSE_FIRST = re.compile(NUM + UNIT + r"\s+(?:of\s+)?(?P<label>" + LABEL + r")(?![A-Za-z])", re.I)
FIELD_VALUE = re.compile(r"(?:[:=]|[-–—])\s*" + QUALIFIER + r"$", re.I)   # the number is the previous field's value
OWN_VALUE = re.compile(r"\s*(?:[:=\-–—]|is\b|of\b)\s*\d", re.I)        # the label has its own value
BARE_VALUE = re.compile(r"\s*\d")                                       # a number on both sides: ambiguous
PART_WORDS = (r"basements?|cellars?|floors?|levels?|mezzanine|attic|loft|veranda[hs]?|terraces?|balcon(?:y|ies)|"
              r"patios?|porch|pergola|garages?|carports?|parking|stor(?:e|age)|roof|annexe?|guest\s*(?:house|apartment|suite|wing)|studio|pool|"
              r"uncovered|semi[- ]covered|plot|land|garden|yard")
PART = re.compile(r"\b(?:" + PART_WORDS + r")\b", re.I)
OTHER = re.compile(r"\b(?:other|additional|extra|remaining|outdoor|external|exterior)\s*$", re.I)   # "Other Covered Areas: 28 m²"
# Parts that disqualify a whole prose sentence. A plot, garden or pool is named alongside the home's
# area all the time ("210 m² on a 600 m² plot"), so those only count right after a value (AFTER).
SENTENCE_PART = re.compile(
    r"\b(?:basements?|cellars?|lower\s+ground|(?:ground|first|second|upper|lower|top)\s+(?:floor|level)s?|floor\s+\d|"
    r"mezzanine|attic|loft|veranda[hs]?|terraces?|balcon(?:y|ies)|patios?|porch|pergola|garages?|carports?|parking|"
    r"stor(?:e|age)(?:\s+rooms?)?|roof|annexe?|guest\s*(?:house|apartment|suite|wing)|pool\s*(?:house|room)|studio|uncovered|"
    r"semi[- ]covered)\b", re.I)
# A part named right after a value, unless it is the next item with its own value ("311 m² Plot Size - 795 m²").
# Where in the house a value is, as opposed to an amenity beside it ("with a swimming pool",
# "on a 600 m² plot" say nothing about which floor area was measured).
PLACE_WORDS = (r"basements?|cellars?|lower\s+ground|(?:ground|first|second|upper|lower|top)\s+(?:floor|level)s?|floors?|levels?|"
               r"mezzanine|attic|loft|veranda[hs]?|terraces?|balcon(?:y|ies)|patios?|porch|pergola|garages?|carports?|"
               r"parking|stor(?:e|age)(?:\s+rooms?)?|roof(?:\s*(?:top|garden|terrace))?|annexe?|"
               r"guest\s*(?:house|apartment|suite|wing)|pool\s*(?:house|room)|studio")
# A part named right after a value, after a preposition ("in the basement", "of 40 m² of basement") or
# directly ("40 m² basement", "300 m² plot") -- unless it is the next item with its own value
# ("Plot Size - 795 m²", "Roof Garden: 31.80 m²"). Parentheses are judged by QUALIFIED below.
NEXT_ITEM = r"(?!\s*(?:area|size|space)?\s*(?:[:=\-–—]|is\b)?\s*\d|(?:\s+[A-Za-z]+){1,3}\s*(?:[:=]|\s[-–—])\s*\d)"
AFTER = re.compile(
    r"\s*,?\s*(?:of|for|in|on|at|within|including|incl\.?|inc\.?|with)\s+(?:the\s+|a\s+)?(?:[A-Za-z-]+\s+){0,2}"
    r"(?:" + PLACE_WORDS + r")\b" + NEXT_ITEM +
    r"|\s*,?\s*(?:(?:un)?covered\s+|private\s+|large\s+|separate\s+|double\s+)?"
    r"(?:" + PLACE_WORDS + r"|plot|land|garden|yard)\b" + NEXT_ITEM, re.I)
# A capacity ("garage for 2 cars") or modifier ("separate garage") still describes the measured
# place. Only an explicit exclusion or the place's own area makes it a separate detail.
PAREN = re.compile(r"\s*[(\[]([^)\]]{0,80})")
PLACE = re.compile(r"\b(?:" + PLACE_WORDS + r")\b", re.I)
EXCLUDED = re.compile(r"\s*,?\s*(?:excl(?:uding|udes?)?|not\s+including|without|apart\s+from|except)\b\.?", re.I)
NEXT_PLACE = re.compile(r"\s*,?\s*(?:the\s+|a\s+)?(?:covered\s+)?(?:" + PLACE_WORDS + r")\b", re.I)
AREA_AFTER = re.compile(r"(?:\s+for\s+\d+\s+(?:cars?|vehicles?))?\s*(?:area|size|space)?\s*(?:[:=\-–—]|is\b|of\b)?\s*"
                        + QUALIFIER + NUM_FIELD + UNIT, re.I)
AREA_BEFORE = re.compile(NUM_FIELD + UNIT + r"\s+(?:of\s+)?(?:(?:covered|double|separate)\s+)?$", re.I)


def qualified(text, end, *, prose=False):
    """Does a component qualify this figure, or (in prose) occur elsewhere in its sentence?"""
    if prose and SENTENCE_PART.search(text, 0, end):
        return True
    m = PAREN.match(text, end)
    if m:
        note = m.group(1)
        places = list(PLACE.finditer(note))
        if places:
            if not EXCLUDED.match(note) and any(
                    not AREA_AFTER.match(note, p.end()) and not AREA_BEFORE.search(note, 0, p.start())
                    for p in places):
                return True
            # Skip only this figure's own breakdown or exclusion.
            end = m.end()
    elif prose:
        # The same detail can follow without parentheses: "195 m² excluding the pool house"
        # or "195 m², pool house: 40 m²". Check the rest of the sentence as usual.
        exclusion = EXCLUDED.match(text, end)
        place = NEXT_PLACE.match(text, exclusion.end() if exclusion else end)
        if place and (exclusion or AREA_AFTER.match(text, place.end())):
            end = place.end()
    return prose and bool(SENTENCE_PART.search(text, end))


WHOLE = re.compile(r"\b(?:internal|living|habitable|indoor)\b", re.I)
TOTAL = re.compile(r"\b(?:total|overall)\b", re.I)
BULLET = re.compile(r"\s[-–•]\s(?=[A-Z])")
# A bullet ending in where-in-the-house heads the next one: "Basement - Internal area 40 m²".
HEADING = re.compile(r"\b(?:basements?|cellars?|lower\s+ground|(?:ground|first|second|upper|lower|top)\s+(?:floor|level)|"
                     r"annexe?|guest\s*(?:house|apartment|suite|wing)|pool\s*(?:house|room)|studio|attic|loft|mezzanine)\s*$", re.I)
# ...and so does a bullet ending in a part ("Garage - Covered area 40 m²", "covered parking - ..."). Plots,
# gardens and pools are listed as amenities, not as headings.
SHORT_HEADING = re.compile(r"(?:^|\s)(?:[A-Za-z-]+\s+)?(?:" + PART_WORDS.replace("|plot|land|garden|yard", "").replace("pool|", "")
                           + r")\s*$", re.I)
# Sentence ends, also where agents run them together: "19%.Areas:", "NeighbourhoodThe villa".
SENTENCE_END = re.compile(r"[.;!?](?=\s*[A-Z(\u0370-\u03ff]|\s*$)|\n|(?<=[a-z])(?=[A-Z][a-z])")


# Where a label's lead-in starts: after a "label: value" item ("Bathrooms: 3", "Parking: 2 spaces"), a
# value with a unit or a sentence end. A count under a place heading is not an item end: "Basement: 2 rooms,
# internal area: 40 m²" still names the basement.
GARAGE = re.compile(r"\b(?:garages?|carports?)\s*$", re.I)
MAIN_HOME = re.compile(r"\bmain\s+(?:house|home|villa|residence)\s*$", re.I)
COUNT = r"(?:rooms?|bedrooms?|bathrooms?|beds?|wc|toilets?|en-?suites?|levels?|floors?|storeys?|cars?|vehicles?|spaces?)\b"
# Another field after the area, e.g. ", Bedrooms: 3", ", 3 bedrooms" or "Total covered area 260".
# Without a field separator, require a known label so "with 2 doors" stays part of the garage.
NEXT_FIELD = re.compile(
    r"\s*,?\s*(?:[A-Za-z]+(?:\s+[A-Za-z]+){0,4}\s*[:=–—-]\s*\d|\d+\s*" + COUNT +
    r"|(?:" + LABEL + r"|plot(?:\s+(?:size|area))?|" + COUNT + r")\s+\d)", re.I)
# Only punctuation between digits belongs to the number. Keep the delimiter in "Bedrooms: 3, Garage: ...".
ITEM_END = re.compile(r"(?:[:=]|[-–—])\s*\d+(?:[.,]\d+)*(?P<count>\s*" + COUNT + r")?(?:" + UNIT + r")?|\d" + UNIT
                      + r"|[.;!?](?:\s|$)", re.I)


def run_before(text, start, width=60, *, item_end=None):
    """The words leading up to `start` since the previous "label: value" item or sentence end:
    "Basement (", "Basement: 2 rooms, ", "Garage - ", but not "Bathrooms: 3" or "Parking: 2 spaces"."""
    offset = max(0, start - width)
    head = text[offset:start]
    last = 0
    for m in ITEM_END.finditer(head):
        if m.group("count"):
            heading = head[last:m.start()]
            if HEADING.search(heading):
                continue
            if item_end is not None and GARAGE.search(heading):
                # A parenthesized area or an isolated "Garage: 2 cars, internal area: ..." describes
                # the garage. In a list, a field on either side makes the capacity its own item.
                gap = head[m.end():].strip()
                if gap.endswith(("(", "[")):
                    continue
                # An earlier field outside "(Garage: 2 cars, internal area: ...)" is unrelated.
                local_heading = re.split(r"[(\[]", heading)[-1]
                if gap == "," and "," not in local_heading and not NEXT_FIELD.match(text, item_end):
                    continue
        last = m.end()
    return head[last:]


def desc_built(text):
    """The home's built m² from description text, or None when absent, a part of the home, or ambiguous."""
    text = text.replace("\u03a4", "T")          # a Greek capital tau typed for "Total"
    seen = []
    main_areas = set()
    for m in ITEM.finditer(text):
        lead = run_before(text, m.start("label"), item_end=m.end())
        if (PART.search(lead) or OTHER.search(lead) or PART.search(m.group("label")) or AFTER.match(text, m.end())
                or qualified(text, m.end())):
            continue
        if (x := plausible(num(m, 2), BUILT)) is not None:
            seen.append((x, m.group("label")))
            if MAIN_HOME.search(lead) and WHOLE.search(m.group("label")):
                main_areas.add(x)
    # Dash bullets ("- Internal area 245 m² - Covered veranda 8 m²") are judged one at a time, except
    # after a one-word part heading ("Basement - internal area 40 m²").
    bullets = []
    for sentence in SENTENCE_END.split(text):
        items = BULLET.split(sentence)
        bullets += [b for i, b in enumerate(items)
                    if not (i and (HEADING.search(items[i - 1]) or SHORT_HEADING.search(items[i - 1])))]
    for sentence in bullets:
        ambiguous = set()
        for m in PROSE_FIRST.finditer(sentence):
            if FIELD_VALUE.search(sentence[:m.start()]) or OWN_VALUE.match(sentence, m.end()):
                continue
            if BARE_VALUE.match(sentence, m.end()):
                ambiguous.add(m.start("label"))
                continue
            if (PART.search(run_before(sentence, m.start())) or PART.search(m.group("label"))
                    or qualified(sentence, m.end(), prose=True)):
                continue
            if (x := plausible(num(m), BUILT)) is not None:
                seen.append((x, m.group("label")))
        for m in PROSE.finditer(sentence):
            if m.start("label") in ambiguous or AFTER.match(sentence, m.end()) or qualified(sentence, m.end(), prose=True):
                continue
            lead = run_before(sentence, m.start("label"))
            if PART.search(lead) or OTHER.search(lead):
                continue
            if (x := plausible(num(m, 2), BUILT)) is not None:
                seen.append((x, m.group("label")))
    # An explicit main-house internal figure disambiguates other internal figures in the same list.
    if len(main_areas) == 1:
        return main_areas.pop()
    values = {x for x, _ in seen}
    if len(values) <= 1:
        return values.pop() if values else None
    for kind in (WHOLE, TOTAL):
        picked = {x for x, label in seen if kind.search(label)}
        if len(picked) == 1:
            return picked.pop()
    return None


def num(m, i=1):
    whole, frac = m.group(i), m.group(i + 1)
    return float(re.sub(r"[,\s\u00a0\u202f]", "", whole) + ("." + frac if frac else ""))


def plausible(x, bounds):
    return x if x is not None and bounds[0] <= x <= bounds[1] else None


def parse(page):
    """{"built", "plot", "src"} from a detail page; ValueError when the page has no details list."""
    ul = re.search(r'<ul class="details[^"]*">(.*?)</ul>', page, re.S)
    if not ul or "apits_property_details" not in page:
        raise ValueError("no property details")
    fields = {}
    for li in re.findall(r"<li>(.*?)</li>", ul.group(1), re.S):
        label, _, value = html.unescape(li).partition(":")
        m = re.match(r"\s*" + NUM_FIELD + UNIT, value, re.I)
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
