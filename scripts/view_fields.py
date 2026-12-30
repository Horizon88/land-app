"""Viewshed data tied to a listing's coordinates, shared by the daily imports."""
import math, os, sys

VIEW_FIELDS = ("view_deg", "view_near_km", "elev_m", "prom_m", "pano_deg", "relief_m", "view_v")
VIEW_CARRY = VIEW_FIELDS + ("view_score", "view_retry")

# A pin geocoded from the town name only (scripts/town_geocode.py): good enough for the map and
# country/region filters, never for a view measurement or a "300 m to the lift" claim.
TOWN_PIN = "town"


def town_pin(row):
    return row.get("loc_src") == TOWN_PIN


def carry_verified_view(row, previous, same_listing=False):
    """Manual evidence follows a matching listing, even if its map pin moves.

    Both verdicts stick: view_verified True (the view is confirmed) and False (checked, no
    such view), each with the label it was given. same_listing: the caller matched by a
    stable listing id, so the evidence follows a corrected property kind too; a looser
    match needs the kind to agree."""
    verdict = previous.get("view_verified")
    if isinstance(verdict, bool) and (same_listing or previous.get("tp") == row.get("tp")):
        row["view_verified"] = verdict
        if "v" in previous:
            row["v"] = previous["v"]


# clean_listings.py stores every pin at 5 dp (~1 m); scrapers hand over 6-7 dp. Two pins this
# close are one point for any view or distance step (the DEM cells are 30 m).
PIN_DP = 5
PIN_TOL_M = 15


def pin_key(lat, lon):
    return round(float(lat), PIN_DP), round(float(lon), PIN_DP)


def same_pin(a, b, tol_m=PIN_TOL_M):
    """True when two rows sit on the same point, whatever precision each pin was stored at."""
    try:
        la, oa, lb, ob = (float(x) for x in (a["lat"], a["lon"], b["lat"], b["lon"]))
    except (KeyError, TypeError, ValueError):
        return False
    if pin_key(la, oa) == pin_key(lb, ob):
        return True
    dy = (la - lb) * 111_320
    dx = (oa - ob) * 111_320 * math.cos(math.radians((la + lb) / 2))
    return math.hypot(dx, dy) <= tol_m


# Fields a re-scrape must not lose: measured or hand-set on the stored row, never by the scraper.
ENRICH_GUARD = ("view_deg", "view_score", "view_verified", "owner_pick", "user_added", "first_seen")
ENRICH_DROP_MAX = 0.2   # share of previously enriched rows a merge may lose before it fails
ENRICH_MIN_ROWS = 10    # below this many enriched rows a share-based drop is only logged
MANUAL_FLAGS = ("view_verified", "owner_pick", "user_added")   # hand-set: losing any one is fatal


def enrichment_guard(pairs, src, fields=ENRICH_GUARD, max_drop=ENRICH_DROP_MAX, min_rows=ENRICH_MIN_ROWS):
    """Fail when merged rows lost an enrichment field for over max_drop of the stored rows that had it,
    or lost a hand-set flag (MANUAL_FLAGS) on any row.

    pairs is (stored row, merged row) for every listing the merge matched. Set ALLOW_ENRICH_DROP=1
    to log instead of failing, e.g. after a deliberate re-pin of a whole source."""
    def has(row, key):   # 0 is a measurement; `0 in (None, False)` would call it missing
        v = row.get(key)
        if key == "view_verified": return isinstance(v, bool)   # False is a verdict too
        return v is not None and v is not False and v != ""

    def lost_on(p, r, key):   # a hand-set value must survive unchanged, label included
        if key in MANUAL_FLAGS:
            return r.get(key) != p.get(key) or (key == "view_verified" and r.get("v") != p.get("v"))
        return not has(r, key)

    stats, bad = {}, []
    for key in fields:
        had = [(p, r) for p, r in pairs if has(p, key)]
        lost = sum(1 for p, r in had if lost_on(p, r, key))
        if not had: continue
        stats[key] = (lost, len(had))
        if lost:
            print(f"{src}: {key} lost on {lost}/{len(had)} re-scraped rows", file=sys.stderr)
        if (key in MANUAL_FLAGS and lost) or (len(had) >= min_rows and lost / len(had) > max_drop):
            bad.append(f"{key} {lost}/{len(had)}")
    if bad:
        msg = f"{src}: merge dropped enrichment (>{max_drop:.0%} of enriched rows, or a hand-set flag): {', '.join(bad)}"
        if os.environ.get("ALLOW_ENRICH_DROP") == "1":
            print("WARNING " + msg + " (ALLOW_ENRICH_DROP=1)", file=sys.stderr)
        else:
            raise SystemExit(msg + "; nothing written. Fix the match, or set ALLOW_ENRICH_DROP=1.")
    return stats
