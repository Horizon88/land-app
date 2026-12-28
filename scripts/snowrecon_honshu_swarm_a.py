"""Resort-only Honshu parcel audit. No raw archive or unfiltered attributes on disk."""
from pathlib import Path
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile

import shapely as sh
import snowrecon_batch as batch
import snowrecon_parcels_src as src
from snowrecon_scan import zone

CACHE = Path(".scan")
OUT = Path("docs/snowrecon_honshu_swarm_a.json")
# GSI reverse-geocoder muniCd at the published lead pins.
CODES = {
    "HON-001": "15461", "HON-002": "15461", "HON-003": "05210", "HON-004": "15461",
    "HON-005": "03214", "HON-006": "20563", "HON-007": "07210", "HON-008": "15461",
    "HON-009": "20202", "HON-010": "20202", "HON-011": "20324", "HON-012": "20214",
    "HON-013": "20350", "HON-014": "15217", "HON-015": "20583", "HON-016": "20562",
    "HON-017": "20561", "HON-018": "04324", "HON-019": "06401", "HON-020": "20321",
    "HON-021": "20213", "HON-022": "15210", "HON-023": "20561", "HON-024": "15226",
    "HON-025": "15226", "HON-026": "15581", "HON-027": "20561", "HON-028": "03214",
    "HON-029": "15226", "HON-030": "20561", "HON-031": "15461", "HON-032": "15217",
    "HON-033": "05213", "HON-034": "06367", "HON-035": "15217", "HON-036": "20211",
}


def read(path):
    return json.loads(Path(path).read_bytes())


def sites():
    plots = {f["properties"]["id"]: sh.geometry.shape(f["geometry"])
             for f in read("docs/snowrecon_plots.geojson")["features"]
             if f["properties"]["id"].startswith("HON-")}
    for r in read("data/snowrecon_decks.json")["cards"]:
        if r["deck"] == "honshu":
            pid = r["snowrecon_id"]
            yield pid, CODES[pid], plots[pid], r
    for pid, code, name, lat, lon in [
        ("A-01", "20201", "飯綱高原スキー場", 36.72333, 138.13889),
        ("A-02", "15461", "土樽スキー場", 36.87083, 138.86278),
    ]:
        yield pid, code, zone(sh.Point(lon, lat), 300), dict(
            name=name, lat=lat, lon=lon, source="https://ja.wikipedia.org/wiki/"+name,
            basis="Closed resort · 300 m search radius")
    ways = read("scripts/snowrecon_honshu_swarm_a_lifts.json")
    for pid, code, name, ids in [
        ("A-03", "03301", "雫石", [737877730, 737877734, 967615738, 967615739]),
        ("A-04", "06201", "スノーパーク面白山", [1487061488, 1487061489, 1487061490, 1487061491]),
    ]:
        lines = sh.MultiLineString([ways[str(i)] for i in ids])
        lon, lat = ways[str(ids[0])][0]
        basis = "Suspended in Nov 2025" if pid == "A-04" else "Abandoned lifts only"
        yield pid, code, zone(lines, 100), dict(
            name=name, lat=lat, lon=lon, osm_ids=ids, basis=basis+" · 100 m lift buffer",
            source="https://ja.wikipedia.org/wiki/"+name if pid == "A-04" else None)


def sheets(archive):
    for n in archive.namelist():
        if n.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(archive.read(n))) as inner:
                yield from sheets(inner)
        elif n.lower().endswith(".xml"):
            yield archive.read(n)


def nearby(raw, area):
    # Skip far sheets by bounding ALL coordinate tuples. Retain an index of
    # locality labels so matching lots on other sheets are still assembled.
    selected, distant = [], {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for i, xml in enumerate(sheets(archive)):
            m = re.search(r"<座標系>公共座標(\d+)系".encode(), xml)
            if not m:
                continue
            xs = list(map(float, re.findall(b"<zmn:X>([^<]+)", xml)))
            ys = list(map(float, re.findall(b"<zmn:Y>([^<]+)", xml)))
            if xs and ys:
                bounds = src.projection(int(m[1])).transform_bounds(min(ys), min(xs), max(ys), max(xs))
                if not area.intersects(sh.box(*bounds).buffer(.001)):
                    distant[i] = set(re.findall(r"<(?:大字名|所在)>([^<]*)".encode(), xml))
                    continue
            selected.extend(src.polygons(io.BytesIO(xml), labels=True))
        places = {p["所在"].encode() for g, p in selected if area.intersects(g)}
        more = {i for i, names in distant.items() if places and (
            not names or any(place.startswith(tuple(names)) for place in places))}
        if more:
            for i, xml in enumerate(sheets(archive)):
                if i in more:
                    selected.extend(src.polygons(io.BytesIO(xml), labels=True))
    return batch.whole_lots(selected)


def extract(code):
    area = sh.union_all([g.envelope.buffer(.003) for _, k, g, _ in sites() if k == code])
    sh.prepare(area)
    manifest = read("scripts/snowrecon_moj2026.json") + read("scripts/snowrecon_honshu_swarm_a_sources.json")
    r, = [r for r in manifest if Path(r["url"]).name.startswith(code+"-")]
    path = Path(os.getenv("SNOWRECON_MOJ_CACHE", CACHE)) / Path(r["url"]).name
    raw = path.read_bytes() if path.exists() else subprocess.check_output(
        ["curl", "-fsSL", "--retry", "2", r["url"]])
    if hashlib.sha256(raw).hexdigest() != r["sha256"]:
        raise ValueError(code)
    lots = [[sh.to_wkb(g, hex=True), p] for g, p in nearby(raw, area) if area.intersects(g)]
    (CACHE / code).write_text(json.dumps(lots))
    print(code, len(lots), flush=True)


def measure(g):
    import numpy as np
    import snowrecon_lidar as lidar
    from snowrecon_batch import core, climate, terrain
    from concurrent.futures import ThreadPoolExecutor

    os.environ.setdefault("SNOWRECON_DEM_CACHE", str(CACHE))
    left, top, right, bottom = lidar.tile_bounds(g, 17)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda xy: lidar.load(*xy, 17) is not None,
                      ((x, y) for y in range(top, bottom+1) for x in range(left, right+1))))
    raw, src, ratio, _, digest = lidar.surface(g)
    metrics = None
    if ratio == 1:
        grid, dst, mask = lidar.resample(g, raw, src, 5)
        metrics, _ = terrain.diagnose(grid, mask, 5, "DEM1A")
    if metrics:
        local = core.to_metres(g, core.local_crs(g))
        y, x = np.unravel_index(np.where(mask, grid, np.inf).argmin(), grid.shape)
        base = core.from_metres(sh.Point(dst * (x+.5, y+.5)), core.local_crs(g))
        metrics.update(base_m=round(float(grid[mask].min())), top_m=round(float(grid[mask].max())),
                       base_pt=list(base.coords[0]), dem_digest=digest,
                       return_chord_drop_m=round(terrain.segment_return(grid, mask, 5, local=local, dst=dst)))
    else:
        metrics, _ = terrain.grid(g, metrics_only=True)
    if metrics:
        point = metrics["base_pt"]
        key = climate.mesh_code(*point[::-1])
        if key[:4] in climate.mesh()["sha256"]:
            metrics.update(floor_v2=batch.floor("", point, region="Tohoku", version="v2"),
                           snow_cm=climate.load_mesh({key}, climate.mesh()["sha256"]).get(key))
        metrics.update(dem1a_coverage=ratio)
    return metrics


def surfaces():
    import snowrecon_context as ctx
    ctx.CACHE = str(CACHE)
    for pid, _, g, r in sites():
        path = CACHE / (pid+".json")
        if path.exists() and sys.argv[1] != "all":
            continue
        try:
            m = measure(g)
            if pid.startswith("A-"):
                roads = ctx.fetch_roads(dict(id=pid, **r))
                lines = sh.STRtree([ctx.line_of(e) for e in roads])
                d, _ = batch.access(m["base_pt"], lines)
                m["road_m"] = round(d) if d < float("inf") else None
            path.write_text(json.dumps(m))
            print(pid, m, flush=True)
        except Exception as exc:
            raise RuntimeError(f"Could not measure {pid}") from exc


TOWNS = {
    "03214": "八幡平市", "03301": "雫石町", "04324": "川崎町", "05210": "由利本荘市",
    "05213": "北秋田市", "06201": "山形市", "06367": "戸沢村", "06401": "小国町",
    "07210": "二本松市", "15210": "十日町市", "15217": "妙高市", "15226": "南魚沼市",
    "15461": "湯沢町", "15581": "関川村", "20201": "長野市", "20202": "松本市",
    "20211": "中野市", "20213": "飯山市", "20214": "茅野市", "20321": "軽井沢町",
    "20324": "立科町", "20350": "長和町", "20561": "山ノ内町", "20562": "木島平村",
    "20563": "野沢温泉村", "20583": "信濃町",
}


def edges(g, h):
    return g.touches(h) and g.intersection(h).length > 0


def select(g, rows):
    lots = sh.from_wkb([b for b, p in rows])
    tree = sh.STRtree(lots)
    direct = {int(i) for i in tree.query(g, predicate="intersects") if lots[i].intersection(g).area > 0}
    around = {int(j) for i in direct for j in tree.query(lots[i]) if j not in direct and edges(lots[i], lots[j])}
    return [(lots[i], dict(rows[i][1], direct=i in direct)) for i in sorted(direct | around)]


def layer_path(kind, pref):
    name = f"{kind}-15_{pref}_GML.zip"
    path = CACHE / name
    if not path.exists():
        subprocess.check_call(["curl", "-fsSL", "--retry", "2", "-o", str(path),
                               f"https://nlftp.mlit.go.jp/ksj/gml/data/{kind}/{kind}-15/{name}"])
    return path


def layers(pref, mask):
    from snowrecon_forest import load_kind
    a13 = layer_path("A13", pref)
    trees = {k: sh.STRtree(load_kind(a13, k, mask, simplify=False, windowed=True))
             for k in ("kokuyu", "hoan", "private_plan")}
    trees["farm"] = sh.STRtree([g for g, _ in batch.permits.features(layer_path("A12", pref), mask)])
    return trees


def classify(g, layers):
    flags = {}
    for key, tree in layers.items():
        hits = tree.geometries.take(tree.query(g, predicate="intersects"))
        flags[key] = bool(len(hits) and any(sh.area(sh.intersection(hits, g)) > 0))
    return flags


def components(lots):
    # Only single connected polygons may link neighbours. Exclude corner contacts.
    tree = sh.STRtree([g for g, _ in lots])
    base = {i for i, (g, p) in enumerate(lots) if not p["kokuyu"] and not p["hoan"]
            and not p["farm"] and g.geom_type == "Polygon"}
    result = []
    while base:
        group, through = [min(base)], set()
        base.remove(group[0])
        for i in group:
            g = lots[i][0]
            for j in sorted(map(int, tree.query(g))):
                h, p = lots[j]
                if h.geom_type != "Polygon" or p["kokuyu"] or p["farm"] or not edges(g, h):
                    continue
                if p["hoan"]:
                    through.add(j)
                elif j in base:
                    base.remove(j)
                    group.append(j)
        if any(lots[i][1]["direct"] for i in group + list(through)):
            result.append(dict(base=sorted(group), through=sorted(through)))
    return result


def screen(pref):
    pending = {}
    for pid, k, g, r in sites():
        if k.startswith(pref):
            pending[pid] = g, select(g, read(CACHE/k))
    mask = sh.union_all([sh.envelope(sh.union_all([g]+[h for h, _ in lots])).buffer(.001)
                         for g, lots in pending.values()])
    indices = layers(pref, mask)
    for pid, (g, lots) in pending.items():
        for h, p in lots:
            p.update(classify(h, indices))
        covered = sh.union_all([h for h, p in lots if p["direct"]]).intersection(g)
        groups = components(lots)
        print(pid, len(lots), len(groups), sum(bool(a["through"]) for a in groups), flush=True)
        report = dict(coverage=covered.area/g.area, footprint=classify(g, indices),
                      lots=[dict(p, geometry=sh.geometry.mapping(h)) for h, p in lots], groups=groups)
        (CACHE/(pid+".lots")).write_text(json.dumps(report, ensure_ascii=False))


def assemblies():
    import snowrecon_context as ctx
    ctx.CACHE = str(CACHE)
    for pid, _, _, r in sites():
        output = CACHE / (pid+".groups")
        source = CACHE/(pid+".lots")
        if not source.exists() or (output.exists() and output.stat().st_mtime > source.stat().st_mtime):
            continue
        report = read(source)
        roads = None
        for group in report["groups"]:
            if roads is None:
                key = r.get("osm_ids", [None])[0]
                path = batch.honshu.CACHE / f"roads-{key}.json"
                elements = read(path) if path.exists() else ctx.fetch_roads(dict(r, id=pid))
                roads = sh.STRtree([ctx.line_of(e) for e in elements if e["tags"]["highway"] in ctx.ROADS])
            for lane in ("base", "combined"):
                if lane == "combined" and not group["through"]:
                    continue
                ids = group["base"] + (group["through"] if lane == "combined" else [])
                g = sh.union_all([sh.geometry.shape(report["lots"][i]["geometry"]) for i in ids])
                if g.envelope.area > .001:
                    group[lane+"_metrics"] = None
                    continue
                metrics = measure(g)
                if metrics:
                    d, _ = batch.access(metrics["base_pt"], roads)
                    metrics["road_m"] = round(d) if d < float("inf") else None
                group[lane+"_metrics"] = metrics
                print(pid, lane, len(ids), metrics, flush=True)
        output.write_text(json.dumps(report["groups"]))


def diagnostic(m):
    if not m:
        return "terrain unavailable"
    if m.get("floor_v2") != "pass":
        return "snow " + (m.get("floor_v2") or "unknown")
    if m["dem"] != "DEM1A":
        return "DEM1A incomplete"
    if m["relief_m"] < 150:
        return "relief below 150 m"
    if m["steep_sustained"]:
        return "sustained >35°"
    if m["return_15_25_m"] < 150:
        return "15–25° return below 150 m"
    return "route review pending"


def publish():
    rows = []
    for pid, code, g, r in sites():
        report = read(CACHE/(pid+".lots"))
        groups = read(CACHE/(pid+".groups"))
        m = read(CACHE/(pid+".json"))
        if pid.startswith("HON"):
            m["road_m"] = r.get("osm_road_m")
            routes = read(f"docs/snowrecon_routes/{pid}.json")
            for key in ("cat", "tracked"):
                line = routes.get(key)
                m[key+"_m"] = (round(batch.core.to_metres(sh.LineString(line), batch.core.local_crs(g)).length)
                              if line and len(line) > 1 else None)
        for group in groups:
            group["base_check"] = diagnostic(group["base_metrics"])
            if group["through"]:
                group["combined_check"] = diagnostic(group["combined_metrics"])
        report.update(id=pid, municipality=TOWNS[code], code=code, name=r.get("name"),
                      basis=r.get("basis", r.get("t")), source=r.get("source"),
                      osm_ids=r.get("osm_ids", []), lat=r["lat"], lon=r["lon"],
                      geometry=sh.geometry.mapping(g), terrain=m, groups=groups,
                      pref_forest="registry hold", private_title="unverified")
        rows.append(report)
    bundle = batch.inputs.stamped(str(OUT), {"sites": rows})
    OUT.write_text(json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    CACHE.mkdir(exist_ok=True)
    (CACHE/".gitignore").write_text("*\n")
    arg = sys.argv[1]
    if arg == "terrain":
        surfaces()
    elif arg == "groups":
        assemblies()
    elif arg == "publish":
        publish()
    elif arg == "all":
        for code in sorted(TOWNS):
            extract(code)
        for pref in sorted({code[:2] for code in TOWNS}):
            screen(pref)
        surfaces()
        assemblies()
        publish()
    elif len(arg) == 2:
        screen(arg)
    else:
        extract(arg)
