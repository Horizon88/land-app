"""Build the swipe deck: the best oceanfront / ski / great-view listings, one card each,
with a local photo (the listing's first photo, or a satellite view of the spot when
the listing has none), for the Plot Swipe artifact.

Writes <out>/deck.json and <out>/img/<code>.jpg (~720 px wide JPEGs).
Usage: python3 scripts/swipe_deck.py <out_dir> [cards]
The verified Thai villa collection is additional to the requested card budget.
"""
import io, json, math, os, subprocess, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

if __package__:
    from . import rank_listings, shards, th_local_comps
else:
    import rank_listings, shards, th_local_comps

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
QUOTA = {"Cyprus": 60, "Japan": 65, "USA": 90, "Alaska": 70, "Okinawa": 30, "Costa Rica": 25, "Canada": 15, "Thailand": 12, "Austria": 12, "Georgia": 40, "Italy": 40}
OTHER = 4                  # every other country
BOOST = {}

def aerial(lat, lon, w_km=0.5, h_km=0.36):
    dx = w_km / 2 / (111.32 * math.cos(math.radians(lat))); dy = h_km / 2 / 110.57
    return ("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/export?"
            f"bbox={lon-dx:.5f},{lat-dy:.5f},{lon+dx:.5f},{lat+dy:.5f}&bboxSR=4326&imageSR=3857&size=900,640&format=jpg&f=image")

def distances(r):
    if th_local_comps.applies(r) and r.get("loc_approx"):
        return None, None
    return r.get("coast_km"), r.get("ski_km")

def score(r):
    if th_local_comps.invalid_pin(r):
        return 0
    photo = 8 if r.get("imgs") else 0
    if r.get("pin_flag"):
        # Keep non-location evidence when the shoreline is uncertain.
        return photo
    v = r.get("view_score") or 0
    c, s = distances(r)
    sea = 22 if (c is not None and c <= 0.1) else 14 if (c is not None and c <= 0.3) else 6 if (c is not None and c <= 1) else 0
    ski = 22 if (s is not None and s <= 0.3) else 14 if (s is not None and s <= 1) else 0
    tag = 10 if r.get("v") in ("beachfront", "waterfront") else 5 if r.get("v") == "sea_view" else 0
    cat = max(r.get("cat_score") or 0, r.get("mt_score") or 0) * 0.8   # Alaska cat-ski / Montana parcel vertical (catski_ak.py, mt_parcels.py)
    bonus = 0
    if rank_listings.acquisition(r):
        bonus = 15 + .35 * r["comp"]["value"] + (20 if r.get("view_verified") else 0)
    if bench_pick(r):   # high view at a deep, supported discount, any market
        bonus = max(bonus, 10 + .3 * r["bench"]["score"])
    return v * 0.7 + max(sea, ski, cat) + tag + photo + bonus - (12 if r.get("loc_approx") else 0)

def bench_pick(r):
    # The ranker's own guards (e.g. a price to verify) still veto a benchmark deal.
    return rank_listings.bench_deal(r) and r.get("rank_tier") != "weak"

def special(r):
    if th_local_comps.invalid_pin(r) or rank_listings.unsupported_segment(r):
        return False
    if th_local_comps.applies(r) and rank_listings.confirmed_open_view(r):
        return True
    c, s = distances(r)
    big_wild = (r.get("state") in ("AK", "MT") and (r.get("ac") or 0) >= 5 and (r.get("view_score") or 0) >= 40) or \
               (r.get("state") == "AK" and (((r.get("ac") or 0) >= 5 and bool(r.get("imgs"))) or (c is not None and c <= 0.5)
                                             or (r.get("cat_score") or 0) >= 40)) or (r.get("mt_score") or 0) >= 55
    return (rank_listings.acquisition(r) or bench_pick(r) or (c is not None and c <= 0.3) or (s is not None and s <= 1) or (r.get("view_score") or 0) >= 65
            or r.get("v") in ("beachfront", "waterfront") or len(r.get("ca_signals") or []) >= 2 or big_wild
            or (r.get("rb") or "").split("+")[0] == "src:italy-homes"
            or (r.get("rb") or "").startswith("src:a5") or ((r.get("rb") or "").startswith("src:georgia-ski") and not (r.get("tp") == "land" and r.get("ag_land")))
            ) and r.get("tp") in ("land", "house", "villa", None)

def fetch(url):
    try:
        b = subprocess.run(["curl", "-sL", "-m", "30", "-A", "Mozilla/5.0", url], capture_output=True, timeout=40).stdout
        im = Image.open(io.BytesIO(b)).convert("RGB")
        if im.width < 200: return None
        im.thumbnail((720, 720))
        out = io.BytesIO(); im.save(out, "JPEG", quality=78, optimize=True)
        return out.getvalue()
    except Exception:
        return None

def main(out, n_cards):
    def read_docs(name):
        with open(os.path.join(ROOT, "docs", name), encoding="utf-8") as f:
            return json.load(f)

    d = shards.read_json(os.path.join(ROOT, "docs", "listings.json"))
    # Build against the entire market before quotas, skips or personal saves.
    rank_listings.rank_listings(d)
    for saved in read_docs("saved_plots.json"):
        # Local copies can have stale asks, coordinates or annotations.
        for field in ("comp", "bench", "pin_flag", "comp_thin_n"):
            saved.pop(field, None)
        d.append(saved)
    tier = shards.STORE.tiers()
    arch = set(read_docs("archived.json").get("archives", {}))
    arch |= set(read_docs("decisions.json").get("skip") or {})   # skipped in the app or a swipe
    hidden = set(read_docs("prefs.json").get("hidden_countries", []))
    pool = defaultdict(list)
    # your own picks (Instagram finds, the scout, the inbox) and cards someone already swiped come first / stay
    must = set(filter(None, os.environ.get("KEEP_CODES", "").split(",")))
    first = []
    featured, villas = [], []
    for r in d:
        if r.get("cf") in hidden or not r.get("code") or r.get("u") in arch or r.get("deal") or r.get("lat") is None: continue
        if r.get("user_added") or r.get("owner_pick") or r.get("code") in must:
            if r["code"] not in [x["code"] for x in first]: first.append(r)
            continue
        if not r.get("usd") or th_local_comps.invalid_pin(r): continue
        # Keep verified Thai company villas outside the general country quota
        # so the whole collection survives a refresh without displacing land.
        if (r.get("cf") == "Thailand" and r.get("tp") == "villa" and r.get("company_owned")
                and r.get("view_verified") and r.get("v") in ("sea_view", "beachfront")):
            # Only photo-backed, supported deals can join the opening cards.
            if rank_listings.acquisition(r):
                featured.append(r)
            else:
                villas.append(r)
            continue
        if special(r): pool["Alaska" if r.get("state") == "AK" else "Okinawa" if r.get("rg") == "Okinawa" else r["cf"]].append(r)
    # guaranteed quota per country, then interleave so countries alternate (best first)
    queues = {}
    for cf, rows in pool.items():
        rows.sort(key=lambda r: (-score(r), r["code"]))
        queues[cf] = rows[:QUOTA.get(cf, OTHER)]
    # Reserve a short opening run before the large fixed country blocks.
    # Take from the existing queues, so no listing consumes two quota slots.
    picks, taken = list(first), defaultdict(int)
    deals = [(cf, r) for cf, queue in queues.items() for r in queue
             if (rank_listings.acquisition(r) or bench_pick(r))
             and (r["cf"] == "Thailand" or tier(r["cf"]) == 1)]
    for cf, r in sorted(deals, key=lambda pair: (-score(pair[1]), pair[1]["code"])):
        if len(picks) >= min(n_cards, len(first) + 12):
            break
        if taken[cf] < 2:
            queues[cf].remove(r)
            picks.append(r)
            taken[cf] += 1
    picks += queues.pop("Cyprus", [])                 # retain the full fixed country quotas
    picks += queues.pop("Alaska", [])                 # the user wants lots of Alaska: its whole quota goes in
    picks += queues.pop("Okinawa", [])                # and a batch of Okinawa sea views
    while len(picks) < n_cards and any(queues.values()):
        cf = max((c for c in queues if queues[c]), key=lambda c: score(queues[c][0]) + BOOST.get(c, 0) - 6 * taken[c] * 75 / QUOTA.get(c, OTHER * 4))
        picks.append(queues[cf].pop(0)); taken[cf] += 1
    # Verified Thai villas are still supplemental, even when promoted.
    picks[len(first):len(first)] = sorted(featured, key=score, reverse=True)
    write_cards(out, picks + villas)


def write_cards(out, picks):
    os.makedirs(os.path.join(out, "img"), exist_ok=True)

    def card(r):
        src = (r.get("imgs") or [None])[0]
        jpg = fetch(src) if src and src.startswith("http") else None
        sat = False
        if not jpg:
            jpg = fetch(aerial(r["lat"], r["lon"])); sat = True
        if not jpg: return None
        with open(os.path.join(out, "img", f"{r['code']}.jpg"), "wb") as f:
            f.write(jpg)
        c, s = distances(r)
        return {"code": r["code"], "u": r["u"], "cf": r["cf"], "rg": r.get("rg") or "", "a": r.get("a") or "",
                "tp": r.get("tp") or "land", "name": (r.get("name") or "")[:140], "usd": r.get("usd"),
                **({"company_owned": True, "land_ownership": r.get("land_ownership"),
                    "price_thb": r.get("lp"), "plot_m2": r.get("plot_m2"), "view_notes": r.get("view_notes"),
                    "distress_signals": r.get("distress_signals", [])}
                   if r.get("company_owned") and r.get("cur") == "THB" else {}),
                # A price or area to verify ships no valuation to the deck.
                **({"comp": r["comp"]} if r.get("comp") and not rank_listings.bench_flag(r) else {}),
                **({"bench": r["bench"]} if r.get("bench") else {}),
                "days_on_market": r.get("days_on_market"), "drop_30d_pct": r.get("drop_30d_pct"),
                "view_verified": r.get("view_verified") is True,
                "pick": bool(r.get("user_added") or r.get("owner_pick")), "lat": round(r["lat"], 5), "lon": round(r["lon"], 5), "cat": r.get("cat_score"), "cat_vert": r.get("cat_vert"), "cat_vert3": r.get("cat_vert3"), "mt": r.get("mt_score"), "mt_vert": r.get("mt_vert"), "mt_ski": r.get("mt_ski"),
                "ac": r.get("ac"), "m2": r.get("m2"), "living_m2": r.get("living_m2"), "beds": r.get("beds"),
                "year": r.get("year_built"), "coast_km": c, "ski_km": s, "ski_r": r.get("ski_r") or "",
                **({"pin_flag": r["pin_flag"]} if r.get("pin_flag") else {}),
                "view": None if r.get("pin_flag") else r.get("view_score"), "view_deg": r.get("view_deg"), "v": r.get("v") or "",
                "approx": bool(r.get("loc_approx")), "sat": sat, "perks": (r.get("perks") or [])[:3],
                "warn": (r.get("warn") or [])[:2], "img": f"img/{r['code']}.jpg",
                # more photos for the public family page (it can load them straight from the listing site)
                "photos": [u for u in (r.get("imgs") or []) if isinstance(u, str) and u.startswith("http")][:10]
                          + [aerial(r["lat"], r["lon"], 0.6, 0.43), aerial(r["lat"], r["lon"], 3, 2.16)]}

    with ThreadPoolExecutor(max_workers=10) as ex:
        cards = [c for c in ex.map(card, picks) if c]
    with open(os.path.join(out, "deck.json"), "w", encoding="utf-8") as f:
        json.dump({"built": __import__("time").strftime("%Y-%m-%d"), "cards": cards},
                  f, ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    size = sum(os.path.getsize(os.path.join(out, "img", f)) for f in os.listdir(os.path.join(out, "img")))
    print(f"{len(cards)} cards · {size/1e6:.1f} MB images · satellite {sum(c['sat'] for c in cards)} · "
          f"{dict(Counter(c['cf'] for c in cards))}", file=sys.stderr)

if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 240)
