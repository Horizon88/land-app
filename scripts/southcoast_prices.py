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

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
# west -> east tiles from Little Compton RI to Wareham, Buzzards Bay shore
TILES = [(-71.25, -71.12), (-71.12, -71.00), (-71.00, -70.88), (-70.88, -70.70)]
SOUTH, NORTH = 41.43, 41.80
WATER = re.compile(r"water ?(?:view|front)s?|ocean ?(?:view|front)s?|views? (?:of|over|across) (?:the )?(?:water|ocean|bay|river|harbou?r|sound|pond|marsh|buzzards bay)|"
                   r"harbou?r views?|river ?(?:view|front)s?|bay views?|on the water|deeded (?:beach|water)|"
                   r"private beach|beach rights|deep ?water dock|own dock|direct(?:ly)? on (?:the )?(?:water|river|bay|harbou?r)", re.I)

def gis(w, e, page=1):
    poly = urllib.parse.quote(f"{w} {SOUTH},{e} {SOUTH},{e} {NORTH},{w} {NORTH},{w} {SOUTH}")
    url = (f"https://www.redfin.com/stingray/api/gis?al=1&num_homes=350&ord=price-desc&page_number={page}"
           f"&poly={poly}&sf=1,2,3,5,6,7&status=9&uipt=1&v=8")
    out = subprocess.run(["curl", "-s", "-L", "-m", "60", "-A", "Mozilla/5.0", url], capture_output=True, text=True).stdout
    i = out.find('{"version')
    return json.loads(out[i:])["payload"].get("homes", []) if i >= 0 else None

def main():
    homes, failed = {}, 0
    for w, e in TILES:
        try: got = gis(w, e)
        except Exception: got = None
        if got is None: failed += 1; continue
        for h in got:
            if h.get("url"): homes["https://www.redfin.com" + h["url"]] = h
    if failed == len(TILES):
        print("southcoast-prices: Redfin did not answer, nothing changed", file=sys.stderr); sys.exit(2)
    d = json.load(open(PATH))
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
        r["redfin_status"] = h.get("mlsStatus") or ""
        m = WATER.search(h.get("listingRemarks") or "")
        r["water_words"] = m.group(0) if m else ""
    json.dump(d, open(PATH, "w"), separators=(",", ":"), ensure_ascii=False)
    print(f"southcoast-prices: {len(homes)} houses from Redfin ({failed} tiles failed), {seen} matched, {changed} new prices", file=sys.stderr)

if __name__ == "__main__":
    main()
