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
slug can change), then by pin and kind when that pin is unique on both sides
and no two home ids disagree. Pins are compared at storage precision (the
scrape has 7 dp, stored rows 5 dp), so view data and hand-set flags carry over.
A listing the scrape found but whose update was rejected (blank size, price or
pin, 0 included) keeps its stored copy, in any region, unless a usable copy
under the same home id replaced it. Several URLs for one home id are one listing:
the merge keeps one and carries hand-set fields from all of its stored URLs. The merge fails without writing if it
would drop enrichment for >20% of a source's enriched rows, or any hand-set
flag (view_fields.enrichment_guard).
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

def carry_forward(row, previous, same_listing=False):
    """same_listing: matched by URL or home id, so manual evidence survives a kind correction."""
    carry_verified_view(row, previous, same_listing=same_listing)
    moved = not same_pin(row, previous)
    for key in CARRY:
        if moved and key in VIEW_CARRY: continue
        if key in previous: row.setdefault(key, previous[key])

# set by hand on a listing; every stored URL of one home id vouches for them
MANUAL = ("owner_pick", "user_added", "added", "restore_until")

def carry_aliases(row, aliases):
    """Fill hand-set fields the primary copy lacked from the other stored URLs of the same home
    id, where they agree. A conflict is left to enrichment_guard, which stops the merge."""
    for key in MANUAL:
        vals = [p[key] for p in aliases if key in p]
        if key not in row and vals and all(v == vals[0] for v in vals): row[key] = vals[0]
    verdicts = [(p["view_verified"], p.get("v")) for p in aliases if isinstance(p.get("view_verified"), bool)]
    if not isinstance(row.get("view_verified"), bool) and verdicts and all(v == verdicts[0] for v in verdicts):
        row["view_verified"], label = verdicts[0]
        if label is not None: row["v"] = label

def has_pin(r, lat="lat", lon="lon"):
    """A usable pin: both numbers present and non-zero. Redfin exports 0 for a missing pin, and
    no listing here sits on the equator or the prime meridian."""
    try:
        return float(r.get(lat)) != 0 and float(r.get(lon)) != 0
    except (TypeError, ValueError):
        return False

def home_id(url):
    """Redfin's listing id, the stable part of a URL whose address slug can change."""
    m = re.search(r"/home/(\d+)", url or "")
    return m.group(1) if m else None

def one_per_home(rows, prev):
    """Usable rows with one listing per home id. Several URLs for one id are one listing: keep
    the URL already stored, else the first by URL, so successive refreshes agree."""
    best = {}
    for r in rows:
        h = home_id(r["u"])
        if h and (h not in best or (r["u"] not in prev, r["u"]) < (best[h]["u"] not in prev, best[h]["u"])):
            best[h] = r
    return [r for r in rows if not home_id(r["u"]) or best[home_id(r["u"])] is r]

def match_previous(rows, prev, rejected=()):
    """({new url: (stored rows, "url" | "id" | "pin")}, retained stored rows).

    The first stored row is the primary copy; the rest are other stored URLs of the same
    home id, which the row replaces too (rows hold one URL per home id, see one_per_home).
    Usable rows claim first, by URL then home id, so a valid replacement under a new slug
    wins over a rejected copy at the old URL. Rejected rows then keep, by URL or id, what no
    usable row took (retained). A pin + kind fallback comes last, for usable rows only: it
    needs a real pin (has_pin), unique among all stored and all scraped rows, and never pairs
    two different home ids (units of one building share a pin)."""
    found, used, retained = {}, set(), []
    by_id = defaultdict(list)
    for u in sorted(prev):
        if home_id(u): by_id[home_id(u)].append(prev[u])
    def take(r):
        """Every unclaimed stored row for r: its own URL first, then the other URLs of its home id."""
        own = prev.get(r["u"])
        ps = [own] if own and own["u"] not in used else []
        if home_id(r["u"]):
            ps += [p for p in by_id[home_id(r["u"])] if p["u"] not in used and p is not own]
        used.update(p["u"] for p in ps)
        return ps
    for r in rows:   # URL matches first, so no home-id match takes a row whose URL came back
        if r["u"] in prev: found[r["u"]] = (take(r), "url")
    for r in rows:
        if r["u"] not in found and home_id(r["u"]):
            ps = take(r)
            if ps: found[r["u"]] = (ps, "id")
    for r in rejected:
        retained += take(r)
    def key(r):
        return (pin_key(r["lat"], r["lon"]), r.get("tp")) if has_pin(r) else None
    stored_at, scraped_at = Counter(map(key, prev.values())), Counter(map(key, list(rows) + list(rejected)))
    by_pin = {key(p): p for p in prev.values()}
    for r in rows:
        k = key(r)
        if r["u"] in found or k is None or stored_at[k] != 1 or scraped_at[k] != 1: continue
        p = by_pin[k]
        if p["u"] in used: continue
        if home_id(p["u"]) and home_id(r["u"]) and home_id(p["u"]) != home_id(r["u"]): continue
        found[r["u"]] = ([p], "pin"); used.add(p["u"])
    return found, retained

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

def build_row(r, med_upa, med_ppsf):
    """The scored row for scraped listing r, or None if its data is unusable."""
    usd = r.get("price_usd"); reg = r["region"]
    if not usd or r.get("blank") or not has_pin(r, "lat", "lng"): return None
    dom = r.get("dom"); rb = [SRC, f"region:{reg}"]; score = 22; rb.append("base+22")
    if dom and dom >= 180: score += 6; rb.append("stale>6mo+6")
    lat, lon = pin_key(r["lat"], r["lng"])   # storage precision, as clean_listings.py writes it
    base = {"cf": "USA", "rg": reg, "a": (r.get("city") or "")[:40], "usd": usd, "v": "", "el": "",
            "lat": lat, "lon": lon, "cur": "USD", "lp": str(usd), "imgs": [], "u": r["url"],
            "days_on_market": int(dom) if dom else None, "dom_src": int(dom) if dom else None, "state": r.get("state")}
    if r["kind"] == "land":
        ac = r.get("acres")
        if not ac or ac < 0.05: return None
        m2 = int(ac * 4046.86)
        b = -8 if ac < 0.25 else 0 if ac < 0.5 else 8 if ac < 1 else 16 if ac < 3 else 24 if ac < 10 else 32
        score += b; rb.append(f"size{'+' if b >= 0 else ''}{b}")
        ratio = (usd / ac) / med_upa.get(reg, usd / ac)
        vb = 12 if ratio < 0.4 else 7 if ratio < 0.7 else 3 if ratio < 1.0 else 0 if ratio < 1.6 else -4 if ratio < 2.6 else -8
        if vb: score += vb; rb.append(f"val{'+' if vb > 0 else ''}{vb}")
        return {**base, "tp": "land", "r": round(score, 1), "ac": ac, "m2": m2, "upm": round(usd / m2, 1),
                     "t": r.get("ptype", ""), "name": f"{r.get('address', '')}, {r.get('city', '')} {r.get('state', '')}".strip(", ")[:180],
                     "rb": "+".join(rb)}
    else:
        sqft = r.get("sqft_living")
        if not sqft or sqft < 300 or usd < 40000: return None
        living_m2 = int(sqft * 0.092903)
        ratio = (usd / sqft) / med_ppsf.get(reg, usd / sqft)
        vb = 12 if ratio < 0.6 else 7 if ratio < 0.8 else 3 if ratio < 1.0 else 0 if ratio < 1.3 else -4 if ratio < 1.8 else -8
        if vb: score += vb; rb.append(f"val{'+' if vb > 0 else ''}{vb}")
        b = -4 if sqft < 900 else 0 if sqft < 1500 else 5 if sqft < 2500 else 9
        score += b; rb.append(f"living{'+' if b >= 0 else ''}{b}")
        ac = r.get("acres") or 0
        if ac >= 1: score += 5; rb.append("lot≥1ac+5")
        beds = int(r["beds"]) if r.get("beds") else None
        return {**base, "tp": "house", "r": round(score, 1), "ac": round(ac, 3), "m2": living_m2,
                     "upm": round(usd / living_m2, 1), "t": r.get("ptype", ""), "beds": beds, "baths": r.get("baths"),
                     "living_m2": living_m2, "sqft_living": int(sqft), "plot_m2": int(ac * 4046.86) if ac else None,
                     "year_built": int(r["year"]) if r.get("year") else None, "hoa": int(r["hoa"]) if r.get("hoa") else None,
                     "usd_per_sqft": round(usd / sqft),
                     "name": f"{beds or '?'}bd {r.get('address', '')}, {r.get('city', '')} {r.get('state', '')}"[:180],
                     "rb": "+".join(rb)}

def main():
    raw, complete = load_scrape(RAW)
    existing = shards.read_json(PATH)
    have = {e.get("u") for e in existing if SRC not in (e.get("rb") or "")}
    prev = {e.get("u"): e for e in existing if SRC in (e.get("rb") or "")}   # keep computed fields on re-crawl
    upa, ppsf = defaultdict(list), defaultdict(list)
    for r in raw:
        # a blank price or pin is kept as a listing, never as a comp
        if not r.get("price_usd") or r.get("blank") or not has_pin(r, "lat", "lng"): continue
        if r["kind"] == "land" and r.get("acres") and r["acres"] >= 0.1: upa[r["region"]].append(r["price_usd"] / r["acres"])
        if r["kind"] == "house" and (r.get("sqft_living") or 0) > 300: ppsf[r["region"]].append(r["price_usd"] / r["sqft_living"])
    med_upa = {k: statistics.median(v) for k, v in upa.items() if v}
    med_ppsf = {k: statistics.median(v) for k, v in ppsf.items() if v}
    rows, rejected = [], []
    for r in raw:
        if r["url"] in have: continue
        row = build_row(r, med_upa, med_ppsf)
        if row: rows.append(row)
        else:   # still listed, but this scrape's copy is unusable (blank lot, no price, ...)
            rejected.append({"u": r["url"], "lat": r.get("lat"), "lon": r.get("lng"),
                             "tp": "land" if r["kind"] == "land" else "house"})
    # Replace the previous US crawl only where this scrape covered the region in
    # full. Elsewhere a held row gives way only to a replacement that was accepted
    # above. A stored listing the scrape found again but could not use keeps its
    # last good copy in every region; only listings absent from the scrape go.
    n = len(rows)
    rows = one_per_home(rows, prev)
    if len(rows) < n:
        print(f"{SRC}: {n - len(rows)} extra URLs for a home id already in this scrape, skipped", file=sys.stderr)
    matched, retained = match_previous(rows, prev, rejected)
    retained_u = {p["u"] for p in retained}
    replaced = {p["u"] for ps, _ in matched.values() for p in ps}
    accepted = {r["u"] for r in rows} | have | replaced
    held = [e for u, e in prev.items()
            if u not in accepted and (e.get("rg") not in complete or u in retained_u)]
    existing = [e for e in existing if SRC not in (e.get("rb") or "")] + held
    for r in rows:
        if r["u"] in matched:
            ps, how = matched[r["u"]]
            carry_forward(r, ps[0], same_listing=how in ("url", "id"))
            carry_aliases(r, ps[1:])
    enrichment_guard([(p, r) for r in rows if r["u"] in matched for p in matched[r["u"]][0]]
                     + [(p, p) for p in retained], SRC)
    if retained:
        print(f"{SRC}: kept {len(retained)} stored rows whose re-scraped copy was unusable", file=sys.stderr)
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
            # a hand-checked label (view_verified True or False) is never overwritten
            if special and c is not None and c <= 0.15 and not isinstance(r.get("view_verified"), bool):
                r["v"] = "waterfront"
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
