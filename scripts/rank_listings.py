"""Market-relative scores for cleaned listings. Run with --report for a read-only audit."""
import argparse
import json
import logging
import math
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import shards
else:
    import shards

# Positive budgets sum to 100. Setting takes the best signal, so a beachfront
# description, short coast distance and view score cannot earn three votes.
WEIGHTS = {
    "percentile": 32,   # share of cohort peers that cost more per m² (or per bed)
    "discount": 8,      # how far below the cohort median; full marks at 50% off
    "scale": 15,        # land area vs 5 ac, living area vs 90 m² (flats) / 200 m²
    "setting": 25,      # best of sea / lift / lake distance, view score, view words, station walk
    "motivation": 15,   # strongest of price cut (15%), days listed (1 yr), distress
    "quality": 5,       # baseline for a usable row; the penalties below take it away
    # Penalties, subtracted from the total.
    "no_price": 35, "no_pin": 20, "no_photo": 5, "approx": 5,
    "no_area": 8, "estimated": 12, "restricted": 12, "warning": 4,
    "outlier": 30,      # suspiciously cheap vs cohort, or a probable area error
    "deal": 35,         # deal-killer found on the listing page
}
MIN_COMPS = 8
MIN_LOCAL_PEERS = 5
MIN_THAI_LAND_RATIO = .05
THAI_NPA_SOURCES = {"src:bam", "src:sam-npa", "src:ktb-npa", "src:krungsri-npa", "src:ghb-npa"}
MIN_DEEP_DISCOUNT_PEERS = 10
MAX_LOCAL_RATIO = 6  # Withhold estimates above a 500% premium.
MIN_AREA_M2 = {"land": 50, "villa": 15, "house": 15, "apartment": 15}
MIN_CANDIDATE, MIN_STRONG = 40, 60
# Aim to fit the current markets in the 600-row table while retaining small markets.
TOP_SHARE, COUNTRY_FLOOR, REGION_CAP = 0.005, 10, 25
# docs/top_picks.json is the app's first paint, so it stays a few MB however big
# the catalogue gets: every top row, then strong rows taken a country at a time.
PREVIEW_MAX = 5000
LISTINGS = Path(__file__).resolve().parents[1] / "docs" / "listings.json"
SLIM_FIELDS = """
    u code cf rg a tp lat lon usd upm ac m2 living_m2 beds v coast_km ski_km
    view_score walk_min loc_approx days_on_market total_drop_pct first_seen
    rank_score rank_tier rank_reasons comp drop_30d_pct living_unknown
""".split()


def number(x, default=0):
    return x if type(x) in (int, float) and math.isfinite(x) else default


def plot_only_home(r):
    """A home whose source says its living area is unknown (living_unknown: set only by the Thai bank-NPA
    scraper th_auction_scrape.py when a house's usable area is not published; m2 is then its plot): its
    plot is never scored as living space. Every other row is scored exactly as before."""
    return bool(r.get("living_unknown")) and not number(r.get("living_m2"))


def area(r):
    if (r.get("tp") or "land") == "land":
        return number(r.get("m2")) or number(r.get("plot_m2")) or number(r.get("ac")) * 4046.86
    return number(r.get("living_m2")) or number(r.get("m2"))


WATER = {"waterfront", "beachfront", "sea_view", "sea_visible", "ocean", "ocean_view", "water_view"}


def standout_view(r):
    # A short distance to shore alone does not establish a view.
    if r.get("v") in ("no_view", "none") or r.get("view_verified") is False:
        return False
    # Headlands may have measured open water but no listing view tag.
    score = number(r.get("view_score"))
    outlook = (score >= 40 and number(r.get("view_deg")) >= 90 and number(r.get("elev_m")) >= 20
               and 0 <= number(r.get("coast_km"), -1) <= 2 and not r.get("loc_approx"))
    return r.get("v") in WATER or score >= 60 or outlook


THAI_PROVINCES = {
    "phangnga": "Phang Nga", "พังงา": "Phang Nga",
    "krabi/andaman": "Krabi", "กระบี่": "Krabi",
    "suratthani": "Surat Thani", "สุราษฎร์ธานี": "Surat Thani", "ตราด": "Trat",
    "buriram": "Buri Ram", "sisaket": "Si Sa Ket", "prachinburi": "Prachin Buri",
}


def thai_island(label):
    # Portals append a province either in parentheses or directly after the island.
    compact = re.sub(r"\s*\(.*\)$", "", label).replace(" ", "")
    for name, pattern in (
        ("Koh Samui", r"(?:(?:koh?)?samui|เกาะสมุย)(?:suratthani|สุราษฎร์ธานี)?"),
        ("Koh Phangan", r"(?:(?:koh?)?phangan|เกาะพะงัน)(?:suratthani|สุราษฎร์ธานี)?"),
        ("Koh Chang", r"(?:koh?chang|เกาะช้าง)(?:trat|ตราด)?"),
    ):
        if re.fullmatch(pattern, compact):
            return name


def market_area(r):
    def clean(text):
        return re.sub(r"[-_\s]+", " ", str(text or "").casefold()).strip()
    region, district = clean(r.get("rg")), clean(r.get("a"))
    if r.get("cf") == "Thailand":
        # Some portals put the island in the province field, others in the district.
        island = thai_island(district)
        if island:
            return island, ""
        region = thai_island(region) or THAI_PROVINCES.get(region.replace(" ", ""), region.title())
        if THAI_PROVINCES.get(district.replace(" ", ""), district.title()) == region:
            district = ""
        return region, district
    return region.title(), district if district != region else ""


def market_ask(r):
    """Share the ranker's eligibility blocks with the peer pool."""
    return (r.get("cf") and r.get("u") and 1000 <= number(r.get("usd")) <= 500_000_000
            and r.get("tp") != "abandoned_ski" and not str(r.get("rb") or "").startswith("src:snowrecon")
            and not (r.get("area_est") or r.get("price_is_official") or r.get("poa") or r.get("price_suspect")
                     or r.get("deal") or r.get("restricted_foreign")))


def suspect_area(tp, size, usd):
    # A missing area (zero) can still use the bedroom fallback.
    return (size < 0 or 0 < size < MIN_AREA_M2.get(tp, 0) or
            (tp == "land" and size > 100_000 and 1000 <= usd <= 500_000_000
             and usd * 4046.86 / size < 400))


def comparison(r):
    """Ordered cohorts. Only local keys with a size band can yield a fair value."""
    cf, tp = r.get("cf"), r.get("tp") or "land"
    usd, size = number(r.get("usd")), area(r)
    if not market_ask(r) or suspect_area(tp, size, usd):
        return 0, []
    rg, district = market_area(r)
    if size <= 0:
        beds = number(r.get("beds"))
        if tp not in ("villa", "house", "apartment") or beds <= 0:
            return 0, []
        return usd, [(cf, tp, region, "beds", beds) for region in ((rg, None) if rg else (None,))]
    unit = usd / size
    if not math.isfinite(unit) or unit <= 0:
        return 0, []
    # Villa listings sometimes give only lot area. Never pool those with floor areas.
    if (tp in ("villa", "house") and not r.get("living_m2")
            and number(r.get("plot_m2")) > 0 and abs(size - r["plot_m2"]) <= 1):
        tp += "_plot"
    if tp == "land":
        limits = (250, 1012, 4047, 20234, 101172, 400000)
    elif tp.endswith("_plot"):
        limits = (400, 1600, 6400)
    elif tp == "apartment":
        limits = (40, 70, 120, 300)
    else:
        limits = (80, 150, 300, 900)
    band = bisect_right(limits, size)
    keys = []
    if rg:
        local = (cf, tp, rg, band)
        if standout_view(r):
            if district:
                keys.append((*local, district, "view"))
            keys.append((*local, None, "view"))
        if district:
            keys.append((*local, district))
        keys += [local, (cf, tp, rg, None)]
    keys += [(cf, tp, None, band), (cf, tp, None, None)]
    return unit, keys


def local_key(key):
    return bool(key[2]) and isinstance(key[3], int)


def peer_stats(values, unit):
    """Median and fraction strictly above the subject, skipping one sorted occurrence."""
    end = bisect_right(values, unit)
    n = len(values) - 1
    def peer(i):
        return values[i + (i >= end - 1)]
    return (peer((n - 1) // 2) + peer(n // 2)) / 2, (len(values) - end) / n


def flag_thai_price_outliers(rows, urls):
    """Check all land sizes and views together before building narrower comp pools."""
    districts = defaultdict(list)
    for r in rows:
        r.pop("price_suspect", None)
        if (r.get("cf") != "Thailand" or (r.get("tp") or "land") != "land"
                or urls[r.get("u")] != 1 or not market_ask(r)):
            continue
        size = area(r)
        if not size or suspect_area("land", size, r["usd"]):
            continue
        region, district = market_area(r)
        # The island amphoe are normalized into the region slot. Never
        # substitute a province-wide median for a missing district.
        if region in ("Koh Samui", "Koh Phangan", "Koh Chang"):
            district = ""
        elif not region or not district:
            continue
        districts[region, district].append((r, r["usd"] * 1600 / size))

    for plots in districts.values():
        if len(plots) <= MIN_LOCAL_PEERS:
            continue
        values = sorted(unit for _, unit in plots)
        for r, unit in plots:
            # Bank and AMC lots can be much larger than the district's town
            # plots. Keep their asks as peers and let size-band comps judge them.
            source = str(r.get("rb") or "").partition("+")[0]
            if r.get("npa") or r.get("npa_code") or source in THAI_NPA_SOURCES:
                continue
            median, _ = peer_stats(values, unit)
            if unit < MIN_THAI_LAND_RATIO * median:
                r["price_suspect"] = True
                r.pop("distressed", None)  # cleaner's cheap-for-area badge


def needs_discount_verification(ratio, n):
    return ratio < .5 and n < MIN_DEEP_DISCOUNT_PEERS


def has_photo(r):
    images = r.get("imgs")
    return isinstance(images, list) and any(isinstance(src, str) and src.strip() for src in images)


def local_comp(r, key, n, mid, ratio):
    discount = round(100 * (1 - ratio), 1)
    # At parity the price component is 30/60. Full credit at 30% below.
    # Count only the strongest motivation signal, even if it also feeds distress.
    price = min(60, max(0, 30 + discount))
    comp = dict(scope="area" if len(key) > 4 and key[4] else "region", n=n,
                usd_m2=round(mid, 5), fair_usd=round(mid * area(r)), discount_pct=discount,
                value=round(price + 40 * motivation(r)[0]))
    if key[1] == "land" or key[1].endswith("_plot"):
        comp["usd_rai"] = round(mid * 1600, 2)
    if len(key) == 6:
        comp["view"] = True
    if (.2 <= ratio <= 1 and not needs_discount_verification(ratio, n)
            and not r.get("loc_approx") and (standout_view(r) or confirmed_open_view(r)) and has_photo(r)):
        comp["priority"] = True
    return comp


def acquisition(r):
    """Require a photo even when reading a previously annotated listing."""
    return bool((r.get("comp") or {}).get("priority") and has_photo(r))


def setting(r):
    signals = [(0, "")]
    if not r.get("loc_approx"):
        for field, label, icon in (("coast_km", "sea", "🌊"), ("ski_km", "lift", "⛷"),
                                   ("lake_km", "lake", "🏞")):
            km = number(r.get(field), -1)
            if 0 <= km <= 5:
                strength = 1 if km <= .3 else .9 if km <= .5 else .8 if km <= 1 else .5 if km <= 2 else .2
                dist = f"{km * 1000:.0f} m" if km < 1 and label != "lift" else f"{km:g} km"
                signals.append((strength, f"{icon} {dist} to {label}"))
    view = number(r.get("view_score"))
    if view > 0:
        signals.append((min(1, view / 80), f"🌅 view {view:g}/100"))
    v = r.get("v")
    if v in ("beachfront", "waterfront", "sea_view", "sea_visible", "ocean", "ocean_view", "coastal", "mountain"):
        strength = {"coastal": .4, "mountain": .4, "sea_view": .8, "sea_visible": .75}.get(v, 1)
        signals.append((strength, "🌅 " + v.replace("_", " ")))
    walk = number(r.get("walk_min"), -1)
    if r.get("tp") == "apartment" and 0 <= walk <= 8:
        signals.append((1 if walk <= 3 else .8 if walk <= 5 else .4, f"🚉 {walk:g} min to station"))
    return max(signals)


def motivation(r):
    drops = r.get("price_drops")
    latest = drops[-1] if isinstance(drops, list) and drops else None
    cut = number(r.get("total_drop_pct"), number(latest.get("pct")) if isinstance(latest, dict) else 0)
    recent = number(r.get("drop_30d_pct"))
    days = max(number(r.get("days_on_market")), number(r.get("dom_src")))
    pressure = max(number(r.get("distress")), number(r.get("leverage")), number(r.get("pressure")))
    # History enrichment also incorporates cuts and age into distress. Use
    # the strongest signal to avoid counting that evidence twice.
    return max((0, ""), (min(1, recent / 10), f"📉 {recent:g}% cut in 30 days"),
               (min(1, cut / 15), f"📉 price cut {cut:g}%"),
               (min(1, days / 365), f"⏳ {days:g} days listed"),
               (min(1, pressure / 60), "🎯 seller pressure"))


# A verified open outlook is a selection criterion independent of terrain
# and bargain scores. "sea_visible" alone can be a partial glimpse.
def confirmed_open_view(r):
    return r.get("view_verified") is True and r.get("v") in (
        "waterfront", "beachfront", "sea_view", "ocean", "ocean_view",
        "panoramic", "lake_view", "water_view", "mountain_view")


def score(r, groups, duplicate=False):
    r.pop("comp", None)
    w = WEIGHTS
    tp = r.get("tp") or "land"
    size, usd = area(r), number(r.get("usd"))
    valid_price = 1000 <= usd <= 500_000_000
    valid_pin = abs(number(r.get("lat"), 91)) <= 90 and abs(number(r.get("lon"), 181)) <= 180
    blocked = not valid_pin or not market_ask(r)
    warnings, reasons = [], []
    points = w["quality"]
    strong = 0
    unit, keys = (0, []) if duplicate else comparison(r)
    if r.get("price_suspect"):
        warnings.append("⚠ verify price and area: below 5% of district median per rai")
        points -= w["outlier"]
    if suspect_area(tp, size, usd):
        warnings.append(f"⚠ verify {tp} area")
        points -= w["outlier"]
        blocked = True
        keys = []
    for key in keys:
        values = groups.get(key)
        if not values:
            continue
        mid, cheaper = peer_stats(values, unit)
        ratio = unit / mid
        if ratio < .2:
            warnings.append("⚠ suspiciously cheap")
            points -= w["outlier"]
            blocked = True
            break
        if local_key(key) and not blocked and ratio <= MAX_LOCAL_RATIO:
            n = len(values) - 1
            r["comp"] = local_comp(r, key, n, mid, ratio)
            if needs_discount_verification(ratio, n):
                warnings.append("⚠ verify price and area")
                points -= w["outlier"]
                blocked = True
                break
        points += w["percentile"] * cheaper + w["discount"] * min(1, max(0, (1 - ratio) * 2))
        strong += cheaper >= .70 and ratio < 1
        if cheaper >= .6:
            basis = f"{key[4]:g}-bed homes" if key[3] == "beds" else ("plots" if tp == "land" else "homes") + " per m²"
            region = key[2] if key[0] == "Thailand" else r.get("rg")
            place = str(region if key[2] else key[0])[:28]
            reasons.append(f"💰 cheaper than {cheaper:.0%} of similar {basis} in {place}")
        break

    if size > 0 and not r.get("area_est") and not plot_only_home(r):
        target = 20234 if tp == "land" else 90 if tp == "apartment" else 200
        scale = min(1, math.sqrt(size / target))
        points += w["scale"] * scale
        strong += scale >= .7
        if scale >= .7:
            reasons.append(f"🌲 {size / 4046.86:.2f} ac" if tp == "land" else f"🏠 {size:,.0f} m²")
    for factor, (strength, reason) in (("setting", setting(r)), ("motivation", motivation(r))):
        points += w[factor] * strength
        strong += strength >= .70
        if strength >= .4:
            reasons.append(reason)

    for condition, penalty, label in (
        (r.get("deal"), "deal", "deal-breaker"),
        (not valid_price, "no_price", "missing or invalid price"),
        (not valid_pin, "no_pin", "missing or invalid pin"),
        (r.get("restricted_foreign"), "restricted", "ownership restricted"),
        (r.get("area_est"), "estimated", "estimated area"),
        (size <= 0, "no_area", "no area"),
        (r.get("loc_approx"), "approx", "approximate pin"),
        (not has_photo(r), "no_photo", "no photos"),
        (r.get("warn"), "warning", "listing warning"),
    ):
        if condition:
            points -= w[penalty]
            warnings.append(f"⚠ {label}")
    if size <= 0 and not any(k in groups for k in keys):
        blocked = True
    result = max(0, min(100, round(points)))
    r["rank_score"] = result
    eligible = not blocked and (confirmed_open_view(r) or
                                (result >= MIN_CANDIDATE and (strong >= 2 or acquisition(r))))
    r["rank_tier"] = ("weak" if blocked or result < 25 else
                      "strong" if eligible and result >= MIN_STRONG else "standard")
    r["rank_reasons"] = (warnings[:1] + reasons + warnings[1:])[:4] or [
        "Limited comparable listings" if not any(k in groups for k in keys) else "No standout signals"]
    return eligible


def priority(r):
    return (not confirmed_open_view(r), not acquisition(r), -r["rank_score"], r.get("u") or "")


def rank_listings(rows):
    """Annotate in place, preserving source ratings and input order."""
    buckets = defaultdict(list)
    countries = Counter()
    # Cleanup normally deduplicates URLs. Exclude ambiguous duplicates on
    # independent re-ranks too, without deleting or reordering any rows.
    urls = Counter(r.get("u") for r in rows)
    flag_thai_price_outliers(rows, urls)
    for r in rows:
        unit, keys = comparison(r) if urls[r.get("u")] == 1 else (0, [])
        if unit > 0:
            for key in keys:
                buckets[key].append(unit)
        countries[r.get("cf")] += 1
    groups = {}
    for key, values in buckets.items():
        if len(values) >= (MIN_LOCAL_PEERS + 1 if local_key(key) else MIN_COMPS):
            values.sort()
            groups[key] = values
    candidates = defaultdict(list)
    for r in rows:
        if score(r, groups, duplicate=urls[r.get("u")] > 1):
            candidates[r["cf"]].append(r)
    for cf, market in candidates.items():
        limit = max(COUNTRY_FLOOR, math.ceil(TOP_SHARE * countries[cf]))
        regions, seen = Counter(), set()
        for r in sorted(market, key=priority):
            region = market_area(r)[0] if cf == "Thailand" else r.get("rg")
            spot = (r["usd"], round(r["lat"], 3), round(r["lon"], 3))
            if regions[region] >= REGION_CAP or spot in seen:
                continue
            r["rank_tier"] = "top"
            regions[region] += 1
            seen.add(spot)
            if len(seen) >= limit:
                break
    return rows


def preview_rows(rows, limit=PREVIEW_MAX):
    """Top and strong rows in feed order, capped at `limit`.

    Top rows go first (if they alone pass the limit, each country keeps its
    COUNTRY_FLOOR best, then the best overall). Strong rows fill what is left
    one country at a time, best first, so small markets keep a share."""
    top = [r for r in rows if r["rank_tier"] == "top"]
    if len(top) > limit:
        by_cf = defaultdict(list)
        for r in sorted(top, key=priority):
            by_cf[r.get("cf")].append(r)
        floor = [r for market in by_cf.values() for r in market[:COUNTRY_FLOOR]]
        picked = {id(r) for r in sorted(floor, key=priority)[:limit]}
        rest = [r for r in sorted(top, key=priority) if id(r) not in picked]
        picked |= {id(r) for r in rest[:limit - len(picked)]}
    else:
        picked = {id(r) for r in top}
        queues = defaultdict(list)
        for r in sorted((r for r in rows if r["rank_tier"] == "strong"), key=priority):
            queues[r.get("cf")].append(r)
        queues = [q[::-1] for _, q in sorted(queues.items(), key=lambda kv: str(kv[0]))]
        while queues and len(picked) < limit:
            for q in queues:
                if len(picked) >= limit:
                    break
                picked.add(id(q.pop()))
            queues = [q for q in queues if q]
    return [r for r in rows if id(r) in picked]


def prepare_feeds(rows):
    rank_listings(rows)
    slim = []
    for row in preview_rows(rows):
        item = {k: row[k] for k in SLIM_FIELDS if row.get(k) is not None}
        # Keep the initial Top Picks view filter consistent with the full shards.
        if row["rank_tier"] == "top":
            for key in ("name", "perks", "view_verified", "owner_pick", "user_added"):
                if row.get(key):
                    item[key] = row[key]
        if row.get("imgs"):
            item["imgs"] = row["imgs"][:1]
        slim.append(item)
    for row in rows:
        # The full feed ships through GitHub. Keep explanations for the default
        # view there, and for both tiers in the preview.
        if row["rank_tier"] != "top":
            if row.get("price_suspect"):
                row["rank_reasons"] = row["rank_reasons"][:1]
            else:
                row.pop("rank_reasons", None)
            # Keep the full inventory light. Publish estimates on view and
            # motivated listings as well as every Top Pick.
            if not (standout_view(row) or confirmed_open_view(row) or motivation(row)[0] >= .4):
                row.pop("comp", None)
    return {"counts": Counter(r.get("cf") or "" for r in rows), "total": len(rows), "rows": slim}


def invalidate_preview(path=LISTINGS):
    """Remove the preview beside a full feed that is about to change.

    The app falls back to the full feed when the preview is missing, so this
    keeps an interrupted refresh or a restored catalogue from showing old picks.
    """
    Path(path).with_name("top_picks.json").unlink(missing_ok=True)


def write_ranked(rows, path=LISTINGS, expect=None):
    """Publish `rows` and their preview. With `expect` (shards.version() taken
    when the rows were read), refuse before touching any file if the inventory
    changed in between."""
    path = Path(path)
    if expect is not None:
        shards.check_version(path, expect)
    try:
        preview = prepare_feeds(rows)
    except Exception:
        logging.exception("Ranking failed, writing unranked listings")
        # Both previous runs and a partly completed pass can leave rank fields.
        for row in rows:
            for key in ("rank_score", "rank_tier", "rank_reasons", "comp"):
                row.pop(key, None)
        preview = {"counts": {}, "rows": []}

    # Stage both files on the destination filesystem. Write failures must
    # propagate, and a partial JSON document must never replace a good feed.
    store = shards.store_for(path)
    if store is not None:
        # docs/listings.json: the full feed is the per-country shards
        with store.locked(), TemporaryDirectory(dir=path.parent) as tmp:
            if expect is not None:   # ranking ran unlocked: check again under the write lock
                shards.check_version(path, expect)
            staged = Path(tmp) / "top_picks.json"
            with staged.open("w", encoding="utf-8") as f:
                json.dump(preview, f, ensure_ascii=False, separators=(",", ":"))
            invalidate_preview(path)
            store.save(rows)
            staged.replace(path.with_name("top_picks.json"))
        return
    with shards.locked(path), TemporaryDirectory(dir=path.parent) as tmp:
        if expect is not None:
            shards.check_version(path, expect)
        feeds = ((path, rows), (path.with_name("top_picks.json"), preview))
        for dest, data in feeds:
            with (Path(tmp) / dest.name).open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        # Drop the old preview first. If the full feed is replaced and the
        # preview write then fails, the app loads the new full feed.
        invalidate_preview(path)
        for dest, _ in feeds:
            (Path(tmp) / dest.name).replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="print country counts without writing files")
    args = parser.parse_args()
    rows = shards.read_json(LISTINGS)
    if not args.report:
        write_ranked(rows)
        return
    counts = defaultdict(Counter)
    for r in rank_listings(rows):
        counts[r.get("cf") or "Unknown"][r["rank_tier"]] += 1
    print("| Country | Top | Strong | Standard | Weak |")
    print("|---|---:|---:|---:|---:|")
    for cf, c in sorted(counts.items()) + [("Total", sum(counts.values(), Counter()))]:
        print(f'| {cf} | {c["top"]} | {c["strong"]} | {c["standard"]} | {c["weak"]} |')


if __name__ == "__main__":
    main()
