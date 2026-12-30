"""Merge Redfin US coast + ski regions (/tmp/redfin_us.json) into listings.json.

Land is scored on size and $/acre vs its region's median; homes on $/sqft vs the
region median, living size and lot. Then scripts/global_distances.py sets
coast_km / ski_km, and rows that are neither within 1.5 km of the sea nor 5 km
of a ski lift are moved to data/raw/redfin_us_rest.json.gz, so the app keeps
only oceanfront and ski-town properties.

Held rows are replaced only for regions the scrape lists as complete. A region
with a failed fetch, a region the run skipped, or an old list-only scrape file
keeps its held rows, updated where the scrape found them again.

A scraped row matches its stored copy by URL, then by Redfin home id (the URL
slug can change), then by pin and kind. Pins are compared at storage precision
(the scrape has 7 dp, stored rows 5 dp), so view data and hand-set flags carry
over. The merge fails without writing if it would drop them for >20% of a
source's enriched rows (view_fields.enrichment_guard).
"""
import gzip, json, os, re, statistics, subprocess, sys
from collections import Counter, defaultdict

if __package__:
    from . import shards
    from .view_fields import VIEW_CARRY, carry_verified_view, enrichment_guard, pin_key, same_pin
else:
    import shards
    from view_fields import VIEW_CARRY, carry_verified_view, enrichment_guard, pin_key, same_pin

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RAW = "/tmp/redfin_us.json"
PATH = os.path.join(ROOT, "docs", "listings.json")
REST = os.path.join(ROOT, "data", "raw", "redfin_us_rest.json.gz")
SRC = "src:redfin-us"

# computed by later pipeline steps; copied from the previous crawl so they needn't be recomputed
CARRY = VIEW_CARRY + ("first_seen", "price_drops", "total_drop_pct",
                      "distress", "distress_breakdown", "code", "perks", "warn",
                      "owner_pick", "user_added", "added", "restore_until")

def carry_forward(row, previous):
    carry_verified_view(row, previous)
    moved = not same_pin(row, previous)
    for key in CARRY:
        if moved and key in VIEW_CARRY: continue
        if key in previous: row.setdefault(key, previous[key])

def home_id(url):
    """Redfin's listing id, the stable part of a URL whose address slug can change."""
    m = re.search(r"/home/(\d+)", url or "")
    return m.group(1) if m else None

def match_previous(rows, prev):
    """{new url: stored row} by URL, then Redfin home id, then a unique pin + kind."""
    found = {r["u"]: prev[r["u"]] for r in rows if r["u"] in prev}
    used = {p["u"] for p in found.values()}
    by_id, by_pin = {}, {}
    for u, p in prev.items():
        if u in used: continue
        if home_id(u): by_id.setdefault(home_id(u), []).append(p)
        if p.get("lat") is not None and p.get("lon") is not None:
            by_pin.setdefault((pin_key(p["lat"], p["lon"]), p.get("tp")), []).append(p)
    for r in rows:
        if r["u"] in found: continue
        for hits in (by_id.get(home_id(r["u"])), by_pin.get((pin_key(r["lat"], r["lon"]), r["tp"]))):
            hits = [p for p in hits or () if p["u"] not in used]
            if len(hits) == 1:
                found[r["u"]] = hits[0]; used.add(hits[0]["u"]); break
    return found

def SPECIAL(r):
    """Keep oceanfront (≤1.5 km) and ski-town (≤5 km from a lift) rows."""
    c, s = r.get("coast_km"), r.get("ski_km")
    return (c is not None and c <= 1.5) or (s is not None and s <= 5)

def load_scrape(path):
    """Scraped rows and the regions whose every fetch succeeded."""
    with open(path) as f:
        raw = json.load(f)
    if isinstance(raw, list):   # older format without coverage: replace nothing
        return raw, set()
    return raw.get("rows") or [], set(raw.get("complete_regions") or [])

def main():
    raw, complete = load_scrape(RAW)
    existing = shards.read_json(PATH)
    have = {e.get("u") for e in existing if SRC not in (e.get("rb") or "")}
    prev = {e.get("u"): e for e in existing if SRC in (e.get("rb") or "")}   # keep computed fields on re-crawl
    upa, ppsf = defaultdict(list), defaultdict(list)
    for r in raw:
        if r["kind"] == "land" and r.get("acres") and r["acres"] >= 0.1: upa[r["region"]].append(r["price_usd"] / r["acres"])
        if r["kind"] == "house" and (r.get("sqft_living") or 0) > 300: ppsf[r["region"]].append(r["price_usd"] / r["sqft_living"])
    med_upa = {k: statistics.median(v) for k, v in upa.items() if v}
    med_ppsf = {k: statistics.median(v) for k, v in ppsf.items() if v}
    rows = []
    for r in raw:
        usd = r.get("price_usd"); reg = r["region"]
        if not usd or r["url"] in have: continue
        dom = r.get("dom"); rb = [SRC, f"region:{reg}"]; score = 22; rb.append("base+22")
        if dom and dom >= 180: score += 6; rb.append("stale>6mo+6")
        lat, lon = pin_key(r["lat"], r["lng"])   # storage precision, as clean_listings.py writes it
        base = {"cf": "USA", "rg": reg, "a": (r.get("city") or "")[:40], "usd": usd, "v": "", "el": "",
                "lat": lat, "lon": lon, "cur": "USD", "lp": str(usd), "imgs": [], "u": r["url"],
                "days_on_market": int(dom) if dom else None, "dom_src": int(dom) if dom else None, "state": r.get("state")}
        if r["kind"] == "land":
            ac = r.get("acres")
            if not ac or ac < 0.05: continue
            m2 = int(ac * 4046.86)
            b = -8 if ac < 0.25 else 0 if ac < 0.5 else 8 if ac < 1 else 16 if ac < 3 else 24 if ac < 10 else 32
            score += b; rb.append(f"size{'+' if b >= 0 else ''}{b}")
            ratio = (usd / ac) / med_upa.get(reg, usd / ac)
            vb = 12 if ratio < 0.4 else 7 if ratio < 0.7 else 3 if ratio < 1.0 else 0 if ratio < 1.6 else -4 if ratio < 2.6 else -8
            if vb: score += vb; rb.append(f"val{'+' if vb > 0 else ''}{vb}")
            rows.append({**base, "tp": "land", "r": round(score, 1), "ac": ac, "m2": m2, "upm": round(usd / m2, 1),
                         "t": r.get("ptype", ""), "name": f"{r.get('address', '')}, {r.get('city', '')} {r.get('state', '')}".strip(", ")[:180],
                         "rb": "+".join(rb)})
        else:
            sqft = r.get("sqft_living")
            if not sqft or sqft < 300 or usd < 40000: continue
            living_m2 = int(sqft * 0.092903)
            ratio = (usd / sqft) / med_ppsf.get(reg, usd / sqft)
            vb = 12 if ratio < 0.6 else 7 if ratio < 0.8 else 3 if ratio < 1.0 else 0 if ratio < 1.3 else -4 if ratio < 1.8 else -8
            if vb: score += vb; rb.append(f"val{'+' if vb > 0 else ''}{vb}")
            b = -4 if sqft < 900 else 0 if sqft < 1500 else 5 if sqft < 2500 else 9
            score += b; rb.append(f"living{'+' if b >= 0 else ''}{b}")
            ac = r.get("acres") or 0
            if ac >= 1: score += 5; rb.append("lot≥1ac+5")
            beds = int(r["beds"]) if r.get("beds") else None
            rows.append({**base, "tp": "house", "r": round(score, 1), "ac": round(ac, 3), "m2": living_m2,
                         "upm": round(usd / living_m2, 1), "t": r.get("ptype", ""), "beds": beds, "baths": r.get("baths"),
                         "living_m2": living_m2, "sqft_living": int(sqft), "plot_m2": int(ac * 4046.86) if ac else None,
                         "year_built": int(r["year"]) if r.get("year") else None, "hoa": int(r["hoa"]) if r.get("hoa") else None,
                         "usd_per_sqft": round(usd / sqft),
                         "name": f"{beds or '?'}bd {r.get('address', '')}, {r.get('city', '')} {r.get('state', '')}"[:180],
                         "rb": "+".join(rb)})
    # Replace the previous US crawl only where this scrape covered the region in
    # full. Elsewhere a held row gives way only to a replacement that was accepted
    # above, so an unusable update never deletes the last good copy.
    matched = match_previous(rows, prev)
    accepted = {r["u"] for r in rows} | have | {p["u"] for p in matched.values()}
    held = [e for u, e in prev.items() if e.get("rg") not in complete and u not in accepted]
    existing = [e for e in existing if SRC not in (e.get("rb") or "")] + held
    for r in rows:
        p = matched.get(r["u"])
        if p: carry_forward(r, p)
    enrichment_guard([(matched[r["u"]], r) for r in rows if r["u"] in matched], SRC)
    shards.write_json(PATH, existing + rows, separators=(",", ":"))
    print(f"merged {len(rows)} US rows {dict(Counter(r['tp'] for r in rows))}, kept {len(held)} held rows "
          f"from incomplete regions; computing distances...", file=sys.stderr)
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "global_distances.py"), PATH], check=True)
    d = shards.read_json(PATH)
    keep, rest = [], []
    for r in d:
        if SRC in (r.get("rb") or ""):
            c = r.get("coast_km")
            special = SPECIAL(r)
            (keep if special else rest).append(r)
            if special and c is not None and c <= 0.15: r["v"] = "waterfront"
        else:
            keep.append(r)
    keep.sort(key=lambda x: x.get("r", 0), reverse=True)
    shards.write_json(PATH, keep, separators=(",", ":"))
    os.makedirs(os.path.dirname(REST), exist_ok=True)
    json.dump(rest, gzip.open(REST, "wt"), separators=(",", ":"))
    kept = [r for r in keep if SRC in (r.get("rb") or "")]
    print(f"kept {len(kept)} oceanfront/ski US rows {dict(Counter(r['tp'] for r in kept))}, archived {len(rest)} -> {REST}", file=sys.stderr)
    print("by region:", Counter(r["rg"] for r in kept).most_common(40), file=sys.stderr)

if __name__ == "__main__":
    main()
