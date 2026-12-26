"""Replace src:snowrecon rows in docs/listings.json from the committed snapshot.

A re-run deletes the previous SnowRecon rows and writes the current snapshot.
Every other listing is copied unchanged (byte for byte in a plain JSON file,
row for row in the docs/shards store), so a refresh cannot reshuffle or
rewrite the rest of the inventory.

    python3 scripts/snowrecon_merge.py
    python3 scripts/clean_listings.py   # snowrecon rows are exempt from the no-price drop

The snapshot (data/snowrecon_winners.json) is the input. Refreshing it from
the private SnowRecon repo is documented in docs/AI_HANDOFF.md.
North-of-44 and multi-parcel cards come from data/snowrecon_decks.json and
are rewritten on every run, with the same checks as the snapshot rows.
"""
import hashlib, json, os, sys

if __package__:
    from . import shards
else:
    import shards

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
CONTEXT = {}
if os.path.isfile(CONTEXT_PATH):
    CONTEXT = json.load(open(CONTEXT_PATH, encoding="utf-8"))
FOREST = {}
if os.path.isfile(FOREST_PATH):
    FOREST = json.load(open(FOREST_PATH, encoding="utf-8"))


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


def row_from(p, url):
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
    ctx = CONTEXT.get(p["id"]) or {}
    for key in ("osm_road_m", "osm_road_class", "ski_name", "ski_km", "ski_drive_km", "ski_drive_min"):
        if ctx.get(key) is not None:
            p[key] = ctx[key]
    for key in ("hoan_pct", "kokuyu_pct", "kokuyu_touch", "kokuyu_above", "kokuyu_above_ha"):
        if (FOREST.get(p["id"]) or {}).get(key) is not None:
            p[key] = FOREST[p["id"]][key]
    for kind in ("near", "far", "region", "slope"):
        rel = f"img/snowrecon/{p['id']}-{kind}.jpg"
        if os.path.isfile(os.path.join(ROOT, "docs", rel)):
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


def winners(doc):
    plots = doc.get("plots") or []
    out, seen = [], set()
    for p in plots:
        if (p.get("status") or "").lower() != "live":
            print(f"skip {p.get('id')}: status {p.get('status')!r}", file=sys.stderr)
            continue
        try:
            score = float(p["score"])
        except (KeyError, TypeError, ValueError):
            print(f"skip {p.get('id')}: no score", file=sys.stderr)
            continue
        # A weaker plot can sit under the usual 70 floor. Shintoku 60-1
        # (W7-02) is the 11 Dec case: rescore 68.3, still marked weaker.
        if score < MIN_SCORE and not p.get("weaker"):
            print(f"skip {p.get('id')}: score {score} < {MIN_SCORE}", file=sys.stderr)
            continue
        if p.get("country") not in ("Japan", "USA") or not p.get("region"):
            print(f"skip {p.get('id')}: missing country/region", file=sys.stderr)
            continue
        url = maps_url(float(p["lat"]), float(p["lon"]), p["id"])
        if url in seen:
            print(f"skip {p.get('id')}: duplicate url", file=sys.stderr)
            continue
        seen.add(url)
        out.append(row_from(p, url))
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
    return (obj.get("rb") or "").startswith("src:snowrecon")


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
    return {pid: dict(region=p["region"], region_floor_m=p["floor_m"], floor_se_m=p["se_m"],
                      floor_verdict=p["verdict"], base_basis=p["base_basis"],
                      **{k: p[k] for k in ("route_m", "basis", "mesh_cm_star", "mesh_se_cm",
                                           "mesh_src", "plot_mesh_cm", "station_id") if k in p})
            for pid, p in evidence["plots"].items()}


def publish_snowline():
    path = os.path.join(ROOT, "data", "snowrecon_snowline.json")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        evidence = json.load(f)
    regions = {name: {k: fit[k] for k in ("n", "r2", "observed_m")}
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


def merge_card(previous, row, source_keys):
    evidence = row.keys() - source_keys
    # The daily cleaner rounds coordinates to five decimal places. Only
    # accept that exact rounding, so an actual relocation still resets ranks.
    source = {k: v for k, v in previous.items() if k not in evidence and k not in DAILY_FIELDS}
    expected = {k: row[k] for k in source_keys - DAILY_FIELDS}
    for key in ("lat", "lon"):
        if key in expected and source.get(key) == round(expected[key], 5):
            expected[key] = source[key]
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


def add_japan_evidence(rows):
    path = os.path.join(ROOT, "data", "snowrecon_resorts.json")
    resorts = json.load(open(path)) if os.path.isfile(path) else {}
    if resorts:
        if __package__:
            from .check_snowrecon_privacy import check_japan
        else:
            from check_snowrecon_privacy import check_japan
        check_japan(FOREST, resorts)
    for row in rows:
        if row["cf"] != "Japan":
            continue
        pid = row["snowrecon_id"]
        forest = FOREST.get(pid) or {}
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


def screen_cards():
    if not os.path.isfile(os.path.join(ROOT, "data/snowrecon_screen.json")):
        return []
    if __package__:
        from .snowrecon_screen import checked_results
    else:
        from snowrecon_screen import checked_results
    pool, results = checked_results()
    cards = []
    for p in pool["plots"]:
        pid = p["id"]
        evidence = results[pid]
        if not evidence["promoted"]:
            continue
        plot = dict(p, country="Japan", region="Hokkaido", name=pid)
        row = row_from(plot, maps_url(p["lat"], p["lon"], pid))
        row.update(deck="hokkaido-screen", screen=True, screen_min=pool["screen_min"],
                   screen_score=p["score"], osm_road_m=evidence["osm_road_m"])
        cards.append(row)
    return cards


def main():
    doc = json.load(open(SNAPSHOT, encoding="utf-8"))
    rows = winners(doc)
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
    if shards.store_for(LISTINGS) is not None:
        # the shard store: rebuild the array text from its rows, one compact object each
        text = "[" + ",".join(shards.row_line(r) for r in shards.read_json(LISTINGS)) + "]"
    else:
        text = open(LISTINGS, encoding="utf-8").read()
    objs = raw_objects(text)
    published = [
        (raw, obj)
        for raw, obj in objs
        if is_snow(obj) and obj.get("deck") in ("north44", "multiparcel", "snowrecon-rankoshi", "snowrecon-furano", "honshu")
    ]
    published_ids = {obj.get("snowrecon_id") for _, obj in published if obj.get("snowrecon_id")}
    decks = load_decks(published_ids)
    if decks is None:
        # No deck file: leave the published deck cards byte for byte.
        preserved = [raw for raw, _ in published]
    else:
        ids = {r.get("snowrecon_id") for r in rows}
        for r in decks:
            if r["snowrecon_id"] in ids:
                sys.exit(f"deck id collides with the snapshot: {r['snowrecon_id']}")
        rows.extend(decks)
        preserved = []

    existing = {r["snowrecon_id"] for r in rows}
    for card in screen_cards():
        if card["snowrecon_id"] in existing:
            sys.exit("screen ID collides with an existing deck")
        rows.append(card)

    # Compare source fields separately from display-only evidence so a new
    # forest or sight-line result never invalidates daily ranks and history.
    source_keys = {r["snowrecon_id"]: set(r) for r in rows}
    add_japan_evidence(rows)
    route_path = os.path.join(ROOT, "docs", "snowrecon_routes.json")
    routes = json.load(open(route_path)) if os.path.isfile(route_path) else {}
    add_road_evidence(rows, CONTEXT, routes)
    kept = [(raw, obj) for raw, obj in objs if not is_snow(obj)]
    removed = len(objs) - len(kept)
    # Keep the daily pipeline's ordering and enrichment when source data
    # is identical. A changed source row must still be rebuilt from scratch.
    pending = {r["snowrecon_id"]: r for r in rows}
    parts = []
    for raw, obj in objs:
        if not is_snow(obj) or raw in preserved:
            parts.append(raw)
            continue
        row = pending.pop(obj.get("snowrecon_id"), None)
        if row is None:
            continue
        record = merge_card(obj, row, source_keys[row["snowrecon_id"]])
        parts.append(raw if record == obj else shards.row_line(record))
    parts.extend(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in pending.values())
    written = rows
    new = "[" + ",".join(parts) + "]"
    # The previous non-snowrecon objects must survive unchanged.
    rebuilt_old = "[" + ",".join(raw for raw, _ in kept) + "]"
    old_only = "[" + ",".join(raw for raw, obj in objs if not is_snow(obj)) + "]"
    if rebuilt_old != old_only:
        sys.exit("internal error: existing listings were not preserved")
    # Format the summary before replacing the file. A bad row must not land
    # in listings.json and then fail while being printed.
    summary = []
    for r in written:
        summary.append(
            f"  {str(r.get('r', '—')):>5}  {r['cf']:6}  {r['snowrecon_id']:16}  {r['name']}"
        )
    if shards.store_for(LISTINGS) is not None:
        shards.write_json(LISTINGS, json.loads(new))
    else:
        open(LISTINGS, "w", encoding="utf-8").write(new)
    publish_snowline()
    if __package__:
        from .snowrecon_shard import publish_tbar
    else:
        from snowrecon_shard import publish_tbar
    publish_tbar()
    extra = len(preserved)
    print(
        f"snowrecon: removed {removed}, wrote {len(written) + extra}, total {len(kept) + len(written) + extra}",
        file=sys.stderr,
    )
    for line in summary:
        print(line, file=sys.stderr)


if __name__ == "__main__":
    main()
