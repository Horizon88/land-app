"""SouthCoast MA (+ Little Compton / Tiverton RI) houses: today's Redfin price, status and water words.

Feeds the "baller SouthCoast" hunt (big houses with a water view AND a price cut). Redfin's map
search (stingray/api/gis, JSON) still answers us directly, unlike its listing pages and history API.
For every house it returns in the SouthCoast tiles, the matching row in docs/listings.json (same
Redfin URL) gets:
  usd / lp        today's price, so scripts/snapshot_history.py records any cut in price_drops
  redfin_status   Redfin's MLS status ("Price Changed", "Active", "Back On Market"...)
  water_words     the water-view phrase from the agent's remarks, if any ("deeded beach", "views of the river")
Rows it doesn't find are left alone (they may simply be outside today's results); new listings
arrive through the daily Redfin scrape. Run it before scripts/snapshot_history.py.

Usage: python3 scripts/southcoast_prices.py
"""
import json, os, re, subprocess, sys, urllib.parse

if __package__:
    from . import shards
else:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
# Little Compton RI to the Cape Cod Canal (all of Wareham, Onset, Buzzards Bay village). Redfin's map search
# returns only a sample of a wide box (one wide eastern box gave 3 Wareham houses, a small one 96), so the
# area is walked as a grid of small boxes.
WEST, EAST, SOUTH, NORTH, STEP = -71.25, -70.55, 41.43, 41.80, 0.06
TILES = [(round(WEST + i * STEP, 3), round(min(EAST, WEST + (i + 1) * STEP), 3)) for i in range(int((EAST - WEST) / STEP) + 1)]
ROWS = [(round(SOUTH + j * STEP, 3), round(min(NORTH, SOUTH + (j + 1) * STEP), 3)) for j in range(int((NORTH - SOUTH) / STEP) + 1)]

WATER = re.compile(r"\b(?:water ?(?:view|front)s?|ocean ?(?:view|front)s?|views? (?:of|over|across) (?:the )?(?:water|ocean|bay|river|harbou?r|sound|pond|marsh|buzzards bay)|"
                   r"harbou?r views?|river ?(?:view|front)s?|bay views?|on the water|deeded (?:beach|water)|"
                   r"private beach|beach rights|deep ?water dock|own dock|direct(?:ly)? on (?:the )?(?:water|river|bay|harbou?r))\b", re.I)
NEGATED = re.compile(r"\b(?:no|not|without|lacks?|lacking|minus)\b[^.;!]{0,20}$", re.I)          # "No water views from this home"
NEARBY = re.compile(r"\b(?:walk|close|near|nearby|minutes?|steps|drive|short distance|proximity)\b(?: \w+){0,2} (?:to|from)\b[^.;!]{0,15}$", re.I)
AMENITY = re.compile(r"^\s*(?:restaurants?|school|shops?|shopping|park|road|street|st\b|drive|lane|club|church|cafe|marina restaurants?|district|center|centre)", re.I)

def water_words(text):
    """The first water phrase that claims a view from or access at THIS house, or "".
    Skips "no water views", "close to waterfront restaurants", "Riverview school"."""
    for m in WATER.finditer(text or ""):
        before, after = text[max(0, m.start() - 40):m.start()], text[m.end():m.end() + 25]
        if NEGATED.search(before) or NEARBY.search(before) or AMENITY.search(after): continue
        return m.group(0)
    return ""

def gis(w, e, south, north, page=1):
    poly = urllib.parse.quote(f"{w} {south},{e} {south},{e} {north},{w} {north},{w} {south}")
    url = (f"https://www.redfin.com/stingray/api/gis?al=1&num_homes=350&ord=price-desc&page_number={page}"
           f"&poly={poly}&sf=1,2,3,5,6,7&status=9&uipt=1&v=8")
    out = subprocess.run(["curl", "-s", "-L", "-m", "60", "-A", "Mozilla/5.0", url], capture_output=True, text=True).stdout
    i = out.find('{"version')
    return json.loads(out[i:])["payload"].get("homes", []) if i >= 0 else None

def main():
    homes, failed, boxes = {}, 0, [(w, e, so, no) for w, e in TILES if w < e for so, no in ROWS if so < no]
    for w, e, so, no in boxes:
        try: got = gis(w, e, so, no)
        except Exception: got = None
        if got is None: failed += 1; continue
        for h in got:
            if h.get("url"): homes["https://www.redfin.com" + h["url"]] = h
    if failed == len(boxes):
        print("southcoast-prices: Redfin did not answer, nothing changed", file=sys.stderr); sys.exit(2)
    d = shards.read_json(PATH)
    seen = changed = 0
    for r in d:
        h = homes.get(r.get("u") or "")
        if not h: continue
        seen += 1
        p = (h.get("price") or {}).get("value")
        if p and p != r.get("usd"):
            changed += 1
            r["usd"] = int(p); r["lp"] = str(int(p))
            if r.get("m2"): r["upm"] = round(p / r["m2"], 1)
            if r.get("sqft_living"): r["usd_per_sqft"] = round(p / r["sqft_living"])    # what the app shows
        r["redfin_status"] = h.get("mlsStatus") or ""
        r["water_words"] = water_words(h.get("listingRemarks") or "")
    shards.write_json(PATH, d, separators=(",", ":"), ensure_ascii=False)
    print(f"southcoast-prices: {len(homes)} houses from Redfin ({failed} of {len(boxes)} boxes failed), {seen} matched, {changed} new prices", file=sys.stderr)

if __name__ == "__main__":
    main()
