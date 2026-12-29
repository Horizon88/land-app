"""Offline geography and radius cohorts for Thai plots and homes."""
import json
import math
from bisect import bisect_left, bisect_right
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import NamedTuple, Optional

RADII = (3, 5, 10)
MIN_PEERS = 5
VIEW_GAP = 10
# Don't trade a supported nearby pool for a handful of more distant views.
MIN_WIDER_VIEW_PEERS = 10


def applies(r):
    return r.get("cf") == "Thailand" and (r.get("tp") or "land") in ("land", "house", "villa")


def invalid_pin(r):
    """Only a definite mismatch blocks pricing. The coastline is approximate."""
    return bool(r.get("pin_flag") and r["pin_flag"] != "at sea")


@lru_cache(maxsize=1)
def land_edges():
    # Index the buffered shoreline by latitude for a horizontal ray test.
    edges = defaultdict(list)
    path = Path(__file__).parent / "geo" / "th_land.json"
    for poly in json.loads(path.read_text()):
        ring = poly["ring"]
        districts = tuple(poly["districts"])
        for (x, y), (xx, yy) in zip(ring, ring[1:]):
            for i in range(int(min(y, yy) * 100), int(max(y, yy) * 100) + 1):
                edges[i].append((x, y, xx, yy, districts))
    return edges


def land_at(lat, lon):
    """Return island district names, an empty tuple on mainland, or None at sea."""
    if lat >= 15:  # north of the Gulf
        return ()
    # Disjoint rings. The nearest crossing identifies the containing ring.
    count, nearest, names = 0, math.inf, ()
    for x, y, xx, yy, districts in land_edges().get(int(lat * 100), ()):
        if (y > lat) == (yy > lat):
            continue
        crossing = x + (lat - y) * (xx - x) / (yy - y)
        if lon < crossing:
            count += 1
            if crossing < nearest:
                nearest, names = crossing, districts
    return names if count % 2 else None


def at_sea(lat, lon):
    return land_at(lat, lon) is None


def km(lat, lon, y, x):
    # Equirectangular distance at the midpoint, accurate at Thai neighbourhood scales.
    return 111.195 * math.hypot(lat - y, (lon - x) * math.cos(math.radians((lat + y) / 2)))


def flag_pins(rows, market_area):
    """Recompute before pricing. Keep the source coordinates and measurements intact."""
    places = defaultdict(list)
    for r in rows:
        r.pop("pin_flag", None)
        r.pop("comp_thin_n", None)
        if not applies(r):
            continue
        lat, lon = r.get("lat"), r.get("lon")
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (lat, lon)):
            r["pin_flag"] = "missing"
            continue
        region, district = market_area(r)
        if not (5 <= lat <= 21 and 97 <= lon <= 106):
            r["pin_flag"] = "outside Thailand"
        elif region == "Koh Samui" and not (9.38 <= lat <= 9.62 and 99.90 <= lon <= 100.11):
            # The island district also contains small offshore islands. A pin on
            # one of those can be on land and still be far from Samui listings.
            r["pin_flag"] = "off island"
        elif (island_districts := land_at(lat, lon)) is None:
            r["pin_flag"] = "at sea"
        elif not r.get("loc_approx"):
            district = str(r.get("district") or district).casefold().replace("-", " ").strip()
            sub = str(r.get("subdistrict") or r.get("tambon") or "").casefold().strip()
            if district and district not in island_districts:
                places[region, district, ""].append(r)
            if sub:
                places[region, district, sub].append(r)

    for (_, _, sub), group in places.items():
        # Use distinct pins so a portal's repeated town centre cannot dominate.
        pins = {(r["lat"], r["lon"]) for r in group}
        if len(pins) <= MIN_PEERS:
            continue
        lat = median(y for y, x in pins)
        lon = median(x for y, x in pins)
        spread = median(km(lat, lon, y, x) for y, x in pins)
        limit = max(12 if sub else 30, 4 * spread)
        for r in group:
            if km(lat, lon, r["lat"], r["lon"]) > limit:
                r["pin_flag"] = "far from subdistrict" if sub else "far from district"


class Cohort(NamedTuple):
    values: list  # sorted USD/m², including the subject once for peer_stats
    radius_km: Optional[int]
    view_matched: bool
    local_n: int


class Peer(NamedTuple):
    size: float
    unit: float
    lat: float
    lon: float
    view: Optional[float]


class LocalMarket:
    """One regional type and size index. Never mix plot area and living area."""

    def __init__(self):
        self.groups = defaultdict(list)
        self.sizes = {}

    def add(self, key, peer):
        self.groups[key].append(peer)

    def prepare(self):
        for key, group in self.groups.items():
            # One vote per pin, area and ask. Prefer the lower measured
            # view score on conflicting duplicates, independent of input order.
            unique = {}
            for p in group:
                existing = unique.get(p[:4])
                if not existing or existing.view is None or (p.view is not None and p.view < existing.view):
                    unique[p[:4]] = p
            group = sorted(unique.values(), key=lambda p: p.size)
            self.groups[key] = group
            self.sizes[key] = [p.size for p in group]

    def select(self, key, subject):
        group = self.groups[key]
        factor = 3 if key[1] == "land" else 2
        # A subject that supplies no peer (an at-sea pin) may have an empty region.
        sizes = self.sizes.get(key, [])
        lo = bisect_left(sizes, subject.size / factor)
        hi = bisect_right(sizes, subject.size * factor)
        regional, mixed, matched = [], [[] for _ in RADII], [[] for _ in RADII]
        signature = subject[:4]
        for p in group[lo:hi]:
            if p[:4] == signature:
                continue
            regional.append(p.unit)
            if abs(p.lat - subject.lat) > RADII[-1] / 111:
                continue
            distance = km(subject.lat, subject.lon, p.lat, p.lon)
            for i, radius in enumerate(RADII):
                if distance <= radius:
                    mixed[i].append(p.unit)
                    if (subject.view is not None and p.view is not None
                            and abs(p.view - subject.view) <= VIEW_GAP):
                        matched[i].append(p.unit)
        nearest = None
        for radius, all_prices, views in zip(RADII, mixed, matched):
            required = max(MIN_WIDER_VIEW_PEERS, nearest.local_n) if nearest else MIN_PEERS
            if len(views) >= required:
                return Cohort(sorted(views + [subject.unit]), radius, True, len(all_prices))
            if nearest is None and len(all_prices) >= MIN_PEERS:
                nearest = Cohort(sorted(all_prices + [subject.unit]), radius, False, len(all_prices))
        if nearest:
            return nearest
        # An empty region must never turn the whole country into a fallback.
        values = sorted(regional + [subject.unit]) if key[0] else []
        return Cohort(values, None, False, len(mixed[-1]))
