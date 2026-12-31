"""Run 145 · offline snow agreement and connected whole-lot census."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr145")
from pathlib import Path
import json, hashlib, math, collections, pickle
from functools import lru_cache
from unittest.mock import patch
import shapely as sh
import numpy as np
from pyproj import Geod
import snowrecon_fewlot as few
import snowrecon_snow_r141 as climate
import snowrecon_crb_belt as belt
from snowrecon_snow_r141 import opp, core, r
from snowrecon_fewlot import inputs as inp

T = belt.T


def read(p):
    return json.loads(Path(p).read_bytes())


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def depths(codes):
    return {src: opp.depths(set(codes), False, source=src) for src in climate.VINTAGES}


@lru_cache(None)
def calibration():
    st = climate.observations()["stations"]
    loo = climate.validate(st)
    assert loo["order"][0] == "G02-22 difference"
    return (
        st,
        loo["stats"][loo["order"][0]]["common"]["rmse"],
        read("data/snowrecon_snowline.json")["regions"],
    )


def snow(pt, z, region, values):
    st, se, fits = calibration()
    code = opp.snow.mesh_code(*pt[::-1])
    cm = {s: v.get(code) for s, v in values.items()}
    _, threshold, error = opp.snow.floor_fields(fits[region])["v1"]
    live = opp.snow.verdict(cm["G02-12"], threshold, error)
    estimates = (
        climate.estimate(dict(point=pt, elevation=z, **cm), st)["methods"]
        if z is not None
        else {}
    )
    diff = estimates.get("G02-22 difference", {})
    side = estimates.get("same side", {})
    lower = diff["adjusted_cm"] - se if diff else None
    lapse = side.get("adjusted_cm")
    ok = live == "pass" and lower is not None and lower >= 159.41 and lapse is not None
    return dict(
        code=code,
        point=pt,
        z=z,
        region=region,
        mesh=cm,
        live=live,
        required=threshold + error,
        difference=diff.get("adjusted_cm"),
        ids=diff.get("ids"),
        lower=lower,
        lapse=lapse,
        station=side.get("station"),
        strict=ok and lapse >= 159.41,
        wide=ok and lapse >= 149.41,
    )


def controls():
    v = read(inp.SNOW_R141)
    a = [
        (k, x["point"], x["elevation"], x["lower"])
        for k, x in v["sites"].items()
        if k.startswith(("f7d3736202f7", "15a79502001b"))
    ]
    for x in read(inp.OTARU_R143)["backup"]["rows"]:
        if x["id"].startswith(("0dbbaa5f22b6", "ef95f25d571d", "fb197122")):
            h = x["history"][x["selected"]]
            a.append((x["id"], h["point"], h["base_m"], h["lower"]))
    values = depths([opp.snow.mesh_code(*p[::-1]) for k, p, z, t in a])
    out = {}
    for k, p, z, t in a:
        q = snow(p, z, "Shiribeshi", values)
        assert q["lower"] == t and not q["strict"] and not q["wide"], (k, q, t)
        out[k] = q
    assert len(out) == 5
    return out


def grid():
    points = {}
    geod = Geod(ellps="WGS84")
    for name, (lon, lat) in belt.lifts().items():
        for j in range(int(lat * 120) - 45, int(lat * 120) + 46):
            for i in range(int((lon - 100) * 80) - 42, int((lon - 100) * 80) + 43):
                pt = [100 + (i + 0.5) / 80, (j + 0.5) / 120]
                if geod.inv(*pt, lon, lat)[2] <= 40000:
                    points[opp.snow.mesh_code(*pt[::-1])] = pt
    return points


def municipalities():
    by = {}
    centres = belt.lifts()
    for f in opp.scan.boundaries():
        p = f["properties"]
        code = p["N03_007"]
        if not code or not p["N03_004"]:
            continue
        g = sh.geometry.shape(f["geometry"])
        if not any(
            abs(g.centroid.x - pt[0]) < 1 and abs(g.centroid.y - pt[1]) < 0.95
            for pt in centres.values()
        ):
            continue
        by.setdefault((code, p["N03_004"]), []).append(g)
    return {k: sh.union_all([sh.make_valid(p) for p in v]) for k, v in by.items()}


def zone():
    control = controls()
    pts = grid()
    values = depths(pts)
    manifest = {}

    @lru_cache(128)
    def load(z, x, y):
        key = f"{z}-{x}-{y}.png"
        for folder in (opp.scan.resorts.CACHE, opp.scan.routes.CACHE):
            f = folder / key
            if f.exists() and f.stat().st_size:
                manifest[key] = digest(f)
                return core.read_tile(f, japan=True)
        manifest[key] = None

    import rasterio
    from snowrecon_candidate_book import PIN

    @lru_cache(None)
    def glo(src):
        p = Path("/tmp/book95") / (src + ".tif")
        assert digest(p) == PIN[src]
        manifest[src] = PIN[src]
        with rasterio.open(p) as tile:
            return tile.read(1), tile.transform

    rows = {}
    for code, pt in sorted(pts.items()):
        alt = core.elev_at(*pt, zoom=14, loader=load)
        layer = "GSI z14"
        if alt is None:
            alt = core.elev_at(*pt, zoom=15, loader=load)
            layer = "GSI z15"
        if alt is None:
            layer = f"Copernicus_DSM_COG_10_N{int(pt[1])}_00_E{int(pt[0])}_00_DEM"
            if layer in PIN:
                arr, tf = glo(layer)
                i, j = map(int, ~tf * tuple(pt))
                z = float(arr[j, i])
                if math.isfinite(z) and z >= 0:
                    alt = z
        rows[code] = dict(
            snow(pt, alt, "Kamikawa" if pt[0] > 141.6 else "Shiribeshi", values),
            source=layer if alt is not None else None,
        )
    shapes = {}
    towns = {}
    for which in ["strict", "wide"]:
        selected = [opp.snow.mesh_cell(k) for k, v in rows.items() if v[which]]
        shapes[which] = sh.union_all(selected)
    for (code, name), g in municipalities().items():
        areas = {
            k: core.to_metres(g.intersection(v), 32654).area / 1e6
            for k, v in shapes.items()
            if v.intersects(g)
        }
        if areas.get("wide", 0) > 0:
            towns[code] = dict(
                town=name, strict=areas.get("strict", 0), wide=areas["wide"]
            )
    for k, q in control.items():
        assert not rows.get(q["code"], {}).get("strict"), (k, rows[q["code"]])
    return dict(
        rows=rows,
        controls=control,
        towns=towns,
        dem=manifest,
        centres=belt.lifts(),
        se=calibration()[1],
    )


def archive(code):
    pin = next(
        (
            p
            for p in read("scripts/snowrecon_moj2026.json")
            if Path(p["url"]).name.startswith(code + "-")
        ),
        None,
    )
    if not pin or code == "01392":
        return None
    name = Path(pin["url"]).name
    for file in [
        Path("/tmp/r90/moj") / name,
        *sorted(Path("/tmp").glob("r*/moj/" + name)),
        *sorted(Path("/tmp").glob("r*/" + name)),
    ]:
        if (
            file.is_file()
            and file.stat().st_size == pin["bytes"]
            and digest(file) == pin["sha256"]
        ):
            return file, pin


def parse(code):
    source = archive(code)
    if not source:
        return print(code, "held" if code == "01392" else "unavailable", flush=True)
    file, pin = source
    target = T / ("whole-" + code)
    if not target.exists():
        lots = list(few.b.whole_lots(r.v.fringe.stream(file)))
        target.write_bytes(pickle.dumps(lots))
    print(code, len(pickle.loads(target.read_bytes())), flush=True)


def osm_layers():
    import osmium
    import snowrecon_otaru_r142 as a

    p = T / "osm"
    assert digest(a.OSM) == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    assert digest(a.SKI) == a.SKI.stem
    if not p.exists():
        stuff = collections.defaultdict(list)
        mask = sh.box(139.9, 42.2, 141.6, 43.6).union(sh.box(141.7, 42.7, 143, 44))
        sh.prepare(mask)
        for w in (
            osmium.FileProcessor(a.OSM)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(
                osmium.filter.KeyFilter(
                    "building",
                    "aerialway",
                    "piste:type",
                    "highway",
                    "waterway",
                    "landuse",
                )
            )
        ):
            if len(w.nodes) < 2:
                continue
            n = w.nodes[0]
            if not (139.8 < n.lon < 143.1 and 42 < n.lat < 44.1):
                continue
            t = w.tags
            g = sh.LineString([(n.lon, n.lat) for n in w.nodes])
            if not mask.intersects(g):
                continue
            if (
                w.is_closed()
                and t.get("building") not in (None, "no")
                and len(w.nodes) > 3
            ):
                stuff["building"].append(sh.make_valid(sh.Polygon(g)))
            if t.get("highway") in few.b.routes.ROADS | {
                "track",
                "service",
                "living_street",
            } or t.get("waterway") in {"river", "stream", "canal", "drain", "ditch"}:
                stuff["strip"].append(g)
            if t.get("piste:type"):
                stuff["piste"].append(g)
            if t.get("aerialway"):
                stuff["lift"].append(g)
            if (
                w.is_closed()
                and t.get("landuse") == "winter_sports"
                and len(w.nodes) > 3
            ):
                stuff["winter"].append(sh.make_valid(sh.Polygon(g)))
        stuff["resort"] = [
            sh.geometry.shape(f["geometry"])
            for f in read(a.SKI)["features"]
            if f["geometry"]
            and f["properties"].get("status") == "operating"
            and mask.intersects(sh.geometry.shape(f["geometry"]))
        ]
        p.write_bytes(pickle.dumps(stuff))
    return {k: sh.STRtree(v) for k, v in pickle.loads(p.read_bytes()).items()}


def claims():
    # Frozen historical exclusions only. Their old route stamps do not affect parcel identity.
    with patch.object(inp, "cached_payload", lambda p: inp.payload(p, read(p))):
        prior = read(inp.VIEW_FIRST)
        parents, banned = few.scope(
            prior,
            {x["fingerprint"] for x in prior["rows"] if x["gate"] == "dem1a_pending"},
        )
        return few.claimed(few.exclusions(), banned)


def baseline():
    data = read(inp.FEWLOT)
    ids = {i for x in data["rows"] if x["town"] == "仁木町" for i in x["lots"]}
    parents = {data["parcels"][i]["parent"] for i in ids}
    ids = sorted(i for i, x in data["parcels"].items() if x["parent"] in parents)
    pp = {few.c.digest(g): g for g, p in pickle.loads((T / "whole-01407").read_bytes())}
    assert archive("01407")[1]["sha256"] == data["archives"]["仁木町"]
    tree = osm_layers()["strip"]
    edges = {i: set() for i in ids}
    for par in parents:
        names = [i for i in ids if data["parcels"][i]["parent"] == par]
        for i, j in few.b.graph([pp[k] for k in names], tree):
            edges[names[i]].add(names[j])
            edges[names[j]].add(names[i])
    assert all(sorted(v) == data["edges"][i] for i, v in edges.items())
    sets = [
        row
        for row in few.connected(ids, edges)
        if core.to_metres(sh.union_all([pp[k] for k in row]), 32654).area >= 30000
    ]
    assert sorted(sets) == sorted(
        tuple(x["lots"]) for x in data["rows"] if x["town"] == "仁木町"
    )
    return len(sets)


def shortlist(data):
    zones = {
        k: sh.union_all(
            [opp.snow.mesh_cell(i) for i, x in data["rows"].items() if x[k]]
        )
        for k in ("strict", "wide")
    }
    for g in zones.values():
        sh.prepare(g)
    refs, used = claims()
    out = {}
    for code, t in data["towns"].items():
        source = archive(code)
        if not source:
            continue
        parse(code)
        raw = pickle.loads((T / ("whole-" + code)).read_bytes())
        arr = np.array([g for g, p in raw])
        idx = np.where(sh.intersects(zones["wide"], arr))[0]
        t.update(sha=source[1]["sha256"], whole=len(raw), outside=len(raw) - len(idx))
        for j in idx:
            g, p = raw[j]
            i = few.c.digest(g)
            a = core.to_metres(g, 32654).area
            fractions = [
                1 if z.covers(g) else core.to_metres(g.intersection(z), 32654).area / a
                for z in zones.values()
            ]
            why = (
                "under half"
                if fractions[1] < 0.5
                else (
                    "claimed"
                    if i in used or few.bst.parcel_keys(t["town"], [p]) & refs
                    else None
                )
            )
            assert i not in out
            out[i] = (g, dict(code=code, area=a, share=fractions, stop=why))
        print(
            t["town"],
            collections.Counter(
                x["stop"] for g, x in out.values() if x["code"] == code
            ),
            flush=True,
        )
    return out


def screen(data, s):
    import snowrecon_otaru_r142 as a

    data["sources"] = a.pins()
    osm = osm_layers()
    for g, x in s.values():
        if not x["stop"] and data["towns"][x["code"]]["town"] in {
            n for _, n in few.b.japan.LISTED
        }:
            x["stop"] = "道有林 unresolved (municipal hold)"
    pool = [i for i, (g, x) in s.items() if not x["stop"]]
    print("pool", len(pool), flush=True)
    mask = sh.box(*sh.total_bounds([s[i][0] for i in pool])).buffer(0.001)
    A = few.b.japan.CACHE
    for k in (
        "resort",
        "winter",
        "piste",
        "building",
        "hoan",
        "kokuyu",
        "A45",
        "private_plan",
        "agriculture",
        "farmland",
        "A09",
        "A29",
    ):
        if k in osm:
            tree = osm[k]
        elif k in ("hoan", "kokuyu", "private_plan"):
            tree = sh.STRtree(
                a.load_kind(
                    A / "A13-15_01_GML.zip", k, mask, simplify=False, windowed=True
                )
            )
        elif k in ("agriculture", "farmland"):
            tree = sh.STRtree(
                list(
                    a.layer(
                        A / "A12-15_01_GML.zip",
                        mask,
                        "05.shp" if k == "agriculture" else "06.shp",
                    )
                )
            )
        else:
            tree = sh.STRtree(
                list(
                    a.layer(
                        a.D / ("A45shp.zip" if k == "A45" else k + ".zip"),
                        mask,
                        code="SectionofUnit" if k == "A45" else None,
                    )
                )
            )
        for i in pool:
            g, x = s[i]
            if x["stop"]:
                continue
            hits = tree.query(g, predicate="intersects")
            if not len(hits):
                continue
            cut = sh.union_all([g.intersection(h) for h in tree.geometries.take(hits)])
            m = core.to_metres(cut, 32654)
            if k == "piste" or m.area:
                x.setdefault("overlaps", {})[k] = dict(m2=m.area, length=m.length)
                if k not in ("private_plan", "farmland", "agriculture", "A09", "A29"):
                    x["stop"] = k
        print(k, sum(not s[i][1]["stop"] for i in pool), flush=True)
        (T / "screen").write_bytes(pickle.dumps((data, s)))


CENSUS = "docs/snowrecon_r145_census.json"
RESULT = "docs/snowrecon_r145.json"


def previous():
    t = read(inp.TBAR_ROAD)
    rows = read(inp.CRB_STATION)["rows"]
    seen = {rows[int(j)]["shape"] for j in t["lifts"]}
    seen.update(x["shape"] for x in t["variants"])
    seen.update(read(inp.FREE_BASE)["reports"])
    v = read(inp.SNOW_R141)
    for k in ("aka", "biei", "neighbours"):
        seen.update(v[k]["reports"])
    seen.update(x["shape"] for x in read(inp.OTARU_R142)["trials"])
    seen.update(x["id"] for x in read(inp.OTARU_R143)["backup"]["rows"])
    seen.update(x["id"] for x in read(inp.R144)["screen"])
    return seen


def groups(edges, group=(), available=None, banned=None):
    # A sibling may never reintroduce an earlier frontier vertex.
    if available is None:
        available = set(edges)
        banned = set()
    while available:
        i = available.pop()
        banned.add(i)
        a = group + (i,)
        yield a
        if len(a) < 5:
            yield from groups(
                edges,
                a,
                (available if group else set()) | (edges[i] - banned),
                banned.copy(),
            )


def graph(data, s, ids):
    tree = osm_layers()["strip"]
    edges = {i: set() for i in range(len(ids))}
    for code in data["towns"]:
        sub = [j for j, i in enumerate(ids) if s[i][1]["code"] == code]
        for i, j in few.b.graph([s[ids[k]][0] for k in sub], tree):
            a, b = sub[i], sub[j]
            edges[a].add(b)
            edges[b].add(a)
    return edges


def dump(p, x):
    Path(p).write_text(
        json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    )


def census(data, s):
    data["baseline"] = baseline()
    ids = sorted(i for i, (g, x) in s.items() if not x["stop"])
    edges = graph(data, s, ids)
    data["lots"] = {i: x for i, (g, x) in s.items()}
    data["edges"] = [sorted(edges[i]) for i in range(len(ids))]
    # Store the entire graph, indexed in sorted lot digest order, not millions of repeated tuples.
    seen = previous()
    geoms = np.array([s[i][0] for i in ids])
    local = core.to_metres(geoms, 32654)
    areas = sh.area(local)
    bounds = np.array([belt.lidar.tile_bounds(g, 17) for g in geoms])
    data["bounds"] = bounds.tolist()
    # Exact union area check at the cutoff, even for overlapping parcels.
    left, right = sh.STRtree(local).query(local, predicate="intersects")
    m = left < right
    overlap = collections.Counter()
    for i, j, v in zip(
        left[m], right[m], sh.area(sh.intersection(local[left[m]], local[right[m]]))
    ):
        if v > 0:
            overlap[i] += v
            overlap[j] += v
    reduction = np.array([overlap[i] for i in edges])
    import itertools

    counts = collections.Counter()
    keys = set()
    exceptions = {}
    # Every component of a repeated footprint must intersect its earlier parcel coverage.
    prior = {}
    for x in [
        read(inp.CRB_STATION)["parcels"],
        read(inp.FREE_BASE)["parcels"],
        read(inp.SNOW_R141)["neighbours"]["parcels"],
        read(inp.OTARU_R142)["parcels"],
        read(inp.OTARU_R143)["backup"]["lots"],
    ]:
        prior.update(x)
    tree = sh.STRtree([sh.geometry.shape(x["geometry"]) for x in prior.values()])
    matched = set(map(int, tree.query(geoms, predicate="intersects")[0]))
    for g in groups({j: edges[j] & matched for j in matched}):
        assert r.gid(sh.union_all(geoms[list(g)])) not in seen, g
    codes = np.array([int(s[i][1]["code"]) for i in ids])
    wide = np.array([s[i][1]["share"][0] < 0.5 for i in ids])
    gen = groups(edges)
    while True:
        batch = list(itertools.islice(gen, 150000))
        if not batch:
            break
        for n in range(1, 6):
            a = np.array([g for g in batch if len(g) == n], dtype=int)
            if not len(a):
                continue
            a.sort(axis=1)
            total = areas[a].sum(axis=1)
            ok = total >= 30000
            for j in np.where(ok & (total - reduction[a].sum(axis=1) < 30000))[0]:
                g = sh.union_all(geoms[a[j]])
                ok[j] = core.to_metres(g, 32654).area >= 30000
                if not ok[j]:
                    exceptions[",".join(map(str, a[j]))] = core.to_metres(g, 32654).area
            flags = codes[a[:, 0]] * 100 + 10 * wide[a].any(axis=1) + ok
            for val, c in zip(*np.unique(flags, return_counts=True)):
                counts[
                    (
                        str(val // 100).zfill(5),
                        n,
                        "wide" if val % 100 >= 10 else "strict",
                        "queue" if val % 10 else "under 3 ha",
                    )
                ] += int(c)
            if not ok.any():
                continue
            b = bounds[a[ok]]
            rect = np.column_stack([b[:, :, :2].min(axis=1), b[:, :, 2:].max(axis=1)])
            for w, h, e, l in set(map(tuple, rect.tolist())):
                keys.update((x, y) for x in range(w, e + 1) for y in range(h, l + 1))
        print(sum(counts.values()), flush=True)
    data["under"] = exceptions
    data["counts"] = [[*k, v] for k, v in sorted(counts.items())]
    data["keys"] = [f"17/{x}/{y}" for x, y in sorted(keys)]
    data["prior"] = sorted(i for i in seen if i)
    data["excluded"] = dict(
        collections.Counter(x["stop"] for g, x in s.values() if x["stop"])
    )
    dump(CENSUS, inp.stamped(CENSUS, data))


if __name__ == "__main__":
    T.mkdir(parents=True, exist_ok=True)
    with patch.object(core, "transformer", lru_cache(96)(core.transformer)), patch(
        "socket.socket.connect", side_effect=RuntimeError("offline")
    ):
        d = zone()
        lots = shortlist(d)
        screen(d, lots)
        census(d, lots)
