"""Replace src:snowrecon rows in docs/listings.json from the committed snapshot.

A re-run deletes the previous SnowRecon rows and writes the current snapshot.
Every other listing is copied unchanged (byte for byte in a plain JSON file,
row for row in the docs/shards store), so a refresh cannot reshuffle or
rewrite the rest of the inventory.

    python3 scripts/snowrecon_merge.py
    python3 scripts/snowrecon_merge.py --check  # read-only comparison
    python3 scripts/clean_listings.py   # snowrecon rows are exempt from the no-price drop

The snapshot (data/snowrecon_winners.json) is the input. Refreshing it from
the private SnowRecon repo is documented in docs/AI_HANDOFF.md.
North-of-44 and multi-parcel cards come from data/snowrecon_decks.json and
are rewritten on every run, with the same checks as the snapshot rows.
"""
import hashlib, json, os, sys
from pathlib import Path

if __package__:
    from . import shards, snowrecon_inputs as inputs
else:
    import shards
    import snowrecon_inputs as inputs

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
SNAPSHOT = os.path.join(ROOT, "data", "snowrecon_winners.json")
DECKS_PATH = os.path.join(ROOT, "data", "snowrecon_decks.json")
CONTEXT_PATH = os.path.join(ROOT, "data", "snowrecon_context.json")
FOREST_PATH = os.path.join(ROOT, "data", "snowrecon_forest.json")
# Japan stays on the default deck. US rows keep their data, but a different
# tag, so a daily re-merge cannot put Montana back on #snowrecon.
SRC = "src:snowrecon"
SRC_US = "src:snowrecon-us"
MIN_SCORE = 70.0

_CC = {"Japan": "JP", "USA": "US"}
_B32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def optional(path, default=None):
    path = Path(path)
    return json.loads(path.read_bytes()) if path.is_file() else default


def plot_code(url, cf):
    """Same stable code clean_listings.py assigns, so a later clean does not churn it."""
    n = int(hashlib.blake2b((url or "").encode(), digest_size=8).hexdigest(), 16)
    s = ""
    for _ in range(6):
        s = _B32[n % 32] + s
        n //= 32
    return f"{_CC.get(cf, 'XX')}-{s}"


def maps_url(lat, lon, pid):
    return f"https://www.google.com/maps?q={lat:.5f},{lon:.5f}#{pid}"


def describe(p):
    bits = [f"SnowRecon {p['score']}/100"]
    if p.get("drop_m") is not None:
        d = f"{_n(p['drop_m'])} m drop"
        if p.get("strict_drop_m") is not None:
            d += f" ({_n(p['strict_drop_m'])} m strict)"
        bits.append(d)
    east = p.get("east_ha")
    north = p.get("north_ha")
    mainly_east = (
        east is not None
        and north is not None
        and float(east) > float(north)
    )
    if mainly_east:
        bits.append(f"east-facing core {_n(east)} ha")
    elif p.get("core_ha") is not None:
        bits.append(f"{_n(p['core_ha'])} ha core")
    if p.get("area_ha") is not None:
        bits.append(f"{_n(p['area_ha'])} ha")
    if p.get("access_m") is not None:
        bits.append(f"road {_n(p['access_m'])} m")
    if p.get("osm_road_m") is not None and p.get("osm_road_class"):
        kind = p["osm_road_class"]
        label = "track" if kind == "track" else f"{kind} road"
        bits.append(f"nearest {label} {int(round(float(p['osm_road_m'])))} m")
    if p.get("ski_name") and p.get("ski_km") is not None:
        ski = f"nearest ski {p['ski_name']} {_n(p['ski_km'])} km"
        if p.get("ski_drive_km") is not None:
            ski += f", drive {int(round(float(p['ski_drive_km'])))} km"
            if p.get("ski_drive_min") is not None:
                ski += f" / {int(round(float(p['ski_drive_min'])))} min"
        bits.append(ski)
    if p.get("snow_cm") is not None:
        bits.append(f"snow {_n(p['snow_cm'])} cm")
    if p.get("winter"):
        bits.append("winter access: " + p["winter"])
    if p.get("winter_demoted"):
        bits.append("nearest road not plowed in winter")
    if p.get("weaker"):
        drop = p.get("drop_m")
        if drop is not None and float(drop) < 250:
            bits.append("under 250 m vertical (weaker pass)")
        else:
            bits.append("weaker pass")
    if p.get("ski_status"):
        bits.append("ski area " + p["ski_status"])
    if p.get("kind") == "protection_forest":
        bits.append("protection-forest openness screen passed")
    if p.get("hoan_pct") is not None and p.get("kokuyu_pct") is not None:
        forest = f"Forest: 保安林 {int(round(float(p['hoan_pct'])))}% · 国有林 {int(round(float(p['kokuyu_pct'])))}%"
        if p.get("kokuyu_above"):
            forest += f" · national forest above (+{int(round(float(p.get('kokuyu_above_ha') or 0)))} ha)"
        elif p.get("kokuyu_touch"):
            forest += " · national forest touches"
        else:
            forest += " · national forest above no"
        bits.append(forest)
    return " · ".join(bits)


def _n(v):
    v = float(v)
    return str(int(v)) if v == int(v) else str(round(v, 1))


def row_from(p, url, inputs):
    p = dict(p)
    ha = p.get("area_ha")
    m2 = int(round(ha * 10000)) if ha else None
    ac = round(m2 / 4046.86, 3) if m2 else None
    # The table and the Triage heading show `a`, so this is the plot name
    # (the town is already in the description and, for the US, in `rg`).
    label = p["name"]
    if p["country"] == "USA" and label.startswith(p["region"] + " "):
        label = label[len(p["region"]) + 1 :]
    image = (p.get("image") or "").strip()
    # Close, wide, and regional aerials, then the slope map. Same-origin files.
    imgs = [image] if image else []
    ctx = inputs["context"].get(p["id"]) or {}
    for key in ("osm_road_m", "osm_road_class", "ski_name", "ski_km", "ski_drive_km", "ski_drive_min"):
        if ctx.get(key) is not None:
            p[key] = ctx[key]
    for key in ("hoan_pct", "kokuyu_pct", "kokuyu_touch", "kokuyu_above", "kokuyu_above_ha"):
        if (inputs["forest"].get(p["id"]) or {}).get(key) is not None:
            p[key] = inputs["forest"][p["id"]][key]
    for kind in ("near", "far", "region", "slope"):
        rel = f"img/snowrecon/{p['id']}-{kind}.jpg"
        if rel in inputs["images"]:
            imgs.append(rel)
    row = {
        "tp": "land",
        "cf": p["country"],
        "rg": p["region"],
        "a": label[:40],
        "name": p["name"],
        "ac": ac,
        "m2": m2,
        "lat": round(float(p["lat"]), 5),
        "lon": round(float(p["lon"]), 5),
        "r": round(float(p["score"]), 1),
        "rb": SRC_US if p.get("country") == "USA" else SRC,
        "u": url,
        "v": "mountain",
        "t": "Terrain candidate (no ask)",
        "desc": describe(p),
        "imgs": imgs,
        "alpine": True,
        "foreign_friction": 0,
        "code": plot_code(url, p["country"]),
        "snowrecon_id": p["id"],
    }
    if p.get("kind") in ("ski_resort", "old_ski_area"):
        row["ski_km"] = 0
        row["ski_r"] = p["name"]
    # No price fields. An ask is not known for these terrain candidates.
    return {k: v for k, v in row.items() if v is not None and v != ""}


def winners(doc, inputs):
    plots = doc.get("plots") or []
    out, seen = [], set()
    for p in plots:
        if (p.get("status") or "").lower() != "live":
            continue
        try:
            score = float(p["score"])
        except (KeyError, TypeError, ValueError):
            continue
        # A weaker plot can sit under the usual 70 floor. Shintoku 60-1
        # (W7-02) is the 11 Dec case: rescore 68.3, still marked weaker.
        if score < MIN_SCORE and not p.get("weaker"):
            continue
        if p.get("country") not in ("Japan", "USA") or not p.get("region"):
            continue
        url = maps_url(float(p["lat"]), float(p["lon"]), p["id"])
        if url in seen:
            continue
        seen.add(url)
        out.append(row_from(p, url, inputs))
    return out


def raw_objects(text):
    dec = json.JSONDecoder()
    i = 0
    n = len(text)
    while i < n and text[i] in " \n\t":
        i += 1
    if i >= n or text[i] != "[":
        sys.exit("listings.json is not a JSON array")
    i += 1
    objs = []
    while True:
        while i < n and text[i] in " \n\t,":
            i += 1
        if i >= n or text[i] == "]":
            break
        obj, end = dec.raw_decode(text, i)
        objs.append((text[i:end], obj))
        i = end
    return objs


def is_snow(obj):
    return (obj.get("rb") or "").startswith("src:snowrecon") or "snowrecon_id" in obj


# Fields the writer and its summary read. Checked before the listings file is replaced.
_DECK_FIELDS = ("snowrecon_id", "name", "cf", "rb", "deck", "r", "u", "lat", "lon")


def load_decks(published_ids):
    """North-of-44 and multi-parcel cards. Same guards as the snapshot rows.

    A missing file keeps the cards already in the listings. A present file
    must include every published deck id, except ids named in `retire`.
    """
    if not os.path.isfile(DECKS_PATH):
        return None
    doc = json.load(open(DECKS_PATH, encoding="utf-8"))
    if isinstance(doc, dict):
        cards = doc.get("cards")
        retire = doc.get("retire") or []
    else:
        cards = doc
        retire = []
    if not isinstance(cards, list):
        sys.exit("snowrecon_decks.json has no cards list")
    if not isinstance(retire, list):
        sys.exit("snowrecon_decks.json retire must be a list of ids")
    retire = set(retire)
    rows = []
    for raw in cards:
        if not isinstance(raw, dict):
            sys.exit("snowrecon_decks.json has a card that is not an object")
        row = dict(raw)
        row.pop("decks", None)
        if row.get("deck") == "honshu":
            row["name"] = row["name"] or row["snowrecon_id"]
            row["imgs"] = []
        rows.append(row)
    blob = json.dumps(rows, ensure_ascii=False)
    for banned in ("登記", "根抵当", "owner", "Owner", "lien", "所有者"):
        if banned in blob:
            sys.exit(f"refusing deck rows: output contains {banned!r}")
    seen = set()
    for r in rows:
        missing = [k for k in _DECK_FIELDS if r.get(k) in (None, "")
                   and not (k == "r" and r.get("deck") == "honshu")]
        pid = r.get("snowrecon_id") or "?"
        if missing:
            sys.exit(f"refusing deck row: {pid} missing {', '.join(missing)}")
        if r["deck"] != "honshu" and (not isinstance(r.get("r"), (int, float)) or isinstance(r.get("r"), bool)):
            sys.exit(f"refusing deck row: {pid} score is not a number")
        if not isinstance(r.get("name"), str) or not isinstance(r.get("cf"), str):
            sys.exit(f"refusing deck row: {pid} name and country must be text")
        if r.get("usd") is not None or r.get("upm") is not None or r.get("lp") is not None:
            sys.exit(f"refusing deck row: {pid} has a price")
        if r.get("rb") != SRC:
            sys.exit(f"refusing deck row: {pid} must use {SRC}")
        if r.get("deck") not in ("north44", "multiparcel", "snowrecon-rankoshi", "snowrecon-furano", "honshu"):
            sys.exit(f"refusing deck row: {pid} has deck {r.get('deck')!r}")
        if r.get("cf") != "Japan":
            sys.exit(f"refusing deck row: {pid} is not a Japan card")
        if pid in seen:
            sys.exit(f"refusing deck row: duplicate id {pid}")
        seen.add(pid)
        imgs = r.get("imgs") or []
        if not isinstance(imgs, list) or (not imgs and r["deck"] != "honshu"):
            sys.exit(f"refusing deck row: {pid} has no images")
        for rel in imgs:
            if not os.path.isfile(os.path.join(ROOT, "docs", rel)):
                sys.exit(f"refusing deck row: {pid} missing {rel}")
        # Same code clean_listings.py will assign, so a later clean does not change it.
        r["code"] = plot_code(r.get("u") or "", r["cf"])
    dropped = set(published_ids) - seen - retire
    if dropped:
        sys.exit(
            "refusing to drop published deck cards that are absent from "
            "snowrecon_decks.json and not listed in retire: "
            + ", ".join(sorted(dropped))
        )
    order = {"north44": 0, "multiparcel": 1, "snowrecon-rankoshi": 2, "snowrecon-furano": 3, "honshu": 4}
    rows.sort(key=lambda r: (order[r["deck"]], r.get("deck_rank") or 0))
    return rows


def snowline_rows(evidence):
    """Compact planner rows keyed by plot, including western plots outside the shards."""
    if __package__:
        from .snowrecon_inputs import V2_FIELDS
    else:
        from snowrecon_inputs import V2_FIELDS
    return {pid: dict(region=p["region"], region_floor_m=p["floor_m"], floor_se_m=p["se_m"],
                      floor_verdict=p["verdict"], base_basis=p["base_basis"],
                      **{("floor_verdict_v2" if k == "verdict_v2" else k): p[k]
                         for k in V2_FIELDS + ("route_m", "basis", "mesh_cm_star", "mesh_se_cm",
                                           "mesh_src", "plot_mesh_cm", "station_id") if k in p})
            for pid, p in evidence["plots"].items()}


def publish_snowline():
    path = os.path.join(ROOT, "data", "snowrecon_snowline.json")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        evidence = json.load(f)
    regions = {name: {k: fit[k] for k in ("n", "r2", "observed_m", "floor_v2")}
               for name, fit in evidence["regions"].items()}
    with open(os.path.join(ROOT, "docs", "snowrecon_snowline.json"), "w", encoding="utf-8") as f:
        if __package__:
            from .snowrecon_inputs import stamped
        else:
            from snowrecon_inputs import stamped
        summary = dict(regions=regions, rows=snowline_rows(evidence))
        json.dump(stamped("docs/snowrecon_snowline.json", summary), f, separators=(",", ":"))
        f.write("\n")


# Daily listing jobs add these fields after the SnowRecon merge. Ski and
# coordinate fields can also be present in the original deck snapshot.
DAILY_FIELDS = set("""
    first_seen days_on_market price_drops total_drop_pct rank_score rank_tier
    coast_km ski_km ski_r ski_lifts perks mt_score mt_north mt_vert mt_ski
    mt_relief3 mt_parcel relief_m view_v pano_deg elev_m view_deg prom_m
    view_near_km view_score
""".split())


HB_TERRAIN = ("planner_rank", "planner", "terrain_basis", "coverage_ratio", "terrain_failure", "relief_1a", "return_1a",
              "steep_1a", "sustained_1a", "graded_1a", "return_single_3m",
              "return_msr", "steep_msr", "graded_3m", "graded_5m")


def merge_card(previous, row, source_keys):
    evidence = row.keys() - source_keys
    # The daily cleaner rounds coordinates to five decimal places. Only
    # accept that exact rounding, so an actual relocation still resets ranks.
    source = {k: v for k, v in previous.items() if k not in evidence and k not in DAILY_FIELDS}
    expected = {k: row[k] for k in source_keys - DAILY_FIELDS}
    for key in ("lat", "lon"):
        if key in expected and source.get(key) == round(expected[key], 5):
            expected[key] = source[key]
    if row.get("deck") == "hokkaido-batch":
        # The audit and nested DEM1A diagnostics are display evidence. Parcel or
        # location changes must still invalidate the daily rank.
        for record in (source, expected):
            if "batch" in record:
                record["batch"] = {k: v for k, v in record["batch"].items() if k not in HB_TERRAIN and k != "audit"}
    if source != expected:
        return row
    return {**previous, **{k: v for k, v in row.items()
                           if k not in previous or k not in DAILY_FIELDS | {"lat", "lon"}}}


def add_road_evidence(rows, context, routes):
    for row in rows:
        pid = row["snowrecon_id"]
        ctx = context.get(pid, {})
        road = (routes.get(pid) or {}).get("road") or {}
        if ctx.get("osm_road_m") is not None:
            row.update(osm_road_m=ctx["osm_road_m"], osm_road_class=ctx["osm_road_class"],
                       road_basis="context")
        elif row.get("osm_road_m") is None and road.get("distance_m") is not None:
            row.update(osm_road_m=road["distance_m"], osm_road_class=road["road_class"],
                       road_basis=road["basis"])


def japan_inputs():
    forest = optional(FOREST_PATH, {})
    resorts = optional(Path(ROOT) / "data/snowrecon_resorts.json", {})
    if resorts:
        if __package__:
            from .check_snowrecon_privacy import check_japan
        else:
            from check_snowrecon_privacy import check_japan
        check_japan(forest, resorts)
    return forest, resorts


def add_japan_evidence(rows, inputs=None):
    forests, resorts = japan_inputs() if inputs is None else (inputs["forest"], inputs["resorts"])
    policy = optional(Path(ROOT) / "scripts/snowrecon_policy.json", {})
    for row in rows:
        if row["cf"] != "Japan":
            continue
        pid = row["snowrecon_id"]
        forest = forests.get(pid) or {}
        if (forest.get("doyu_basis") == "outside-a13-forest" and forest.get("base_clear") is True
                and policy.get("accept_a13_outside") is not True):
            forest = dict(forest, base_clear="unverified")
        if row.get("deck") == "honshu":
            if (not pid.startswith("HON-") or row["jp_base"] != forest.get("base_clear")
                    or row["jp_skithru"] != forest.get("skithru")):
                sys.exit(f"Honshu forest status mismatch for {pid}")
            row["jp_bonus"] = dict(base_clear=forest["base_clear"],
                                   skithru=forest["skithru"], resort_view=None)
            continue
        resort = resorts.get(pid) or {}
        row.update(forest)
        row.update(resort)
        view = None
        if resort.get("view_targets") is not None:
            view = resort["resort_km"] <= 25 and bool(resort["view_targets"])
        row["jp_bonus"] = dict(base_clear=forest.get("base_clear"),
                               skithru=forest.get("skithru"), resort_view=view)


def load_screen():
    if not os.path.isfile(os.path.join(ROOT, "data/snowrecon_screen.json")):
        return []
    if __package__:
        from .snowrecon_screen import checked_results
    else:
        from snowrecon_screen import checked_results
    return checked_results()


def screen_cards(inputs):
    if not inputs["screen"]:
        return []
    pool, results = inputs["screen"]
    cards = []
    for p in pool["plots"]:
        pid = p["id"]
        evidence = results[pid]
        if not evidence["promoted"]:
            continue
        plot = dict(p, country="Japan", region="Hokkaido", name=pid)
        row = row_from(plot, maps_url(p["lat"], p["lon"], pid), inputs)
        row.update(deck="hokkaido-screen", screen=True, screen_min=pool["screen_min"],
                   screen_score=p["score"], osm_road_m=evidence["osm_road_m"])
        cards.append(row)
    return cards


def belt_cards(data):
    for pid, p in data.get("plots", {}).items():
        if p["base_clear"] is not True or (not p["marker"] and p["parcel_clear"] is not True) or not 0 <= p["resort_km"] <= 25:
            raise ValueError("invalid resort-belt marker")
        lon, lat = p["run"][0]
        url = maps_url(lat, lon, pid)
        road = p["road"]
        parcel = {"resolution": p["resolution"]} if not p["marker"] else (
            {"parcel_clear": False} if p["parcel_clear"] is False else {})
        if p.get("origin") == "parcel_first":
            parcel.update(origin=p["origin"], parcel_count=p["parcel_count"], area_m2=p["area_m2"])
        yield dict(snowrecon_id=pid, cf="Japan", rg="Hokkaido", rb=SRC, deck="resort-belt",
                   name=pid, a=p["town"] + " · " + pid, tp="land", code=plot_code(url, "Japan"),
                   u=url, lat=lat, lon=lon, desc="Terrain pod, not a parcel. Parcel outline pending." if p["marker"] else "Cadastral outline from terrain scan.",
                   **parcel,
                   osm_road_m=road["distance_m"], osm_road_class=road["road_class"], road_basis=road["basis"],
                   resort=p["resort"], resort_km=p["resort_km"], view_targets=p["view_targets"],
                   view_clear_m=p["view_clear_m"],
                   jp_bonus=dict(base_clear=True if "origin" in parcel else None, skithru=p.get("skithru"),
                                 resort_view=None if p["view_targets"] is None else bool(p["view_targets"])),
                   pod={k: p[k] for k in ("base_m", "top_m", "drop", "region", "plot_mesh_cm",
                                          "mesh_cm_star", "mesh_se_cm", "terrain", "routes", "lift")})


def load_belt(previous):
    path = Path(ROOT) / "data/snowrecon_resort_belt.json"
    known = {r["snowrecon_id"] for r in previous if r.get("deck") == "resort-belt"}
    if not path.exists() and not known:
        return {}
    if __package__:
        from .check_snowrecon_privacy import check_belt
    else:
        from check_snowrecon_privacy import check_belt
    data = check_belt()
    if not known <= data["plots"].keys():
        raise ValueError("resort belt refresh dropped a published ID")
    return data


def load_landuse():
    if __package__:
        from .snowrecon_inputs import LANDUSE, cached_payload
    else:
        from snowrecon_inputs import LANDUSE, cached_payload
    root = Path(ROOT)
    if not (root / LANDUSE).exists() and not (root / "data/snowrecon_resort_belt.json").exists():
        return {}  # Older snapshots predate scan and land-use products.
    return cached_payload(LANDUSE, root)["plots"]


def load_permits():
    if __package__:
        from .snowrecon_permit_rules import check_permits
    else:
        from snowrecon_permit_rules import check_permits
    path = Path(ROOT) / "data/snowrecon_permits.json"
    return check_permits(json.loads(path.read_bytes())) if path.exists() else None


def batch_policy(row, policy):
    if __package__:
        from .snowrecon_inputs import lidar_failure
    else:
        from snowrecon_inputs import lidar_failure
    if lidar_failure(row):
        return "fail", False
    preview = row["lane"] == "kamikawa-v2"
    if preview:
        adopted = policy.get("regions", {}).get("Kamikawa") == "v2"
        floor = row["floor_v2"] if adopted else "pending"
    else:
        floor = row["floor"]
    return floor, policy.get("return_graded") is True


def batch_cards(data):
    audit = inputs.load_audit()
    policy = optional(Path(ROOT) / "scripts/snowrecon_policy.json", {})
    inputs.require_replay_policy(data.get("plots", {}).values(), policy)
    for pid, p in data.get("plots", {}).items():
        lon, lat = p["run"][-1]
        url = maps_url(lat, lon, pid)
        card = dict(
            snowrecon_id=pid,
            cf="Japan",
            rg=p.get("region", "Hokkaido"),
            rb=SRC,
            deck="hokkaido-batch",
            name=pid,
            a=p["municipality"] + " · " + pid,
            tp="land",
            code=plot_code(url, "Japan"),
            u=url,
            lat=lat,
            lon=lon,
            desc="MOJ 2026 cadastral assembly. Clearing rights require confirmation.",
            jp_bonus=dict(base_clear=p.get("region") != "Honshu"),
            osm_road_m=p["road_m"],
            parcels=p.get("parcels"),
            area_m2=round(p["area_ha"] * 10000),
            batch=dict(
                p["terrain"] | p["lift"],
                drop=p["vertical_m"],
                floor_verdict=p["floor"],
                **p["routes"],
                has_lines=True,
                has_tbar=True,
                land_use=p["land_use"],
                permit=p["permit"],
                edge=p["ski_through_edge_m"],
                **{k: p[k] for k in ("pref_forest", "floor_v1", "floor_v2") if k in p},
            ),
        )
        card["batch"].update({k: p[k] for k in HB_TERRAIN if k in p})
        if pid in audit and audit[pid]["input_sha256"] == inputs.parcel_digest(p):
            card["batch"]["audit"] = audit[pid]["status"]
        if p.get("lane") in inputs.BST_LANES:
            if __package__:
                from .snowrecon_inputs import ready
            else:
                from snowrecon_inputs import ready
            if "bounded" in p:
                card["batch"].update(gap_count=len(p["bounded"]["patches"]), gap_m2=p["bounded"]["gap_m2"],
                                     bounded_accepted=ready(p, policy))
            del card["parcels"]
            card.update(handoff_lane="bst", base_parcels=p["base_parcels"], skithru_parcels=p["skithru_parcels"],
                        resort=p["resort"], resort_km=p["resort_km"], jp_bonus=dict(base_clear=p["base_clear"], skithru=True))
            if p["lane"] == "trim-bst":
                card["handoff_lane"] = "hokkaido-batch"
                card["batch"].update({k: p[k] for k in ("parent_id", "approximate", "added_base", "added_ski")})
            elif p["lane"] == "doyu-outside":
                card.update(handoff_lane="hokkaido-batch", doyu_basis=p["doyu_basis"], doyu_pct=0)
                card["jp_bonus"]["skithru"] = bool(p["skithru_parcels"])
                if policy.get("accept_a13_outside") is not True:
                    card["jp_bonus"]["base_clear"] = "unverified"
            card["batch"].update(bst_ready=ready(p, policy), return_graded=policy.get("return_graded") is True,
                                 **{k:p[k] for k in ("lane", "base_ha", "skithru_ha", "skithru_share", "return_mode",
                                                     "return_track_km", "return_switchbacks", "return_graded_m") if k in p})
            if "floor_v2" in p and policy.get("regions", {}).get("Kamikawa") != "v2":
                card["batch"]["floor_verdict"] = "pending"
        elif "lane" in p:
            card["handoff_lane"] = "hokkaido-batch" if p["lane"] == "component" else "returns"
            floor, graded = batch_policy(p, policy)
            card["batch"].update(floor_verdict=floor, return_graded=graded,
                                 **{k:p[k] for k in ("lane", "component_ha", "return_mode", "return_graded_m",
                                     "return_track_km", "return_max_deg", "return_switchbacks", "grown",
                                     "lidar_min_deg", "lidar_max_deg", "lidar_track_m") if k in p})
            if p["lane"] == "restation":
                card["batch"].update(coarse_road_m=p["coarse_road_m"], station_votes=p["station_votes"])
            if p["lane"] == "kamikawa-v2":
                targets = p["view_targets"]
                if targets:
                    targets = [k for k in targets if p["view_clear_m"][k] >= 15]
                card.update(resort=p["resort"], resort_km=p["resort_km"], view_targets=targets)
        if p.get("handoff_lane") == "verify-doyu":
            # Bare-earth sight lines do not establish a view through trees.
            view = p["view_targets"]
            if view:
                view = [k for k in view if p["view_clear_m"][k] >= 15]
            card["batch"].update({k: p[k] for k in ("lidar_coverage", "lidar_return_5m", "lidar_return_10m")})
            card["batch"]["doyu_checked_at"] = data["_inputs"]["doyu_checked_at"]
            card.update(handoff_lane="verify-doyu", base_clear="unverified",
                        jp_bonus=dict(base_clear="unverified",
                                      resort_view=None if view is None else bool(view) and p["resort_km"] <= 25),
                        resort=p["resort"], resort_km=p["resort_km"], view_targets=view)
        yield card


def load_inputs(previous):
    published = [r for r in previous if r.get("deck") in
                 ("north44", "multiparcel", "snowrecon-rankoshi", "snowrecon-furano", "honshu")]
    forest, resorts = japan_inputs()
    docs = Path(ROOT) / "docs"
    images = {str(f.relative_to(docs)) for f in (docs / "img/snowrecon").glob("*.jpg") if f.is_file()}
    return dict(snapshot=json.loads(Path(SNAPSHOT).read_bytes()), context=optional(CONTEXT_PATH, {}),
                forest=forest, resorts=resorts, images=images, screen=load_screen(),
                belt=load_belt(previous),
                batch=optional(Path(ROOT) / "data/snowrecon_batch.json", {}),
                landuse=load_landuse(), permits=load_permits(),
                routes=optional(docs / "snowrecon_routes.json", {}),
                decks=load_decks({r["snowrecon_id"] for r in published}),
                published=published, previous=previous)


def build_rows(inputs):
    """Build only SnowRecon rows without I/O or mutating any input."""
    rows = winners(inputs["snapshot"], inputs)
    if not rows:
        sys.exit("no SnowRecon winners to merge")
    blob = json.dumps(rows, ensure_ascii=False)
    for banned in ("登記", "根抵当", "owner", "Owner", "lien"):
        if banned in blob:
            sys.exit(f"refusing to merge: output contains {banned!r}")
    for r in rows:
        if "usd" in r or "upm" in r or "lp" in r:
            sys.exit(f"refusing to merge: {r['snowrecon_id']} has a price")
    japan = [r for r in rows if r["cf"] == "Japan"]
    usa = [r for r in rows if r["cf"] == "USA"]
    if not japan:
        sys.exit("the default SnowRecon deck has no Japan rows")
    if any(r["rb"] != SRC for r in japan):
        sys.exit("Japan rows must stay on the default SnowRecon deck")
    if any(r["rb"] != SRC_US for r in usa):
        sys.exit("US rows must not use the default SnowRecon tag")
    decks = inputs["decks"]
    if decks is not None:
        ids = {r.get("snowrecon_id") for r in rows}
        for r in decks:
            if r["snowrecon_id"] in ids:
                sys.exit(f"deck id collides with the snapshot: {r['snowrecon_id']}")
        rows.extend(dict(r) for r in decks)

    existing = {r["snowrecon_id"] for r in rows}
    for card in screen_cards(inputs):
        if card["snowrecon_id"] in existing:
            sys.exit("screen ID collides with an existing deck")
        rows.append(card)

    # Compare source fields separately from display-only evidence so a new
    # forest or sight-line result never invalidates daily ranks and history.
    source_keys = {r["snowrecon_id"]: set(r) for r in rows}
    add_japan_evidence(rows, inputs)
    for card in belt_cards(inputs.get("belt", {})):
        pid = card["snowrecon_id"]
        if pid in source_keys:
            raise ValueError("duplicate resort belt ID")
        rows.append(card)
        source_keys[pid] = set(card)
    for card in batch_cards(inputs.get("batch", {})):
        pid = card["snowrecon_id"]
        if pid in source_keys:
            raise ValueError("duplicate HB ID")
        rows.append(card)
        source_keys[pid] = set(card)
    add_road_evidence(rows, inputs["context"], inputs["routes"])
    previous = {r.get("snowrecon_id"): r for r in inputs["previous"]}
    result = []
    for row in rows:
        pid = row["snowrecon_id"]
        if row.get("cf") == "Japan" and row.get("deck") != "hokkaido-batch" and inputs.get("landuse"):
            row["jp_landuse"] = inputs["landuse"][pid]
        if row["cf"] == "Japan" and row.get("deck") != "hokkaido-batch" and inputs.get("permits") is not None:
            row["permit_profile"] = inputs["permits"][pid]
        if pid in previous:
            row = merge_card(previous[pid], row, source_keys[pid])
        result.append(row)
    if decks is None:
        result.extend(inputs["published"])
    return result


def differences(actual, expected):
    """Report keys only. Never print listing contents."""
    for pid in sorted(actual.keys() | expected.keys()):
        if pid not in actual or pid not in expected:
            yield f"{pid}: " + ("missing" if pid not in actual else "unexpected")
            continue
        old, new = actual[pid], expected[pid]
        # Python treats False and 0 as equal, including inside jp_bonus.
        fields = sorted(k for k in old.keys() | new.keys()
                        if k not in old or k not in new
                        or json.dumps(old[k], sort_keys=True) != json.dumps(new[k], sort_keys=True))
        if fields:
            yield f"{pid}: {', '.join(fields)}"


def check_rows(previous):
    actual = {}
    for row in previous:
        pid = row.get("snowrecon_id")
        if not pid or pid in actual:
            sys.exit(f"missing or duplicate SnowRecon ID: {pid}")
        actual[pid] = row
    expected = {r["snowrecon_id"]: r for r in build_rows(load_inputs(previous))}
    errors = list(differences(actual, expected))
    if errors:
        sys.exit(f"Stale SnowRecon rows ({len(errors)}):\n" + "\n".join(errors))
    return len(actual)


def consistent(path=LISTINGS):
    store = shards.store_for(path)
    if store is not None and store.manifest_path.exists():
        with store.locked():
            rows = store.read_parts(store.manifest())
    else:
        rows = json.loads(Path(path).read_bytes())
    return check_rows([row for row in rows if is_snow(row)])


def main():
    if "--check" in sys.argv[1:]:
        print(f"Consistent: {consistent()} SnowRecon rows")
        return
    store = shards.store_for(LISTINGS)
    if store is not None:
        listings = shards.read_json(LISTINGS)
        objs = [(None, r) for r in listings]
    else:
        objs = raw_objects(Path(LISTINGS).read_text(encoding="utf-8"))
    previous = [r for _, r in objs if is_snow(r)]
    written = build_rows(load_inputs(previous))
    pending = {r["snowrecon_id"]: r for r in written}
    parts = []
    for raw, obj in objs:
        record = obj
        if is_snow(obj):
            record = pending.pop(obj.get("snowrecon_id"), None)
            if record is None:
                continue
        if store is not None:
            parts.append(record)
        else:
            parts.append(raw if record == obj else shards.row_line(record))
    parts.extend(pending.values() if store is not None else map(shards.row_line, pending.values()))
    # Format the summary before replacing the file. A bad row must not land
    # in listings.json and then fail while being printed.
    summary = []
    for r in written:
        summary.append(
            f"  {str(r.get('r', '—')):>5}  {r['cf']:6}  {r['snowrecon_id']:16}  {r['name']}"
        )
    if store is not None:
        shards.write_json(LISTINGS, parts)
    else:
        Path(LISTINGS).write_text("[" + ",".join(parts) + "]", encoding="utf-8")
    publish_snowline()
    if __package__:
        from .snowrecon_shard import publish_tbar
    else:
        from snowrecon_shard import publish_tbar
    publish_tbar()
    print(
        f"snowrecon: removed {len(previous)}, wrote {len(written)}, total {len(parts)}",
        file=sys.stderr,
    )
    for line in summary:
        print(line, file=sys.stderr)


if __name__ == "__main__":
    main()
