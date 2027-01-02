"""Fail closed on unexpected text, attributes or geometry in the public bundle."""
from collections import Counter
from decimal import Decimal
import json
import math
import os
from pathlib import Path
import re

if __package__:
    from .snowrecon_inputs import BST_LANES, payload, policy
    from .snowrecon_permit_rules import check_permits
    from .snowrecon_shard import encode, read_routes, read_terrain, terrain_files
else:
    from snowrecon_inputs import BST_LANES, payload, policy
    from snowrecon_permit_rules import check_permits
    from snowrecon_shard import encode, read_routes, read_terrain, terrain_files

DOCS = Path(__file__).resolve().parents[1] / "docs"
ID = re.compile(r"[A-Z0-9-]+v?")
METRICS = set("score low high drop intermediate return_m lift storm track capacity".split())
FIELDS = set("snowrecon_id deck deck_rank lat lon m2 area scan scan_drop scan_return scan_lift refill".split())


def require(condition, where):
    if not condition:
        raise ValueError(f"Unexpected public data in {where}")


def coordinates(a, depth):
    if not depth:
        return (len(a) == 2 and all(type(v) in (int, float) for v in a)
                and abs(a[0]) <= 180 and abs(a[1]) <= 90)
    return isinstance(a, list) and a and all(coordinates(v, depth-1) for v in a)


def features(path, data=None, *, allow_empty=False):
    if data is None:
        data = json.loads(path.read_bytes())
    require(set(data) == {"type", "features"} and data["type"] == "FeatureCollection"
            and isinstance(data["features"], list) and (allow_empty or data["features"]), path)
    for ft in data["features"]:
        require(set(ft) == {"type", "properties", "geometry"} and ft["type"] == "Feature", path)
        g = ft["geometry"]
        depth = {"Polygon": 2, "MultiPolygon": 3, "MultiLineString": 2}[g["type"]]
        require(set(g) == {"type", "coordinates"} and coordinates(g["coordinates"], depth), path)
        yield ft["properties"]


DISTANCES = {"fee_m", "edge_m", "shared_m", "wilderness_m", "roadless_m"}
UNITS = {"Boise National Forest", "Payette National Forest", "Humboldt National Forest",
         "Whitman National Forest", "Wallowa National Forest", "Vale Baker Field Office",
         "Wells Field Office", "Four Rivers Field Office", "Tuscarora Field Office"}
TRACKS = {"private-only", "private-base+usfs-sup", "private-base+blocked"}


ROAD_CLASSES = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}


# Reviewed public designation names only. Never accept arbitrary source text.
PARKS = set("上信越高原 中部山岳 八ケ岳中信高原 支笏洞爺 日高山脈襟裳 暑寒別天売焼尻 最上川 狩場茂津多 磐梯朝日 蔵王".split())
RESERVES = set(("アポイ岳 乗鞍 佐武流山 倉ノ山 八島ヶ原 八幡平市矢神岳 北大簾舞 地獄谷 大門 妙高山 小国 志賀高原 "
                "斑尾 新得山 東明 歌登王子 浅間 焼額 白金 碓氷湖 苗場山 蔵王連峰 車山白樺湖 高社山 鷹泊").split())
ZONES = set(("park_protection park_special park_ordinary park_1 park_2 park_3 wildlife wildlife_special "
             "conservation conservation_special").split())


def check_landuse():
    product = "data/snowrecon_landuse.json"
    data = payload(product, json.loads((DOCS.parent / product).read_bytes()))
    require(set(data) == {"sources", "plots"}, product)
    for pid, row in data["plots"].items():
        require(row["status"] in ("blocked", "permit", "notice", "unknown", "none")
                and type(row["dam_point"]) is bool, pid)
        for key, allowed in (("parks", PARKS), ("reserves", RESERVES), ("water_sources", {"OSM", "W09"})):
            require(isinstance(row[key], list) and set(row[key]) <= allowed, pid)
        base = {"status", "parks", "reserves", "water_sources", "dam_point"}
        if "reason" in row:
            require(set(row) == base | {"reason", "point_zones"} and row["reason"] == "no_outline"
                    and row["status"] == "unknown" and isinstance(row["point_zones"], list)
                    and set(row["point_zones"]) <= ZONES, pid)
        else:
            require(set(row) == base | {"water_m2", "water_pct", "water_block", "zones"}
                    and type(row["water_block"]) is bool and isinstance(row["zones"], dict)
                    and row["zones"].keys() <= ZONES and all(type(v) in (float, int) and math.isfinite(v)
                    and v >= 0 for v in [row["water_m2"], row["water_pct"], *row["zones"].values()]), pid)
    return data["plots"]


def check_batch_snapshot(cards, fields, digest, label):
    """Hourly fields are allowed only as a complete reviewed snapshot or entirely absent."""
    import hashlib

    snapshot = {}
    for card in cards:
        if card.get("deck") == "hokkaido-batch" and fields.intersection(card):
            pid = card["snowrecon_id"]
            require(pid not in snapshot, "duplicate " + label)
            snapshot[pid] = {k: card[k] for k in fields.intersection(card)}
    if snapshot:
        require(hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest() == digest, label)
    return snapshot


def check_batch_distances(cards):
    """Reviewed global_distances snapshot from main 4a283f76."""
    return check_batch_snapshot(cards, {"ski_km", "ski_r", "ski_lifts", "coast_km"},
                                "599b42ccd1e792e7a7fbc53d30a938e2f1b4b635599276723925880faa88c386",
                                "batch distances")


def check_batch_views(cards):
    """Reviewed view-land measurements on 11 HB cards from main 87905170."""
    fields = {"view_deg", "elev_m", "view_near_km", "relief_m", "view_v", "pano_deg", "view_score", "prom_m"}
    return check_batch_snapshot(cards, fields,
                                "acdbb4589a02b75a6ada79e6afd9ade4e8bef83bb0657dae05ba5dc4261481d6",
                                "batch views")


def checked_hb_history(card):
    """Accept only the empty listing-history snapshot added on main 46558f93."""
    snapshot = {"first_seen": "2026-12-28", "days_on_market": 0, "price_drops": [], "total_drop_pct": 0}
    if snapshot.keys().isdisjoint(card):
        return card
    require(all(type(card.get(k)) is type(v) and card[k] == v for k, v in snapshot.items()),
            "batch listing history")
    return {k: v for k, v in card.items() if k not in snapshot}


def check_card_roads():
    if __package__:
        from .shards import Store
    else:
        from shards import Store
    store = Store(DOCS)
    with store.locked():
        cards = store.read_parts(store.manifest(), want={"Japan", "USA"})
    landuse = check_landuse()
    permits = check_permits(json.loads((DOCS.parent / "data/snowrecon_permits.json").read_bytes()))
    if __package__:
        from .snowrecon_merge import batch_cards as cards_for_batch
    else:
        from snowrecon_merge import batch_cards as cards_for_batch
    batch_cards = list(cards_for_batch(json.loads((DOCS.parent/"data/snowrecon_batch.json").read_bytes())))
    distances = check_batch_distances(cards)
    views = check_batch_views(cards)
    # Main 87793748 advanced the empty histories by one day. Only accept
    # this variant as the complete reviewed set of 18 cards.
    day_one = {}
    if any(c.get("deck") == "hokkaido-batch" and c.get("days_on_market") == 1 for c in cards):
        day_one = check_batch_snapshot(
            cards, {"first_seen", "days_on_market", "price_drops", "total_drop_pct"},
            '747020a8ea6170f091c8483bc405f64e77e8303c2278b89bfba305efdde478fb', "batch listing history")
    for card in cards:
        if card.get("deck") == "hokkaido-batch":
            pid = card["snowrecon_id"]
            if pid in day_one:
                card = {k: v for k, v in card.items() if k not in day_one[pid]}
            else:
                card = checked_hb_history(card)
            approved = distances.get(pid, {}).keys() | views.get(pid, {}).keys()
            card = {k: v for k, v in card.items() if k not in approved}
            # The hourly ranking refresh assigns the default pair to unscored HB cards.
            require(card in batch_cards or any(card == dict(r, rank_score=0, rank_tier="weak")
                                                for r in batch_cards), "batch shard")
            continue
        if card.get("snowrecon_id") and card.get("cf") == "Japan":
            require(card.get("jp_landuse") == landuse[card["snowrecon_id"]], "Japan land use")
            require(card.get("permit_profile") == permits[card["snowrecon_id"]], "Japan permits")
        elif "permit_profile" in card:
            raise ValueError("Unexpected permits outside Japan cards")
        elif "jp_landuse" in card:
            raise ValueError("Unexpected land use outside Japan cards")
        if not card.get("snowrecon_id") or "road_basis" not in card:
            continue
        kind = card.get("osm_road_class")
        basis = card["road_basis"]
        require(basis in ("context", "routes_osm") and
                (kind in ROAD_CLASSES or (kind == "track" and basis == "context")) and
                type(card.get("osm_road_m")) is int and card["osm_road_m"] >= 0, "card road")


def check_routes(rows, plots):
    require(set(rows) == set(plots), "route coverage")
    for entry in rows.values():
        require(isinstance(entry, dict) and set(entry) == {"cat", "tracked", "road"}, "route fields")
        road = entry["road"]
        if isinstance(road, dict) and road.get("basis") == "gsi_rdcl":
            require(set(road) == set("point distance_m basis road_src rdCtg rnkWidth state tile sha256".split())
                    and road["road_src"] == "gsi_rdcl" and road["rdCtg"] in {"市町村道", "国道", "都道府県道"}
                    and road["state"] in {"通常部", "橋・高架", "トンネル"}
                    and re.fullmatch(r"[0-9.m未満以上-]+", road["rnkWidth"])
                    and re.fullmatch(r"16/\d+/\d+", road["tile"]) and re.fullmatch("[a-f0-9]{64}", road["sha256"])
                    and 0 <= road["distance_m"] <= 1000 and coordinates(road["point"], 0), "GSI road")
        elif road != {"reason": "no_eligible_road"}:
            require(isinstance(road, dict) and set(road) == {"point", "road_class", "distance_m", "basis"}
                    and road["basis"] in ("context", "routes_osm")
                    and road["road_class"] in ROAD_CLASSES
                    and type(road["distance_m"]) is int and road["distance_m"] >= 0
                    and isinstance(road["point"], list) and coordinates(road["point"], 0), "road")
        for vehicle, limit in (("cat", 25), ("tracked", 15)):
            route = entry[vehicle]
            if route is None:
                continue
            require(type(route["feasible"]) is bool, "route feasibility")
            if not route["feasible"]:
                require(set(route) == {"feasible"}, "blocked route")
                continue
            distance = vehicle + "_route_km"
            require(set(route) == {"feasible", distance, "max_grade", "round_trip_m_per_km", "path"},
                    "route fields")
            for key in (distance, "max_grade", "round_trip_m_per_km"):
                value = route[key]
                if key == "round_trip_m_per_km" and route[distance] == 0 and value is None:
                    continue
                require(type(value) in (float, int) and math.isfinite(value) and value >= 0, key)
            require(route["max_grade"] <= limit and coordinates(route["path"], 1), "route geometry")


def check_public(data):
    data = payload("data/snowrecon_publicland.json", data)
    require(set(data) == {"version", "sha256", "plots"} and data["version"] == "4.0", "PAD-US")
    require(set(data["sha256"]) <= {"OR", "ID", "NV"} and all(
        re.fullmatch("[a-f0-9]{64}", v) for v in data["sha256"].values()), "PAD-US hashes")
    for pid, entry in data["plots"].items():
        require(re.fullmatch(r"(ORID|RUBY)-[0-9]{3}", pid), "PAD-US ID")
        if entry is None:
            continue
        require(set(entry) == DISTANCES | {"track", "agency", "unit"}, "PAD-US fields")
        require(entry["track"] in TRACKS and entry["agency"] in {None, "BLM", "USFS"}
                and entry["unit"] in UNITS | {None}, "PAD-US text")
        for key in DISTANCES:
            n = entry[key]
            require(n is None or type(n) in (float, int) and math.isfinite(n) and n >= 0, key)


def check_inventory(rows):
    counts = Counter(x["deck"] for x in rows)
    # December 23 selected 40 Oregon/Idaho plots and all 18 Ruby passes.
    # Additional Ruby passes are retained, never used to fill the other deck.
    require(set(counts) == {"orid", "ruby"} and counts["orid"] == 40
            and counts["ruby"] >= 18, "deck sizes")
    require(len({x["snowrecon_id"] for x in rows}) == len(rows), "duplicate western IDs")
    areas = Counter(x["area"] for x in rows)
    require(set(areas) == {"McCall", "Baker / Elkhorns", "Wallowas", "Ruby Mountains"}
            and min(areas.values()) >= 3, "coverage")
    for row in rows:
        require((row["area"] == "Ruby Mountains") == (row["deck"] == "ruby"), "deck area")
        require(row["deck_rank"] > 0 and row["snowrecon_id"] ==
                f'{row["deck"].upper()}-{row["deck_rank"]:03}', "western ID")


def check_tbar(plots):
    source = "data/snowrecon_tbar.json"
    rows = payload(source, json.loads((DOCS.parent/source).read_bytes()))
    public = "docs/snowrecon_tbar.json"
    require(rows == payload(public, json.loads((DOCS.parent/public).read_bytes()))
            and rows.keys() == plots.keys(), "T-bar coverage")
    numbers = set("tbar_len_m tbar_gain_m tbar_avg_deg tbar_max_deg tbar_cross_deg tbar_access_m".split())
    flags = {"tbar_ok", "tbar_model", "tbar_agree"}
    folder = DOCS/"snowrecon_tbar"
    expected = set()
    for pid, row in rows.items():
        require(set(row) == numbers | flags | {"dem", "tbar_reason"}, pid)
        require(all(row[k] is None or type(row[k]) is bool for k in flags), pid)
        ok, model = row["tbar_ok"], row["tbar_model"]
        require(row["tbar_agree"] is (None if ok is None or model is None else ok == model), pid)
        require(row["tbar_reason"] == ("DEM unavailable" if ok is None else None), pid)
        if not ok:
            require(row["dem"] is None and all(row[k] is None for k in numbers), pid)
            continue
        require(row["dem"] in {"Terrarium", "DEM5A", "DEM10B", "DEM5A+DEM10B"}, pid)
        require(all((k == "tbar_access_m" and row[k] is None) or
                    (type(row[k]) in (int, float) and math.isfinite(row[k]) and row[k] >= 0)
                    for k in numbers), pid)
        file = folder/(pid+".geojson")
        expected.add(file)
        ft = json.loads(file.read_bytes())
        require(set(ft) == {"type", "properties", "geometry"} and ft["type"] == "Feature"
                and ft["properties"] == {"id": pid, "kind": "tbar"}, file)
        g = ft["geometry"]
        require(set(g) == {"type", "coordinates"} and g["type"] == "LineString"
                and len(g["coordinates"]) == 2 and all(isinstance(p, list) and len(p) == 3
                and coordinates(p[:2], 0) and type(p[2]) in (int, float) and -500 < p[2] < 9000
                for p in g["coordinates"]), file)
    require(set(folder.iterdir()) == expected, "T-bar shards")
    return rows


def check_terrain(plots):
    raw = (DOCS / "snowrecon_terrain.json").read_bytes()
    rows = payload("docs/snowrecon_terrain.json", json.loads(raw))
    files = terrain_files(DOCS, plots)
    tbar = check_tbar(plots)
    for pid, row in rows.items():
        if row is not None:
            require(row.pop("has_tbar") is (tbar[pid]["tbar_ok"] is True), pid)
            del row["has_lines"]
    raw_source = (DOCS.parent / "data/snowrecon_terrain.json").read_bytes()
    source = json.loads(raw_source)
    payload("data/snowrecon_terrain.json", source)
    if "_inputs" in source:
        rows_with_inputs = {"_inputs": source["_inputs"], **rows}
    else:
        rows_with_inputs = rows
    require(encode(rows_with_inputs) == raw_source, "terrain snapshot")
    require(rows.keys() == plots.keys(), "terrain coverage")
    bands = {"pct_15_25", "pct_25_35", "pct_35p"}
    lengths = {"steep_max_run_m", "return_15_25_m", "relief_m"}
    for pid, row in rows.items():
        if row is None:
            continue
        require(set(row) == bands | lengths | {"dem", "steep_sustained", "base_m", "top_m", "base_pt"}, pid)
        require(type(row["base_m"]) is int and type(row["top_m"]) is int, pid)
        require(isinstance(row["base_pt"], list) and coordinates(row["base_pt"], 0)
                and all(round(v, 5) == v for v in row["base_pt"]), pid)
        require(row["dem"] in {"Terrarium", "DEM5A", "DEM10B", "DEM5A+DEM10B"}, pid)
        require(all(type(row[k]) in (int, float) and 0 <= row[k] <= 100 for k in bands), pid)
        require(all(type(row[k]) is int and row[k] >= 0 for k in lengths), pid)
        require(row["steep_sustained"] is (row["steep_max_run_m"] >= 100)
                and row["return_15_25_m"] <= row["relief_m"], pid)
    seen = set()
    for file in files:
        for props in features(file, read_terrain(file)):
            require(set(props) == {"id", "class"} and props["id"] == file.stem, "terrain properties")
            pid, kind = props["id"], props["class"]
            require(rows.get(pid) and kind in {"steep", "return"} and (pid, kind) not in seen, pid)
            seen.add((pid, kind))
    for pid, row in rows.items():
        if row:
            require(((pid, "steep") in seen) == row["steep_sustained"], pid)
            require(not row["return_15_25_m"] or (pid, "return") in seen, pid)


def check_japan(forest, resorts):
    forest = payload("data/snowrecon_forest.json", forest)
    resorts = payload("data/snowrecon_resorts.json", resorts)
    from datetime import date
    anchors = {"niseko": ("relation", 14756845), "furano": ("way", 598421263),
               "rusutsu": ("way", 1081650975), "yotei": ("node", 204683948)}
    sources = resorts.get("_sources", {})
    require(sources.keys() == anchors.keys(), "OSM anchors")
    for key, (kind, ref) in anchors.items():
        src = sources[key]
        require(src == dict(type=kind, id=ref, date=date.fromisoformat(src["date"]).isoformat()), "OSM source")
    honshu = {pid for pid in forest if re.fullmatch(r"HON-\d{3}", pid)}
    require(forest.keys() - honshu == resorts.keys() - {"_sources"}, "Japan coverage")

    def number(v):
        return type(v) in (int, float) and math.isfinite(v)

    a13 = set("hoan_pct kokuyu_pct kokuyu_touch kokuyu_above kokuyu_above_ha".split())
    # Exact public N03 names for this inventory, never arbitrary address text.
    towns = (
        "むかわ町 ニセコ町 上富良野町 上砂川町 下川町 中富良野町 京極町 仁木町 伊達市 "
        "倶知安町 共和町 南富良野町 名寄市 喜茂別町 増毛町 士別市 壮瞥町 夕張市 "
        "奈井江町 富良野市 寿都町 岩見沢市 島牧村 幌加内町 斜里町 新ひだか町 新得町 "
        "札幌市 枝幸町 栗山町 様似町 歌志内市 沼田町 洞爺湖町 浜頓別町 浦河町 "
        "深川市 清水町 滝上町 滝川市 留寿都村 真狩村 石狩市 積丹町 紋別市 "
        "美唄市 美瑛町 芦別市 蘭越町 豊浦町 赤平市 黒松内町 "
    ).split()
    gate = set("doyu_basis doyu_muni doyu_pct doyu_touch doyu_src doyu_shift base_clear skithru skithru_ha skithru_edge_m".split())
    for pid, f in forest.items():
        require(ID.fullmatch(pid), "Japan plot ID")
        require(a13 <= f.keys(), "A13 fields")
        for k in a13:
            require(type(f[k]) is (bool if k in ("kokuyu_touch", "kokuyu_above") else int), k)
        if pid in honshu:
            require(set(f) == a13 | {"base_clear", "skithru"}, "Honshu forest fields")
            require((f["base_clear"] is False or f["base_clear"] == "unverified")
                    and f["skithru"] == "unverified", "Honshu forest status")
            continue
        r = resorts[pid]
        blocked = f.get("base_clear") is False
        fields = a13 if r is None else a13 | gate
        if blocked:
            require(f.get("block_basis") in ("kokuyu", "hoan", "kokuyu+hoan", "doyu"), "forest block basis")
            fields = fields | {"block_basis"}
        require(set(f) == fields, "forest fields")
        if r is None:
            continue
        label, src = f["doyu_muni"], f["doyu_src"]
        require(label is None or isinstance(label, str) and
                all(name in towns for name in label.split(" / ")), "municipality")
        if f["doyu_basis"] == "municipality-absent":
            require(label in towns and src == "code-table:ad163632" and f["doyu_shift"] is None
                    and f["doyu_pct"] == 0 and f["doyu_touch"] is False, "municipal absence")
        elif f["doyu_basis"] == "outside-a13-forest":
            require(label in towns and src == "A13-15 L07/08/09 + 30 m" and f["doyu_pct"] == 0
                    and f["doyu_touch"] is False and f["doyu_shift"] is None
                    and f["skithru"] == "unverified", "A13 forest")
        elif f["doyu_basis"] == "polygon":
            require(isinstance(src, str) and re.fullmatch(r"(?:DOP|199(?:12|13|16|18|19|21)00)/2021", src), "district")
        else:
            require(f["doyu_basis"] == "unverified" and src is None and f["doyu_pct"] is None
                    and f["doyu_touch"] is None and f["doyu_shift"] is None, "unknown coverage")
        require(f["doyu_shift"] in (None, "helmert", "TKY2JGD"), "datum")
        require(f["doyu_touch"] is None or type(f["doyu_touch"]) is bool, "touch")
        for k in ("doyu_pct", "skithru_ha", "skithru_edge_m"):
            require(f[k] is None or number(f[k]) and f[k] >= 0, k)
        for k in ("base_clear", "skithru"):
            require(f[k] == "unverified" or type(f[k]) is bool, k)
            if f["doyu_src"] is None or f["doyu_pct"] is None:
                require(f[k] == "unverified" or (k == "base_clear" and blocked), "unverified forest")
        require(set(r) == {"resort", "resort_km", "resort_drive_km", "view_targets", "view_clear_m", "dem"}, "resort fields")
        require(r["resort"] in anchors.keys() - {"yotei"} and number(r["resort_km"]), "resort")
        require(r["resort_drive_km"] is None or number(r["resort_drive_km"]), "drive")
        require(r["dem"] in (None, ["DEM5A"], ["DEM10B"], ["DEM10B", "DEM5A"]), "DEM")
        margins = r["view_clear_m"]
        require(set(margins) in ({r["resort"]}, {r["resort"], "yotei"}), "targets")
        require(all(v is None or number(v) for v in margins.values()), "margins")
        views = r["view_targets"]
        require(views is None or type(views) is list and set(views) <= margins.keys(), "views")


def check_resort_parcels(data):
    """Only reviewed public locality names, numeric lot labels and known metadata."""
    import hashlib
    labels = set()
    def inspect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                labels.add(key)
                if key == "地番":
                    require(isinstance(item, str) and re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", item),
                            "Honshu parcel number")
                elif key == "dem_digest":
                    require(isinstance(item, str) and re.fullmatch(r"[0-9a-f]{64}", item), "Honshu DEM digest")
                else:
                    inspect(item)
        elif isinstance(value, list):
            for item in value:
                inspect(item)
        elif isinstance(value, str):
            labels.add(value)
        else:
            require(value is None or type(value) in (bool, int, float), "Honshu scalar")
    inspect(data)
    digest = hashlib.sha256(json.dumps(sorted(labels)).encode()).hexdigest()
    require(digest == "435a05f229df52e69443cad001120850f2977ea998c9a3ffa08e2e0a26e47d55",
            "Honshu resort field or text changed, review public labels")
    print("Checked Honshu resort metadata and", sum(len(r["lots"]) for r in data["sites"]), "parcel labels.")


def check_honshu(plots):
    ids = {pid for pid, deck in plots.items() if deck == "honshu"}
    data = DOCS.parent / "data"
    cards = payload("data/snowrecon_decks.json", json.loads((data / "snowrecon_decks.json").read_bytes()))["cards"]
    forest = json.loads((data / "snowrecon_forest.json").read_bytes())
    roads = json.loads((data / "snowrecon_context.json").read_bytes())
    payload("data/snowrecon_context.json", roads)
    rows = [r for r in cards if r["deck"] == "honshu"]
    require(ids == {pid for pid in forest if pid.startswith("HON-")}, "Honshu forest coverage")
    require(len(ids) == len(rows) and ids == {r["snowrecon_id"] for r in rows}, "Honshu cards")
    require({p.name for p in (DOCS / "snowrecon_lifts").iterdir()} ==
            {pid+".geojson" for pid in ids}, "Honshu lifts")
    fields = set("snowrecon_id deck deck_rank cf rg tp rb a u t lift osm_road_m jp_base jp_skithru desc "
                 "lat lon osm_ids name top_m base_m morioka_km amedas_id amedas_max_cm".split())
    used = set()
    for r in rows:
        pid = r["snowrecon_id"]
        require(set(r) == fields and re.fullmatch(r"HON-\d{3}", pid), pid)
        require(r["a"] == pid and r["cf"] == "Japan" and r["rg"] == "Honshu" and
                r["tp"] == "land" and r["rb"] == "src:snowrecon" and
                r["t"] in ("MOJ assembly", "OSM footprint, not a parcel"), pid)
        require(r["u"] == f"https://www.google.com/maps?q={r['lat']:.5f},{r['lon']:.5f}#{pid}", pid)
        require(r["name"] is None or re.fullmatch(r"[一-龥ぁ-んァ-ヶー０-９0-9Ａ-ＺA-Za-z ・]{1,64}", r["name"]), pid)
        require(not re.search(r"owner|chiban|地番|所在|所有|登記|地目", json.dumps(r, ensure_ascii=False), re.I), pid)
        require(re.fullmatch(r"\d+ disused lifts · footprint high \d+ m · planner floor \d+ m · "
                             r"AMeDAS [一-龥ぁ-んァ-ヶー]+ · A13 国有林 \d+% · 保安林 \d+%", r["desc"]), pid)
        require(re.fullmatch(r"\d{5}", r["amedas_id"]) and type(r["lift"]) is bool, pid)
        for key in ("deck_rank", "lat", "lon", "base_m", "top_m", "morioka_km", "amedas_max_cm", "osm_road_m"):
            n = r[key]
            require((key in ("amedas_max_cm", "osm_road_m") and n is None) or
                    (type(n) in (int, float) and math.isfinite(n) and n >= 0), pid)
        require(r["lat"] <= 41.4 and r["osm_ids"] and all(type(k) is int and k > 0 for k in r["osm_ids"])
                and sorted(set(r["osm_ids"])) == r["osm_ids"] and used.isdisjoint(r["osm_ids"]), pid)
        used.update(r["osm_ids"])
        road = roads[pid]
        require(set(road) == {"osm_road_m", "osm_road_class", "road", "lot_pt", "road_pt"}
                and road["osm_road_m"] == r["osm_road_m"] and
                road["osm_road_class"] in {"motorway", "trunk", "primary", "secondary", "tertiary",
                                           "unclassified", "residential"}
                and coordinates(road["road"], 2) and coordinates(road["road_pt"], 0)
                and coordinates(road["lot_pt"], 0), pid)
        require(r["jp_base"] == forest[pid]["base_clear"] and
                (r["jp_base"] is False or r["jp_base"] == "unverified") and
                r["jp_skithru"] == forest[pid]["skithru"] == "unverified", pid)
        for props in features(DOCS / f"snowrecon_lifts/{pid}.geojson"):
            require(props == {"id": pid}, pid)


def check_floor_reference():
    path = "docs/snowrecon_floor_check.json"
    public = payload(path, json.loads((DOCS.parent / path).read_bytes()))
    audit = json.loads((DOCS.parent / "data/snowrecon_floor_check.json").read_bytes())["regions"]
    names = json.loads((DOCS / "snowrecon_snowline.json").read_bytes())["regions"]
    require(set(public) == {"regions"} and public["regions"].keys() == names.keys(), path)
    keys = {"count", "pass", "fail", "floor_suspect", "lowest_pass_m", "radius_km", "reference_only"}
    for name, row in public["regions"].items():
        require(row == {k: audit[name][k] for k in keys}, path)
        require(all(type(row[k]) is int for k in ("count", "pass", "fail", "radius_km"))
                and all(type(row[k]) is bool for k in ("floor_suspect", "reference_only"))
                and (row["lowest_pass_m"] is None or type(row["lowest_pass_m"]) in (int, float)), path)


def check_snowline():
    if __package__:
        from . import snowrecon_snowline as model
        from .snowrecon_merge import snowline_rows
    else:
        import snowrecon_snowline as model
        from snowrecon_merge import snowline_rows
    data = json.loads((DOCS.parent / "data/snowrecon_snowline.json").read_bytes())
    public = json.loads((DOCS / "snowrecon_snowline.json").read_bytes())
    data = payload("data/snowrecon_snowline.json", data)
    public = payload("docs/snowrecon_snowline.json", public)
    require(set(data) == {"regions", "regions_g02_22", "plots", "calibration"}, "snow-line keys")
    expected = model.plots()
    require(set(data["regions"]) == {r["region"] for r in expected.values() if r["region"]},
            "snow-line regions")
    mesh = model.mesh()
    screen = json.loads((DOCS.parent / "data/snowrecon_screen_pool.json").read_bytes())
    require(set(mesh) == {"sha256", "cm", "screen", "stations", "within_15km"}
            and set(mesh["within_15km"]) <= set(expected) | set(mesh["screen"])
            and all(isinstance(ids, list) and ids == sorted(set(ids)) and set(ids) <= set(mesh["stations"])
                    for ids in mesh["within_15km"].values())
            and set(mesh["screen"]) <= {p["id"] for p in screen["plots"]}
            and all(re.fullmatch(r"[0-9]{5}", k) for k in mesh["stations"])
            and all(re.fullmatch(r"[0-9]{4}", k) and re.fullmatch(r"[a-f0-9]{64}", h)
                    for k, h in mesh["sha256"].items())
            and all(re.fullmatch(r"[0-9]{4}[0-7]{2}[0-9]{2}", k) and k[:4] in mesh["sha256"]
                    and type(v) is int and 0 <= v < 1000 for k, v in mesh["cm"].items())
            and all(re.fullmatch(r"[0-9]{4}[0-7]{2}[0-9]{2}", code) for group in ("screen", "stations")
                    for code in mesh[group].values()), "mesh evidence")
    groups = {}
    for name, region in data["regions"].items():
        stations = region.get("local_stations", region["stations"])
        require(len({s["id"] for s in stations}) == len(stations), "duplicate station")
        for s in stations:
            fields = {"id", "elev_m", "years", "snow_days", "max_cm"}
            if name in model.MESH_REGIONS:
                fields.update(("mesh_code", "mesh_max_cm"))
                require(s["mesh_code"] == mesh["stations"][s["id"]]
                        and s["mesh_max_cm"] == mesh["cm"].get(s["mesh_code"]), "station mesh")
            if model.regional_us(name):
                require(re.fullmatch(r"[0-9]+:[A-Z]{2}:SNTL", s["id"]), "AWDB network")
                if "ghcn_id" in s:
                    fields.add("ghcn_id")
                    require(re.fullmatch(r"USS[A-Za-z0-9]{8}", s["ghcn_id"]), "SNOTEL crosswalk")
            require(set(s) == fields, "station fields")
            years = s["years"]
            if re.fullmatch(r"[0-9]{5}", s["id"]):
                require(re.fullmatch(r"[0-9]{4}-[0-9]{4}", years), "normal period")
            else:
                require(re.fullmatch(r"USS[A-Za-z0-9]{8}|[0-9]+:[A-Z]{2}:SNTL", s["id"])
                        and len(years) == model.SEASONS and all(type(y) is int and 1900 <= y <= model.END
                                                              for y in years), "SNOTEL series")
            for key in ("elev_m", "snow_days", "max_cm"):
                value = s[key]
                require((value is None and key == "max_cm") or
                        (type(value) in (float, int) and math.isfinite(value)), key)
        groups[name] = stations
    fits, target = model.region_fits(groups)
    local_path = "data/snowrecon_local.json"
    local = payload(local_path, json.loads((DOCS.parent / local_path).read_bytes()))
    codes = {code for row in expected.values() if row.get("mesh_code")
             for code, _ in model.neighborhood(row["mesh_code"])}
    terrain = json.loads((DOCS.parent / "data/snowrecon_terrain.json").read_bytes())
    require(set(local) == {"cells", "pods"} and local["cells"].keys() <= codes
            and set(local["pods"]) == {k for k, t in terrain.items() if (t or {}).get("return_15_25_m")},
            "local snow-line inventory")
    for depth, height in local["cells"].values():
        require(type(depth) is int and 0 <= depth < 1000 and type(height) in (int, float)
                and -500 <= height <= 9000, "local G02 sample")
    for pid, (base, top) in local["pods"].items():
        t = terrain[pid]
        require(all(type(x) in (float, int) for x in (base, top))
                and t["base_m"]-1 <= base <= top <= t["top_m"]+1
                and abs(top-base-t["return_15_25_m"]) <= .51, "return pod")
    results = model.plot_results(expected, fits, lambda pid, point: data["plots"][pid].get("route_m"))
    model.enrich(expected, fits, results)
    require(data["regions"] == fits, "snow-line fits")
    require(set(data["regions_g02_22"]) == model.MESH_REGIONS, "comparison regions")
    from snowrecon_inputs import FLOOR_CURRENCY, cached_payload
    pairs = cached_payload(FLOOR_CURRENCY)["regions"]
    for name, fit in data["regions_g02_22"].items():
        old = fits[name]["stations"]
        require(len(old) == len(fit["stations"]) and all(
            s == dict(base, mesh_max_cm=s["mesh_max_cm"]) and type(s["mesh_max_cm"]) is int
            and 0 <= s["mesh_max_cm"] < 1000 for s, base in zip(fit["stations"], old)),
            "comparison station fields")
        expected_fit = model.fit_mesh(fit["stations"], target, source="G02-22")
        operator = pairs[name]["G02-22"]["floor_v2"]
        require(fit == dict(expected_fit, floor_v2=operator), "comparison fit")
    require(data["calibration"] in [dict(D_star=target, anchor="score.cfg floor_m ID 1700", snotel=src)
                                    for src in ("ghcn", "awdb")], "calibration")
    require(data["plots"] == results, "snow-line verdicts")
    summary = {name: {k: fit[k] for k in ("n", "r2", "observed_m", "floor_v2")} for name, fit in fits.items()}
    require(public == dict(regions=summary, rows=snowline_rows(data)), "published snow lines")


def check_doyu(data_dir):
    if __package__:
        from .snowrecon_doyu_watch import ZONES, url
        from .snowrecon_inputs import DOYU_POLYGONS, OUTLINES, PLOTS, WINNERS, stamp
    else:
        from snowrecon_doyu_watch import ZONES, url
        from snowrecon_inputs import DOYU_POLYGONS, OUTLINES, PLOTS, WINNERS, stamp
    path = data_dir / "snowrecon_doyu_watch.json"
    watch = json.loads(path.read_bytes())
    require((data_dir.parent / "docs" / path.name).read_bytes() == path.read_bytes(), "DOP mirror")
    require(set(watch) == {"checked_at", "dns_ok", "http", "maintenance_notice"}
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", watch["checked_at"])
            and type(watch["dns_ok"]) is type(watch["maintenance_notice"]) is bool
            and watch["http"].keys() == ZONES.keys()
            and all(type(v) is int and (v == 0 or 100 <= v <= 599)
                    for v in watch["http"].values()), "DOP watcher")
    path = data_dir.parent / DOYU_POLYGONS
    if not path.exists():
        return
    require(path.stat().st_size <= 2_000_000, path)
    data = json.loads(path.read_bytes())
    require(set(data) == {"type", "features", "shift", "inputs"}
            and data["type"] == "FeatureCollection" and data["shift"] in ("TKY2JGD", "helmert")
            and data["inputs"] == stamp((WINNERS, OUTLINES, PLOTS, "data/snowrecon_screen_pool.json"),
                                        data_dir.parent), path)
    codes = []
    for ft in data["features"]:
        require(set(ft) == {"type", "geometry", "properties"} and ft["type"] == "Feature", path)
        p, g = ft["properties"], ft["geometry"]
        require(set(p) == {"kanriku_code", "vintage", "source_url", "sha256"}
                and p["kanriku_code"] in ZONES and p["vintage"] == "R3"
                and p["source_url"] == url(p["kanriku_code"])
                and re.fullmatch("[a-f0-9]{64}", p["sha256"]), path)
        codes.append(p["kanriku_code"])
        if g is not None:
            require(set(g) == {"type", "coordinates"} and g["type"] in ("Polygon", "MultiPolygon")
                    and coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3), path)
    require(sorted(codes) == sorted(ZONES), path)


def check_belt():
    import hashlib
    product = "data/snowrecon_resort_belt.json"
    data = payload(product, json.loads((DOCS.parent / product).read_bytes()))
    require(set(data) == {"anchors", "excluded", "funnel", "plots", "parcel_first"}, product)
    pf = data["parcel_first"]
    require(set(pf) == {"eligible", "tiles", "funnel"} and set(pf["funnel"]) == set(data["funnel"])
            and type(pf["tiles"]) is int and type(pf["eligible"]) is int
            and 0 <= pf["tiles"] <= min(400, pf["eligible"]), "parcel-first budget")
    stages = "parcels clear islands relief terrain snow road gate published".split()
    for name, counts in pf["funnel"].items():
        require(set(counts) == {"eligible", "tiles", *stages}
                and all(type(v) is int and v >= 0 for v in counts.values())
                and counts["tiles"] <= min(pf["tiles"], counts["eligible"])
                and all(counts[a] >= counts[b] for a,b in zip(stages, stages[1:]))
                and counts["published"] == sum(p.get("origin") == "parcel_first" and p["town"] == name
                                           for p in data["plots"].values()), "parcel-first counts")
    # Pin the two public N03 name lists, never accept arbitrary location strings.
    names = json.dumps([sorted(data["funnel"]), data["excluded"]]).encode()
    require(hashlib.sha256(names).hexdigest() ==
            "15ea6e6f2907df5cc7f575add1bb87bfd75bdbd1cbd469ffa8d5e53b949d1f4a", "belt towns")
    require(data["anchors"] == dict(niseko=14756845, rusutsu=1081650975, furano=598421263,
                                    kiroro=1081650641, yotei=204683948), "belt anchors")
    reasons = {"ok", "no_tiles", "partial", "gap", "window_truncated"}
    for counts in data["funnel"].values():
        require(set(counts) == set("searched pods snow road fude clear published".split()) | reasons
                and all(type(v) is int and v >= 0 for v in counts.values())
                and counts["fude"] == counts["ok"]
                and counts["road"] == sum(counts[k] for k in reasons), "belt counts")
    folder = DOCS / "snowrecon_belt"
    require({f.name for f in folder.iterdir()} == {pid+".json" for pid in data["plots"]}, "belt shards")
    for pid, p in data["plots"].items():
        assembly = p.get("origin") == "parcel_first"
        extra = {"origin", "parcel_count", "doyu_basis", "skithru"} if assembly else set()
        if assembly:
            require(p["marker"] is False and p["resolution"] == {"reason": "ok"}
                    and type(p["parcel_count"]) is int and p["parcel_count"] > 0
                    and p["doyu_basis"] == "municipality-absent" and type(p["skithru"]) is bool, pid)
        require(re.fullmatch(r"RB-\d{3}", pid) and set(p) == set((
            "run drop base_m top_m town region mesh_code plot_mesh_cm mesh_cm_star mesh_se_cm marker resolution parcel_clear "
            "road area_m2 base_clear resort resort_km view_targets view_clear_m terrain lift routes overlay_sha256"
        ).split()) | extra, "belt fields")
        result = p["resolution"]
        require(result["reason"] in reasons and type(p["marker"]) is bool
                and (type(p["parcel_clear"]) is bool if result["reason"] == "ok" else p["parcel_clear"] is None)
                and (p["marker"] or p["parcel_clear"] is True), pid)
        if "gap_m" in result:
            require(set(result) == {"reason", "gap_m", "gap_basis"}
                    and type(result["gap_m"]) in (float, int) and math.isfinite(result["gap_m"])
                    and result["gap_m"] >= 0 and isinstance(result["gap_basis"], list)
                    and set(result["gap_basis"]) <= {"road", "waterway", "short", "unexplained"}, pid)
        else:
            require(set(result) == {"reason"} and (assembly or result["reason"] not in {"ok", "gap"}), pid)
        require(p["base_clear"] is True and p["town"] in data["funnel"]
                and p["region"] in ("Shiribeshi", "Kamikawa") and re.fullmatch(r"\d{8}", p["mesh_code"])
                and coordinates(p["run"], 1) and p["resort"] in data["anchors"].keys() - {"yotei"}
                and set(p["view_clear_m"]) <= {p["resort"], "yotei"}
                and (p["view_targets"] is None or isinstance(p["view_targets"], list))
                and set(p["view_targets"] or []) <= p["view_clear_m"].keys(), pid)
        def numeric(values):
            return all(type(v) in (int, float) and math.isfinite(v) for v in values)
        require(numeric(p[k] for k in "drop base_m top_m plot_mesh_cm mesh_cm_star mesh_se_cm area_m2 resort_km".split())
                and numeric(v for v in p["view_clear_m"].values() if v is not None), pid)
        for k, keys in [("terrain", "pct_15_25 pct_25_35 pct_35p steep_max_run_m steep_sustained return_15_25_m "
                         "relief_m dem base_m top_m base_pt has_lines has_tbar"),
                        ("lift", "tbar_ok tbar_model tbar_agree dem tbar_reason tbar_len_m tbar_gain_m "
                         "tbar_avg_deg tbar_max_deg tbar_cross_deg tbar_access_m")]:
            require(set(p[k]) == set(keys.split()), pid)
            for field, value in p[k].items():
                if field == "dem":
                    require(value in (None, "DEM10B", "DEM5A", "DEM5A+DEM10B"), pid)
                elif field == "base_pt":
                    require(coordinates(value, 0), pid)
                else:
                    require(value is None or type(value) is bool or numeric([value]), pid)
        raw = (folder / (pid+".json")).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == p["overlay_sha256"], pid)
        shard = json.loads(raw)
        require(set(shard) == {"lines", "tbar", "paths"} and set(shard["lines"]) <= {"return", "steep"}
                and set(shard["paths"]) <= {"cat", "tracked"}, pid)
        for geom in shard["lines"].values():
            require(set(geom) == {"type", "coordinates"} and
                    coordinates(geom["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[geom["type"]]), pid)
        line = shard["tbar"]
        if line is not None:
            require(set(line) == {"type", "coordinates"} and line["type"] == "LineString"
                    and len(line["coordinates"]) == 2 and all(len(pt) == 3 and numeric(pt)
                    for pt in line["coordinates"]), pid)
        require(set(p["routes"]) == {"cat", "tracked"}, pid)
        routes = dict(p["routes"], road=p["road"])
        for key, path in shard["paths"].items():
            routes[key] = dict(routes[key], path=path)
        check_routes({pid: routes}, {pid})
    return data


def check_parcel_cache(cache):
    for pattern in ("amx-*.json", "mojxml-*.json"):
        for path in cache.glob(pattern):
            rows = json.loads(path.read_bytes())
            require(isinstance(rows, list), path)
            for g in rows:
                require(isinstance(g, dict) and set(g) == {"type", "coordinates"}
                        and g["type"] in ("Polygon", "MultiPolygon")
                        and coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3),
                        path)


def check_handoff_audit(reports, rows):
    metrics = set("area_pct centroid_m old_pct outline_pct recorded_area_pct seam_pct".split())
    fields = set("archive errors fixes hashes input_sha256 lane parcels sha256 status".split())
    for pid, r in reports.items():
        require(pid in rows and re.fullmatch(r"HB-[0-9]+", pid)
                and set(r) in (fields, fields | metrics), "audit fields")
        require(r["lane"] in {"hokkaido-batch", "component", "restation", "graded", "kamikawa-v2", *BST_LANES,
                              "verify-doyu", "forestry-laser"}
                and r["status"] in {"ok", "seam fixed", "re-survey flag", "chiban pending", "mismatch"}
                and type(r["parcels"]) is int and r["parcels"] == rows[pid]["parcel_count"]
                and all(type(r[k]) in (int, float) and math.isfinite(r[k]) and r[k] >= 0
                        for k in metrics & r.keys()), "audit metrics")
        require(re.fullmatch(r"(?:[0-9]{5}-[0-9]{4}-2026[.]zip)?", r["archive"])
                and all(type(r[k]) is list for k in ("hashes", "errors", "fixes"))
                and all(re.fullmatch("[0-9a-f]{64}", h) for h in
                        [r["input_sha256"], *r["hashes"]] + ([] if r["sha256"] is None else [r["sha256"]]))
                and set(r["errors"]) <= {"duplicate", "shape mismatch", "chiban missing",
                                         "candidate found", "unpinned", "placement"}
                and all(re.fullmatch(r"neighbors|outline [0-9]+[.][0-9]{6}%", f)
                        for f in r["fixes"]), "audit evidence")


def check_gap_report(report):
    numbers = {"coverage_ratio", "gap_pixels", "gap_m2", "z16_finite", "halo_delta_m"}
    hashes = {"mask_sha256", "dem1a_sha256", "reference_sha256", "forest_sha256"}
    require(set(report) <= numbers | hashes | {"patches", "eligible", "verdict", "low", "high"}
            and report["verdict"] in {"ineligible", "near-miss", "bounded uncertain", "bounded pass"}
            and type(report["eligible"]) is bool, "gap report")
    for k in hashes & report.keys():
        require(re.fullmatch("[a-f0-9]{64}", report[k]), "gap hash")
    for k in numbers & report.keys():
        require(type(report[k]) in (int, float) and math.isfinite(report[k]), "gap metric")
    for p in report["patches"]:
        require(set(p) <= {"area_m2", "edge", "touches", "delta_m"}
                and type(p["edge"]) is bool and type(p["area_m2"]) in (int, float)
                and type(p.get("delta_m", 0)) in (int, float)
                and all(re.fullmatch("(low|high)/(base|track|tbar)", t) for t in p["touches"]), "gap patch")
    for side in {"low", "high"} & report.keys():
        r = report[side]
        fields = {"relief_m", "median", "p25", "steep", "graded_3m", "graded_5m", "road_m", "cat_km",
                  "uphill", "cat", "tbar"}
        require(set(r) <= fields | {"floor", "failures"} and r.get("floor") in {None, "fail", "marginal", "pass"}
                and set(r["failures"]) <= {"relief", "return", "steep", "uphill", "floor", "road",
                                           "cat", "tbar", "no diagnosis"}
                and all(r[k] is None or type(r[k]) in (int, float, bool) for k in fields & r.keys()), "gap gates")


def check_components(data):
    import hashlib
    digest = lambda v: isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
    number = lambda v: type(v) in (float, int) and math.isfinite(v)
    count = lambda v: type(v) is int and v >= 0
    require(set(data) == {"towns", "tiles", "full_tiles", "measurements"}
            and all(count(data[k]) for k in data if k != "towns"), "component report")
    pins = (DOCS.parent / "scripts/snowrecon_component_seeds.json").read_bytes()
    require(hashlib.sha256(pins).hexdigest() == "f590b45dc5333b9d84803e1fb1612be029e20369c9137ec6370b0c4c15b5f1c4",
            "Run 76 seed geometry fingerprints")
    fields = set("cells lots clearable components area relief missing outside study measured covered msr trimmed gates limit audit published".split())
    metrics = set("parent mesh lots hectares outline coarse relief gate coverage dem1a msr steep trim ski members audit id".split())
    gates = set("base limit coverage return geometry blocked road floor relief steep cat tbar passed not_uphill".split())
    for town, stats in data["towns"].items():
        require(re.fullmatch("[一-龯ぁ-んァ-ンー々]+[市町村]", town)
                and all(k in fields and count(v) for k, v in stats.items() if k != "rows"), "component town")
        for r in stats["rows"]:
            require(set(r) <= metrics and digest(r["outline"]) and re.fullmatch(r"\d{8}", r["mesh"])
                    and r["coarse"] in ("DEM5A", "DEM5A+DEM10B", "DEM10B") and r["gate"] in gates
                    and all(number(r[k]) for k in ("parent", "lots", "hectares", "relief"))
                    and ("dem1a" not in r or digest(r["dem1a"]) and number(r["coverage"]) and 0 <= r["coverage"] <= 1)
                    and (r.get("steep") is None or number(r["steep"]))
                    and (r.get("msr") is None or isinstance(r["msr"], list) and len(r["msr"]) == 2 and all(map(number, r["msr"])))
                    and all(k in gates | {"eligible", "msr"} and count(v) for k, v in r.get("ski", {}).items())
                    and isinstance(r.get("members", []), list) and all(map(digest, r.get("members", [])))
                    and ("id" not in r or re.fullmatch(r"HB-\d{3}", r["id"]))
                    and r.get("audit") in (None, "ok", "seam fixed", "re-survey flag"), "component row")
            for k, v in r.get("trim", {}).items():
                require((k == "gate" and v in gates) or (k in ("outline", "dem1a_sha256") and digest(v))
                        or (k == "floor" and v in ("pass", "fail", "marginal", None))
                        or (k in ("cat", "tbar") and type(v) is bool)
                        or (k in "lots hectares coverage_ratio relief_1a graded_3m graded_5m median p25 steep road_m".split()
                            and (v is None or number(v))), "component trim")


def check_trim(data, forest):
    numeric = set("""delta_pct parent_lots dropped clear_lots ski_lots hoan_pct assemblies bases_3ha
        grown_bases outside_base_lots base_count ski_count base_ha ski_ha added_base added_ski coverage_ratio relief_1a
        graded_3m graded_5m median p25 steep road_m""".split())
    fields = set("""reconstruction municipality lane region block_basis eligible approximate gates stops verdict
        outline_sha256 dem1a_sha256 floor cat tbar child""".split())
    require(set(data) == {"parents"}, "trim")
    for pid, r in data["parents"].items():
        require(ID.fullmatch(pid) and pid in forest and set(r) <= numeric | fields
                and r["municipality"] == forest[pid]["doyu_muni"]
                and r["block_basis"] in ("hoan", "kokuyu+hoan")
                and r["reconstruction"] in ("no_majority", "matched", "reconstruction_mismatch")
                and r["lane"] in ("verify-doyu", "trim-bst")
                and r["region"] in ("Shiribeshi", "North44", "Kamikawa", None)
                and r.get("floor") in ("pass", "fail", "marginal", None)
                and r["verdict"] in ("no_majority no_base small_base no_ski geometry blocked coverage "
                    "not_uphill road floor relief return steep cat tbar registry published duplicate").split()
                and all(type(r[k]) is bool for k in {"eligible", "approximate", "cat", "tbar"} & r.keys())
                and all(r[k] is None or type(r[k]) in (int, float) and math.isfinite(r[k])
                        for k in numeric & r.keys())
                and all(re.fullmatch("[0-9a-f]{64}", r[k]) for k in {"outline_sha256", "dem1a_sha256"} & r.keys())
                and set(r["stops"]) <= set("geometry blocked coverage not_uphill road floor relief return steep cat tbar registry passed".split())
                and all(type(v) is int and v > 0 for v in r["stops"].values())
                and set(r["gates"]) == set("coverage road floor relief return steep cat tbar".split())
                and all(type(v) is int and v >= 0 for v in r["gates"].values())
                and ("child" not in r or re.fullmatch("HB-[0-9]+", r["child"])), "trim record")


def check_batch(data, sent):
    import hashlib
    from copy import deepcopy

    if __package__:
        from .snowrecon_inputs import batch_csv, companion, PARK, TOYA_PARK, exclusion_csv, require_replay_policy
    else:
        from snowrecon_inputs import batch_csv, companion, PARK, TOYA_PARK, exclusion_csv, require_replay_policy
    require(
        set(sent) == {"sent"}
        and isinstance(sent["sent"], list)
        and all(re.fullmatch(r"[A-Z0-9]+-\d+", k) for k in sent["sent"]),
        "handoff IDs",
    )
    require(set(data) == {"_inputs", "funnel", "backup", "near_misses", "plots", "sources", "honshu_leads", "companion"} |
            (set(data) & {"return_audit", "bounded_audit", "northern", "belt_resume", "outside"}), "batch")
    require_replay_policy(data["plots"].values(), policy(DOCS.parent))
    targets = json.loads((DOCS.parent / "scripts/snowrecon_forest_dem.json").read_bytes())["pending"]
    keys = {f'{r["town"]}/{r["base_ordinal"]}' for r in targets}
    for key, report in data.get("bounded_audit", {}).items():
        require(key in keys, "unknown gap assembly")
        check_gap_report(report)
    track_fields = {"return_track_km", "return_max_deg", "return_switchbacks", "return_graded_m"}
    lidar_codes = {"lidar_steep", "lidar_return", "lidar_incomplete", "lidar_track"}
    for audit in data.get("return_audit", []):
        if audit["status"] in lidar_codes:
            require(re.fullmatch(r"HB-\d{3}", audit["reserved_id"]) and any(
                m.get("reserved_id") == audit["reserved_id"] and m["failed"] == audit["status"]
                for m in data["near_misses"]), "withdrawn upgrade")
            audit = dict(audit, status="lidar")
            del audit["reserved_id"]
        require(set(audit) <= track_fields | {"best_m", "status", "mesh"}
                and all(type(v) in (int, float) and math.isfinite(v) for k,v in audit.items() if k not in {"status", "mesh"})
                and re.fullmatch(r"\d{8}", audit["mesh"])
                and re.fullmatch(r"HB-\d{3}|return|duplicate|boundary|seam|unnumbered|active_resort|lidar|snow|steep|tbar|cat|road|chiban|land_use",
                                 audit["status"]), "return audit")
    batch = payload("data/snowrecon_batch.json", data)
    require(
        not re.search(
            r"owner|氏名|所有者|住所|address|登記|recipient", json.dumps(batch, ensure_ascii=False), re.I
        ),
        "batch personal fields",
    )
    def public_lots(row):
        for lot in row["parcels"]:
            require(
                set(lot) == {"所在", "地番", "area_m2"}
                and re.fullmatch(r"[一-龯ぁ-んァ-ヶー々０-９0-9－丁目ヶ字・ノ-]+", lot["所在"])
                and re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", lot["地番"])
                and type(lot["area_m2"]) in (int, float)
                and lot["area_m2"] > 0,
                "public lot",
            )

    leads = batch["honshu_leads"]
    require(set(leads) == {"HON-003", "HON-027"}, "Honshu coverage")
    for row in leads.values():
        public_lots(row)
        if row["parcels"]:
            require(
                re.fullmatch("MOJ 2026 XML [0-9a-f]{64}", row["chiban_source"])
                and len(row["parcel_geometries"]) == len(row["parcels"])
                and all(
                    set(g) == {"type", "coordinates"}
                    and g["type"] in {"Polygon", "MultiPolygon"}
                    and coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3)
                    for g in row["parcel_geometries"]
                ),
                "lead outlines",
            )
        else:
            require(not ({"parcel_geometries", "chiban_source"} & row.keys()), "empty lead")
        require(
            row["pref_forest"] == "verify via registry"
            and row["failed"] in {"no_moj", "no_dem", "parcel", "disconnected", "relief", "assembly_screen"}
            and row.get("permit") in (None, "light", "standard")
            and row.get("land_use") in (None, "notice", "none")
            and all(row.get(k) in (None, "pass", "fail", "marginal") for k in ("floor_v1", "floor_v2")),
            "lead gates",
        )
        require(all(type(row[k]) is bool for k in ("cat", "tbar") if k in row), "lead access")
        for key in set(row) - {
            "cat",
            "tbar",
            "parcels",
            "parcel_geometries",
            "chiban_source",
            "pref_forest",
            "failed",
            "permit",
            "land_use",
            "floor_v1",
            "floor_v2",
        }:
            require(
                key
                in {
                    "matched",
                    "forest",
                    "farm",
                    "components",
                    "area_ha",
                    "vertical_m",
                    "return_m",
                    "steep_m",
                    "road_m",
                }
                and (row[key] is None or type(row[key]) in (float, int)),
                "lead evidence",
            )
    folder = DOCS.parent / "data"
    require(batch["companion"] == companion(
        json.loads((folder / "snowrecon_forest.json").read_bytes()),
        json.loads((folder / "snowrecon_decks.json").read_bytes())["cards"],
        {pid for pid, row in batch["companion"].items() if row.get("parcels")}),
        "registry companion")
    north_fields = set((
        "cells parcels clear protection bases adjacent grown no_contact_height chain_under_3ha "
        "area_cap no_slope_height no_higher_slope geometry blocked pending partial_coverage "
        "empty_diagnosis coverage not_uphill road floor relief return steep cat_no_data "
        "cat_infeasible cat tbar"
    ).split())
    for group in ("backup", "funnel", "northern", "belt_resume", "outside"):
        for town, counts in batch.get(group, {}).items():
            require(
                re.fullmatch(r"[一-龯ァ-ヶ]+[市町村]", town)
                and all(
                    (k in north_fields | {"moj", "outside", "base_only"} if group == "outside" else k in north_fields if group in ("northern", "belt_resume") else re.fullmatch("[a-z_]+", k))
                    and type(n) is int and n >= 0 for k, n in counts.items()
                ),
                group,
            )
    require(
        all(
            re.fullmatch(r"[a-z0-9_]+", k) and re.fullmatch("[a-f0-9]{64}", v)
            for k, v in batch["sources"].items()
        ),
        "batch provenance",
    )
    summary = set(
        "municipality mesh area_ha vertical_m floor road_m return_m steep_m cat tbar land_use parcel_count".split()
    )
    base_summary = summary
    for pid, row in [*batch["plots"].items(), *((None, r) for r in batch["near_misses"])]:
        summary = base_summary
        if row.get("region") == "Honshu":
            require(
                row["prefecture"] in {"岩手県", "秋田県", "長野県"}
                and row["pref_forest"] == "verify via registry"
                and row["base_clear"] is False
                and all(row[k] in (None, "pass", "fail", "marginal") for k in ("floor_v1", "floor_v2")),
                "Honshu gates",
            )
            summary = base_summary | {
                "region",
                "prefecture",
                "pref_forest",
                "base_clear",
                "floor_v1",
                "floor_v2",
            }
        require(
            (row["municipality"] in batch["funnel"] or row.get("lane") == "trim-bst" and re.fullmatch("[一-龯ぁ-んァ-ンー々]+[市町村]", row["municipality"])
             or row.get("lane") == "doyu-outside" and row["municipality"] in batch["outside"])
            and re.fullmatch(r"\d{8}", row["mesh"])
            and row["floor"] in ("pass", "fail", "marginal", None)
            and row["land_use"] in ("none", "notice", "blocked", "permit", "unknown")
            and all(
                row[k] is None or type(row[k]) in (float, int, bool)
                for k in base_summary - {"mesh", "municipality", "floor", "land_use"}
            ),
            "batch metrics",
        )
        if "park_zone" in row:
            require(row["park_zone"] in (PARK, TOYA_PARK) and (row["special_zone_m"] is None or
                    type(row["special_zone_m"]) in (int, float)), "A10 ordinary zone")
            summary = summary | {"park_zone", "special_zone_m"}
        if "lidar_coverage" in row:
            require(row["lidar_coverage"] in {"full", "partial", "absent"}
                    and all(row[k] is None or type(row[k]) in (int, float) and row[k] >= 0
                            for k in ("lidar_return_5m", "lidar_return_10m")), "DEM1A samples")
            summary = summary | {"lidar_coverage", "lidar_return_5m", "lidar_return_10m"}
        bst = row.get("lane") in BST_LANES
        base_only = row.get("lane") == "doyu-outside" and not row["skithru_parcels"]
        if bst:
            require(pid and row.get("base_clear") is True and "parcels" not in row
                    and row["base_parcels"] and (0 if base_only else 1) <= len(row["skithru_parcels"]) <= 10
                    and row["return_mode"] in {"natural", "graded"}
                    and row["resort"] in {"niseko", "rusutsu", "furano", "kiroro"}
                    and type(row["resort_km"]) in (float, int)
                    and all(type(row[k]) in (float, int) for k in ("base_ha", "skithru_ha", "skithru_share"))
                    and set(row["view_clear_m"]) <= {"niseko", "rusutsu", "furano", "kiroro", "yotei"}
                    and set(row["view_targets"] or []) <= set(row["view_clear_m"])
                    and all(v is None or type(v) in (int, float) for v in row["view_clear_m"].values()), "BST")
            row = row.copy()
            row["parcels"] = row.pop("base_parcels") + row.pop("skithru_parcels")
            require(not re.search("所在|地番", json.dumps({k:v for k,v in row.items() if k != "parcels"}, ensure_ascii=False)), pid)
        if "lane" in row and not bst:
            grids = row["lidar_grids"]
            require([g["step_m"] for g in grids] == [5, 10] and all(
                set(g) == {"step_m", "cells", "covered", "valid", "steep_m", "return_m"}
                and 0 <= g["valid"] <= g["covered"] <= g["cells"]
                and all(type(v) in (int, float) and math.isfinite(v) and v >= 0
                        for k,v in g.items() if k != "steep_m" or v is not None)
                for g in grids), "DEM1A grid evidence")
            summary = summary | {"lidar_grids"}
            if "lidar_track_m" in row:
                fields = {"lidar_min_deg", "lidar_max_deg", "lidar_track_m"}
                require(all(type(row[k]) in (float, int) and math.isfinite(row[k]) for k in fields), "DEM1A grades")
                summary |= fields
            if pid is None:
                require(row["failed"] in lidar_codes and row["lane"] in {"graded", "natural-grown", "kamikawa-v2"}
                        and row["floor_v1"] in ("pass", "fail", "marginal")
                        and row["return_mode"] in {"natural", "graded"}, "DEM1A withdrawal")
                summary |= {"floor_v1", "lane", "return_mode"}
                if row["lane"] == "kamikawa-v2":
                    require(row["floor_v2"] == "pass", "preview withdrawal")
                    summary |= {"floor_v2"}
                if row["return_mode"] == "graded":
                    require(all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in track_fields),
                            "withdrawn track")
                    summary |= track_fields
        if pid is None:
            if "replayed" in row:
                result = row["replayed"]
                require(row["failed"] in {"boundary", "road"} and
                        (result == {"verdict": "passed", "gate": None} or
                         result in [dict(verdict="rejected", gate=k) for k in
                                    "boundary seam shared_edge forest land_use active_resort snow road coverage relief steep return cat tbar duplicate".split()]),
                        "near-miss replay")
                summary = summary | {"replayed"}
            if "reserved_id" in row:
                require(re.fullmatch(r"HB-\d{3}", row["reserved_id"]) and
                        row["reserved_id"] not in batch["plots"], "reserved ID")
                summary = summary | {"reserved_id"}
            require(
                set(row) == summary | {"failed"}
                and row["failed"]
                in lidar_codes | {"active_resort", "relief", "shared_edge", "boundary", "tbar", "road", "snow", "steep", "return", "land_use", "cat", "chiban"},
                "near miss",
            )
            continue
        if "road_src" in row:
            require(row["road_src"] == "gsi_rdcl" and row["rdCtg"] == row["routes"]["road"]["rdCtg"], "road source")
            summary = summary | {"road_src", "rdCtg"}
        if "planner" in row:
            # payload() has already checked the closed planner schema.
            require(type(row["planner_rank"]) is int, "planner rank")
            summary = summary | {"planner", "planner_rank"}
        numbers = set("relief_1a return_1a steep_1a graded_1a relief_delta_m return_delta_m steep_delta_m graded_delta_m".split())
        if bst:
            numbers = {"relief_1a", "return_1a", "steep_1a", "graded_1a"}
        numbers.update(("return_single_3m", "graded_3m", "graded_5m"))
        for key in ("return_msr", "steep_msr"):
            stats = row[key]
            if stats is None and row["terrain_basis"] != "dem1a":
                continue
            require(set(stats) == {"median", "p25", "p75", "min", "max", "stable", "estimates"}
                    and type(stats["stable"]) is bool and type(stats["estimates"]) is list
                    and len(stats["estimates"]) == 16
                    and all(type(v) in (float, int) and math.isfinite(v)
                            for v in stats["estimates"] + [stats[k] for k in ("median", "p25", "p75", "min", "max")]),
                    "DEM1A grid statistics")
        summary = summary | {"return_msr", "steep_msr"}
        require(row["terrain_basis"] in {"dem1a", "dem5a (no lidar)"}
                and row["terrain_failure"] in {None, "pending", "track", "steep", "return", "relief", "incomplete"}
                and type(row["coverage_ratio"]) in (float, int) and 0 <= row["coverage_ratio"] <= 1
                and (row["sustained_1a"] is None or type(row["sustained_1a"]) is bool)
                and all(row[k] is None or type(row[k]) in (int, float) and math.isfinite(row[k])
                        for k in numbers), "DEM1A metrics")
        summary = summary | numbers | {"terrain_basis", "terrain_failure", "coverage_ratio", "dem1a_sha256", "sustained_1a"}
        extra = set()
        if bst:
            if "bounded" in row:
                check_gap_report(row["bounded"])
                summary |= {"bounded"}
            extra = set("lane base_clear base_ha skithru_ha skithru_share return_mode resort resort_km view_targets view_clear_m".split())
            if row["lane"] == "trim-bst":
                require(ID.fullmatch(row["parent_id"]) and type(row["approximate"]) is bool
                        and all(type(row[k]) is int and row[k] >= 0 for k in ("added_base", "added_ski")), pid)
                extra |= {"parent_id", "approximate", "added_base", "added_ski"}
            if row["lane"] == "doyu-outside":
                require(row["doyu_basis"] == "outside-a13-forest" and row["doyu_pct"] == 0
                        and row["doyu_src"] == "A13-15 L07/08/09 + 30 m", "A13 basis")
                extra |= {"doyu_basis", "doyu_pct", "doyu_src"}
            if "floor_v2" in row:
                require(row["floor_v2"] == "pass" and row["floor_v1"] in ("pass", "fail", "marginal"), pid)
                extra |= {"floor_v1", "floor_v2"}
            if row["return_mode"] == "graded":
                require(all(type(row[k]) in (int, float) for k in track_fields), pid)
                extra |= track_fields
        elif "lane" in row:
            extra = {"return_mode", "lane", "seed_mesh", "seed_count", "grown", "floor_v1"}
            if row["lane"] == "restation":
                extra |= {"station_votes", "coarse_road_m"}
                require(type(row["station_votes"]) is int and 12 <= row["station_votes"] <= 16
                        and type(row["coarse_road_m"]) in (int, float) and row["coarse_road_m"] > 1000, pid)
            if row["lane"] == "component":
                require(type(row["component_ha"]) in (int, float) and row["component_ha"] >= 3
                        and re.fullmatch("[0-9a-f]{64}", row["component_hash"]), "component origin")
                require(row["base_clear"] is True and row["doyu_basis"] == "municipality-absent"
                        and row["kokuyu_pct"] == row["hoan_pct"] == 0, "component clearance")
                extra |= {"component_hash", "component_ha", "base_clear", "doyu_basis", "kokuyu_pct", "hoan_pct"}
            require(row["lane"] in ("graded", "natural-grown", "kamikawa-v2", "replay-access", "replay-boundary", "component", "restation")
                    and row["return_mode"] in ("natural", "graded")
                    and re.fullmatch(r"\d{8}", row["seed_mesh"])
                    and type(row["seed_count"]) is int and type(row["grown"]) is bool
                    and row["floor_v1"] in ("pass", "fail", "marginal"), "lane")
            if row["return_mode"] == "graded":
                extra |= track_fields
                require(all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in track_fields), pid)
            if row["lane"] == "kamikawa-v2":
                extra |= {"floor_v2", "resort", "resort_km", "view_targets", "view_clear_m"}
                require(row["floor_v2"] == "pass" and row["resort"] == "furano"
                        and type(row["resort_km"]) in (int, float)
                        and row["view_targets"] in (None, [], ["furano"])
                        and set(row["view_clear_m"]) == {"furano"}
                        and (row["view_clear_m"]["furano"] is None
                             or type(row["view_clear_m"]["furano"]) in (int, float)), pid)
        if row.get("handoff_lane") == "verify-doyu":
            extra |= set("handoff_lane pref_forest base_clear lidar_m resort resort_km view_targets view_clear_m".split())
            targets = {"niseko", "rusutsu", "yotei", "furano"}
            require(row["base_clear"] == "unverified" and row["pref_forest"] == "verify via registry"
                    and row["lidar_coverage"] in {"full", "partial", "absent"}
                    and (row["lidar_m"] is None or type(row["lidar_m"]) in (int, float))
                    and row["resort"] in targets and type(row["resort_km"]) in (int, float)
                    and (row["view_targets"] is None or (isinstance(row["view_targets"], list)
                         and set(row["view_targets"]) <= targets))
                    and set(row["view_clear_m"]) <= targets
                    and all(v is None or type(v) in (int, float) for v in row["view_clear_m"].values()),
                    "registry-only lane")
        require(
            re.fullmatch(r"HB-\d{3}", pid)
            and pid not in sent["sent"]
            and set(row)
            == summary | extra
            | set(
                "area_crs forest_office_m permit forestplan_ha parcels chiban_source ski_through_edge_m terrain run parcel_geometries district lift routes overlay_sha256".split()
            ),
            "batch plot",
        )
        require(
            re.fullmatch("MOJ 2026 XML [0-9a-f]{64}", row["chiban_source"])
            and row["area_crs"] in (32654, 32655)
            and (row["forest_office_m"] is None or type(row["forest_office_m"]) in (float, int) and 0 <= row["forest_office_m"] <= 5)
            and len(row["parcels"]) == len(row["parcel_geometries"]) == row["parcel_count"] > 0,
            "batch source",
        )
        public_lots(row)
        for g in row["parcel_geometries"]:
            require(
                set(g) == {"type", "coordinates"}
                and coordinates(g["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[g["type"]]),
                "parcel shape",
            )
        require(
            coordinates(row["run"], 1)
            and row["permit"] in ("light", "standard")
            and re.fullmatch("[一-龯]+", row["district"]),
            "batch evidence",
        )
        require(
            all(type(v) in (int, float, bool) for v in (row["forestplan_ha"], row["ski_through_edge_m"])),
            pid,
        )
        for k in ("lift", "terrain"):
            require(
                all(
                    re.fullmatch("[a-z0-9_]+", name)
                    and (
                        v is None
                        or type(v) in (int, float, bool)
                        or (name == "dem" and (v == "DEM1A" if bst or (row.get("lane") == "restation" and k == "lift") else v in ("DEM5A", "DEM10B", "DEM5A+DEM10B")))
                    )
                    for name, v in row[k].items()
                ),
                pid,
            )
        raw = (DOCS / "snowrecon_batch" / (pid + ".json")).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == row["overlay_sha256"], pid)
        overlay = json.loads(raw)
        if row.get("return_mode") == "graded":
            track = overlay.pop("return_track")
            line = track["geometry"]
            require(track == dict(type="Feature", properties=dict(kind="return_track"), geometry=line)
                    and set(line) == {"type", "coordinates"} and line["type"] == "LineString"
                    and len(line["coordinates"]) >= 2 and all(
                        len(pt) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in pt)
                        for pt in line["coordinates"]), "return track")
        optional_lines = {"return", "dropped"} if row.get("lane") == "trim-bst" else {"return"}
        require(
            set(overlay) == {"tbar", "paths", "lines"}
            and (set(overlay["lines"]) - optional_lines == ({"base"} if base_only else {"base", "skithru"}) if bst else set(overlay["lines"]) <= {"steep", "return"})
            and set(overlay["paths"]) <= {"cat", "tracked"},
            pid,
        )
        for g in overlay["lines"].values():
            require(
                set(g) == {"type", "coordinates"}
                and coordinates(g["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[g["type"]]),
                pid,
            )
        line = overlay["tbar"]
        require(
            (line is None and row["tbar"] is False and policy().get("tbar_role") == "flag")
            or isinstance(line, dict) and set(line) == {"type", "coordinates"}
            and line["type"] == "LineString"
            and len(line["coordinates"]) == 2
            and all(
                len(pt) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in pt)
                for pt in line["coordinates"]
            ),
            pid,
        )
        route = deepcopy(row["routes"])
        for key, path in overlay["paths"].items():
            route[key]["path"] = path
        check_routes({pid: route}, {pid})
    product = "data/snowrecon_handoff_audit.json"
    audit = payload(product, json.loads((DOCS.parent / product).read_bytes()))
    require(set(audit) == {"plots"}, "audit envelope")
    check_handoff_audit(audit["plots"], batch["plots"])
    require(
        (DOCS.parent / "data/snowrecon_handoff_batch.csv").read_text()
        == batch_csv(batch["plots"], sent["sent"]),
        "batch CSV",
    )
    require((folder / "snowrecon_handoff_exclusions.csv").read_text() == exclusion_csv(batch["near_misses"]),
            "withdrawn batch rows")
    return set(batch["plots"])


def check_restation(report, batch):
    """Only reviewed numerical trials and opaque source fingerprints may ship."""
    import hashlib
    expected = {i for i,r in enumerate(batch["near_misses"]) if r["failed"] == "road"}
    seen = set()
    belt = Counter()
    for r in report["rows"]:
        require(set(r) == {"town", "row", "source", "lane", "previous_m", "attempts"}
                and r["lane"] in {"verify-doyu", "restation"} and r["previous_m"] > 1000
                and 1 <= len(r["attempts"]) <= 4, "station row")
        if r["source"] == "near":
            i = r["row"]
            require(i in expected and i not in seen and r["town"] == batch["near_misses"][i]["municipality"]
                    and r["previous_m"] == batch["near_misses"][i]["road_m"], "station origin")
            seen.add(i)
        else:
            require(r["source"] == "belt" and r["town"] in batch["belt_resume"], "station belt")
            belt[r["town"]] += 1
        for j, a in enumerate(r["attempts"]):
            require(a["added"] == j == len(a["added_for_access"])
                    and all(re.fullmatch("[0-9a-f]{64}", h) for h in [a["dem"], *a["added_for_access"]]),
                    "access growth")
            if "station" in a:
                require(a["coverage"] == 1 and a["median"] >= 150 and a["p25"] >= 135
                        and 12 <= a["votes"] <= 16 and coordinates(a["station"], 0), "station agreement")
            else:
                require(a["failed"] and not a["owned_access"], "unqualified bottom")
    require(seen == expected and dict(belt) == {
        name: v["coverage"]-v["road"] for name,v in batch["belt_resume"].items()
        if v.get("coverage",0) > v.get("road",0)}, "station inventory")
    # Closed offline snapshot includes the trial coordinates, all text and control IDs.
    require(hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
            == "cd329caf0f2ab2e12ca3a9b3f355cefadf288e49186c2b6ce3759692946959e0", "unreviewed station evidence")


def check_forest_review():
    import csv
    root = DOCS / "evidence/run75"
    forest = json.loads((DOCS.parent / "data/snowrecon_forest.json").read_bytes())
    expected = {pid for pid, row in forest.items()
                if row.get("doyu_basis") in ("unverified", "outside-a13-forest", "polygon")}
    seen = set()
    for row in features(root / "envelope.geojson"):
        require(set(row) == {"id", "overlap_m2"} and ID.fullmatch(row["id"])
                and row["id"] in expected - seen and type(row["overlap_m2"]) in (int, float)
                and math.isfinite(row["overlap_m2"]) and row["overlap_m2"] >= 0, "A13 envelope")
        seen.add(row["id"])
    require(seen == expected, "A13 inventory")
    lead = json.loads((DOCS.parent / "scripts/snowrecon_forest_dem.json").read_bytes())["registry_review"]
    expected = [[lead["town"], *lot, role] for role in ("base", "ski") for lot in lead[role+"_lots"]]
    with (root / "registry.csv").open() as file:
        fields, *rows = csv.reader(file)
    require(fields == "municipality 所在 地番 role a13_buffer_overlap_m2 status".split()
            and [r[:4] for r in rows] == expected
            and all(len(r) == 6 and re.fullmatch(r"[0-9]+[.][0-9]{1,2}", r[4])
                    and r[5] == "unverified / graded policy pending" for r in rows), "A13 registry")
    print(f"Checked {len(seen)} forest overlays and {len(rows)} registry parcel references.")


def check_component_counts(item, cells):
    fields = set("cells seeds lots clearable components area relief missing outside study measured covered "
                 "msr trimmed gates limit audit published held".split())
    gates = set("base limit coverage return geometry blocked road floor relief steep cat tbar passed not_uphill".split())
    require(set(item) <= fields | {"stops", "ski"} and item["cells"] == cells
            and set(item["stops"]) <= gates and set(item["ski"]) <= gates | {"eligible", "msr"}
            and all(type(n) is int and n >= 0 for n in (
                *(item[k] for k in fields & item.keys()), *item["stops"].values(), *item["ski"].values()))
            and sum(item["stops"].values()) == item["study"] >= item["measured"]
            and item["study"] - item["measured"] <= item["limit"] == item["stops"].get("limit", 0)
            and item["measured"] >= item["covered"] >= item["msr"] >= item["trimmed"] >= item["gates"]
            and item["stops"].get("passed", 0) == item["gates"]
            and item["ski"].get("eligible", 0) == sum(v for k, v in item["ski"].items()
                                                      if k not in ("eligible", "msr")), "component counts")


def check_pipeline():
    from snowrecon_inputs import BATCH, PIPELINE, RESTATION, cached_payload, load_audit
    from snowrecon_pipeline import TOWNS, blocking, cohort, grid
    from snowrecon_batch import resumed_cells

    from snowrecon_components import LIMITS
    report = cached_payload(PIPELINE)
    replay = cached_payload(RESTATION)
    by_town = Counter(row["town"] for row in replay["rows"])
    budget = report["budget"]
    require(set(budget) == {"measurements", "tiles", "full_tiles"}
            and all(type(n) is int and n >= 0 for n in budget.values())
            and budget["measurements"] <= LIMITS["components"]
            and budget["tiles"] <= LIMITS["tiles"], "pipeline budget")
    expected = cohort(grid.extend({}, grid.read(grid.GRID)))
    require(set(report) == {"towns", "audit", "ranked", "budget", "station_rows"}
            and list(report["towns"]) == TOWNS and type(report["station_rows"]) is int
            and report["station_rows"] == len(replay["rows"])
            and report["audit"] == len(load_audit()) and report["ranked"] == len(cached_payload(BATCH)["plots"]),
            "pipeline inventory")
    stages = set("cells parcels clear protection bases adjacent grown no_contact_height chain_under_3ha "
                 "area_cap no_slope_height no_higher_slope geometry blocked pending partial_coverage "
                 "empty_diagnosis coverage not_uphill road floor relief return steep cat_no_data "
                 "cat_infeasible cat tbar shared_parcel graded_only policy_hold".split())
    for name, item in report["towns"].items():
        stats = item["bst"]
        require(set(item) == {"screens", "bst", "blocking_gate", "components", "station", "station_rows", "published"}
                and item["screens"] == expected[name] and set(stats) <= stages
                and all(type(x) is int and x >= 0 for x in [*stats.values(), item["published"]])
                and stats["cells"] == len(set(resumed_cells([name])))
                and item["blocking_gate"] == blocking(expected[name], stats)
                and item["station"] == "ran" and type(item["station_rows"]) is int
                and item["station_rows"] == by_town[name],
                "pipeline funnel")
        check_component_counts(item["components"], stats["cells"])


def check_minyurin():
    """Allow only the reviewed aggregate table, lookup fields and annotated photos."""
    import hashlib
    from snowrecon_inputs import MINYURIN, MINYURIN_SOURCES, cached_payload

    report = cached_payload(MINYURIN)
    require(report["sources"] == {k: v[1] for k, v in MINYURIN_SOURCES.items()}, "2014 sources")
    root = DOCS / "evidence/run83"
    expected = {"conditional.csv", "registry.csv", "index.html"} | {t + ".jpg" for t in report["photos"]}
    require({p.name for p in root.iterdir()} == expected, "2014 files")
    # Hash the reviewed payload independently of refreshable upstream stamps.
    review = hashlib.sha256(json.dumps(report, sort_keys=True).encode())
    for name in sorted(expected):
        review.update(hashlib.sha256((root / name).read_bytes()).digest())
    require(review.hexdigest() == "c66a263c4069617b9dce5d1e45a7ef44236ce7a1d7ba43a7688c08f10b754374",
            "2014 coverage review")
    print("Checked 54 municipal aggregates, 6 aerials and 5 conditional parcel references.")


def fringe_fields(data):
    def fields(row, allowed):
        require(set(row) <= set(allowed.split()), "Run 99 fields")

    def geometry(g, kind):
        require(set(g) == {"type", "coordinates"} and g["type"] == kind, "Run 99 geometry")
        points = g["coordinates"]
        depth = {"LineString": 1, "Polygon": 2, "MultiPolygon": 3}[kind]
        require(coordinates(points, depth), "Run 99 coordinates")

    fields(data, "cache_bytes census deferred funnel group native peak_bytes road_tiles roads sites slots "
                 "tiles towns view_tiles")
    for road in data["roads"].values():
        fields(road, "absent admitted box cm12 cm22 code gsi_m margin_cm osm_m road source tiles")
        geometry(road["box"], "Polygon")
    for town in data["towns"].values():
        fields(town, "cells codes funnel growth inventory missing_z17 parcel_tiles paths region registry slots "
                     "stage2 tiles trials xml")
        for cell in town["cells"]:
            fields(cell, "box cm12 cm22 code km margin_cm native relief_5a screen source stage1")
            geometry(cell["box"], "Polygon")
        for trial in town["trials"]:
            fields(trial, "base_cell bounds_info cat cells coverage_ratio dem1a_sha256 floor floor_src gate "
                          "graded_3m graded_5m lots low median outline p25 parent relief_1a road_m stage steep tbar town")
    for site in data["sites"]:
        fields(site, "access audit cat_km cat_km_per_100m cat_max_deg cell dem dem_layers fingerprint flag "
                     "graded ha hoan_pct id km kokuyu_pct lane low map median miss natural needs observer p25 "
                     "permit reason relief road_m road_src share_le25 snow snow_robust station steep tier town "
                     "view_clear_m view_status view_targets")
        fields(site["audit"], "archive area_pct centroid_m errors fixes hashes input_sha256 lane old_pct "
                              "outline_pct parcels recorded_area_pct seam_pct sha256 status")
        fields(site["access"], "basis distance_m point road_src segment")
        geometry(site["access"]["segment"], "LineString")
        m = site["map"]
        fields(m, "above35 band base cat natural parcels rays steep tbar track")
        for key in ("base", "band", "above35", "steep", "natural"):
            if m[key] is not None:
                require(m[key]["type"] in ("Polygon", "MultiPolygon"), "Run 99 polygon")
                geometry(m[key], m[key]["type"])
        require(coordinates(m["cat"], 1) and coordinates(m["tbar"], 1), "Run 99 routes")
        track = m["track"]
        require(set(track) == {"type", "coordinates"} and track["type"] == "LineString" and
                all(len(p) == 3 and coordinates(p[:2], 0) and type(p[2]) in (int, float)
                    for p in track["coordinates"]), "Run 99 graded track")
        for lot in m["parcels"]:
            require(set(lot) == {"所在", "地番", "geometry", "area_m2"}, "Run 99 parcel fields")
            geometry(lot["geometry"], "Polygon")


def check_candidate_book():
    import csv
    import hashlib
    from snowrecon_inputs import BOOK95, CANDIDATE_BOOK, CANDIDATE_PACKET, CANDIDATE_SHEET, cached_payload

    data = cached_payload(CANDIDATE_BOOK)
    for group in data["groups"]:
        for site in [group, *group["alternatives"]]:
            for p in site["map"]["parcels"]:
                fields = {"所在", "地番", "geometry", "area_m2", "hash"}
                require(set(p) in (fields, fields | {"fingerprint"}) and
                        set(p["geometry"]) == {"type", "coordinates"} and
                        p["geometry"]["type"] == "Polygon", "candidate lot fields")
    header = "lot_count group rank needs town 所在 地番 area_m2 map_link G02-12_cm G02-22_cm DSM_clear highway winter lookup_now lot_sha256 configurations original_lot_count in_primary pitch evidence_scope"
    with (DOCS.parent / CANDIDATE_PACKET).open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    require(rows[0] == header.split() and all(len(row) == len(rows[0]) for row in rows[1:]), "candidate packet fields")
    # Pin reviewed public evidence, independent of regenerated input stamps.
    for key, expected in (
        (BOOK95, "b5da0fd732c50f54e9cee610c9ca95d8d9dbf06fb04c2a01f510b50ca245599c"),
        (CANDIDATE_BOOK, "05ed436bb330ea07ebe65d9e1383785ed3afdf253e33d5a0b1ac1ad09ed7ba5a"),
        (CANDIDATE_PACKET, "c14e9c41dca303599a45dc96f7f08644bc1984ad43112e1ad899e157ba7458b5"),
        (CANDIDATE_SHEET, "29ef0e10d35ce0023cb6065d106f5c4e298e6fdfaaad74676c5c54311e662f2c"),
    ):
        raw = (json.dumps(cached_payload(key), sort_keys=True, allow_nan=False).encode()
               if key in (BOOK95, CANDIDATE_BOOK) else (DOCS.parent / key).read_bytes())
        require(hashlib.sha256(raw).hexdigest() == expected, key)


def check_lot_min():
    """Run 113 public subset evidence, historical book and lookup packets."""
    import hashlib
    from snowrecon_inputs import CANDIDATE_BOOK, LOT_MIN, LOT_POLICY, cached_payload, ROOT

    data = cached_payload(LOT_MIN)
    book = cached_payload(CANDIDATE_BOOK)
    require(set(data) == {"policy", "roads", "native", "empty_sources", "rows"}, "lot report")
    for row in data["rows"]:
        require(set(row) <= set("id needs original sizes status town trials missing site".split()), "lot search")
        for trial in row["trials"]:
            require(set(trial) <= set("indices town outline lots gate coverage_ratio dem1a_sha256 median p25 "
                    "steep graded_3m graded_5m relief_1a floor floor_src low road_m base_cell tbar cat miss "
                    "missing needs".split()), "subset measurements")
        if "site" not in row:
            continue
        site = row["site"]
        require(set(site) <= set("access audit cat_km cat_km_per_100m cat_max_deg cell dem fingerprint flag "
                "graded ha hoan_pct id km kokuyu_pct lane lot_count low map median miss natural needs p25 permit "
                "pitch reason reduced_from relief road_m road_src share_le25 shares_lots_with snow snow_robust "
                "station steep tier town".split()), "reduced site")
        require(set(site["map"]) == set("above35 band base cat natural parcels steep tbar track".split()), "map")
        for lot in site["map"]["parcels"]:
            g = lot["geometry"]
            require(set(lot) == {"所在", "地番", "area_m2", "geometry"} and set(g) == {"coordinates", "type"}
                    and g["type"] == "Polygon" and coordinates(g["coordinates"], 2), "subset lot")
    require(all(not s["pitch"] or not s["lookup_now"] for s in book["groups"]), "pitch hold")
    digest = hashlib.sha256()
    for key in (LOT_MIN, LOT_POLICY, "data/snowrecon_handoff_lot_min.csv"):
        raw = (ROOT / key).read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner_name|mailing_address", raw.decode(), re.I), key)
        digest.update(raw)
    for path in sorted((DOCS / "evidence/run113").iterdir()):
        require(path.suffix == ".png" and path.stat().st_size <= 300000, "Run 113 mobile evidence")
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "90b58e68bc4eccc8fd8335a6a20d332a28b39b449e9304d9019548f559e4e6d5", "unreviewed lot-count evidence")


def check_backlog_106():
    """Only native diagnostics, whole-lot references, routes and approved gate fields."""
    import hashlib
    from snowrecon_inputs import BACKLOG_106, BACKLOG_106_PACKET, cached_payload
    d = cached_payload(BACKLOG_106)
    require(set(d) == set("rows preflight manifest limit margin_cm sites peak_bytes cache_bytes summary".split()),
            "Run 109 report")
    for row in d["rows"]:
        require(set(row) <= {"seed", "fingerprint", "review", "audit", "cat", "lift"}, "Run 109 trial")
        require(set(row.get("lift", {})) <= {"metrics", "line", "reason"}, "Run 109 lift")
        require(set(row["review"]) <= set("town outline gate lots coverage_ratio relief_1a graded_3m graded_5m "
                "dem1a_sha256 median p25 steep road_m floor_src floor cat tbar low base_cell needs missing miss".split()),
                "Run 109 measurements")
    for site in d["sites"]:
        require(set(site) <= set("access audit cat_km cat_km_per_100m cat_max_deg cell dem fingerprint flag "
                "graded ha hoan_pct id km kokuyu_pct lane low map median miss natural needs p25 permit reason "
                "relief road_m road_src seed share_le25 snow snow_robust station steep tier town".split()), "Run 109 site")
        m = site["map"]
        require(set(m) == set("above35 band base cat natural parcels steep tbar track".split()), "Run 109 overlays")
        for lot in m["parcels"]:
            g = lot["geometry"]
            require(set(lot) == {"所在", "地番", "geometry", "area_m2"} and set(g) == {"type", "coordinates"}
                    and g["type"] == "Polygon" and coordinates(g["coordinates"], 2), "Run 109 parcel")
    for key in ("peak_bytes", "cache_bytes"):
        require(type(d[key]) is int and 0 <= d[key] <= 1536 * 1024**2, "Run 109 byte counter")
        del d[key]
    require(hashlib.sha256(json.dumps(d, sort_keys=True, allow_nan=False).encode()).hexdigest() ==
            "78a9fc578625b357c8efe3d3e2d47228c55bba545949cc1651863bface81a8f1", "Run 109 reviewed survey")
    require(hashlib.sha256((DOCS.parent / BACKLOG_106_PACKET).read_bytes()).hexdigest() ==
            "c8f65658cd36b63fbee09990885bd8c05f16d6c20e12ec642e561e15a9a64e7c", "Run 109 reviewed lookup rows")


def check_lift_growth():
    """Only reviewed public parcel geometry, GSI imagery bytes and gate measurements."""
    import hashlib
    from snowrecon_inputs import LIFT_GROWTH, LIFT_GROWTH_PACKET, cached_payload

    data = cached_payload(LIFT_GROWTH)
    require(set(data) == set("seeds verified coarse roads sites peak_bytes cache_bytes".split())
            and not data["sites"], "Run 106 survey")
    for s in data["seeds"]:
        require(set(s) == set(("archive attempt gap id lots low needs reason sha256 town view cat "
                               "control base area_m2 registry neighbors variants best").split()), "seed fields")
        for v in s["variants"]:
            require(set(v) == set("added fingerprint growth keys lift missing review".split()), "trial fields")
            require(set(v["review"]) <= set(("base_cell coverage_ratio dem1a_sha256 floor floor_src gate "
                    "graded_3m graded_5m lots low median outline p25 relief_1a road_m steep town").split()), "gate fields")
        for parcel in s["base"] + [p for v in s["variants"] for p in v["added"]]:
            geom = parcel["geometry"]
            require(set(parcel) == {"fingerprint", "所在", "地番", "geometry", "area_m2"} and
                    set(geom) == {"type", "coordinates"} and geom["type"] == "Polygon", "Run 106 lot")
    require((DOCS.parent / LIFT_GROWTH_PACKET).read_bytes() ==
            "id,town,所在,地番,area_m2,map_link,needs,lane,G02-12_cm,G02-22_cm,median_m,p25_m,road_m,road_src\n".encode(), "Run 106 empty packet")
    require(hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest() ==
            "c16220050167c457c60bc758824cbc0827eb3017fa0d6b97beadc99e672a7a26", "Run 106 reviewed measurements")
    require(hashlib.sha256((DOCS.parent / "scripts/snowrecon_lift_growth_sources.json").read_bytes()).hexdigest() ==
            "7c3817e1a172c33735fe7f842cf8ff9e95147467ce5bb3368f67cb2c95a6af88", "Run 106 public projection")


def check_fringe():
    import hashlib
    from snowrecon_inputs import FRINGE, FRINGE_PACKET, cached_payload
    data = cached_payload(FRINGE)
    fringe_fields(data)
    import csv
    header = "id town 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm median_m p25_m road_m road_src"
    with (DOCS.parent / FRINGE_PACKET).open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    require(rows[0] == header.split() and all(len(row) == len(rows[0]) for row in rows[1:]), "Run 99 packet fields")
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "03e91713ce7abcca3575099c2da6ee6642e765595bef759a5a6abbc361c85e66", "Run 99 report")
    require(hashlib.sha256((DOCS.parent / FRINGE_PACKET).read_bytes()).hexdigest() ==
            "4d5efe55323d39a77547786aaac69f515e8492410c563d354c3418b2296cc2e2", "Run 99 packet")


def check_return_scale():
    """Accept only the reviewed measurements and images, without upstream stamp churn."""
    import hashlib
    from snowrecon_inputs import RETURN_SCALE, cached_payload

    data = cached_payload(RETURN_SCALE)
    encoded = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(encoded).hexdigest() ==
            "a8b351ec8834779023280feee9b84ed951670249aa3d26b78d477716865b7d2d", "return scale measurements")
    folder = DOCS / "evidence/run82"
    expected = {key + ".jpg": digest for key, digest in data["overlays"].items()}
    require({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == expected,
            "return scale overlays")


def check_lift_decision():
    import hashlib
    from snowrecon_inputs import TBAR_DECISION, cached_payload
    data = cached_payload(TBAR_DECISION)
    for r in data["rows"].values():
        for lot in r.get("map", {}).get("parcels", []):
            require(set(lot) == {"所在", "地番", "geometry"}, "lift preview lot")
    encoded = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(encoded).hexdigest() ==
            "cb3c3ae0f2ccb3d0f27b1387dbb81c37758522410b5c5a2f3fa3841eb945fd0b", "lift preview evidence")
    expected = {
        "f78929bf5746.png": "2ac614e36c0f6c78689b9ff70fb9fb34f725b4034ad134a3aeda232f71074380",
        "7136bc45e1b8.png": "a41c2deee9c19e7bbc16da67fa920f6a655d595375ec50a92db757cf62c6f9e2",
        "a28e451e8cb7.png": "37b20b3ef3744578dfe1e18a81f19149dd214cbe6e22b591d549cc95ea30ea9b"
    }
    folder = DOCS / "evidence/run84"
    require({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == expected,
            "lift preview maps")


def check_iwate():
    import hashlib
    from snowrecon_inputs import IWATE, IWATE_MAP, cached_payload
    expected = {
        "HON-005.png": "bf988a7f407be2d590ff3cd67bd12dc70909c8f5b6936a4c96ea504b65685ed4",
        "HON-028.png": "645de2453a64cb14341dd34eb321635948c15b3a1fbc1127466022406c3a7661",
        "HON-033.png": "51b91f7dd9b90b10bfd2e6ba372bf59157bd8cc6e8b3ab075c0970b2e35e88d0"
    }
    folder = DOCS / "evidence/run85"
    require({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()} == expected,
            "Iwate map screenshots")
    # Municipal totals and clipped map context only. No row-level register data.
    for product, sha in ((IWATE, "72a477d28c48471c0bae301c5cb2c70a037bb361733ad4a6bd3c513a360b8155"),
                         (IWATE_MAP, "5c86b444c15f5bc58b58a9dff4dd3c28b86e8d1f8c9ad0639f313b7b9df805f5")):
        data = cached_payload(product)
        for site in data.get("sites", {}).values():
            for feature in site["features"]:
                fields = {"kind", "geometry"}
                if feature["kind"] == "lot":
                    fields.add("地番")
                    require(re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", feature["地番"]), "MOJ number")
                require(set(feature) == fields, "Iwate map fields")
        encoded = json.dumps(data, sort_keys=True, allow_nan=False).encode()
        require(hashlib.sha256(encoded).hexdigest() == sha, "Iwate public evidence")


def decision_refs(cards, current):
    from snowrecon_inputs import PASSING
    refs = Counter()
    for site in cards + current:
        registry = site["lane"] == "verify-doyu" and site in current
        require((registry or site["lane"] == "conditional") and site["audit"] in PASSING, "conditional site")
        for lot in site["map"]["parcels"]:
            require(set(lot) == {"所在", "地番", "geometry", "area_m2"}, "conditional parcel")
            if not registry:
                refs[site["id"], lot["所在"], lot["地番"]] += 1
    return refs


def check_rankoshi_finish():
    import hashlib
    from check_snowrecon_niseko_g02_22 import privacy

    pins = {
        "docs/snowrecon_rankoshi_finish.json": "68dfa40f8c026686c0baaaf649010fb18fe447d8bac63ca2d28ca9ee37e873ad",
        "docs/snowrecon_rankoshi_finish.html": "fdd5aeba3d8514725f3fc7ff9d0ebcf31e09d5a541824248297e7b9b562ec7e2",
        "data/snowrecon_handoff_rankoshi_finish.csv": "6a7fec115b39ab3015f0f25ee8c58f22dab0e49389eb771ca0a7d060f0f99d04",
        "docs/evidence/run101/gates.png": "8c310d9febc3d7e9a6f0f8f2f37050402347b2dab717f7859ee8e03092acbb36",
        "docs/evidence/run101/overview.png": "36d78e19ba9b651d05e063f4c2187d93704d45c96376cf6934aa70071b49a5f3",
        "docs/evidence/run101/surveys.png": "0fa32a21f422ed35a39a5cf83ef6578efb68f5ac0a16a83a32343fad813ef980",
    }
    root = DOCS.parent
    folder = DOCS / "evidence/run101"
    require(set(folder.iterdir()) == {root / k for k in pins if k.startswith("docs/evidence/")},
            "Run 101 screenshot inventory")
    for name, expected in pins.items():
        path = root / name
        require(path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                "Run 101 reviewed " + name)
        if path.suffix != ".png":
            privacy(path.read_text())


def check_rankoshi_resume():
    import hashlib
    from check_snowrecon_niseko_g02_22 import privacy

    pins = {
        "docs/snowrecon_rankoshi_resume.json": "6632131a23b3071f78f60335c47285ccb1fc6b87f4b9eacf6166447dd2804366",
        "docs/snowrecon_rankoshi_resume.html": "516cbb3369765727a46b1a2557c3d42ca7fa7ba8280afebde1cf2bbb6081b515",
        "data/snowrecon_gsi_rdcl_manifest_r98.json": "f426c90c4ad36932e3841401a9213001ff58baa5193287fc66f989c0efa87c75",
        "data/snowrecon_handoff_rankoshi.csv": "6a7fec115b39ab3015f0f25ee8c58f22dab0e49389eb771ca0a7d060f0f99d04",
        "docs/evidence/run98/gates.png": "95e9f3cc20ef98f027f4f8f7d795fd2bb9a886d135ae188ed9ba3a89607a0e2f",
        "docs/evidence/run98/overview.png": "61877f5495a2832d5ee1260443fac099144e34b35efb85768502dfe3525615ec",
        "docs/evidence/run98/roads.png": "26f6daec6cd95cd765706863e50a40531a60e71246f14af8bb6b41129c2bd3f2",
    }
    root = DOCS.parent
    folder = DOCS / "evidence/run98"
    require(set(folder.iterdir()) == {root / k for k in pins if k.startswith("docs/evidence/")},
            "Run 98 screenshot inventory")
    for name, expected in pins.items():
        path = root / name
        require(path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                "Run 98 reviewed " + name)
        if path.suffix != ".png":
            privacy(path.read_text())


def furano_fields(data):
    """Run 97 contains no finds. Any site or lookup row needs a new review."""
    def fields(row, allowed):
        require(set(row) <= set(allowed.split()), "Run 97 fields")

    require(set(data) == {"absent", "cells", "groups", "prior", "sites", "tiles"} and data["sites"] == [],
            "Run 97 report")
    for key, row in data["cells"].items():
        require(re.fullmatch(r"[0-9]{8}", key), "Run 97 mesh")
        fields(row, "absent admitted box cm gsi_m link margin osm_m rdCtg region rnkWidth road screen "
                    "segment sha256 state tile tiles town v1")
        for field, kind, depth in (("box", "Polygon", 2), ("link", "LineString", 1), ("segment", "LineString", 1)):
            g = row.get(field)
            if field != "box" and g is None:
                continue
            require(set(g) == {"coordinates", "type"} and g["type"] == kind and coordinates(g["coordinates"], depth),
                    "Run 97 geometry")
    require(set(data["groups"]) == {"furano-core", "minami"}, "Run 97 groups")
    for group in data["groups"].values():
        fields(group, "backup queue slots tiles towns trials")
        for row in group["queue"].values():
            fields(row, "cm dem furano_km margin order region relief screen town v1")
        for trial in group["trials"]:
            fields(trial, "base_cell certificate certificate_reason code coverage_ratio dem1a_sha256 floor "
                          "floor_src gate graded_3m graded_5m intersects lots low median outline p25 relief_1a "
                          "road_m stage steep town")
        for town in group["towns"].values():
            fields(town, "admitted beyond certificates codes growth inventory measured parcel_marginal region "
                         "registry screened stage_two stages unknown v1")
            fields(town.get("growth", {}), "clear parcels protection base_only bases")
            fields(town.get("inventory", {}), "area clearable components lots relief")
            fields(town["stage_two"], "parcel_unknown")
            fields(town["certificates"], "indeterminate ineligible")
            fields(town["stages"], "bst component trim")
            for counts in town["stages"].values():
                fields(counts, "coverage return floor road")


def check_furano_roads():
    import csv
    import hashlib
    from snowrecon_inputs import FURANO_ROADS, FURANO_ROADS_PACKET, cached_payload
    data = cached_payload(FURANO_ROADS)
    furano_fields(data)
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "d553da97792b4f5f4d859ef750d08a9ef7c8f4c6a5a6f959d12c6443dc470b97", "Run 97 reviewed values")
    header = "id town 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm median_m p25_m road_m road_src"
    with (DOCS.parent / FURANO_ROADS_PACKET).open(newline="", encoding="utf-8") as f:
        require(list(csv.reader(f)) == [header.split()], "Run 97 empty packet")


def check_niseko():
    import hashlib
    from snowrecon_inputs import NISEKO_SEARCH, cached_payload
    from check_snowrecon_niseko_g02_22 import privacy

    data = cached_payload(NISEKO_SEARCH)
    privacy(json.dumps(data, ensure_ascii=False))
    for site in data["sites"]:
        require(all(set(p) == {"所在", "地番", "geometry", "area_m2"} for p in site["map"]["parcels"]),
                "Run 96 parcel fields")
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "a5e16e9fd11361dfd843a50e6f0ac6538caecafd4ed3a086253774713ddc6e73", "Run 96 reviewed evidence")
    pins = {
        "docs/snowrecon_niseko_g02_22.html": "54c1a164d5b5aa10948fd367aa35b8b13b04e1825f1a3bc01cf336919c1a9e82",
        "data/snowrecon_handoff_niseko.csv": "7965ac6418dbd0d41aad57658c8610497d99bb3eed0231cb21248bedfeaa515b",
        "docs/evidence/run96/R96-994343341272.png": "d06b82c1596e00e807b8ff4452d0401936ee934b8f801771fac18ac7fe218a11",
        "docs/evidence/run96/gates.png": "776bc9cf1939d0c49ea89a23f3a8c76ff2f5ec8fe2a74fba784a98b1254c89bd",
        "docs/evidence/run96/overview.png": "4f3e4ebfcc21c3fd2d42c0bbe59b27ec11fc2e572d676f97d265a0a513ea5d10",
    }
    root = DOCS.parent
    folder = DOCS / "evidence/run96"
    require(set(folder.iterdir()) == {root / k for k in pins if k.startswith("docs/evidence/")},
            "Run 96 screenshot inventory")
    for name, expected in pins.items():
        path = root / name
        require(path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                "Run 96 reviewed " + name)
        if path.suffix != ".png":
            privacy(path.read_text())


def check_sapporo_fewlot_ops():
    import hashlib
    from snowrecon_inputs import SAPPORO_FEWLOT_OPS, SAPPORO_HASHES, ROOT

    report = ROOT / SAPPORO_FEWLOT_OPS
    folder = report.with_suffix("")
    paths = [report, report.with_suffix(".html"), *sorted(folder.iterdir())]
    require({f.name for f in paths[2:]} == {key + ".geojson" for key in SAPPORO_HASHES},
            "Run 116 layer inventory")
    for layer in paths[2:]:
        geo = json.loads(layer.read_bytes())
        require(set(geo) == {"type", "features"} and geo["type"] == "FeatureCollection", "Sapporo layers")
        for feature in geo["features"]:
            g, props = feature["geometry"], feature["properties"]
            require(set(feature) == {"type", "geometry", "properties"} and feature["type"] == "Feature"
                    and set(g) == {"type", "coordinates"} and g["type"] in ("Point", "LineString", "Polygon")
                    and coordinates(g["coordinates"], ("Point", "LineString", "Polygon").index(g["type"])),
                    "Run 116 geometry")
            require(set(props) <= set("layer reason degrees route band drop length span_m variant target kind hash".split())
                    and props["layer"] in ("base", "added", "returnPitch", "cat", "road", "liftFit", "ray",
                                           "station", "capacity"), "Run 116 layer properties")
    for lead in json.loads(report.read_bytes())["rows"]:
        for site in [lead, lead["variant"]] if lead["variant"] else [lead]:
            require(site["lane"] == "pending_moj" and "moj2026_audit" in site["metrics"]["needs"]
                    and all(re.fullmatch("[a-f0-9]{64}", value) for value in site["lots"])
                    and set(site["access"]["osm"]) == {"way", "highway", "access", "winter_service", "seasonal"},
                    "Run 116 geometry-only survey")
    shots = sorted((DOCS / "evidence/run116").iterdir())
    require(0 < len(shots) <= 7, "Run 116 evidence count")
    digest = hashlib.sha256()
    for file in paths + shots:
        raw = file.read_bytes()
        if file in shots:
            require(file.suffix == ".png" and len(raw) <= 300000, "Run 116 screenshot")
        else:
            require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), file.name)
        digest.update(file.name.encode())
        digest.update(raw)
    require(digest.hexdigest() == "8f1b21d7740279228e8fe78b522d601b3b84be3927fe77b03c43906a3d9d430e",
            "unreviewed operating evidence")


def check_candidate_ops():
    import hashlib
    from snowrecon_inputs import CANDIDATE_OPS, CANDIDATE_OPS_IDS, ROOT

    report = ROOT / CANDIDATE_OPS
    folder = report.with_suffix("")
    paths = [report, report.with_suffix(".html"), *sorted(folder.iterdir())]
    require({f.name for f in paths[2:]} == {key + ".geojson" for key in CANDIDATE_OPS_IDS},
            "Run 107 layer inventory")
    shots = sorted((DOCS / "evidence/run107").iterdir())
    require(0 < len(shots) <= 7, "Run 107 evidence count")
    digest = hashlib.sha256()
    for file in paths + shots:
        raw = file.read_bytes()
        if file in shots:
            require(file.suffix == ".png" and len(raw) <= 300000, "Run 107 screenshot")
        else:
            require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), file.name)
        digest.update(file.name.encode())
        digest.update(raw)
    require(digest.hexdigest() == "62cdc44f54cf55c7a008b5b405c15f5a28f710be8e5258e5e230d3ecb5f12c08",
            "unreviewed operating evidence")


def check_view_first():
    import csv
    import hashlib
    from snowrecon_inputs import VIEW_FIRST, VIEW_FIRST_PACKET, cached_payload
    data = cached_payload(VIEW_FIRST)
    sources = DOCS.parent / "scripts/snowrecon_view_first_sources.json"
    require(hashlib.sha256(sources.read_bytes()).hexdigest() ==
            "25a3e2412c3fdc1ddc7abfa3da7ade209c0ce7a1ea88a1fb76467b9f454d6559", "Run 104 source projections")

    def fields(row, names, optional=""):
        required = set(names.split())
        require(required <= set(row) <= required | set(optional.split()), "Run 104 fields")

    fields(data, "towns rows targets lifts native inventory snapshots unavailable_targets coarse anchors roads peak_bytes cache_bytes sites")
    require(not data["sites"], "Run 104 queue only")
    for town in data["towns"].values():
        fields(town, "archive sha256 registry verified cells region clear measured",
               "lots clearable components area relief missing shared")
    for target in data["targets"].values():
        fields(target, "point dem")
    for lift in data["lifts"].values():
        fields(lift, "node point way")
    for row in data["rows"]:
        fields(row, "fingerprint lots ha relief dem codes town observer view_dem margins clear "
               "snow_cell margin_cm km road outline bounds gate discretion", "rank keys missing measurement extra_missing")
        geom = row["outline"]
        fields(geom, "type coordinates")
        depth = {"Polygon": 2, "MultiPolygon": 3}.get(geom["type"])
        require(depth and coordinates(geom["coordinates"], depth), "Run 104 component")
        if "measurement" in row:
            m = row["measurement"]
            metrics = "coverage_ratio relief_1a dem1a_sha256 graded_3m graded_5m median p25 steep"
            fields(m, "gate trims", metrics)
            for trial in m["trims"]:
                fields(trial, "town stage outline gate lots", metrics + " low base_cell road_m")
    packet = DOCS.parent / VIEW_FIRST_PACKET
    header = "id town 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm median_m p25_m road_m road_src"
    with packet.open(encoding="utf-8", newline="") as f:
        require(list(csv.reader(f)) == [header.split()], "Run 104 empty packet")
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "bc5be875542a4d02b562d439b5a74999057dc48777e06e520ffafc6ec69ed0f2", "Run 104 evidence")


def check_ashibetsu():
    import csv
    import hashlib
    from snowrecon_inputs import ASHIBETSU, ASHIBETSU_PACKET, cached_payload
    data = cached_payload(ASHIBETSU)
    def fields(row, names):
        require(set(row) == set(names.split()), "Run 100 fields")
    fields(data, "status census order baseline measured planned slots tiles towns sites road_tiles native missing_z17 peak_bytes cache_bytes")
    require(data["status"] == "archive_pending" and not data["sites"], "Run 100 survey only")
    common = "town code source cm12 cm22 margin_cm furano_km relief_5a dem"
    for row in data["order"]:
        fields(row, common + " index priority_rank weight new_keys cumulative selected keys gate")
    for town in data["towns"].values():
        fields(town, "cells codes expected_xml funnel parcel_tiles region registry stage2 trials")
        require(not town["trials"], "Run 100 pending trials")
        for cell in town["cells"]:
            fields(cell, common + " box native screen stage1" + (" elev_src" if "elev_src" in cell else ""))
            fields(cell["box"], "type coordinates")
            require(cell["box"]["type"] == "Polygon", "Run 100 mesh shape")
            fields(cell["native"], "gate ratio relief_m sha256 voids")
            fields(cell["native"]["voids"], "count largest_m2 area_m2")
    packet = DOCS.parent / ASHIBETSU_PACKET
    header = "id town 所在 地番 area_m2 map_link needs lane G02-12_cm G02-22_cm median_m p25_m road_m road_src"
    with packet.open(encoding="utf-8", newline="") as f:
        require(list(csv.reader(f)) == [header.split()], "Run 100 empty packet")
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "ce2ee46f70050877b7d96fed582f7e518b5cf6027b44100b7e4b28c042a4e85b", "Run 100 report")
    require(hashlib.sha256(packet.read_bytes()).hexdigest() ==
            "5d1a208d1a8a1113a1c4ba248c8e7c780043c3202c343a2c138d5d08aa7d4c17", "Run 100 packet")


def check_resume():
    import hashlib
    from snowrecon_inputs import RESUME, RESUME_PACKET, cached_payload
    data = cached_payload(RESUME)
    for site in data["sites"]:
        require(all(set(p) == {"所在", "地番", "geometry", "area_m2"} for p in site["map"]["parcels"]),
                "Run 93 parcel fields")
    # Pin reviewed text and geometry independently of the generator's input stamps.
    evidence = json.dumps(data, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(evidence).hexdigest() ==
            "0befc9ef0f1b5b1fe0cb09d28731aa55b0928b7e5366c8e827427eed54053d03", "Run 93 report")
    require(hashlib.sha256((DOCS.parent / RESUME_PACKET).read_bytes()).hexdigest() ==
            "66e6665265ace002d0bf40e2ae7b3ebadbd7e1eb920343d13d20c7c9d4a9b471", "Run 93 packet")


def check_decisions():
    import csv
    import hashlib
    from snowrecon_inputs import DECISIONS, DECISION_PROOF, PASSING, PREVIEW_CSV, cached_payload
    from snowrecon_inputs import CURRENT_SEARCH, CURRENT_CARDS
    data = cached_payload(DECISIONS)
    current = cached_payload(CURRENT_CARDS)
    for product, pin in ((CURRENT_SEARCH, "c372b087a4fe7b6cad24f2ad6531baa0782901d86e59eb2b3eec590093ebf7e3"), (CURRENT_CARDS, "17c7e269c1150a999487ba7be051a8c65be023375760c10536e721eca89e9191")):
        evidence = json.dumps(cached_payload(product), sort_keys=True, allow_nan=False).encode()
        require(hashlib.sha256(evidence).hexdigest() == pin, "reviewed current-normal evidence")
    for row in cached_payload(CURRENT_SEARCH)["sites"]:
        require(all(set(p) == {"所在", "地番"} for p in row["lots"]), "current lot reference")
    refs = decision_refs(data["cards"], current["cards"])
    root = DOCS.parent
    packet = root / "data/snowrecon_handoff_conditional.csv"
    reader = csv.DictReader(packet.read_text().splitlines())
    columns = next(csv.reader((root / PREVIEW_CSV).read_text().splitlines()))
    require(reader.fieldnames == columns + ["alternative_group", "needs", "shares_lots_with"],
            "conditional packet columns")
    rows = list(reader)
    require(all(r["lane"] == r["check"] == "conditional" and r["audit"] in PASSING for r in rows)
            and Counter((r["id"], r["所在"], r["地番"]) for r in rows) == refs, "conditional lookup")
    # Pin the reviewed non-stamp content, including all strings, screenshots and audit evidence.
    files = [packet, root / DECISION_PROOF, *sorted((DOCS / "evidence/run86").iterdir())]
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode())
    for path in files:
        digest.update(path.name.encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    require(digest.hexdigest() == "aaa197159fe5e23823617167a82218465d2ed9088803862ba399cba41c61d8e6",
            "decision deck, packet or evidence")


def check_cache_complete():
    import hashlib
    from snowrecon_inputs import CACHE_COMPLETE, CACHE_COMPLETE_PACKET, ROOT

    product = ROOT / CACHE_COMPLETE
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / CACHE_COMPLETE_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run105").iterdir())
    require(0 < len(shots) <= 5, "Run 105 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 105 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "5aaddd550149c78c0139fbd96ab9d866225dac9f0eae86318a264bb44251c481",
            "unreviewed Run 105 survey or screenshots")


def check_forest_review():
    """Pin the aggregate comparison, parcel overlay, packet and four reviewed screens."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_forest_review.json", DOCS / "snowrecon_forest_review.html",
                 DOCS.parent / "data/snowrecon_forest_review.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner|address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run131").iterdir())
    require(0 < len(images) <= 4, "Run 131 screens")
    for image in images:
        require(image.suffix == ".png" and image.stat().st_size < 300000, image)
        digest.update(image.read_bytes())
    require(digest.hexdigest() == "86edc6f584dc45e3722d7d3368f1ff5614494ab5156030d1464dbaedf8b5cccd", "Run 131 evidence")


def check_p1_bnb():
    """Only the reviewed public parcel and survey evidence may ship."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_p1_bnb.json", DOCS / "snowrecon_p1_bnb.html",
                 DOCS.parent / "data/snowrecon_p1_bnb.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner|address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run134").iterdir())
    require(0 < len(images) <= 5, "Run 134 screens")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "b2654e090760dc3dcd0b47140ac6e3266913b15a0cf5e011236ac21590bdc1ee", "Run 134 evidence")


def check_registry_worklist():
    import hashlib
    files = [DOCS / "snowrecon_registry_worklist.json", DOCS / "snowrecon_registry_worklist.html",
             DOCS.parent / "data/snowrecon_registry_worklist.csv"]
    digest = hashlib.sha256()
    for path in files:
        raw = path.read_bytes()
        public = raw.decode().replace("Q-SAME-OWNER", "")
        require(not re.search(r'所有者|氏名|登記名義|住所|森林所有形態|owner|address|proprietor|answer|["_,]name["_,]', public, re.I), path)
        digest.update(raw)
    for path in sorted((DOCS / "evidence/run132").iterdir()):
        require(path.suffix == ".png" and path.stat().st_size <= 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "0b60f260e0f4bc906bcc02ee6179d005b7133bc2efa45a30d67aa758f4b20dcd", "registry worklist review")


def check_r172():
    import hashlib
    digest = hashlib.sha256()
    for name in ("snowrecon_r172.json", "snowrecon_r172.html", "snowrecon_peaks_hokkaido.json",
                 "snowrecon_peaks_hokkaido.js", "dossiers/r172.json"):
        path = DOCS / name
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "f82c8674db5eb076bee2cb2659228b3ccea5e8acc9303a4a9ad4ae8ed8c6fd07", "Run 172 evidence")


def check_r179():
    import gzip, hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r179" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", (gzip.decompress(raw) if suffix.endswith(".gz") else raw).decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "d9defbe4cbe2f72f482d9b139874fc3738b06182856584bbc72395b4c463c204", "Run 179 evidence")


def check_r178():
    import gzip, hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_plan.json.gz", "_ledger.json.gz"):
        path = DOCS / ("snowrecon_r178" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", (gzip.decompress(raw) if suffix.endswith(".gz") else raw).decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "0983e3b7902dc77714ce20e370938ab794e597255dac24dfc8a741bf458bad97", "Run 178 evidence")


def check_r177():
    import gzip, hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_plan.json.gz", "_ledger.json.gz"):
        path = DOCS / ("snowrecon_r177" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", (gzip.decompress(raw) if suffix.endswith(".gz") else raw).decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "ed3ffcead2a46ac2a303b1b0a19624f7c637d743010635ca1828e6a08c34fd6e", "Run 177 evidence")


def check_r176():
    import gzip, hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_plan.json.gz", "_ledger.json.gz"):
        path = DOCS / ("snowrecon_r176" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", (gzip.decompress(raw) if suffix.endswith(".gz") else raw).decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "e2df7cf5ea0775db68f0fac1536da8a09f059a3e3f7ecb4f0ad697f28b05b725", "Run 176 evidence")


def check_r175():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r175" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "ed021c1cd2c6c9460670af20689a79c7afef6dbb7651c3226cfa2aa030fbd033", "Run 175 evidence")


def check_r174():
    import gzip, hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json", "_ledger.json.gz"):
        path = DOCS / ("snowrecon_r174" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", (gzip.decompress(raw) if suffix.endswith(".gz") else raw).decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "41f5904e76789028234e2162dc85dcfdd5b5bd7db2e1df568590042d2ccb47ee", "Run 174 evidence")


def check_r173():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r173" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "a676934b0961eae4be9805f8fee8bb04ad2594e6b43cf9fa4abc0024d0afbc9e", "Run 173 evidence")


def check_r171():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r171" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "02b8a940bbb2ac7df695f09676e786b26ed9bbdb1952c30853f96e38a6b93b5c", "Run 171 evidence")


def check_r170():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r170" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "a062731de585137ceb8e936481c8144f34eaf91e52985dd79a741febbd49f816", "Run 170 evidence")


def check_r169():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r169" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "840ce34954240de806f69fc644f2e4914e31f4b235b310a142c34c93c37a0906", "Run 169 evidence")


def check_r168():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r168" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "4a820ba2fbff8130791987f36c7082e84b1c7029a637318fb8aacbff5aaff8c3", "Run 168 evidence")


def check_r167():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json", "_bounds.json.gz"):
        path = DOCS / ("snowrecon_r167" + suffix)
        raw = path.read_bytes()
        if suffix.endswith('.gz'):
            import gzip
            raw = gzip.decompress(raw)
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "68a995743ae933632b7cd25a7a8a75ab9ecd8f43aa672f90160a6dd5958cbdeb", "Run 167 evidence")


def check_r166():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r166" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "252912a8a1181f32a1c4ffede3e153fb266ad67278d7ca7c06a24b669068fc5d", "Run 166 evidence")


def check_r165():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_r165" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "5bc85fd0f5e1911eef5efcacfe026e09f885c814524b76084d4eacbca1a220cc", "Run 165 evidence")


def check_r164():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_r164" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "f41fa5de6dbf42447204fad6948d6bdb40799a8d2884304a4b495b8b8be3b656", "Run 164 evidence")


def check_r163():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_r163" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "0f1adfed778357197cdd4df733cd64a59daf7854f95123dedcae04f3c63f8228", "Run 163 evidence")


def check_r162():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_r162" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "439b6f43f971f051d77bd59d330727620449aa8a2d6c7a2d80dac3e69965e508", "Run 162 evidence")


def check_r161():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json", "_land.json", "_screen.json"):
        path = DOCS / ("snowrecon_r161" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "41822fbc93c39d6edd93b24afa4d7e73bc8e382f68c6a3f0838f6518b810cf7c", "Run 161 evidence")


def check_r160():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json", "_slivers.json"):
        path = DOCS / ("snowrecon_r160" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "b27dd39c07e0093c9eab546f7aa11e8200256f0bc5afb09a6533d5a38bf50aae", "Run 160 evidence")


def check_r159():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r159" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "c85b23c1a304461ff403947e0de1d0a8cadba25d2680972fc1825ed57669126e", "Run 159 evidence")


def check_r158():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r158" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "bf80206a7411382b258721144681c5f2ec1d03fc52ff210fc8f8048ef2a78b8b", "Run 158 evidence")


def check_r157():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r157" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "8281498c151575f993ce8315dcee0550c7eeddebfe47dacb259ae0511e63214b", "Run 157 evidence")


def check_r156():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r156" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "edef5b2510c0063186fe0436d9f0b67b6a4f0de560cb0ca83d7d3907c694a357", "Run 156 evidence")


def check_r155():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r155" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "a95897a7128269b343ac1496a764ed1e65c11b7c031fbbcbb143db923a784f54", "Run 155 evidence")


def check_r154():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json"):
        path = DOCS / ("snowrecon_r154" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "2ce20058a0794c9055b479c13a5e0af34d68f71d87419f321a5be21546e4128d", "Run 154 evidence")


def check_r153():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json"):
        path = DOCS / ("snowrecon_r153" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "f7783ffe0874d8fb7fc5d564a61821c6744af06be63fc3a04070de2ea4358e20", "Run 153 evidence")


def check_r152():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r152" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "b18d4d823062c09bdd06ded90dd796a276eb877a979ddd7e9f9e092d6d32b895", "Run 152 dossier")


def check_r151():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json"):
        path = DOCS / ("snowrecon_r151" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "93f83fc6f7688115f4d633d9def680fff3979e1a4faaef85823b2a713702a4e4", "Run 151 dossier")


def check_r150():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html"):
        path = DOCS / ("snowrecon_r150" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "d34a3bf6b6fbb9f493b1908f67880128e45c7ba1eda9f529567774e43fc5be15", "Run 150 dossier")


def check_r149():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js"):
        path = DOCS / ("snowrecon_r149" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "ecef24f940edd8510e0c4aebdd46240907c979c31e2e28f210003f851b9ec30e", "Run 149 dossier")


def check_r148():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html"):
        path = DOCS / ("snowrecon_r148" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "96337beb2c364a4b115b71d6fcc004333aff1220970a09949197c64332ea1a1a", "Run 148 dossier")


def check_r147():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html"):
        path = DOCS / ("snowrecon_r147" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "6431aaa4b50a57fb1b358fddd9f5775da5c02e1de2d9589e8783ff8074b7dff5", "Run 147 dossier")


def check_r146():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", "_method.md"):
        path = DOCS / ("snowrecon_r146" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "89385941e7407f30a88704b7436c61443cf9f2f1b4c675385c041077138ae113", "Run 146 dossier")


def check_b71_r10():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json", "_census.json", "_free.json"):
        path = DOCS / ("snowrecon_b71_r10" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "a84bd2169939b5c72bc70f226570ad364a584f76eba900089430b99650615f7f", "B71 large parcel survey")


def check_b71_r9():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json", "_windows.json"):
        path = DOCS / ("snowrecon_b71_r9" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "bfea2bf88f19aafd43ea51d17ce4ce047af3f1936d2abc0113faaa46c389ee46", "B71 hill completion")


def check_b71_r8():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json", "_windows.json", "_census.json", "_sets.json", "_lots.json"):
        path = DOCS / ("snowrecon_b71_r8" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "cc9fea9f3d136d429a5bb9a2ca5a418aaed622cfacdb1abc79fac0d1c267d41c", "B71 hill windows")


def check_b71_r7():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json", "_archives.json"):
        path = DOCS / ("snowrecon_b71_r7" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "8dc164bb1ad4d79468a757f0870a18ea649d4df3c428754dbb000b3d17a5086e", "B71 terrain windows")


def check_b71_r6():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json"):
        path = DOCS / ("snowrecon_b71_r6" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "bf30ea10f7d9d4cb78938613dd7e6cfa71853ff764d43bbbeb50aa031a93b2c2", "B71 former ski survey")


def check_hok_b71_r5():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_hok_b71_r5" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "e5b473a2ac1796ee89d2150886cc0018fdd5cd806637fd2f83617e6166e59223", "B71 Rusutsu survey")


def check_hok_b71_r4():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json", "_census.json"):
        path = DOCS / ("snowrecon_hok_b71_r4" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "9e65da2eb6bdb4f309356fa17bdcbdfa247977fb337403aa11c3b224d4fac344", "B71 land survey")


def check_hok_b71_r3():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_hok_b71_r3" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "28be6682d4e33c51f0f9db6e68602f01ea14cd873322097bebd06c9b0f9ae333", "B71 gap survey")


def check_hok_b71_r2():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_ledger.json"):
        path = DOCS / ("snowrecon_hok_b71_r2" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "a131197f9146d86e32cf0192eef5f0925fc07e506d41f5d3a34be654703daa76", "B71 road survey")


def check_hok_b71():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_census.json"):
        path = DOCS / ("snowrecon_hok_b71" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "6c0a4204403933cea4455cf184a4cc004c5b733c4184b69e8c4949284d574be0", "B71 steep belts")


def check_r145():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_method.md", "_census.json"):
        path = DOCS / ("snowrecon_r145" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "1f70472a4488d9b89e990823ba052b43dcbaf34107f005d7cd639fdc5822f408", "Run 145 dossier")


def check_r144():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", "_method.md"):
        path = DOCS / ("snowrecon_r144" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "ae514089d7e65e591724c37a035a8398477ec18c83357b8b4849fa8e520ad476", "Run 144 dossier")


def check_otaru_r143():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".js", "_method.md"):
        path = DOCS / ("snowrecon_otaru_r143" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "3c8539f1028e2680d93f2c77c4eff437403fa52db4fa66c913b9fe7bb84f85e2", "Run 143 dossier")


def check_otaru_r142():
    import hashlib
    digest = hashlib.sha256()
    for suffix in (".json", ".html", ".csv", "_method.md"):
        path = DOCS / ("snowrecon_otaru_r142" + suffix)
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|代表者|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    require(digest.hexdigest() == "945f5e18bee68b793723820cab58a6d934e080c48a904584d153819ba2c2cd76", "Run 142 dossier")


def check_snow_r141():
    """The private lookup request never enters the public survey."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_snow_r141.json", DOCS / "snowrecon_snow_r141.html",
                 DOCS / "snowrecon_snow_r141_method.md", DOCS.parent / "data/snowrecon_r141_observations.json"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    d = json.loads((DOCS / "snowrecon_snow_r141.json").read_bytes())
    refs = [ref for x in d["sites"].values() for ref in x["refs"]]
    refs.extend(x["ref"] for x in d["neighbours"]["parcels"].values())
    require(all(set(ref) == {"所在", "地番"} for ref in refs), "Run 141 parcel references")
    require(digest.hexdigest() == "699b6f4080eb00a3daf0c9a47caf68ee7493ff964fd3528aa6c26670491fdb3c", "Run 141 evidence")


def check_free_base():
    """Pin the public measurements, parcel references and one phone image per pass."""
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_free_base"
    product = DOCS / (name + ".json")
    for path in (product, DOCS / (name + ".html"), DOCS.parent / "data" / (name + ".csv")):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    cards = json.loads(product.read_bytes())["cards"]
    images = sorted((DOCS / "evidence/run140").iterdir())
    require({p.name for p in images} == {k + ".png" for k, a in cards.items() if a["status"] == "pass"},
            "Run 140 phone evidence")
    for image in images:
        digest.update(image.read_bytes())
    require(digest.hexdigest() == "6c0129819fcf2aca1f4fa23ffd698f9e3131a5922bf759c0b5e3ef357032eb12", "Run 140 evidence")


def check_tbar_road():
    """Pin only reviewed survey data, exports and the five phone captures."""
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_tbar_road"
    for path in (DOCS / (name + ".json"), DOCS / (name + ".html"),
                 DOCS.parent / "data" / (name + ".csv"), DOCS.parent / "data" / (name + "_ledger.csv"),
                 DOCS.parent / "data" / (name + "_review.csv"),
                 DOCS.parent / "data/snowrecon_gsi_rdcl_manifest_r139.json"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run139").iterdir())
    require(0 < len(images) <= 5, "Run 139 phone evidence")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 350000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "920fde5010e25dfc0b1d28263a20808237ac290e99d5f941d30fa3e9bb51a8a7", "Run 139 evidence")


def check_crb_station():
    """Pin only reviewed survey data, exports and the five phone captures."""
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_crb_station"
    for path in (DOCS / (name + ".json"), DOCS / (name + ".html"),
                 DOCS.parent / "data" / (name + ".csv"), DOCS.parent / "data" / (name + "_ledger.csv"),
                 DOCS.parent / "data" / (name + "_review.csv")):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run138").iterdir())
    require(0 < len(images) <= 5, "Run 138 phone evidence")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 350000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "7529dde64b60eacb157fe4cb274d522562d5a6706d1c57e158319582e525f91f", "Run 138 evidence")

def check_crb_belt():
    """Pin only reviewed survey data, exports and the five phone captures."""
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_crb_belt"
    for path in (DOCS / (name + ".json"), DOCS / (name + ".html"),
                 DOCS.parent / "data" / (name + ".csv"), DOCS.parent / "data" / (name + "_ledger.csv")):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run137").iterdir())
    require(0 < len(images) <= 5, "Run 137 phone evidence")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 350000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "49d0fc1f8473ab5eb9f586a6ef10f728a3ce8188d808e5b0e16dcd8245ee8c9c", "Run 137 evidence")


def check_crb():
    """Pin the reviewed survey, list evidence and phone captures together."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_crb.json", DOCS / "snowrecon_crb.html",
                 DOCS / "snowrecon_crb.md", DOCS.parent / "data/snowrecon_crb_effect.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run136").iterdir())
    require(0 < len(images) <= 6, "Run 136 screens")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "df5fb1c2bd8b4092cf2406a4df92d761d615cf9aa57ba5fbb661cb02ca1e81c4", "Run 136 evidence")


def check_return_definition():
    """Pin the reviewed survey, list evidence and phone captures together."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_return_definition.json", DOCS / "snowrecon_return_definition.html",
                 DOCS / "snowrecon_return_definition.md", DOCS.parent / "data/snowrecon_return_definition_effect.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner_name|mailing_address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run135").iterdir())
    require(0 < len(images) <= 6, "Run 135 screens")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "433bf31a06cb279c008d816175612538e572ef528046ee65f3d8624d54856f2b", "Run 135 evidence")


def check_p1_wholesite():
    """Only the reviewed public parcel and survey evidence may ship."""
    import hashlib
    digest = hashlib.sha256()
    for path in (DOCS / "snowrecon_p1_wholesite.json", DOCS / "snowrecon_p1_wholesite.html",
                 DOCS.parent / "data/snowrecon_p1_wholesite.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner|address|proprietor|KEYCODE", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run133").iterdir())
    require(0 < len(images) <= 5, "Run 133 screens")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size < 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "35bb02301c258aa229a495cddab88aa38d56df6318833a362ae2615e6a73451c", "Run 133 evidence")


def check_day1():
    if __package__:
        from .check_snowrecon_day1 import forest_fields
    else:
        from check_snowrecon_day1 import forest_fields
    files = [DOCS / "snowrecon_day1.json", DOCS / "snowrecon_day1.html",
             DOCS.parent / "data/snowrecon_day1_lookup.csv"]
    pins = DOCS.parent / "data/snowrecon_moj2026_day1_pins.json"
    if pins.exists():
        files.append(pins)
    for path in files:
        raw = path.read_text()
        require(not re.search("所有者|氏名|登記名義|住所|森林所有形態|owner|address|proprietor|KEYCODE", raw, re.I), path)
    report = json.loads(files[0].read_text())
    for table in (report["forest"], report["precheck"]["forest"]):
        for row in table.values():
            if "area_m2" in row:
                forest_fields(row)
            else:
                require(set(row) == {"status"}, "Day 1 forest schema")
    for image in (DOCS / "evidence/run130").iterdir():
        require(image.suffix == ".png" and image.stat().st_size <= 300000, image)


def check_furano_rusutsu_fringe():
    import hashlib
    digest = hashlib.sha256()
    files = [DOCS / ("snowrecon_furano_rusutsu_fringe" + suffix) for suffix in (".json", ".html")]
    files += [DOCS.parent / "data" / ("snowrecon_furano_rusutsu_fringe" + suffix)
              for suffix in (".csv", "_pending_moj.csv", "_ledger.csv")]
    for path in files:
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address|proprietor", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run129").iterdir())
    require(0 < len(images) <= 5, "Run 129 evidence")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size <= 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "e3830ad79af70ccb1fc3cb64f529b12cd763636bae403f2de1ad339c62c6507e", "Run 129 reviewed outputs")


def check_niseko_coast():
    import hashlib
    digest = hashlib.sha256()
    files = [DOCS / ("snowrecon_niseko_coast" + suffix) for suffix in (".json", ".html")]
    files += [DOCS.parent / "data" / ("snowrecon_niseko_coast" + suffix)
              for suffix in ("_ledger.csv", "_pending_moj.csv")]
    packet = DOCS.parent / "data/snowrecon_niseko_coast.csv"
    if packet.exists():
        files.append(packet)
    for path in files:
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address|proprietor", raw.decode(), re.I), path)
        digest.update(raw)
    images = sorted((DOCS / "evidence/run127").iterdir())
    require(0 < len(images) <= 5, "Run 127 evidence")
    for path in images:
        require(path.suffix == ".png" and path.stat().st_size <= 300000, path)
        digest.update(path.read_bytes())
    require(digest.hexdigest() == "e1fb4dd17f850335a69c6c18f13ba75df2d47d1468481b462b0628f320743a2d", "Run 127 reviewed outputs")


def check_sapporo_verified():
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_sapporo_verified"
    for folder, suffixes in ((DOCS, (".json", ".html", ".js")), (DOCS.parent / "data", (".csv", "_ledger.csv"))):
        for suffix in suffixes:
            path = folder / (name + suffix)
            raw = path.read_bytes()
            require(not re.search("所有者|氏名|登記名義|住所|owner|address|proprietor", raw.decode(), re.I), path)
            digest.update(raw)
    shots = sorted((DOCS / "evidence/run124").iterdir())
    require(0 < len(shots) <= 6, "Run 124 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, shot)
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "ed50d7e8831696673ed786b1ad7e7743b7afde7465486e97d5c8416d60c4b5db",
            "unreviewed Run 124 survey or screenshots")


def check_sweetgrass_niseko():
    import hashlib
    digest = hashlib.sha256()
    name = "snowrecon_sweetgrass_niseko"
    for folder, suffixes in ((DOCS, (".json", ".html", ".js")), (DOCS.parent / "data", (".csv", "_all.csv"))):
        for suffix in suffixes:
            path = folder / (name + suffix)
            raw = path.read_bytes()
            require(not re.search("所有者|氏名|登記名義|住所|owner|address|proprietor", raw.decode(), re.I), path)
            digest.update(raw)
    shots = sorted((DOCS / "evidence/run121").iterdir())
    require(0 < len(shots) <= 6, "Run 121 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 250000, shot)
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "74fd67464cada41504f377fe7a776e97f714b11529d84ae03cede1c4bee7d78d",
            "unreviewed Run 121 survey or screenshots")


def check_hb035_tomamu():
    """Pin the public, geometry-only review package and mobile renders."""
    import hashlib
    from snowrecon_inputs import HB035_TOMAMU, HB035_BLOCKS, ROOT

    product = ROOT / HB035_TOMAMU
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / HB035_BLOCKS):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address|所有形態|在＿不在村", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run126").iterdir())
    require(0 < len(shots) <= 4, "Run 126 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 126 mobile evidence")
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "c207632aff074a549685104ad77846e1a65bfbae0fcd9765575be9acb351b7cd", "Run 126 reviewed evidence")


def check_yubari_ring():
    """Pin the audited public fields, three CSVs, evidence page and screenshots together."""
    import hashlib
    from snowrecon_inputs import YUBARI_RING, ROOT

    product = ROOT / YUBARI_RING
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), product.with_suffix(".js"),
                 ROOT / "docs/snowrecon_yubari_ring_cards.json", ROOT / "data/snowrecon_yubari_ring.csv",
                 ROOT / "data/snowrecon_yubari_ring_review.csv", ROOT / "data/snowrecon_yubari_ring_ledger.csv"):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run125").iterdir())
    require(0 < len(shots) <= 6, "Run 125 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 125 mobile evidence")
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "6027475d959ef5b223ee26179449ed1232b0a260a255e912b5070d4af46a0282", "Run 125 reviewed evidence")


def check_verified_fringe():
    """Pin the audited public fields, two CSVs, evidence page and screenshots together."""
    import hashlib
    from snowrecon_inputs import VERIFIED_FRINGE, VERIFIED_FRINGE_LEDGER, VERIFIED_FRINGE_PACKET, ROOT

    product = ROOT / VERIFIED_FRINGE
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), product.with_suffix(".js"),
                 ROOT / VERIFIED_FRINGE_LEDGER, ROOT / VERIFIED_FRINGE_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run122").iterdir())
    require(0 < len(shots) <= 6, "Run 122 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 122 mobile evidence")
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "0329c32cc45185f9af326d440c5a9227fb8408341c3c36d1d4b02ee65b9a165f", "Run 122 reviewed evidence")


def check_niseko_midlot():
    """Pin the reviewed geometry-only report, empty packet headers and mobile evidence."""
    import hashlib
    from snowrecon_inputs import NISEKO_MIDLOT, NISEKO_MIDLOT_PACKET, NISEKO_MIDLOT_PENDING, ROOT

    product = ROOT / NISEKO_MIDLOT
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / NISEKO_MIDLOT_PACKET, ROOT / NISEKO_MIDLOT_PENDING):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run120").iterdir())
    require(0 < len(shots) <= 4, "Run 120 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 250000, "Run 120 mobile evidence")
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "e36cffb84755745204f9c3a3422464a1775a620f9d58ae7b1b2da6129ec3d6d5", "Run 120 review")


def check_discretion_sweep():
    import hashlib
    import csv
    name = "snowrecon_discretion_sweep"
    report = DOCS / (name + ".json")
    records = json.loads(report.read_bytes())
    local, pending = [DOCS.parent / "data" / (name + suffix + ".csv") for suffix in ("", "_pending_moj")]
    fields = "lot_count town source id tier metric measured_m shortfall_m needs lane".split()
    for path, extra in [(local, ["所在", "地番"]), (pending, ["geometry_sha256"])]:
        with path.open() as f:
            reader = csv.DictReader(f)
            require(reader.fieldnames == fields + extra, path)
            for row in reader:
                require(None not in row and row["tier"] == "discretion", path)
                if path == pending:
                    require(row["lane"] == "pending_moj" and re.fullmatch("[a-f0-9]{64}", row["geometry_sha256"]), path)
                else:
                    require(row["lane"] == "local" and row["所在"] and row["地番"], path)
    for row in records["rows"] + records["frontier"]:
        if "cat_path" in row:
            require(coordinates(row["cat_path"], 1), report)
        for g in ([row["geometry"]] if "geometry" in row else []) + row.get("members", []):
            require(set(g) == {"type", "coordinates"} and g["type"] in ("Polygon", "MultiPolygon")
                    and coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3), report)
        require("refs" not in row or row["lane"] == "local" and row["gates"]["audit"] is True
                and all(set(ref) == {"所在", "地番"} for ref in row["refs"]), report)
    shots = sorted((DOCS / "evidence/run117").iterdir())
    require(0 < len(shots) <= 6 and all(p.suffix == ".png" and p.stat().st_size <= 300000 for p in shots), report)
    digest = hashlib.sha256()
    for path in [report, report.with_suffix(".html"), local, pending, *shots]:
        raw = path.read_bytes()
        if path not in shots:
            require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path)
        digest.update(path.name.encode())
        digest.update(raw)
    require(digest.hexdigest() == "ff090333628e35505411c537f313300bf48c76d465cf67ab621ace50672bf753", report)


def check_furano_verified():
    import hashlib
    import snowrecon_inputs as inputs

    product = inputs.ROOT / inputs.FURANO_VERIFIED
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), product.with_suffix(".js"),
                 inputs.ROOT / inputs.FURANO_VERIFIED_CARDS, inputs.ROOT / inputs.FURANO_VERIFIED_PACKET,
                 inputs.ROOT / inputs.FURANO_VERIFIED_LEDGER):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address|proprietor", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run123").iterdir())
    require(0 < len(shots) <= 6, "Run 123 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 123 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "462035806b027d00132d3e7687ce4caf2590233202aa3337bf5a276f236af712",
            "unreviewed Run 123 evidence")


def check_furano_midlot():
    import hashlib
    from snowrecon_inputs import FURANO_MIDLOT, FURANO_MIDLOT_PACKET, ROOT

    product = ROOT / FURANO_MIDLOT
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / FURANO_MIDLOT_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address|地番|chiban", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run119").iterdir())
    require(0 < len(shots) <= 4, "Run 119 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 250000, "Run 119 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "07054bfb703973676edcd02e62111a380ac25bb58d4a0b9b1298efd28980b502",
            "unreviewed Run 119 survey or screenshots")


def check_furano_followup():
    import hashlib
    from snowrecon_inputs import FURANO_FOLLOWUP, FURANO_FOLLOWUP_PACKET, ROOT

    product = ROOT / FURANO_FOLLOWUP
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), product.with_suffix(".js"), ROOT / FURANO_FOLLOWUP_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run118").iterdir())
    require(0 < len(shots) <= 5, "Run 118 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 250000, "Run 118 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "8e1cdd926f58ad2b050f985080011eacf24e0d0462060901174996bca0c3ffbf",
            "unreviewed Run 118 survey or screenshots")


def check_fewlot_niseko_ring():
    """Run 115 permits only geometry and derived evidence, never lot labels."""
    import hashlib
    from snowrecon_inputs import RING115, RING115_CSV, ROOT, cached_payload

    data = cached_payload(RING115)
    require(set(data) == set("preflight basis town_order towns rows shapes finds manifest coarse roads "
                             "peak_bytes amx_bytes amx ranges controls fields lot_policy pins".split()), "ring fields")
    for row in data["rows"] + data["finds"]:
        require(set(row) <= set("lot_count lots town mesh ha coarse_m near_m gate keys missing lane region "
                "coverage_ratio relief_1a dem1a_sha256 median p25 steep graded graded_3m graded_5m "
                "floor floor_src road_m station cat tbar base_cell needs point cat_km view both km".split()), "ring measurements")
        if "view" in row:
            require(set(row["view"]) == set("samples visible unknown share counts point clear margins lattice void".split())
                    and set(row["view"]["margins"]) == {"niseko", "rusutsu", "furano", "kiroro", "yotei"}
                    and set(row["km"]) == {"niseko", "rusutsu", "furano"}, "ring views")
            require(row["lane"] == "pending_moj" and "moj2026_audit" in row["needs"] and
                    set(row["needs"]) <= {"moj2026_audit", "return_graded", "mesh_src=G02-22", "tbar_flag", "verify-doyu"},
                    "AMX pending only")
        require(all(re.fullmatch("[a-f0-9]{64}", k) for k in row["lots"]), "AMX hashes only")
    for g in data["shapes"].values():
        require(set(g) == {"type", "coordinates"} and g["type"] == "Polygon" and
                coordinates(g["coordinates"], 2), "ring polygon")
    product = ROOT / RING115
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / RING115_CSV):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    lines = ["lot_count,town,geometry_sha256,lane,needs,basis"]
    for row in data["finds"]:
        require(row["gate"] == "pending_moj" and row in data["rows"], "ring find")
        lines.append(f"{row['lot_count']},{row['town']},{'+'.join(row['lots'])},pending_moj,"
                     f"{'+'.join(row['needs'])},AMX 2024 (unaudited) geometry only")
    require((ROOT / RING115_CSV).read_text().splitlines() == lines, "AMX CSV")
    shots = sorted((DOCS / "evidence/run115").iterdir())
    require(0 < len(shots) <= 4, "Run 115 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 115 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "6b5c7ef4bd0442952f78dee5561554b42bf951fdee5dfa0bac5323a7b12adfa6", "unreviewed Run 115 survey or screenshots")


def check_view_clear():
    """A survey-only release. No plot records, lot attributes or lookup rows."""
    import hashlib
    from snowrecon_inputs import VIEW_CLEAR, VIEW_CLEAR_PACKET, ROOT, cached_payload

    data = cached_payload(VIEW_CLEAR)
    require(data["sites"] == [] and all(r["trims"] == [] for r in data["rows"]), "Run 110 survey only")
    for row in data["rows"]:
        require(set(row) <= set("bounds median dem1a_sha256 keys fingerprint steep no_data masks view trims "
                "clipped_share graded_3m relief_1a window_hash coverage_ratio gate missing p25 outline "
                "graded_5m town".split()), "Run 110 evidence fields")
        require(set(row.get("masks", {})) <= {"band", "steep", "above35"}, "Run 110 masks")
        for g in [row["outline"], *row.get("masks", {}).values()]:
            require(set(g) == {"type", "coordinates"} and g["type"] in ("Polygon", "MultiPolygon") and
                    coordinates(g["coordinates"], 2 if g["type"] == "Polygon" else 3), "Run 110 outline")
    product = ROOT / VIEW_CLEAR
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / VIEW_CLEAR_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run110").iterdir())
    require(0 < len(shots) <= 6, "Run 110 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 110 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "99f64c1d43bf6dd3ab8fce8ea74a354d39d27a39d377c59c952ea566a3e61a7f",
            "unreviewed Run 110 survey or screenshots")


def check_fewlot():
    import hashlib
    from snowrecon_inputs import FEWLOT, FEWLOT_PACKET, ROOT

    product = ROOT / FEWLOT
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / FEWLOT_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run112").iterdir())
    require(0 < len(shots) <= 5, "Run 112 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 112 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "6b6634e738ae4f48d4b3a15fb62f1cebac3fed3c74a8c7a1afc1836c4897ce76",
            "unreviewed Run 112 survey or screenshots")


def check_fewlot_furano():
    import hashlib
    from snowrecon_inputs import FEWLOT_FURANO, FEWLOT_FURANO_PACKET, ROOT

    product = ROOT / FEWLOT_FURANO
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), product.with_suffix(".js"), ROOT / FEWLOT_FURANO_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run114").iterdir())
    require(0 < len(shots) <= 5, "Run 114 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 114 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "56c80cff668637998af36c4118ccebb4639145baad532811f73ae5a15b57c3f0",
            "unreviewed Run 114 survey or screenshots")


def check_backlog_105():
    import hashlib
    from snowrecon_inputs import BACKLOG_105, BACKLOG_105_PACKET, ROOT

    product = ROOT / BACKLOG_105
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / BACKLOG_105_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run108").iterdir())
    require(0 < len(shots) <= 5, "Run 108 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 108 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "fb387e08af6e22c7a7ee70059939ae631adf2b26b4e42c9c099abe46f3536259",
            "unreviewed Run 108 survey or screenshots")


def check_skithrough_preview():
    import hashlib
    from snowrecon_inputs import SKITHROUGH_PREVIEW, SKITHROUGH_PREVIEW_PACKET, ROOT

    product = ROOT / SKITHROUGH_PREVIEW
    digest = hashlib.sha256()
    for path in (product, product.with_suffix(".html"), ROOT / SKITHROUGH_PREVIEW_PACKET):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    shots = sorted((DOCS / "evidence/run111").iterdir())
    require(0 < len(shots) <= 6, "Run 111 evidence count")
    for shot in shots:
        require(shot.suffix == ".png" and shot.stat().st_size <= 300000, "Run 111 screenshot")
        digest.update(shot.name.encode())
        digest.update(shot.read_bytes())
    require(digest.hexdigest() == "0f2e7dee7551bf09e759b656d4a90abffed0058455381b7f4093d1a559ae0356",
            "unreviewed Run 111 survey or screenshots")


def check_capacity_new_sites():
    import hashlib
    from snowrecon_inputs import CAPACITY_NEW_SITES, ROOT

    # Lock both the reviewed public text and the lot-fingerprint-only ledger.
    digest = hashlib.sha256()
    product = ROOT / CAPACITY_NEW_SITES
    for path in (product, product.with_suffix(".html")):
        raw = path.read_bytes()
        require(not re.search("所有者|氏名|登記名義|住所|owner|address", raw.decode(), re.I), path.name)
        digest.update(raw)
    require(digest.hexdigest() == "07f6f977dcfb4de68a91a197ec4bec8c95b6af539c328276d2487abcf2ac8c49",
            "unreviewed capacity report")


def check_frontier():
    import hashlib
    from snowrecon_inputs import CAPACITY_AREAS, CAPACITY_SOURCES, FRONTIER, cached_payload
    # Pin all public fields and text independently of input stamps.
    digest = hashlib.sha256()
    for product in (FRONTIER, CAPACITY_AREAS):
        data = cached_payload(product)
        rows = (data["areas"] if product == CAPACITY_AREAS else
                [r for site in data["sites"].values() for r in site["tiers"]])
        for row in rows:
            require(all(re.fullmatch("[a-f0-9]{64}", key) and role in (1, 2, 3)
                        and (distance is None or type(distance) in (float, int))
                        for key, role, distance in row["lots"]), "frontier fingerprint")
            require(set(row["outline"]) == {"type", "coordinates"}, "frontier outline")
        digest.update(json.dumps(data, sort_keys=True, allow_nan=False).encode())
    digest.update((DOCS.parent / CAPACITY_SOURCES).read_bytes())
    for file in sorted((DOCS / "evidence/run87").iterdir()):
        digest.update(file.name.encode())
        digest.update(hashlib.sha256(file.read_bytes()).digest())
    require(digest.hexdigest() == "161250aa1015aa2461e7a42d9cb8fec6b9a5dcde0a9d6e051cf90b21af68f99a",
            "frontier data or screenshots")


def check_us_calibration(data):
    data = payload("data/snowrecon_us_calibration.json", data)
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False)
    require(not re.search(r"owner|氏名|所有者|住所|address|登記|recipient|PropertyDetails|https?://|svc\.mt\.gov",
                          encoded, re.I), "US calibration privacy")
    require(set(data) == {"baseline", "active", "D_star", "anchor", "controls", "controls_accepted",
                          "decks", "fits", "storms", "v2_deviations", "sources", "changes",
                          "control_inputs", "known_gaps"},
            "US calibration report fields")


def check_us_metrics(row):
    c = row["calibration"]
    numeric = {"floor_m", "se_m", "n", "r2", "vert_above_floor_m", "ski_ac_above_floor", "ski_share"}
    def number(x):
        return x is None or (type(x) in (float, int) and math.isfinite(x))
    require(set(c) - {"shortfall"} == numeric | {"basis", "tier", "models", "gross_models", "gates", "binding_gate"}
            and all(number(c[k]) for k in numeric) and c["basis"] in {"D_star", "unverified"}
            and c["tier"] in {"pass", "discretion", "near", "fail", "unverified"}
            and row["passed"] is (c["tier"] == "pass"), "US site calibration")
    for models in (c["models"], c["gross_models"]):
        require(set(models) == {"commercial_cat", "private_tracked", "tbar"} and all(
            set(m) == {"ac_per_day", "days_without_refill"} and all(map(number, m.values()))
            for m in models.values()), "US operating models")
    require(set(c["gates"]) - {"vertical"} == {"floor", "road", "steep", "intermediate", "transport", "capacity"}
            and c["binding_gate"] in {*c["gates"], None}, "US gate names")
    for key, gate in c["gates"].items():
        require(set(gate) == {"value", "threshold", "margin", "pass"} | ({"ski_ac"} if key=="floor" else set())
                and all(number(v) for k,v in gate.items() if k!="pass")
                and (gate["pass"] is None or type(gate["pass"]) is bool)
                and gate["pass"] is row["gates"]["cat" if key=="transport" and "cat" in row["gates"] else key],
                "US calibration gate")
    if c["tier"] == "discretion" or "shortfall" in c:
        cfg = json.loads(Path(__file__).with_name("snowrecon_us_gates.json").read_bytes())
        failed = [k for k,g in c["gates"].items() if g["pass"] is False]
        missing = [k for k,g in c["gates"].items() if g["pass"] is None]
        require(len(failed) == 1 and failed[0] in {"floor", "intermediate", "vertical"}
                and row["passed"] is False and c["tier"] == ("unverified" if missing else "discretion")
                and c["binding_gate"] == (missing or failed)[0], "US shortfall verdict")
        key = failed[0]
        gate = c["gates"][key]
        value = {"floor": c["vert_above_floor_m"], "vertical": row["drop"],
                 "intermediate": row.get("return_15_25_m", row.get("return_m"))}[key]
        threshold = cfg["minimum_return_m" if key == "intermediate" else "minimum_vertical_m"]
        require(number(value) and value is not None, "US shortfall value")
        margin = float(Decimal(str(value)) - Decimal(str(threshold)))
        require(-cfg["discretion_margin_m"] <= margin < 0
                and c.get("shortfall") == dict(gate=key, value=value, threshold=threshold, margin=margin)
                and (gate["value"], gate["threshold"], gate["margin"]) == (value, threshold, margin)
                and (key == "vertical" or row["drop"] >= cfg["minimum_vertical_m"]
                     or (key == "floor" and value <= row["drop"]))
                and (missing or (c["floor_m"] is not None and c["ski_ac_above_floor"] > 0
                     and c["models"][cfg["active"]]["days_without_refill"] >= cfg["capacity_target_days"])),
                "US shortfall evidence")


def check_bitterroot(folder):
    data = payload("docs/bitterroot/index.json", json.loads((folder/"index.json").read_bytes()))
    require(set(data) == {"rows","sites","counts","floor"} and
            (data["floor"] is None or type(data["floor"]) in (float,int)), folder)
    require(set(data["counts"]) == {"singles","pairs","missing_dem"} and
            all(type(n) is int for n in data["counts"].values()), folder)
    require(set(data["sites"]) == {"USS0014C05S","USS0014C12S","USS0014C13S","USS0014D02S"}, folder)
    for site in data["sites"].values():
        require(set(site) == {"lat","lon","elev","winters","depth","storm"} and
                all(type(n) in (float,int) for n in site.values()), folder)
    numeric = set("low high drop intermediate steep sustained north capacity_days lat lon m2 "
                  "road storm public usfs wilderness return_m".split())
    files = set()
    for row in data["rows"]:
        check_us_metrics(row)
        require(set(row) == numeric | {"ids","site","cat","tbar","round_trip","gates","calibration","passed"} and
                all(type(row[k]) in (float,int) and math.isfinite(row[k]) for k in numeric) and
                row["site"] in data["sites"] and type(row["cat"]) is type(row["tbar"]) is bool and
                (row["round_trip"] is None or type(row["round_trip"]) in (int,float)), folder)
        require(set(row["gates"]) == set(row["calibration"]["gates"])
                and all(type(b) is bool or (k in ("floor","capacity") and b is None) for k,b in row["gates"].items()), folder)
        require(1 <= len(row["ids"]) <= 2 and all(re.fullmatch(r"13[0-9]{15}", p)
                                                   for p in row["ids"]), folder)
        path = folder/("BR-"+"-".join(row["ids"])+".json")
        require(path not in files, path)
        files.add(path)
        geom = json.loads(path.read_bytes())
        require(set(geom) == {"plot","lines"}, path)
        for key, kind in (("plot","Polygon"),("lines","MultiLineString")):
            g = geom[key]
            require(set(g) == {"type","coordinates"} and g["type"] == kind and
                    coordinates(g["coordinates"], 2), path)
    require(files and set(folder.glob("*.json")) == files | {folder/"index.json"}, folder)
    print(f"Checked {len(files)} Bitterroot plots and neighbor outlines.")



def check_id_sweep(folder):
    from snowrecon_id_sweep import validate, PRODUCT, STATE, LOCAL, ID_PATTERN, DECKS
    from snowrecon_swan import TIERS

    validate(folder)
    files = {"fits.json", "sources.json", "index.json", "report.json", "masks", "README.md"}
    require({p.name for p in folder.iterdir()} == files, folder)
    counties = set(
        """Ada Adams Bannock Bear_Lake Benewah Bingham Blaine Boise Bonner Bonneville Boundary Butte
        Camas Canyon Caribou Cassia Clark Clearwater Custer Elmore Franklin Fremont Gem Gooding Idaho Jefferson
        Jerome Kootenai Latah Lemhi Lewis Lincoln Madison Minidoka Nez_Perce Oneida Owyhee Payette Power
        Shoshone Teton Twin_Falls Valley Washington""".split()
    )
    counties = {s.replace("_", " ") for s in counties}
    src = json.loads((folder / "sources.json").read_bytes())
    require(set(src) == counties, folder)
    for name, entry in src.items():
        require(
            set(entry) == {"layer", "outFields", "returnCountOnly", "status"}
            and entry["layer"] in ("state", "county")
            and entry["outFields"] == (STATE if entry["layer"] == "state" else LOCAL[name])[1]
            and entry["status"]
            in ("available", "restricted", "no public layer located", "unreachable", "empty")
            and (entry["returnCountOnly"] is None or type(entry["returnCountOnly"]) is int),
            name,
        )
    keys = (
        set(
            """rows cell lat lon inside n r2 floor_m se_m unverified_cells sites passes distinct_pass_sites
        screened records tribal public private in_mask singles assemblies invalid road_reject relief_reject routed
        duplicates prior new_ids ambiguous class_unknown coverage mask sha256 shape affine high query_cells reason
        totals windows tiers also_in deck zone area parcel snowrecon_id m2 road_m public_adjacent usfs_adjacent
        station pilot_storm_days view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m
        lift calibration cat tracked gates passed floor_verdict floor_stations vert_above_snowline_m pilot_capacity_days
        score tier binding_gate geometry neighbors coordinates type feasible km round_trip_m_per_km basis winter_status
        vert_above_floor_m ski_ac_above_floor ski_share models gross_models commercial_cat private_tracked tbar
        ac_per_day days_without_refill floor road steep transport capacity vertical value threshold margin ski_ac
        shortfall gate""".split()
        )
        | set(TIERS)
        | counties
    )
    keys.update("bind_" + k for k in "floor road steep intermediate capacity vertical transport".split())
    labels = (
        set(TIERS)
        | set(DECKS)
        | set(
            "D_star west-us Polygon MultiLineString floor road steep intermediate transport capacity vertical unknown".split()
        )
    )
    labels.update(
        (
            "no high ground",
            "excluded ground",
            "coverage gap",
            "no intersections",
            "prior or ambiguous",
            "no private candidates",
            "pre-route rejects",
            "qualified",
        )
    )

    def visit(v):
        if isinstance(v, dict):
            require(set(v) <= keys, "Idaho field")
            for x in v.values():
                visit(x)
        elif isinstance(v, list):
            for x in v:
                visit(x)
        elif isinstance(v, str):
            require(
                v in labels or re.fullmatch(ID_PATTERN, v) or re.fullmatch("USS[0-9A-Z]{8}|[0-9a-f]{64}", v),
                "Idaho text",
            )
        else:
            require(v is None or math.isfinite(v), "Idaho number")

    for file in files - {"masks"}:
        text = (folder / file).read_text()
        require(
            not re.search(
                r"owner|mail_|site_|lgl_descr|home_exmpt|website|displaynam|attentionl|mailing|situs|deed|lastsell|address",
                text,
                re.I,
            ),
            file,
        )
    report = json.loads((folder / "report.json").read_bytes())
    keys.update(str(i) for i in range(391))
    for pid, decks in report.pop("also_in").items():
        require(re.fullmatch(ID_PATTERN, pid) and set(decks) <= set(DECKS), "Idaho overlap")
    visit(report)
    visit(json.loads((folder / "fits.json").read_bytes()))
    data = payload(PRODUCT, json.loads((folder / "index.json").read_bytes()))
    for row in data["rows"]:
        check_us_metrics(row)
        pid = row.pop("parcel")
        require(
            all(re.fullmatch(ID_PATTERN, k) for k in pid.split("+"))
            and row.pop("snowrecon_id") == "IDS-" + pid.replace("+", "-")
            and row["area"].endswith(", ID")
            and set(row.pop("area")[:-4].split(", ")) <= counties
            and row.pop("zone") in {"cell-" + k for k in report["windows"]},
            "Idaho parcel",
        )
    visit(data)


def check_swan(folder, *, seam=False, clearwater=False):
    from snowrecon_swan import TIERS, pass_sites
    if clearwater:
        from snowrecon_clearwater import WINDOWS, PRODUCT, check_masks
        WINDOWS = set(WINDOWS) | {"montana"}
        COUNTIES = {"Madison", "Park", "Gallatin"}
        check_masks(folder)
    elif seam:
        from snowrecon_bigbelt import WINDOWS, COUNTIES as codes
        COUNTIES = codes.values()
    else:
        from snowrecon_swan import WINDOWS, COUNTIES, verdict

    labels = set(WINDOWS) | set(TIERS) | set("D_star Polygon MultiLineString west-us floor road steep intermediate transport capacity vertical".split())
    keys = set("""n r2 floor_m se_m basis bounds center fits windows totals tiers sites screened passes distinct_pass_sites
        rows records tribal_features tribal public private in_mask singles assemblies invalid road_reject relief_reject routed
        deck zone area parcel snowrecon_id lat lon m2 road_m public_adjacent usfs_adjacent station pilot_storm_days
        view_rays low high drop intermediate return_15_25_m steep_sustained steep_max_run_m lift calibration cat tracked
        gates passed floor_verdict floor_stations vert_above_snowline_m pilot_capacity_days score tier binding_gate
        wilderness scenic roadless geometry neighbors coordinates type feasible km round_trip_m_per_km
        vert_above_floor_m ski_ac_above_floor ski_share models gross_models commercial_cat private_tracked tbar
        ac_per_day days_without_refill floor road steep transport capacity vertical value threshold margin ski_ac
        shortfall gate""".split()) | set(WINDOWS) | set(TIERS)
    if seam:
        keys.update({"ring", "above_floor", "also_in", "floor_rejects"})
    keys.update("bind_" + k for k in "floor intermediate capacity transport vertical road steep".split())

    if clearwater:
        labels.update({"unknown", "Clearwater, ID", "Latah, ID"})
        keys.update("above_floor winter_status prior new_ids ambiguous".split())
        keys.update(k.replace("bind_", "binding_") for k in list(keys) if k.startswith("bind_"))

    def visit(item):
        if isinstance(item, dict):
            require(set(item) <= keys, "Swan field " + str(set(item) - keys))
            for value in item.values():
                visit(value)
        elif isinstance(item, list):
            for child in item:
                visit(child)
        elif isinstance(item, str):
            require(item in labels or (clearwater and re.fullmatch(
                        r"(?:CW-(?:ID|MT)-)?(?:[A-Z]{2}[A-Z0-9]{12}|[0-9]{17})(?:[-+](?:[A-Z]{2}[A-Z0-9]{12}|[0-9]{17})){0,2}", item))
                    or re.fullmatch(r"MT-[A-F0-9]{16}|[0-9]{17}(?:[+][0-9]{17})*|USS[0-9A-Z]{8}", item)
                    or (item.endswith(", MT") and set(item[:-4].split(", ")) <= set(COUNTIES)), "Swan text")
        else:
            require(item is None or math.isfinite(item), "Swan number")

    files = {"fits.json", "report.json", "index.json", "README.md"}
    extra = {"masks", "mt-mask.json", "mt-fits.json", "sources.json"} if clearwater else set()
    require({p.name for p in folder.iterdir()} == files | extra, folder)
    for path in (folder / name for name in files):
        text = path.read_text()
        require(not re.search(r"owner|mail_|situs_|site_add|propertycardlink|coparcel_url|geocode|svc[.]mt[.]gov/msl/cadastral", text, re.I), path)
        if path.suffix == ".json":
            data = json.loads(text)
            visit(payload(PRODUCT, data) if clearwater and path.name == "index.json" else data)
    data = json.loads((folder/"index.json").read_bytes())
    for r in data["rows"]:
        check_us_metrics(r)
        if clearwater:
            state = "MT" if r["zone"] == "montana" else "ID"
            require(r["snowrecon_id"] == "CW-" + state + "-" + r["parcel"].replace("+", "-")
                    and r["area"].endswith(", " + state) and r["winter_status"] == "unknown", "Clearwater row")
        if seam or clearwater:
            from snowrecon_bigbelt import us
            measured = dict(r["calibration"], road_m=r["road_m"], steep_sustained=r["steep_sustained"],
                            return_15_25_m=r["return_15_25_m"], transport=r["cat"]["feasible"])
            if r["drop"] < us.CFG["minimum_vertical_m"]:
                measured["drop"] = r["drop"]
            decision = us.evaluate(measured)
            require(decision["gates"] == r["calibration"]["gates"], "Seam gates")
        else:
            decision = verdict(r)
        require(decision["tier"] == r["tier"] and decision["binding_gate"] == r["binding_gate"]
                == r["calibration"]["binding_gate"]
                and decision.get("shortfall") == r["calibration"].get("shortfall"), "Swan gate decision")
        require(r["tier"] == r["calibration"]["tier"] and r["passed"] is (r["tier"] == "pass")
                and r["zone"] in WINDOWS and re.fullmatch(
                    r"[A-Z]{2}[A-Z0-9]{12}(?:[+][A-Z]{2}[A-Z0-9]{12}){0,2}" if clearwater and state == "ID"
                    else r"[0-9]{17}(?:[+][0-9]{17})*", r["parcel"]), folder)
    require(data["distinct_pass_sites"] == len(pass_sites(data["rows"])), folder)
    print("Checked Montana window fits, parcels and outlines", len(data["rows"]))


def check_swmt(folder):
    zones = set("""flint-creek-north flint-creek-west anaconda-west pintler-south big-hole-north
        wise-river tobacco-root-south deer-lodge-west flint-creek-southwest pioneer-elkhorn
        pioneer-argenta pioneer-hecla tobacco-root-pony tobacco-root-sheridan highland
        flint-creek-philipsburg flint-creek-georgetown big-hole pintler-east boulder-basin wickes""".split())
    counties = {"Beaverhead", "Madison", "Silver Bow", "Deer Lodge", "Granite", "Jefferson"}
    labels = zones | set("Feature FeatureCollection Polygon west-us pass near unverified D_star floor capacity intermediate".split())
    tokens = re.compile(r"SWMT-[A-F0-9]{16}|[0-9]{17}(?:[+][0-9]{17})*|USS[0-9A-Z]{8}|[0-9]+:[A-Z]{2}:SNTL|[a-f0-9]{64}")
    expected = {"index.json", "report.json", "index.html", "README.md"}
    expected.update(name + suffix for name in zones for suffix in (".json", ".geojson"))
    require({p.name for p in folder.iterdir()} == expected, folder)

    def validate(item, path):
        if isinstance(item, dict):
            for key, value in item.items():
                require(key in zones or key in counties or re.fullmatch(
                    r"[a-zA-Z0-9_]+|dem/USGS_13_n[0-9]{2}w[0-9]{3}[.]tif|tl_2025_30[0-9]{3}_roads[.]zip", key), path)
                validate(value, path)
        elif isinstance(item, list):
            for value in item:
                validate(value, path)
        elif isinstance(item, str):
            require(item in labels or tokens.fullmatch(item) or
                    (item.endswith(", MT") and set(item[:-4].split(", ")) <= counties), path)
        elif isinstance(item, float):
            require(math.isfinite(item), path)

    for path in folder.iterdir():
        text = path.read_text()
        require(not re.search(r"PropertyDetails|svc[.]mt[.]gov|owner|address|recipient|mailing|email|phone",
                              text, re.I), path)
        if path.suffix in (".json", ".geojson"):
            data = json.loads(text)
            validate(data, path)
            for row in data.get("rows", []):
                check_us_metrics(row)
                require(re.fullmatch(r"[0-9]{17}(?:[+][0-9]{17})*", row["parcel"])
                        and row["zone"] in zones and row["tier"] in {"pass", "near", "unverified"}
                        and row["tier"] == row["calibration"]["tier"], path)
    print("Checked SW Montana data and map across", len(zones), "windows")


def check_inholdings(data):
    """Only cadastral IDs, fixed geographic labels, numeric metrics and outlines."""
    data = payload("docs/snowrecon_inholdings.json", data)
    zones = {'MT': ('Silver Bow', 'USS0012D09S', r'01[0-9]{15}'),
             'WY': ('Lincoln', 'USS0010G25S', r'[0-9]{4}-[0-9]{3}-[0-9]{2}-[0-9]{3}'),
             'ID': ('Valley', 'USS0016E11S', r'RP[A-Z0-9]{12}')}
    fields = set(('deck snowrecon_id parcel area lat lon m2 road_m usfs_adjacent public_adjacent '
                  'station pilot_storm_days floor_m se_m floor_stations vert_above_snowline_m view_rays low high drop intermediate return_15_25_m '
                  'steep_sustained steep_max_run_m lift pilot_capacity_days cat tracked score gates passed '
                  'floor_verdict geometry deck_rank calibration').split())
    require(set(data) == {'screened', 'rows'} and set(data['screened']) == set(zones)
            and all(type(n) is int for n in data['screened'].values()), 'western counts')
    for v in data['rows']:
        check_us_metrics(v)
        require(set(v) == fields and v['deck'] == 'west-us', 'western fields')
        state = v['area'][-2:]
        county, station, pattern = zones[state]
        require(v['area'] == county+', '+state and v['station'] == station
                and re.fullmatch(pattern, v['parcel'])
                and v['snowrecon_id'] == 'WEST-'+state+'-'+v['parcel']
                and v['floor_verdict'] in ('pass', 'fail', 'marginal', 'unverified'), 'western labels')
        geom = v['geometry']
        require(set(geom) == {'type', 'coordinates'} and coordinates(
            geom['coordinates'], {'Polygon': 2, 'MultiPolygon': 3}[geom['type']]), 'western outline')
        gates = v['gates']
        require(set(gates) == set('floor vertical road steep intermediate cat capacity'.split())
                and gates['floor'] is {'pass': True, 'fail': False}.get(v['floor_verdict'])
                and all(type(b) is bool or (k=='capacity' and b is None) for k, b in gates.items() if k != 'floor'), 'western gates')
        for key in ('cat', 'tracked'):
            require(set(v[key]) <= {'feasible', 'km', 'round_trip_m_per_km'}
                    and all(type(n) in (bool, int, float) for n in v[key].values()), 'western route')
        for key in fields - set('deck snowrecon_id parcel area station floor_verdict geometry gates cat tracked calibration'.split()):
            if key in ('floor_m', 'se_m', 'vert_above_snowline_m') and v['floor_verdict'] == 'unverified':
                require(v[key] is None, 'unverified western floor')
            else:
                require(type(v[key]) in (int, float, bool) and math.isfinite(v[key]), 'western metric')


def check_honshu_pairs():
    # Independently reviewed public-coordinate MOJ labels and geometry only.
    # Fail closed on any change until the new labels and fields are reviewed.
    from hashlib import sha256

    from snowrecon_inputs import HONSHU_PAIRS, cached_payload

    data = cached_payload(HONSHU_PAIRS)
    fields = {"所在", "地番", "geometry", "ha", "hoan_pct", "kokuyu_pct", "private_plan_pct"}
    for row in data["rows"] + data["extensions"]:
        if "parcels" in row:
            parcels = row["parcels"]
            for lot in parcels:
                require({"所在", "地番", "geometry"} <= set(lot) <= fields, "Honshu parcel fields")
                require(set(lot["geometry"]) == {"type", "coordinates"}, "Honshu geometry fields")
        else:
            require(set(row) == {"所在", "地番", "first"}, "Honshu excluded extension fields")
            parcels = [row]
        for lot in parcels:
            require(isinstance(lot["地番"], str) and re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", lot["地番"]),
                    "Honshu MOJ number")
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    require(sha256(encoded.encode()).hexdigest() ==
            "1749179e662c47a141cd9c13a161b2420a81677df1a25800f60f6018bcd8765f", HONSHU_PAIRS)
    print("Checked reviewed Honshu cadastral bundle.")


def check_preview_search():
    from snowrecon_inputs import PREVIEW_SEARCH, cached_payload
    data = cached_payload(PREVIEW_SEARCH)
    require(set(data) == {"towns", "scenarios", "tiles", "slots", "sites"}, "preview sections")
    require(all(type(data[k]) is int for k in ("tiles", "slots")), "preview budget")
    for mode in data["scenarios"]:
        require(set(mode) == {"switches", "searched", "replayed"} and
                set(mode["switches"]) <= {"Kamikawa", "return_graded", "tbar_flag"} and
                all(type(mode[k]) is int for k in ("searched", "replayed")), "preview counts")
    stages = {"component", "component_trim", "bst", "resume", "resume_trim"}
    stops = set("limit repeat geometry blocked not_uphill coverage road floor relief return steep cat "
                "corridor passed shared_lot audit".split())
    numeric = set("coverage_ratio relief_1a median p25 steep graded_3m graded_5m road_m skip".split())
    hashes = {"outline", "dem1a_sha256"}
    for name, t in data["towns"].items():
        require(name in "上富良野町 美瑛町 富良野市 中富良野町 占冠村 留寿都村 赤井川村 小樽市 伊達市 壮瞥町".split(),
                "preview town")
        require(t.keys() <= set("cells stages trials inventory growth run76 marginal band lower_pass".split()),
                "preview funnel")
        require(all(type(t[k]) is int for k in {"cells", "run76", "marginal"} & t.keys())
                and all(type(n) in (int, float) for n in t.get("band", []))
                and all(re.fullmatch(r"[0-9]{8}", v) for v in t.get("lower_pass", [])), "preview cells")
        for key, allowed in (("inventory", "lots clearable components area relief missing"),
                             ("growth", "parcels clear bases base_only protection")):
            require(all(k in allowed.split() and type(n) is int for k,n in t.get(key, {}).items()), "preview inventory")
        require(t["stages"].keys() <= stages and all(k in stops and type(n) is int
                for stats in t["stages"].values() for k,n in stats.items()), "preview stages")
        for r in t["trials"]:
            require(r.keys() <= numeric | hashes | set("stage gate msr graded floor tbar cat station".split()) and
                    r["stage"] in stages and r["gate"] in stops and
                    all(re.fullmatch("[0-9a-f]{64}", r[k]) for k in hashes & r.keys()) and
                    all(r[k] is None or type(r[k]) in (int, float) for k in numeric & r.keys()) and
                    all(v is None or type(v) in (int, float) for k in ("msr", "graded") for v in r.get(k) or []) and
                    r.get("floor") in (None, "pass", "fail", "marginal") and
                    all(type(r[k]) is bool for k in {"cat", "tbar"} & r.keys()) and
                    r.get("station") in stops | {None, "consensus", "snow", "forest", "land_use", "chiban", "tbar"},
                    "preview measurements")
    # Site publication requires a separate reviewed lot and deck allowlist.
    require(data["sites"] == [], "unreviewed preview parcels")


def check_snake_schell(folder):
    """A stopped screen can only publish aggregate counts and centroid fits."""
    fits = json.loads((folder / "fits.json").read_bytes())
    report = json.loads((folder / "report.json").read_bytes())
    require(json.loads((folder / "plots.json").read_bytes()) == {"rows": []}, "White Pine shard")
    require(set(report) == {"zones", "passes", "distinct_pass_sites"} and
            report["passes"] == report["distinct_pass_sites"] == 0 and
            set(report["zones"]) == set(fits) == {"Snake South", "Snake North", "Schell Creek"},
            "White Pine report")
    counts = set("terrain_cells screened outside tribal public private_proxy above_floor_minus_se "
                 "above_floor assemblies passes distinct_pass_sites discretion near unverified".split())
    for name, f in fits.items():
        require(set(f) == set("bounds lat lon n r2 floor_m se_m basis".split()) and
                f["basis"] in ("D_star", "unverified") and len(f["bounds"]) == 4 and
                all(type(x) in (float, int) and math.isfinite(x) for x in
                    [*f["bounds"], f["lat"], f["lon"], f["n"]]) and
                all(f[k] is None or type(f[k]) in (float, int) and math.isfinite(f[k])
                    for k in ("floor_m", "se_m", "r2")), "White Pine fit")
        r = report["zones"][name]
        require(set(r) == counts | {"max_private_m"} and
                all(type(r[k]) is int and r[k] >= 0 for k in counts) and
                (r["max_private_m"] is None or type(r["max_private_m"]) is float and
                 math.isfinite(r["max_private_m"])), "White Pine totals")


def check_honshu_ledger(data=None, packet=None, p2=None, corridors=None):
    import csv
    import hashlib
    import io
    from snowrecon_inputs import HONSHU_LEDGER, HONSHU_PACKET, IWATE_P2, HONSHU_CORRIDORS_B, cached_payload, RETURN_MIN, HONSHU_GATES

    margin = json.loads((DOCS.parent / HONSHU_GATES).read_bytes())["discretion_margin_m"]

    if data is None:
        data = cached_payload(HONSHU_LEDGER)
    if packet is None:
        packet = (DOCS.parent / HONSHU_PACKET).read_text()
    forbidden = re.compile(r"所有者|氏名|住所|owner|name_of|address|holder", re.I)

    def inspect(item):
        if isinstance(item, dict):
            for key, value in item.items():
                require(not forbidden.search(key), "Honshu restricted field")
                inspect(value)
        elif isinstance(item, list):
            for value in item:
                if isinstance(value, (dict, list)):
                    inspect(value)

    if p2 is None:
        p2 = cached_payload(IWATE_P2)
    inspect(data)
    from snowrecon_honshu_ledger import validate_evidence
    data = validate_evidence(data)
    inspect(p2)
    if corridors is None:
        corridors = cached_payload(HONSHU_CORRIDORS_B)
    inspect(corridors)
    companion = (DOCS.parent / HONSHU_CORRIDORS_B.replace(".json", "_packet.csv")).read_text()
    require(corridors["status"] == data["acceptance"] == "pending acceptance", "Honshu acceptance")
    for corridor in corridors["corridors"]:
        for p in corridor.get("lot_cover", []):
            require(set(p) == {"所在", "地番", "base_low"} and
                    re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"]), "corridor lot")
    require(set(p2) == {"towns", "acceptance"} and p2["acceptance"] == data["p2_acceptance"] ==
            "pending acceptance", "Iwate pending acceptance")
    require(set(p2["towns"]) == set("03366 03303 03213 03214 03301 03302 03201 03216 03483".split()),
            "Iwate P2 municipalities")
    for town in p2["towns"].values():
        require(set(town) == {"polygons", "joined", "join_rate", "plan_m2", "coverage",
                "public_or_contract_m2", "sample", "agree", "status"}, "Iwate P2 aggregate fields")
        require(all(type(v) in (float, int) and v >= 0 for k, v in town.items() if k != "status")
                and town["status"] in ("hold", "pending acceptance"), "Iwate aggregate values")
    require(data["station_node"] == 3647437876, "Morioka station")
    for code, counts in data["extension"].items():
        require(re.fullmatch(r"0[235][0-9]{3}", code) and set(counts) <= set((
            "numbered size snow_sample unmeasured_mesh pairs screened forest_or_farm land assemblies "
            "first_stops growth subsets terrain_pass source_unavailable unmeasured pair_cap_omitted").split()), "extension funnel")
        require(all(type(v) is int and v >= 0 for k, v in counts.items() if k != "first_stops"),
                "extension counts")
    require(set(data) == {"rows", "alternatives", "overlap", "packet", "dem1a_tiles", "extension", "station_node",
                          "inquiries", "p2_acceptance", "acceptance", "discretion_margin_m",
                          "ingest", "uncapped", "tail_tiles_reserved"}, "ledger fields")
    require(0 <= data["dem1a_tiles"] <= 3000, "Honshu tile budget")
    fields = set(("key code lane origin stage site registry gates snow_v1 snow_v2 snow_cm dem provisional tier shortfall_m label snow_status "
                  "snow_g02_12_v1 snow_g02_12_v2 snow_g02_22_v1 snow_g02_22_v2 snow_g02_22_cm "
                  "p2 p2_coverage public_or_contract_30m p1_fallback morioka low road_m relief_m return_m steep_m robustness first_stop tile_ids a13_09_outside_30m").split())
    allowed = {"registry", "relief", "steep", "return", "snow", "road", "provisional", "robustness",
               "low_outside_base", "no_dem", "tile_budget", "snow_fail_g02_22", "snow_unverified_g02_22", "p2_block", "land", "discretion", "p25", "incomplete_grids", "provisional_dem"}
    uncapped = set()
    for item in data["uncapped"]:
        require(isinstance(item, dict) and set(item) == {"code", "key", "first_stop"}
                and item["code"] in ("03366", "05464")
                and isinstance(item["key"], str) and re.fullmatch("[0-9a-f]{64}", item["key"])
                and item["key"] not in uncapped
                and item["first_stop"] in allowed | {"national", "farm", "no_base"}, "uncapped audit")
        uncapped.add(item["key"])
    require(len(uncapped) == 408, "uncapped inventory")
    for counts in data["extension"].values():
        require(set(counts["first_stops"]) <= allowed and all(type(n) is int and n >= 0
                for n in counts["first_stops"].values()), "extension stops")
    seen = set()
    for group in ("rows", "alternatives"):
        for row in data[group]:
            expected = fields | ({"parcels"} if group == "rows" else set())
            require(set(row) - {"growth", "discretion_review", "vertical"} == expected, "Honshu row fields")
            require(row["tier"] in ("pass", "discretion", "unverified", "fail") and row["registry"] == {"status": "hold"},
                    "Honshu pending tier")
            snow = row["snow_g02_22_v2"]
            connected = row["return_m"]
            connected_ok = row["gates"]["G6"] is True or (
                row["gates"]["G6"] is False and row["tier"] in ("discretion", "unverified")
                and connected is not None and RETURN_MIN - margin <= connected < RETURN_MIN)
            require(row["snow_status"] == (snow if snow in ("pass", "fail") else "unverified")
                    and (row["tier"] == "fail" or (connected_ok and
                         row["snow_status"] == ("unverified" if row["tier"] == "unverified" else "pass"))),
                    "Honshu snow and connected return")
            if "discretion_review" in row:
                review = row["discretion_review"]
                require(set(review) == {"tier", "cutoff_m", "misses", "snow", "other_gates"}
                        and review["tier"] in ("discretion", "fail", "unverified")
                        and review["snow"] in ("pass", "fail", "unverified")
                        and set(review["other_gates"]) <= set(row["gates"])
                        and set(review["misses"]) <= {"G4", "G6"}, "Honshu discretion review")
                for miss in review["misses"].values():
                    require(set(miss) == {"tier", "measured_m", "shortfall_m"}
                            and miss["tier"] in ("discretion", "fail")
                            and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", miss["shortfall_m"]), "Honshu shortfall")
            require(row["key"] not in seen and re.fullmatch("[0-9a-f]{64}", row["key"]), "ledger fingerprint")
            seen.add(row["key"])
            require(row["p2"] in (("hold", "clear", "block") if row["code"].startswith("03") else ("n/a",))
                    and all(type(v) in (int, float) and 0 <= v <= 1 for v in row["p2_coverage"]), "P2 result")
            require(row["morioka"] is None or set(row["morioka"]) ==
                    {"km", "inside_80km", "station_snap_m", "base_snap_m"}, "Morioka route")
            require(all(row[f"snow_g02_{edition}_v{version}"] in (None, "pass", "fail", "marginal")
                        for edition in (12, 22) for version in (1, 2)), "snow diagnostics")
            require(row["registry"] in ({"status": "hold"}, {"status": "confirmed_clear"},
                                        {"status": "confirmed_block"}), "registry status only")
            require(row["lane"] in ("strict", "base+ski-through") and row["origin"] in ("A", "B", "ledger", "A-snowbelt", "A-corridors", "B-corridors")
                    and row["first_stop"] in allowed, "Honshu lane or stop")
            require(set(row["gates"]) == {f"G{i}" for i in range(9)}
                    and all(v is None or type(v) is bool for v in row["gates"].values()), "Honshu gates")
            require(row["robustness"] is None or set(row["robustness"]) ==
                    {"median_m", "p25_m", "max_steep_m", "passed"}, "Honshu robustness")
            if "growth" in row:
                g = row["growth"]
                require(set(g) == {"attempts", "stops", "best"} and
                        sum(g["stops"].values()) == g["attempts"] <= 200, "growth attempts")
                require(set(g["stops"]) <= allowed | {"national", "farm", "disconnected_base",
                        "land_permit", "land_blocked", "land_unknown", "land_unavailable"}, "growth stops")
            for p in row.get("parcels", []):
                require(set(p) == {"所在", "地番", "geometry", "through", "area_m2"}, "ledger parcel fields")
                require(re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"]), "ledger MOJ number")
                require(set(p["geometry"]) == {"type", "coordinates"} and p["geometry"]["type"] == "Polygon"
                        and coordinates(p["geometry"]["coordinates"], 2), "ledger polygon")
    table = list(csv.reader(io.StringIO(packet)))
    require(table and not any(forbidden.search(k) for k in table[0]), "Honshu restricted CSV column")
    require(table[0] == ["key", "rank", "municipality_code", "所在", "地番", "area_m2", "lane", "checks"],
            "Honshu packet columns")
    rows = {r["key"]: r for r in data["rows"]}
    expected = []
    labels = set()
    def eligible(row):
        return row["snow_g02_22_v2"] == "pass" and row["tier"] in ("pass", "discretion")

    for rank, key in enumerate(data["packet"], 1):
        require(key in rows and eligible(rows[key]), "packet eligibility")
        row = rows[key]
        for p in row["parcels"]:
            label = row["code"], p["所在"], p["地番"]
            if p["through"] or label in labels:
                continue
            labels.add(label)
            checks = "乙区 地上権/分収" if row["p2"] == "clear" else "甲区 owner class; 乙区 地上権/分収"
            expected.append([key, str(rank), *label, str(p["area_m2"]), row["lane"], checks])
    for key in data["inquiries"]:
        row = rows[key]
        require(eligible(row) and row["p2"] == "hold" and p2["towns"][row["code"]]["status"] == "hold", "inquiry hold")
        for p in row["parcels"]:
            label = row["code"], p["所在"], p["地番"]
            if not p["through"] and label not in labels:
                labels.add(label)
                expected.append(["", "", *label, "", "", "岩手県森林整備課 県有林または分収の有無（はい／いいえ）"])
    require(table[1:] == expected, "Honshu packet content")
    # Pin reviewed public labels and measurements, including all free text and nested values.
    encoded = json.dumps([data, p2, corridors, companion], sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    require(hashlib.sha256(encoded).hexdigest() == "73596f35875474c0f21c56dbb0bfcedf0d1fa4c00fae81ba926fc21deaa83320", "reviewed Honshu ledger")
    print("Checked Honshu ledger and", len(labels), "lookup labels.")


def check_disposals(root=DOCS.parent):
    """Pin every reviewed field, free-text value, URL and CSV byte, including input stamps."""
    import hashlib
    for name, digest in (
        ("docs/snowrecon_honshu_disposals.json", "404e085fe2286ef33120ca3aee3869b8449f96d1ec988d8c73cfd14c4d5c7b68"),
        ("docs/snowrecon_honshu_disposals_packet.csv", "6d2b06394ee0d96837001307e7888605bfbd317f873a72e7b86abe59f9c858e8"),
        ("scripts/snowrecon_honshu_disposals_sources.json", "c48d0e4bc6eda14403dd5ae24de55fd7aedcacdb49b5adbe1a9f7a55ebe60eac"),
    ):
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, "unreviewed disposal data")


def check_sierra_west(folder):
    import hashlib
    expected = {
        "fits.json": "3c41f4ca6d50cccc53d014a998c05c495cb7192c199845a1fe3e7852127ce0db",
        "mask.json": "2ca6909f3e72ecc0411312741a17d6c8f126a7328a63ef1ec76ecce446ea2aea",
        "plan.json": "e904472d82daad279d8d40c9e4eb36cd40a67ed74f1dd899dc30fa686bbd51a5",
        "plots.json": "19303ae2d6b2290f129e276ade481f930e5ed20908a8c63fa441a91c7e224257",
        "report.json": "e0cdb531f9da3da894e2dba43b65b525c1b9b2d82a48451058eb503dfd4f2747",
    }
    require({p.name for p in folder.iterdir()} == set(expected) | {"masks","README.md","deck.js"}, "Sierra inventory")
    for name, digest in expected.items():
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest, "Sierra data")
    parts = json.loads((folder/"mask.json").read_bytes())["parts"]
    require({p.name for p in (folder/"masks").iterdir()} == {r["key"]+".bin" for r in parts}, "Sierra masks")
    for part in parts:
        path = folder/"masks"/(part["key"]+".bin")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == part["sha256"], "Sierra mask")


def check_nv_sweep(folder):
    import hashlib
    # Pin the reviewed JSON, including the digest and dimensions of every packed mask.
    expected = {
        "fits.json": "b8e700a3f8ddbb3e062193306cd35fd379757e808c0a09a6ab46b894542afdba",
        "index.json": "5747bdc1f535ec310e64381e856764249a4da75395f98f9527b925d434684ea9",
        "plan.json": "b5ecbc0874ffe0870e016611c8c913f68f63d3aa321c43afe73b89e378251bc5",
        "report.json": "f558a2b765f398af61244a70a5f57a957cc098999a9d703a6134416d2a4951e4",
        "r0-newcells.json": "3a318622c0ce9c494d244fc0cf3d073cf9fe80610848d1a726db1a6f75998b04",
        "r0-newcells/plan.json": "8510cecc5b731aa432b6ed19b844711d7f9a73ef8a40ca2a9cf56fe0efe5e221",
        "r0-newcells/report.json": "253e5edeeebe49a0ba0275b9d7e95970e0df3e95cc523c047c9a58cf1f06d2d7",
        "r0-newcells/sources.json": "ad40c660871c919fffc102e81e358cee16deb3dd246318d3412e21f00da31e93",
    }
    public_files = {str(p.relative_to(folder)) for p in folder.rglob("*")
                    if p.is_file() and p.parent != folder/"masks"}
    require(public_files == set(expected), "Nevada sweep inventory")
    for name, digest in expected.items():
        require(hashlib.sha256((folder/name).read_bytes()).hexdigest() == digest, "Nevada sweep data")
    report = json.loads((folder/"report.json").read_bytes())
    masks = {k+".bin":w["sha256"] for k,w in report["windows"].items() if w["dem_source"]}
    require({p.name for p in (folder/"masks").iterdir()} == set(masks), "Nevada mask inventory")
    for name, digest in masks.items():
        require(hashlib.sha256((folder/"masks"/name).read_bytes()).hexdigest() == digest, "Nevada mask")


def check_nvca_assemblies(folder):
    import hashlib
    # Pin the reviewed inventory, route measurements and adjacency evidence.
    expected = {
        "index.json": "9c88b00d37a8f8c6ed12a5a8c538aac58d890eebf2771d383a94c9c051ef4321",
        "report.json": "cef66053aa60561222040fb1aa5bfa7e52db7e81ad0677a6959a845108f775b4",
        "seeds.json": "5a222f124c264e1eb37ed22409df242d83d214dcce77fd0051fd2293bdd1d608",
    }
    require({p.name for p in folder.iterdir()} == set(expected) | {"deck.js", "README.md"},
            "Nevada assemblies inventory")
    for name, digest in expected.items():
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest,
                "Nevada assembly evidence")
    for row in json.loads((folder / "index.json").read_bytes())["rows"]:
        check_us_metrics(row)


def check_nv_shadow(root):
    """Pin reviewed diagnostic inputs, rows and geometry, including nested keys."""
    import hashlib
    reviewed = {
        "data/nv_shadow/relief.json": "8fe4627f6b87885dd5137bbb462e10b5651bd1e44908e7852c8a6e5be2877210",
        "data/nv_shadow/sources.json": "b5cfede38c97fa90a5f1d09aaf3f9d504411fe0a5929716941c64337f9520f32",
        "data/snowrecon_us_nv_shadow.json": "e1ed0735b7b26e6ce146b61dafb20c4e18ca4b9d511a956519b075297c74c5bf",
        "docs/nevada/terrain_shadow.json": "1c4864da6aa26f9ee614e2d22cbb5483a1dad65a3a88c6e10015c8e44ec1fcc1",
    }
    for name, expected in reviewed.items():
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, "Nevada shadow " + name)


def check_base_usfs_study():
    import hashlib
    expected = {
        "data/snowrecon_us_base_usfs_shadow_2.plan.json": "6c2a2f31c20261c2c33d0081faf7707919d3ebea5512372821177af44a2145a4",
        "data/snowrecon_us_base_usfs_shadow_2.json": "8ba1977eb828f9f89a4a56e5284b9cb36f6d9cc7479723cdfbdfd0f1531beb82",
        "docs/snowrecon_us/base-usfs/index.json": "d2b463602e812956a72dea3a7e1b2439936506f783fa2ad6e3224e8b26fec6cd",
    }
    folder = DOCS / "snowrecon_us/base-usfs"
    require({p.name for p in folder.iterdir()} == {"index.json", "deck.js", "README.md"}, "USFS study inventory")
    for name, digest in expected.items():
        require(hashlib.sha256((DOCS.parent / name).read_bytes()).hexdigest() == digest, "USFS study evidence")


def check_wy_rescreen():
    import hashlib
    for name, digest in {
        "rescreen/report.json": "72d54cf2ba4bca73f078c17756872d7ab43c312cf536c9bffe058eefd8e30bff",
        "rescreen.json": "d54594f571f93d9d073e50361e3ea1a1a4c737551fd432e155b51e3f5d555ec7",
    }.items():
        require(hashlib.sha256((DOCS / "snowrecon_us/wy-sweep" / name).read_bytes()).hexdigest() == digest,
                "Wyoming lowered-floor evidence " + name)


HONSHU_CLOSED_DIGESTS = {
    "scripts/snowrecon_honshu_amx_nearmiss_sources.json": "6ad731d625cce785f803101c822ddc3df5969e8dbbba68952f469538da477d0f",
    "docs/snowrecon_honshu_amx_nearmiss.json": "ff5349a0777d4216ca10a79a86549e11eb41784ea25cc1257cb65e597f77ab12",
    "scripts/snowrecon_honshu_amx_south_sources.json": "3554a47619da118e14565234ba8d50e92b874f0a190fa4f4dd71947938e11886",
    "docs/snowrecon_honshu_amx_south.json": "718f1e7df9b73f45a648fb4d4ea5e2162912a34f4567c20ffa411750eedf9b5b",
    "scripts/snowrecon_honshu_amx_belt_sources.json": "d665a6eb32eefd885531572ca02ad575ccce631b80140781b744f8277f03a59d",
    "docs/snowrecon_honshu_amx_belt.json": "f81b50913f4601b499a44d049bffdcf9a8588b0d83d209328410afa128420666",
    "docs/snowrecon_honshu_reopen.json": "47bb083a8e1959eb064d57ba9a05bcf104f27b7c979ad4d4e55edef98e9756ba",
    "scripts/snowrecon_honshu_reopen_queue.json": "a0a59d4a7b2a66bdc20b15d428f2332731b552ad9bac8b5d7fd133fbf911558b",
    "scripts/snowrecon_honshu_reopen_sources.json": "a9e1271d01e3bf1d62694448727e8836f76c8bf2ae9e4e9d69959a1353644997",
    "scripts/snowrecon_sugawa_sources.json": "0dc0b64864d12f90eccc3b3909e581b776f3febaba3812a2a7894bf6ddb2da56",
    "scripts/snowrecon_sugawa_resort_history_sources.json": "24d558509f4c8e3dd6c23817b2dc03d08c97dbd31e4063159c4d53c75cc519d2",
    "scripts/snowrecon_sugawa_canopy_sources.json": "1cb8e1a47158d2d05639e8f37e984dddfab82c89e9b0fb57c36548c5b3e81a4a",
    "docs/snowrecon_honshu_actions.csv": "b62253e6c5f83beebf9dc91bdf212b98270cf3f756ebbc44e66d9c614dad7eb7",
    "docs/snowrecon_sugawa_resort_history.json": "9aa9aef474a1a92830193c3a0eb0159cd7c3b1138300753c2604532c65138e26",
    "docs/snowrecon_sugawa_canopy.json": "df893e3eebf52d070c3c671f31b2614938a49977f71a7071b7fc61d352bd3abf",
    "docs/snowrecon_sugawa_access_staged.json": "837c8add4076c0b5e9f5ee406dd28bcd8f288d1f332b8f49d0ccc7941f3c0c99",
    "docs/snowrecon_honshu_closeout.json": "62ca64c1f17cbb0ae75cfa92cca3840b1a7cfacbaed76da7197a914bdccfb9e3",
    "docs/snowrecon_honshu_belt_sweep.json": "a7bc93c386c1800dccee1420426941a83303af58a07ee3e655eb37533a05005a",
    "docs/snowrecon_honshu_belt_sweep_packet.csv": "cfb72d5f9ddfa270148021ed9603047b5d96b499c2b2cb46e022c8996db4357a",
    "scripts/snowrecon_honshu_belt_sweep_sources.json": "52165d07463bb24eaf549c23daec699a3caf34ab9e1ec0ffa5058e881b419d5a",
    "docs/snowrecon_tsukioka_canopy.json": "f6cadeb8bb5c9e4407ff7f34b2db3aabbb65408cf1dfb7eecc654e1e01ffbbe9",
    "scripts/snowrecon_tsukioka_canopy_sources.json": "f4e2f0701f82960e0a06185c7760acc765c1b3a98b14a3c80cdb76a53cd95a76",
    "scripts/snowrecon_honshu_dem5a_tiles.json": "69efc97f009496ec071f373dd4e9fe955e7f0bda7ee9ce998b9eeeb10b5a2e09",
    "docs/snowrecon_honshu_dem5a.json": "052f436fc4e668aecdd709c51cb4e1de62fdcaf3bfc9d967b6db812f8db0ea6d",
    "scripts/snowrecon_honshu_amx_sources.json": "031e3ee7a6cadb46dfa7ea4f30ce745f642f4c2bfee06c8e19009b99b1989100",
    "docs/snowrecon_honshu_amx.json": "7ae0c49373b1cab440686200cc6df45e072e1256b97b881a94ccb530cc731218",
    "scripts/snowrecon_honshu_nishiwaga_tiles.json": "b1cddecea2b1a26c92ab2ba5a6ccad3f87cc8768b3a48914e6b7eca410243cf8",
    "docs/snowrecon_honshu_cardlots.json": "4e129f9b304cf835a7792c58b55be331bfe5f27300298ecef673029aab97c674",
    "scripts/snowrecon_honshu_sweep_resume_sources.json": "a6c9327b6e23c5df5358ed1e9443a588027936ce0532b7967b19767659592ded",
    "docs/snowrecon_honshu_sweep.json": "a05a26d89726417a36eecf92dcbdbbd8a51ec8dcbb34d3cc6879c81d15917821",
    "scripts/snowrecon_honshu_sweep_sources.json": "deb7ed7a11d6fbc91c51e42e55908f513d4144e12ef7176fb5e02af0ad049f32",
    "docs/snowrecon_honshu_sweep_packet.csv": "cd35288b53feaa04b40c7b984b69f8b64b98cb844f8640392d42ba956b2cf8e4",
    "docs/snowrecon_honshu_rules_packet.csv": "f2cc08f00e5ce207b480dc9d8207acae37640b83fa3e6377fd991c41e9b1200c",
    "docs/snowrecon_honshu_rules.json": "38fe7bd42c11d49a8210e1f60cc7089f2ccf771471fd17b79eaa2d4e4edea808",
    "scripts/snowrecon_honshu_rules_sources.json": "c1089ec9b6a9e3fdad382001d949eed51ea2e8a09d55aa74aa0062a75f35913d",
    "scripts/snowrecon_honshu_closed_sources.json": "8d2d772828560d0eeea24c3b275d3ea6c891fb7c1ddbf07c911ec1471022862d",
    "docs/snowrecon_honshu_closed.json": "510ffd0a61c946ae7f093f18a57f0f3f146a4035bfa9694434b3d5c930d5f423",
    "docs/snowrecon_honshu_closed_packet.csv": "9a0de35051ef3209b3ead72fbc27133cf0abf4d7c8f68359c192a1ac5818a6e0",
}

def check_dossiers(directory=None):
    """Only public locations, technical identifiers and reviewed labels."""
    root = directory or DOCS / "dossiers"
    identifier = re.compile(r"[a-zA-Z0-9_+./|-]{1,240}")
    vocabulary = set("""
        AKB ASM OSA Beaver Benewah Big Boise Cache Cassia Central Clearwater Corridor Davis
        Duchesne Elko Esashi FSE Front Gallatin Garfield Idaho Iron Juan KENAI Lake Lemhi
        Madison Morgan North OBW PNA PNW Park Pierce Record Return Rich SSF Salmon Salt San
        Sawtooth Sevier South Summit Survey Tooele Utah Valley Wasatch Weber add case east
        grid trace west window coverage gaps
    """.split())
    def label(value):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_+./| ·:#()\-ぁ-ヿ一-龯]{1,160}", value):
            return False
        if re.search(r"[ぁ-ヿ一-龯]", value):
            return re.fullmatch(r"[ァ-ヿ一-龯]+[市町村]/[0-9]+ · coverage gaps", value)
        if re.search(r"\b(owner|address|name|po box|street|st|rd|road|dr|drive|ave|avenue|lane|ln|apt|suite|blvd)\b", value, re.I):
            return False
        clean = re.sub(r"Survey window|Return trace|Salt Lake|San Juan|Lemhi trace|coverage gaps", "", value)
        return not re.search(r"\b[A-Za-z]+[ .]+[A-Za-z]+\b", clean) and all(
            word in vocabulary for word in re.findall(r"\b[A-Za-z]{3,}\b", value)
        )

    def shape(g):
        if not isinstance(g,dict):
            return False
        if g.get("type") == "GeometryCollection":
            return set(g) == {"type","geometries"} and g["geometries"] and all(shape(x) for x in g["geometries"])
        depth = {"Point":0, "LineString":1, "Polygon":2, "MultiPolygon":3, "MultiLineString":2}.get(g.get("type"))
        return depth is not None and set(g) == {"type","coordinates"} and coordinates(g["coordinates"],depth)

    for path in root.glob("*.json"):
        data = json.loads(path.read_bytes())
        if path.name == "corridors.json":
            require(all(k.isdigit() and coordinates(v,1) for k,v in data.items()), path)
        elif path.name == "reports.json":
            require(all(identifier.fullmatch(k) and identifier.fullmatch(v) for k,v in data.items()), path)
        elif path.name == "targets.json":
            require(set(data)=={"targets","aliases","parcels"},path)
            for table in [data["targets"], *data["aliases"].values()]:
                require(all(identifier.fullmatch(k) and identifier.fullmatch(v) for k,v in table.items()),path)
            require(all(identifier.fullmatch(k) for k in data["aliases"]),path)
            for k,pair in data["parcels"].items():
                require(identifier.fullmatch(k.replace("Salt Lake","SaltLake").replace("San Juan","SanJuan"))
                        and isinstance(pair,list) and len(pair)==2 and all(identifier.fullmatch(v) for v in pair),path)
        else:
            require(isinstance(data,list),path)
            for row in data:
                require(set(row) <= {"id","label","plot","geometry","trace"} and label(row.get("label"))
                        and identifier.fullmatch(row.get("id","")) and identifier.fullmatch(row.get("plot","-"))
                        and (("geometry" in row) != ("trace" in row)),path)
                require(shape(row["geometry"]) if "geometry" in row else type(row["trace"]) is int,path)


def main():
    check_dossiers()
    import snowrecon_honshu_belt_sweep as belt_sweep
    import snowrecon_tsukioka_canopy as canopy
    import snowrecon_honshu_closeout as closeout
    import snowrecon_sugawa as sugawa
    import snowrecon_sugawa_resort_history as history
    import snowrecon_sugawa_canopy as sugawa_canopy
    cached = belt_sweep.s.inputs.cached_payload
    history.check(cached(history.OUT))
    sugawa_canopy.check(cached(sugawa_canopy.OUT))
    sugawa.check_access(cached(sugawa.ACCESS))
    import snowrecon_honshu_reopen as reopen
    import snowrecon_honshu_amx_belt as amx_belt
    amx_belt.public_check()
    import snowrecon_honshu_amx_south as amx_south
    amx_south.public_check()
    import snowrecon_honshu_amx_nearmiss as amx_nearmiss
    amx_nearmiss.public_check()
    reopen.public_check()
    closeout.public_check()
    belt_sweep.public_check()
    canopy.check(belt_sweep.s.inputs.cached_payload(canopy.OUT))
    import snowrecon_honshu_dem5a as triage
    triage.public_check()
    import snowrecon_honshu_amx as amx
    amx.check(amx.s.inputs.cached_payload(amx.OUT))
    import snowrecon_honshu_nishiwaga
    snowrecon_honshu_nishiwaga.check()
    import snowrecon_honshu_cardlots as cardlots
    cardlots.check(cardlots.inputs.cached_payload(cardlots.OUT))
    from snowrecon_honshu_sweep import public_check as check_sweep
    check_sweep()
    from snowrecon_honshu_closed import check_public as check_closed
    check_closed()
    import snowrecon_tsukioka as tsukioka
    tsukioka.check(tsukioka.inputs.cached_payload(tsukioka.OUT))
    import snowrecon_honshu_retry as retry
    retry.check(retry.inputs.cached_payload(retry.OUT))
    import snowrecon_honshu_rules as rules
    rules.check(rules.inputs.cached_payload(rules.OUT))
    import hashlib
    for name, expected in HONSHU_CLOSED_DIGESTS.items():
        require(hashlib.sha256((DOCS.parent/name).read_bytes()).hexdigest()==expected, "Honshu gap evidence")
    from check_snowrecon_story import check as check_story
    check_story()
    from check_ak_owner_blocks import check as check_ak_blocks
    check_ak_blocks()
    from check_owner_blocks import check as check_owner_blocks
    check_owner_blocks()
    from check_owner_windows import check as check_owner_windows
    check_owner_windows()
    from check_snowrecon_access import check as check_access
    check_access()
    from check_r2_id import check as check_r2_id
    check_r2_id()
    from check_wy_snow_evidence import check as check_wy_snow
    check_wy_snow()
    check_base_usfs_study()
    check_nv_shadow(DOCS.parent)
    check_nvca_assemblies(DOCS / "snowrecon_us/nvca-assemblies")
    check_sierra_west(DOCS / "snowrecon_us/sierra-west")
    check_nv_sweep(DOCS / "snowrecon_us/nv-sweep")
    from check_truckee import privacy as truckee_privacy
    truckee_privacy(DOCS / "snowrecon_us/truckee")
    from snowrecon_payette import check as check_payette
    check_payette()
    check_snake_schell(DOCS / "snowrecon_us/snake-schell")
    check_disposals()
    if __package__:
        from .snowrecon_mountain_checks import check_privacy
    else:
        from snowrecon_mountain_checks import check_privacy
    check_privacy(DOCS, coordinates)
    from snowrecon_wyoming_map import check as check_wyoming
    check_wyoming(DOCS / "snowrecon_us/wyoming")
    check_honshu_ledger()
    check_preview_search()
    check_iwate()
    check_frontier()
    check_cache_complete()
    check_forest_review()
    check_registry_worklist()
    check_r146()
    check_r147()
    check_r148()
    check_r149()
    check_r150()
    check_r161()
    check_r172()
    check_r179()
    check_r178()
    check_r177()
    check_r176()
    check_r175()
    check_r174()
    check_r173()
    check_r171()
    check_r170()
    check_r169()
    check_r168()
    check_r167()
    check_r166()
    check_r165()
    check_r164()
    check_r163()
    check_r162()
    check_r160()
    check_r159()
    check_r158()
    check_r157()
    check_r156()
    check_r155()
    check_r154()
    check_r153()
    check_r152()
    check_r151()
    check_r145()
    check_hok_b71()
    check_hok_b71_r2()
    check_hok_b71_r3()
    check_hok_b71_r5()
    check_b71_r6()
    check_b71_r7()
    check_b71_r8()
    check_b71_r10()
    check_b71_r9()
    check_hok_b71_r4()
    check_r144()
    check_otaru_r143()
    check_otaru_r142()
    check_snow_r141()
    check_free_base()
    check_tbar_road()
    check_crb_station()
    check_crb_belt()
    check_crb()
    check_return_definition()
    check_p1_wholesite()
    check_p1_bnb()
    check_day1()
    check_furano_rusutsu_fringe()
    check_niseko_coast()
    check_sapporo_verified()
    check_sweetgrass_niseko()
    check_niseko_midlot()
    check_hb035_tomamu()
    check_yubari_ring()
    check_verified_fringe()
    check_discretion_sweep()
    check_furano_verified()
    check_furano_midlot()
    check_furano_followup()
    check_fewlot_niseko_ring()
    check_view_clear()
    check_fewlot_furano()
    check_backlog_105()
    check_skithrough_preview()
    check_fewlot()
    check_capacity_new_sites()
    check_honshu_pairs()
    check_decisions()
    check_resume()
    check_sapporo_fewlot_ops()
    check_candidate_ops()
    check_view_first()
    check_rankoshi_finish()
    check_rankoshi_resume()
    check_ashibetsu()
    check_furano_roads()
    check_niseko()
    if __package__:
        from .check_carson import check_carson
    else:
        from check_carson import check_carson
    check_carson(json.loads((DOCS/"snowrecon_us/carson/index.json").read_bytes()))
    if __package__:
        from .check_nevada import check_nevada
    else:
        from check_nevada import check_nevada
    check_nevada(json.loads((DOCS/"nevada/index.json").read_bytes()))
    if __package__:
        from .check_utah import check_utah
    else:
        from check_utah import check_utah
    check_utah(json.loads((DOCS/"snowrecon_us/utah/index.json").read_bytes()))
    check_us_calibration(json.loads((DOCS.parent/"data/snowrecon_us_calibration.json").read_bytes()))
    from snowrecon_panhandle import validate as check_panhandle
    check_panhandle(json.loads((DOCS / "snowrecon_us/panhandle/index.json").read_bytes()))
    check_bitterroot(DOCS/"bitterroot")
    if __package__:
        from .check_plateaus import check_plateaus
    else:
        from check_plateaus import check_plateaus
    check_plateaus(json.loads((DOCS/"snowrecon_us/plateaus/index.json").read_bytes()))
    from snowrecon_wy_sweep import check_privacy
    check_privacy(DOCS / "snowrecon_us/wy-sweep", check_us_metrics)
    check_wy_rescreen()
    check_swan(DOCS/"snowrecon_us/swan-bigbelt")
    check_swan(DOCS/"snowrecon_us/bigbelt-seam", seam=True)
    check_swan(DOCS/"snowrecon_us/clearwater", clearwater=True)
    from snowrecon_mtid_gaps import privacy as check_mtid_gaps
    check_mtid_gaps(DOCS/"snowrecon_us/mtid-gaps")
    from check_or_gaps import check as check_or_gaps
    check_or_gaps(DOCS/"snowrecon_us/or-gaps")
    check_id_sweep(DOCS/"snowrecon_us/id-sweep")
    from check_ak_matsu import check as check_matsu
    check_matsu(DOCS/"snowrecon_us/alaska")
    from snowrecon_winter_access import check as check_winter_access
    check_winter_access(DOCS/"snowrecon_us")
    import hashlib
    for name,digest in {
        "data/snowrecon_us_winter_access_3.json": "660c1b2694b53dac7f97dcdce4c45629eb213cb60e9e93661e44d32567599bb1",
        "docs/snowrecon_us/winter-access-3.json": "17230c27fae174189bafc8a2584cef568e2d436ce4b0efb737ebca49ba9dd78b",
    }.items():
        require(hashlib.sha256((DOCS.parent/name).read_bytes()).hexdigest() == digest, "Winter approaches " + name)
    from check_ak_terrain_first import check as check_ak_terrain
    for borough in ("fairbanks","anchorage"):
        check_ak_terrain(borough, DOCS/"snowrecon_us/alaska")
    from snowrecon_mt_assemblies3 import validate as check_mt_wave3
    check_mt_wave3(DOCS/"snowrecon_us/mt-assemblies-3", check_us_metrics)
    from snowrecon_mt_assemblies2 import validate as check_mt_wave2
    check_mt_wave2(DOCS/"snowrecon_us/mt-assemblies-2", check_us_metrics)
    from snowrecon_site_profiles import check as check_site_profiles
    check_site_profiles(DOCS/"snowrecon_us/mtidwy-assemblies")
    from snowrecon_mtidwy_assemblies import validate as check_assemblies
    check_assemblies(DOCS/"snowrecon_us/mtidwy-assemblies", check_us_metrics)
    from snowrecon_idwy_assemblies2 import validate as check_idwy2
    check_idwy2(metrics=check_us_metrics)
    from snowrecon_idwy_assemblies3 import validate as check_idwy3
    check_idwy3(metrics=check_us_metrics)
    from snowrecon_idwy_newsites import validate as check_newsites
    check_newsites(metrics=check_us_metrics)
    from snowrecon_id_residual import validate as check_id_residual
    check_id_residual()
    from snowrecon_mtidwy_recovery import validate as check_recovery
    check_recovery(DOCS/"snowrecon_us/mtidwy-recovery", check_us_metrics)
    from check_orwa_assemblies3 import check as check_orwa3
    check_orwa3(DOCS/"snowrecon_us/orwa-assemblies-3", check_us_metrics)
    from check_pnw_sweep import check as check_pnw
    check_pnw(DOCS/"snowrecon_us/pnw-sweep", check_us_metrics)
    from check_pnw_recovery import check as check_recovery
    check_recovery(DOCS/"snowrecon_us/pnw-recovery", check_us_metrics)
    from check_pnw_assemblies import check as check_assemblies
    check_assemblies(DOCS/"snowrecon_us/pnw-assemblies")
    from check_orwa_assemblies2 import check as check_orwa
    check_orwa(DOCS/"snowrecon_us/orwa-assemblies-2", check_us_metrics)
    check_swmt(DOCS/"snowrecon_us/swmt")
    if __package__:
        from .snowrecon_south_checks import privacy as south_privacy
    else:
        from snowrecon_south_checks import privacy as south_privacy
    # The closed schema excludes SITUS_*, SUB_ADDRESS and DATA_LINK.
    south_privacy(DOCS/"snowrecon_us/south-cascades", coordinates)
    check_inholdings(json.loads((DOCS/'snowrecon_inholdings.json').read_bytes()))
    from check_wa_west import privacy as wa_west_privacy
    wa_west_privacy(DOCS/"snowrecon_us/wa-west", coordinates)
    from snowrecon_bear_river import check as check_bear_river
    check_bear_river()
    from snowrecon_wave2 import validate as check_wave2
    check_wave2(json.loads((DOCS / "snowrecon_us/wave2/plots.json").read_bytes()))
    check_lift_decision()
    from snowrecon_inputs import FLOOR_CURRENCY, cached_payload
    import hashlib
    comparison = cached_payload(FLOOR_CURRENCY)
    require(comparison.pop("preview_source") == policy()["mesh_src"], "snow comparison switch")
    encoded = json.dumps(comparison, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256(encoded).hexdigest() == "640e281d49043dd7fc63b8c7d33dc9716d2ffd9523d3a24e7ab6da23e57f7a44", "reviewed mesh comparison")
    check_fringe()
    check_candidate_book()
    check_lot_min()
    check_backlog_106()
    check_lift_growth()
    check_return_scale()
    check_minyurin()
    check_forest_review()
    if __package__:
        from .snowrecon_landsale import check as check_sales
    else:
        from snowrecon_landsale import check as check_sales
    check_sales()
    from snowrecon_inputs import RESTATION, BATCH, cached_payload
    check_restation(cached_payload(RESTATION), cached_payload(BATCH))
    check_resort_parcels(cached_payload("docs/snowrecon_honshu_swarm_a.json"))
    __import__("snowrecon_honshu_snowbelt").check(cached_payload("docs/snowrecon_honshu_snowbelt.json"))
    __import__("snowrecon_honshu_corridors").check(cached_payload("docs/snowrecon_honshu_corridors_a.json"))
    __import__("snowrecon_honshu_mojgaps").check(cached_payload("docs/snowrecon_honshu_mojgaps.json"))
    __import__("snowrecon_honshu_gassan").check(cached_payload("docs/snowrecon_honshu_gassan.json"))
    __import__("snowrecon_honshu_edge").check(cached_payload("docs/snowrecon_honshu_edge.json"))
    if __package__:
        from .snowrecon_policy_report import generate
    else:
        from snowrecon_policy_report import generate
    # Regenerate from approved fields and reject even extra columns or keys.
    generate(check=True)
    print("Checked public land allowlist and published copy.")
    from snowrecon_opportunity import check_products
    check_products()
    check_pipeline()

    folder = DOCS.parent/"data"
    check_components(payload("data/snowrecon_components.json", json.loads((folder/"snowrecon_components.json").read_bytes())))
    check_trim(payload("data/snowrecon_trim.json", json.loads((folder/"snowrecon_trim.json").read_bytes())),
               json.loads((folder/"snowrecon_forest.json").read_bytes()))
    tiles = json.loads((folder / "snowrecon_gsi_rdcl_manifest.json").read_bytes())
    require(tiles and all(re.fullmatch(r"16/\d+/\d+", key) and
                          re.fullmatch(r"[a-f0-9]{64}|404", value) for key, value in tiles.items()), "GSI manifest")
    batch_ids = check_batch(json.loads((folder/"snowrecon_batch.json").read_bytes()),
                            json.loads((folder/"snowrecon_handoff.json").read_bytes()))
    check_parcel_cache(Path(os.environ.get("SNOWRECON_HONSHU_CACHE", "/tmp/sr-honshu")))
    check_doyu(DOCS.parent / "data")
    belt = check_belt()
    check_japan(*(json.loads((DOCS.parent/f"data/snowrecon_{name}.json").read_bytes())
                  for name in ("forest", "resorts")))
    check_snowline()
    check_floor_reference()
    if __package__:
        from .snowrecon_screen import checked_results
    else:
        from snowrecon_screen import checked_results
    _, screen = checked_results()
    print(f"Checked {len(screen)} screen candidates and gate records.")
    data = json.loads((DOCS / "snowrecon_v2.json").read_bytes())
    data = payload("docs/snowrecon_v2.json", data)
    require(set(data) == {"rows", "matches"}, "v2")
    rows = data["rows"]
    check_inventory(rows)
    for pid, v in data["matches"].items():
        require(ID.fullmatch(pid) and set(v) - {"capacity_days"} == METRICS, "matches")
    source = json.loads((DOCS.parent / "data/snowrecon_publicland.json").read_bytes())
    check_public(source)
    require(set(source["plots"]) == {r["snowrecon_id"] for r in rows}, "PAD-US coverage")
    for v in rows:
        require(set(v) - {"capacity_days"} == METRICS | FIELDS | {"public_land"}, "new row")
        expected = source["plots"][v["snowrecon_id"]]
        if expected is None:
            require(v["track"] is None and v["public_land"] is None, "unverified")
        else:
            require(v["track"] == expected["track"] and v["public_land"] ==
                    {k: n for k, n in expected.items() if k != "track"}, "PAD-US evidence")
    for v in data["matches"].values():
        require(v["track"] in {"private-only", "private-base+usfs-sup"}, "track")
    for v in rows + list(data["matches"].values()):
        for key in ("capacity", "capacity_days"):
            n = v.get(key)
            require(n is None or type(n) in (float, int) and math.isfinite(n) and n >= 0, key)
        for k in v.keys() - {"area", "deck", "snowrecon_id", "track", "public_land"}:
            require(v[k] is None or isinstance(v[k], (float, int)) and math.isfinite(v[k]), k)

    legacy = json.loads((DOCS.parent / "data/snowrecon_legacy.json").read_bytes())
    for pid, record in payload("data/snowrecon_legacy.json", legacy).items():
        require(ID.fullmatch(pid) and type(record["count"]) is int and record["count"] >= 0, "lookup")
        if record["count"] == 1:
            g = record["geometry"]
            require(set(record) == {"count", "geometry"} and set(g) == {"type", "coordinates"}
                    and coordinates(g["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[g["type"]]), pid)
        else:
            require(set(record) == {"count"}, pid)
    plots = {}
    scan_ids = {pid for pid, row in belt["plots"].items() if not row["marker"]}
    for p in features(DOCS / "snowrecon_plots.geojson"):
        if p.get("deck") == "hokkaido-batch":
            pid = p["id"]
            require(pid in batch_ids and p == dict(id=pid,label=pid,deck="hokkaido-batch"),"batch outline")
            batch_ids.remove(pid)
            continue
        if p.get("deck") == "resort-belt":
            pid = p["id"]
            require(pid in scan_ids and p == dict(id=pid, label=pid, deck="resort-belt"), "belt outline")
            scan_ids.remove(pid)
            continue
        if "verifiedParcel" in p:
            require(p.pop("verifiedParcel") is True and legacy[p["id"]]["count"] == 1, "lookup")
        require(set(p) == {"id", "label", "deck"} and ID.fullmatch(p["id"])
                and p["label"] == p["id"] and p["id"] not in plots and p["deck"] in
                {"japan", "montana", "north44", "multiparcel", "rankoshi", "furano", "orid", "ruby", "honshu"}, "plot")
        plots[p["id"]] = p["deck"]
    require(not batch_ids,"missing HB outline")
    require(not scan_ids, "missing belt outline")
    check_honshu(plots)
    check_terrain(plots)
    for v in rows:
        require(plots.get(v["snowrecon_id"]) == v["deck"], "plot coverage")
    # District and cadastral lot references must originate in the public map.
    jp = set()
    for ft in json.loads((DOCS / "jp_parcels.geojson").read_bytes())["features"]:
        p = ft["properties"]
        jp.add(((p.get("place") or p.get("area") or "") + " " + p["chiban"]).strip())
    for p in features(DOCS / "snowrecon_parcels.geojson"):
        keys = {"kind", "id", "label"}
        if p["kind"] == "mt-parcel":
            require(set(p) == keys | {"code", "parcel"} and p["code"] == p["id"]
                    and ID.fullmatch(p["id"]) and p["label"] == p["parcel"]
                    and p["parcel"].isdigit(), "MT parcel")
        else:
            require(set(p) == keys | {"chiban"} and re.fullmatch(r"[0-9XV()/ -]+", p["chiban"]), "lot")
            require((p["kind"] == "jp-parcel" and not p["id"] and p["label"] in jp) or
                    (p["kind"] == "parcel" and p["id"] in plots and
                     p["label"] == p["id"] + " " + p["chiban"]), "lot label")
    check_routes(read_routes(DOCS), plots)
    check_card_roads()
    neighbors = list((DOCS / "snowrecon_neighbors").glob("*.geojson"))
    require(set(plots) | {pid for pid,p in belt["plots"].items() if p.get("origin")} <= {f.stem for f in neighbors}, "neighbor coverage")
    for path in neighbors:
        require(ID.fullmatch(path.stem), path)
        for p in features(path, allow_empty=plots.get(path.stem) == "honshu"):
            require(set(p) == {"forest"} and type(p["forest"]) is bool, path)
    print(f"Zero PII detected. Checked {len(plots)} plots, terrain, T-bars, parcel labels, "
          f"{len(neighbors)} neighbor files and {len(rows)+len(data['matches'])} metric records.")


if __name__ == "__main__":
    main()
