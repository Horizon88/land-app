"""Screen AMX 2024 lots while MOJ is offline. No card or registry output."""

from pathlib import Path
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
import sys
import time
import numpy as np
import shapely as sh
import snowrecon_honshu_belt_sweep as belt
import snowrecon_honshu_closed as closed

a, s, b = belt.a, belt.s, belt.b
W = a.WORK.parent / "honshu-amx-belt"
north = s.ROOT
read, write = s.read, s.write


def windows():
    data = read(closed.OUT)
    points = {v["id"]: v["point"] for v in data["seeds"]}
    return {
        r["site"]: (r["diagnosis"], closed.window(points[r["site"]]), r["coverage"]["missing"])
        for r in data["rows"]
        if r["diagnosis"].get("reason") == "archive_unavailable"
    }


def setup():
    W.mkdir(exist_ok=True)
    s.DIRS.extend([a.WORK, a.DEM, belt.W, belt.W / "dem", north])
    belt.setup()
    a.WORK = W
    a.DEM = W / "dem"
    s.ROOT = W
    s.guard()


def mesh(g):
    sh.prepare(g)
    return sorted(k for k in s.g.c.cell_codes(g) if g.intersects(s.climate.mesh_cell(k)))


def towns():
    groups = {}
    for pref in belt.prefs:
        names, _ = b.borders(pref)
        b.CODES = set(names) - set(belt.arcs)
        b.borders.cache_clear()
        _, polys = b.borders(pref)
        assert set(polys) == b.CODES
        for code, g in polys.items():
            groups[code] = dict(name=names[code], cells=mesh(g))
        print(pref, len(groups), flush=True)
    win = {}
    for site, (d, g, missing) in windows().items():
        cells = mesh(g)
        win[site] = dict(code=d["code"], cells=cells, missing=missing)
        row = groups.setdefault(d["code"], dict(name=d["town"], cells=[]))
        row["cells"] = sorted(set(row["cells"]) | set(cells))
    write(W / "towns.json", groups)
    write(W / "windows.json", win)
    print(sorted({k[:4] for r in groups.values() for k in r["cells"]}))


def snow():
    groups = read(W / "towns.json")
    cells = {k for r in groups.values() for k in r["cells"]}
    s.DIRS.append(W)
    s.KNOWN["G02-22_5238-jgd_GML.zip"] = (
        "3570fc3bd2d3ddfc182a7b7c2704c1959c00ad4c426c43a9f193cb9d7c5cda37"
    )
    table = s.depths(cells, "G02-22")
    write(W / "snow.json", table)
    return groups, table


def candidates():
    groups, table = snow()
    items = defaultdict(dict)
    for region in ("chubu", "tohoku"):
        roads = road_index(region)
        for code, row in sorted(groups.items()):
            pref = code[:2]
            if (pref in belt.prefs) != (region == "chubu"):
                continue
            b.CACHE = belt.W if pref in belt.prefs else closed.CACHE
            for k in row["cells"]:
                cm = table.get(k)
                if (cm or 0) < 161.3:
                    continue
                g = s.climate.mesh_cell(k)
                m = s.core.to_metres(g, 32654)
                r = items[code][k] = dict(cm=cm, road_m=m.distance(roads.geometries[roads.nearest(m)]))
                if r["road_m"] > 1000:
                    r["stop"] = "road"
                    continue
                nat = s.overlap(g, s.layer(pref, "08"))
                rem = s.core.to_metres(g.difference(nat), 6678)
                if rem.is_empty:
                    r["stop"] = "national"
                elif not (s.K / (pref + ".gis")).exists():
                    r["stop"] = "gis_unavailable"
                elif s.overlap(rem, s.g.forest(pref)[0]).covers(rem):
                    r["stop"] = "national"
                else:
                    r["stop"] = "pending"
        del roads
        road_index.cache_clear()
        print(region, Counter(v["stop"] for d in items.values() for v in d.values()), flush=True)
        write(W / "candidates.json", items)
    need = {
        key
        for d in items.values()
        for k, v in d.items()
        if v["stop"] == "pending"
        for key in s.keys(a.margin(k), 15)
    }
    write(W / "need5.json", sorted(need))
    print(len(need), sum(not a.existing(k).exists() for k in need), flush=True)
    belt.acquire(need)


def layers():
    from unittest.mock import patch

    p = W / "chubu.pbf"
    if not p.exists():
        p.symlink_to((belt.W / p.name).resolve())
    candidates = read(W / "candidates.json")
    masks = {
        c: sh.box(*sh.total_bounds([s.climate.mesh_cell(k) for k in rows])).buffer(0.06)
        for c, rows in candidates.items()
    }
    with patch.object(belt, "W", W), patch.object(
        b, "borders", lambda pref: ({}, {c: m for c, m in masks.items() if c.startswith(pref)})
    ):
        belt.layers()


def screen_one(c, values):
    keys = {key for k, v in values.items() if v["stop"] == "pending" for key in s.keys(a.margin(k), 15)}
    if not all(a.existing(key).is_file() for key in keys):
        return False
    for k, v in values.items():
        if v["stop"] == "pending":
            d = v["dem5a"] = s.span(a.margin(k), 15)
            v["stop"] = (
                "qualified"
                if (d["span_m"] or 0) >= 145
                else ("dem_gap" if d["missing"] or not d["pixels"] else "relief")
            )
    write(W / (c + ".screen"), values)
    return True


def census():
    a.ALLOW_RANGES = True
    groups = read(W / "towns.json")
    items = read(W / "candidates.json")
    for c in items:
        path = W / (c + ".screen")
        if not path.exists():
            require(screen_one(c, items[c]), f"finish DEM5A acquisition before census {c}")
        values = read(path)
        row = dict(name=groups[c]["name"], detail=values)
        print(c, Counter(v["stop"] for v in values.values()), flush=True)
        if a.tilekeys(row) and not (W / (c + ".inventory")).exists():
            a.ranges({c: row})
            a.inventory(c, row)


def northern_windows():
    # Include the neighbouring districts across each northern window, even
    # though only the primary municipality is in the closed report's diagnosis.
    groups = read(W / "towns.json")
    b.CACHE = north
    b.CODES = {c for _, _, missing in windows().values() for c in missing if c not in groups}
    b.borders.cache_clear()
    for site, (d, g, missing) in windows().items():
        for code in set(missing) - set(groups):
            names, polys = b.borders(code[:2])
            cells = mesh(g.intersection(polys[code]))
            groups[code] = dict(cells=cells, name=names[code])
            rows = read(W / (d["code"] + ".screen"))
            sub = {k: v for k, v in rows.items() if k in cells}
            write(W / (code + ".screen"), sub)
            row = dict(name=names[code], detail=sub)
            if a.tilekeys(row):
                a.ALLOW_RANGES = True
                a.inventory(code, row)
    write(W / "scope.json", groups)


def akita_layers():
    import osmium

    path = north / "tohoku.pbf"
    assert s.sha(path) == read(s.SOURCES)["sha256"][path.name]
    envelope = next(g for d, g, _ in windows().values() if d["code"] == "05434").buffer(0.06)
    fac = osmium.geom.WKBFactory()
    layers = {"building": [], "residential": []}
    stream = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.KeyFilter("building", "landuse"))
    )
    for f in stream:
        if f.tags.get("building") not in (None, "no"):
            kind = "building"
        elif f.tags.get("landuse") == "residential":
            kind = "residential"
        else:
            continue
        if f.is_area():
            g = sh.make_valid(sh.from_wkb(fac.create_multipolygon(f)))
        elif f.is_node() and kind == "building":
            g = sh.Point(f.location.lon, f.location.lat)
        else:
            continue
        if envelope.intersects(g):
            layers[kind].append(g.wkb_hex)
    write(W / "akita.json", layers)


def configure_town(code):
    b.CACHE = north if code.startswith("05") else belt.W
    b.CODES = set(read(W / "scope.json"))
    b.borders.cache_clear()
    s.layer.cache_clear()
    s.land.cache_clear()
    a.built_layers.cache_clear()
    if code.startswith("05"):
        layers = read(W / "akita.json")
        a.built_layers = lru_cache(1)(
            lambda: {k: sh.STRtree(sh.from_wkb(v) if v else []) for k, v in layers.items()}
        )
    s.DIRS.append(W)
    s.raw_snow = lambda: {}
    s.snow = lru_cache(None)(s.snow)


class ScreenTown(a.ScreenTown):
    def lot(self, i):
        if i not in self.info:
            row = super().lot(i)
            if row["role"] != "unnumbered":
                row.update(a.built(self.gs[i]))
                if row["role"] in ("base", "ski_through") and row["buildings"] and row["residential_m2"]:
                    row["role"] = "subdivision"
        return self.info[i]


def grow(code):
    from unittest.mock import patch

    configure_town(code)
    inv = read(W / (code + ".inventory"))
    need = {k for _, w, _ in inv["rows"] for k in s.keys(sh.from_wkb(w), 15)}
    belt.acquire(need)
    with patch.object(a, "ScreenTown", ScreenTown):
        a.grow(code)
    write(W / (code + ".dem5"), s.DEM)


@lru_cache(1)
def road_index(region):
    path = Path("/tmp/hbnew") / (region + ".npy")
    # Local WKB arrays from scan.road_index on the two pinned regional PBFs.
    expected = {
        "chubu": "7eec293c76224ac3c5a98a2a2ac0ad784d7302413d46b968cd13f2c156a1e74a",
        "tohoku": "b3c6c2a8598b59f9c14135d2c2b669f01d128ace5cc113f3d0423807fc0beb5a",
    }
    require(s.sha(path) == expected[region], region)
    raw = np.load(path, allow_pickle=True)
    return sh.STRtree(s.core.to_metres(sh.from_wkb(raw), 32654))


def fine(code):
    # Apply #474's coarse bound, then #499's classed DEM1A measurement.
    deadline = time.monotonic() + 2700
    configure_town(code)
    t, d = a.restore(code)
    s.road_tree = lambda: road_index("tohoku" if code.startswith("05") else "chubu")
    usable = lru_cache(None)(t.usable)
    coverage = lru_cache(None)(lambda i: a.coverage(usable(i)))
    pieces = lru_cache(None)(lambda i: belt.gaps.pieces(usable(i)))
    rows = []
    new = set()
    pending = []
    needed = set()

    def flush():
        if not pending:
            return
        if time.monotonic() + len(needed) * 0.3 + 30 < deadline and a.disk() >= 6.5 * 2**20:
            belt.acquire(needed)
            new.update(needed)
            for j in pending:
                if time.monotonic() >= deadline:
                    break
                r = belt.measure_group(t, d["assemblies"][j], usable, coverage, pieces)
                if r.get("tier"):
                    r.update(tier="amx_screen_" + r["tier"], first_stop="needs_moj2026")
                    print(code, j, r, flush=True)
                rows[j] = r
        pending.clear()
        needed.clear()

    for j, ids in enumerate(d["assemblies"]):
        h = [t.height(i)[0] for i in ids]
        width = a.bounds(h)
        if width is not None and width < 145 and all(v["pixels"] and not v["missing"] for v in h):
            rows.append(dict(first_stop=belt.coarse_stop(width), span_m=width, shortfall_m=150 - width))
            continue
        poly = sh.union_all([usable(i) for i in ids])
        if not poly.area:
            rows.append(
                dict(
                    first_stop="boundary_review",
                    reason="no_usable_area_after_public_clip",
                    usable_m2=0.0,
                )
            )
            continue
        missing = {k for k in s.keys(poly, 17) if not a.existing(k).exists()}
        r = dict(first_stop="deferred_budget", reason="time_or_disk")
        rows.append(r)
        if len(new | needed | missing) > 6000:
            r.update(reason="tiles", additional=len(missing - needed), used=len(new | needed))
            continue
        needed.update(missing)
        pending.append(j)
        if len(needed) >= 150 or len(pending) >= 200:
            flush()
    flush()
    print(code, len(new), Counter(r["first_stop"] for r in rows), flush=True)
    write(W / (code + ".fine"), dict(rows=rows, tiles=s.DEM, new=sorted(new), sources=s.PINS))


OUT = "docs/snowrecon_honshu_amx_belt.json"
PINS = "scripts/snowrecon_honshu_amx_belt_sources.json"
ROOT = s.inputs.ROOT
ACCESS = Path.home() / ".cache/snowrecon/story/access"
encode = closed.order.encode


def require(condition, message):
    if not condition:
        raise ValueError(message)


def snow_fields(cm):
    f = s.FITS[0]
    return dict(
        cm=cm,
        v1=s.climate.verdict(cm, f["mesh_cm_star"], f["mesh_se_cm"]),
        v2=s.climate.verdict(cm, f["floor_v2"]["threshold"], f["floor_v2"]["se"]),
        hokuriku_shinetsu=belt.diagnostic(cm),
    )


@lru_cache(1)
def pois():
    import snowrecon_access as access
    from scipy.spatial import cKDTree

    access.sources(ACCESS)
    air = [(xy, v) for country, xy, v in access.airports(ACCESS) if country == "JP"]
    towns = [(xy, v) for country, xy, v in access.towns(ACCESS) if country == "JP"]
    out = []
    for pool, count, include in [
        (air, 1, lambda v: True),
        (air, 2, lambda v: v[2] == "public"),
        (air, 2, lambda v: v[5]),
        (air, 1, lambda v: v[6]),
        (towns, 3, lambda v: True),
        (towns, 1, lambda v: v[1] >= 50000),
        (towns, 1, lambda v: v[1] >= 100000),
    ]:
        points = np.array([xy for xy, v in pool if include(v)])
        out.append((count, points, cKDTree(access.xyz(points))))
    return out


def travel(coords):
    # Vectorized form of access.nearest. Same 2% candidate radius and
    # ellipsoidal distances, without persisting POI labels or creating plots.
    import snowrecon_access as access

    if not coords:
        return []
    coords = np.array(coords)
    xyz = access.xyz(coords)
    out = np.empty((len(coords), 11))
    col = 0
    for n, points, tree in pois():
        radius = tree.query(xyz, k=[n])[0][:, 0] * 1.02 + 1e-10
        candidates = tree.query_ball_point(xyz, radius)
        ix = np.repeat(np.arange(len(coords)), [len(v) for v in candidates])
        targets = points[np.concatenate(candidates)]
        metres = access.GEOD.inv(*coords[ix].T, *targets.T)[2]
        order = np.lexsort((metres, ix))
        starts = np.flatnonzero(np.r_[True, np.diff(ix[order]) != 0])
        out[:, col : col + n] = np.rint(metres[order[starts[:, None] + np.arange(n)]] / 100) / 10
        col += n
    return out.tolist()


def distances(code):
    path = W / (code + ".growth")
    inventory = W / (code + ".inventory")
    d = read(path)
    geoms = sh.from_wkb([r[1] for r in read(inventory)["rows"]])
    result = []
    for start in range(0, len(d["assemblies"]), 5000):
        batch = d["assemblies"][start : start + 5000]
        xy = [sh.union_all(geoms[ids]).centroid.coords[0] for ids in batch]
        result.extend(travel(xy))
    write(W / (code + ".distances"), dict(inventory=s.sha(inventory), growth=s.sha(path), values=result))


def inventory_row(code, entry, pins, polys):
    inv = read(W / (code + ".inventory"))
    pins["amx"].update({f"14/{x}/{y}": s.sha(a.mvt(x, y)) for x, y in inv["tiles"]})
    entry.update(counts=inv["counts"], lots=[], roots={}, edges={}, assemblies=[])
    if not inv["rows"]:
        return
    d = read(W / (code + ".growth"))
    fine_data = read(W / (code + ".fine"))
    for name, sha in {**read(W / (code + ".dem5")), **fine_data["tiles"]}.items():
        require(pins["dem"].setdefault(name, sha) == sha, name)
    pins["new_dem1a"][code] = [a.NAME(k) for k in fine_data["new"]]
    # The mosaic envelope can include tiles outside all clipped components.
    # Pin these downloads too even when the polygon sampler never opened them.
    for name in pins["new_dem1a"][code]:
        if name not in pins["dem"]:
            pins["dem"][name] = s.sha(a.DEM / name)
    pins["sources"].update(fine_data["sources"])
    for i, (key, w, size) in enumerate(inv["rows"]):
        area = size if size is not None else s.core.to_metres(sh.from_wkb(w), 32654).area
        entry["lots"].append(
            [key[0], key[1], key[2] if a.numbered(key) else None, area, d["info"].get(str(i))]
        )
    entry.update(roots=d["roots"], edges=d["edges"])
    require(len(d["assemblies"]) == len(fine_data["rows"]), code)
    distances_path = W / (code + ".distances")
    if not distances_path.exists():
        distances(code)
    dist = read(distances_path)
    require(
        dist["inventory"] == s.sha(W / (code + ".inventory"))
        and dist["growth"] == s.sha(W / (code + ".growth")),
        code,
    )
    require(len(d["assemblies"]) == len(dist["values"]), code)
    for j, (ids, r) in enumerate(zip(d["assemblies"], fine_data["rows"])):
        if r["first_stop"] == "deferred_budget":
            entry.setdefault("deferred_indexes", []).append(j)
        if r["first_stop"] == "return_bound":
            r["p25_shortfall_at_least_m"] = 140 - r["p25_upper_m"]
        if "relief_m" in r and r["relief_m"] < 150:
            r["relief_shortfall_m"] = 150 - r["relief_m"]
        r["direct_km"] = dist["values"][j]
        if r.get("tier"):
            parts = [sh.from_wkb(inv["rows"][i][1]) for i in ids]
            polys[f"{code}/{j}"] = sh.union_all(parts)
        entry["assemblies"].append(dict(lots=ids, vintage=a.VINTAGE, needs_moj2026=code, **r))


def classify_band(t):
    # Normalize #474 root stops and frozen pre-cleanup measurement caches alike.
    for rows, field in ((t["roots"].values(), "stop"), (t["assemblies"], "first_stop")):
        for row in rows:
            if row[field] in ("relief_prescreen", "unresolved_near_miss"):
                row[field] = belt.coarse_stop(row["span_m"] or 0)


def summarize(t):
    counts = list(t.get("counts", {}).values())
    roots = t.get("roots", {})
    rows = t.get("assemblies", [])
    return dict(
        cells=dict(Counter(r["stop"] for r in t["detail"].values())),
        numbered_hits=sum(v["numbered"] for v in counts),
        other_hits=sum(v["other"] for v in counts),
        numbered_unique=len(roots),
        roots=sum(v["area_m2"] >= 1000 for v in roots.values()),
        root_stops=dict(Counter(v["stop"] for v in roots.values())),
        assemblies=len(rows),
        stops=dict(Counter(r.get("tier", r["first_stop"]) for r in rows)),
    )


def rank(towns):
    result = []
    for code, t in towns.items():
        f = t["funnel"]
        stops = f["stops"]
        roots = f["root_stops"].get("unresolved_near_miss", 0)
        groups = stops.get("unresolved_near_miss", 0)
        priority = (
            "screen"
            if any(k.startswith("amx_screen_") for k in stops)
            else "unresolved_near_miss" if roots or groups else "no_dem1a" if stops.get("no_dem1a") else "remaining"
        )
        result.append(
            dict(
                code=code,
                priority=priority,
                unresolved_roots=roots,
                unresolved_assemblies=groups,
                no_dem1a=stops.get("no_dem1a", 0),
                qualified=f["cells"].get("qualified", 0),
                max_cm=max(
                    (v["cm"] for v in t["detail"].values() if v["stop"] == "qualified"), default=None
                ),
                evidence=f"snowrecon_honshu_amx_belt.json#/towns/{code}",
            )
        )
    return sorted(
        result,
        key=lambda r: (
            ["screen", "unresolved_near_miss", "no_dem1a", "remaining"].index(r["priority"]),
            -(r["max_cm"] or 0),
            -r["qualified"],
            r["code"],
        ),
    )


def manifest():
    sources = {}
    for cache, prefixes in ((belt.W, belt.prefs), (north, ["02", "05"])):
        for p in cache.glob("*.zip"):
            if p.name.startswith(("N03-", "A10-", "A11-", "A12-", "A13-", "A15-", "W01-", "W09-")) and (
                p.name.startswith("W") or any("_" + pref + "_" in p.name for pref in prefixes)
            ):
                sources[p.name] = s.sha(p)
    for pref in ("04", "07"):
        path = closed.CACHE / f"A13-15_{pref}_GML.zip"
        sources[path.name] = s.sha(path)
    for path in [
        W / "chubu.pbf",
        north / "tohoku.pbf",
        W / "akita.json",
        W / "buildings.json",
        W / "ski.json",
        W / "invalid.json",
        Path("/tmp/hbnew/chubu.npy"),
        Path("/tmp/hbnew/tohoku.npy"),
        *W.glob("G02-22*.zip"),
        *(s.K / (p + ".gis") for p in [*belt.prefs, "02", "05"]),
    ]:
        sources[path.name] = s.sha(path)
    return dict(source=s.inputs.PARCEL_SOURCES["amx2024"], sources=sources, amx={}, dem={}, new_dem1a={})


SHARDS = ROOT / "docs/snowrecon_honshu_amx_belt"


def shard(code, t, folder=SHARDS):
    if "evidence" not in t:
        return t
    require(t["evidence"] == code + ".json.gz", code)
    p = folder / t["evidence"]
    require(s.sha(p) == t["sha256"], "unexpected town evidence")
    with gzip.open(p, "rb") as f:
        extra = json.load(f)
    require(set(extra) == {"lots", "roots", "edges", "assemblies"}, code)
    return {**t, **extra}


def build(folder):
    towns = read(W / "scope.json")
    snow_table = read(W / "snow.json")
    controls, tiles = a.control()
    require(controls == read("tests/fixtures/honshu_picks.json")["amx"]["control"], "AMX control")
    pins = manifest()
    pins["amx"] = {f"14/{x}/{y}": s.sha(a.mvt(x, y)) for x, y in tiles}
    for k in read(W / "need5.json"):
        pins["dem"][a.NAME(k)] = s.sha(a.existing(tuple(k)))
    for path in sorted(a.DEM.glob("*.png")):
        pins["dem"][path.name] = s.sha(path)
    polys = {}
    win = read(W / "windows.json")
    boundaries = windows()
    for row in win.values():
        row.update(root_indexes={}, assembly_stops=Counter())
    for code, t in towns.items():
        screen = W / (code + ".screen")
        detail = read(screen) if screen.exists() else {}
        for k in t.pop("cells"):
            cm = snow_table.get(k)
            if k not in detail:
                require((cm or 0) < 161.3, (code, k))
                detail[k] = dict(stop="snow_unknown" if cm is None else "snow")
            detail[k].update(snow_fields(cm))
        t.update(detail=detail, scope="municipality" if code[:2] in belt.prefs else "window_only")
        if a.tilekeys(t):
            inventory_row(code, t, pins, polys)
            classify_band(t)
        t["funnel"] = summarize(t)
        if not t.get("lots"):
            continue
        # An intersecting mesh can extend outside the original resort window.
        # Trace a window only to roots touching its actual two-kilometre polygon.
        for site, row in win.items():
            if code not in row["missing"]:
                continue
            polygon = boundaries[site][1]
            inv = read(W / (code + ".inventory"))
            ids = np.array([int(i) for i in t["roots"]], dtype=int)
            mask = sh.intersects(polygon, sh.from_wkb([inv["rows"][i][1] for i in ids]))
            idxs = sorted(ids[mask].tolist())
            row["root_indexes"][code] = idxs
            links = {j for i in idxs for j in t["roots"][str(i)].get("links", [])}
            row["assembly_stops"].update(t["assemblies"][j]["first_stop"] for j in links)
            del inv
        t["screens"] = {
            str(i): dict(**r, parcels=[t["lots"][k][:4] for k in r["lots"]])
            for i, r in enumerate(t["assemblies"])
            if r.get("tier")
        }
        evidence = {k: t.pop(k) for k in ("lots", "roots", "edges", "assemblies")}
        filename = code + ".json.gz"
        with (folder / filename).open("wb") as f:
            with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=5) as stream:
                stream.write(encode(evidence).encode())
        del evidence
        t.update(evidence=filename, sha256=s.sha(folder / filename))
        print(code, t["funnel"]["stops"], flush=True)
    for site, row in win.items():
        row["prior_stop"] = next(r["first_stop"] for r in read(closed.OUT)["rows"] if r["site"] == site)
        t = towns[row["code"]]
        row["stops"] = dict(Counter(t["detail"][k]["stop"] for k in row["cells"]))
        row["by_code"] = {c: sorted(set(towns[c]["detail"]) & set(row["cells"])) for c in row["missing"]}
    # Site grouping is local to this evidence. No plot IDs or shared records.
    survivors = []
    for key, g in polys.items():
        code, j = key.split("/")
        r = towns[code]["screens"][j]
        if r.get("tier"):
            survivors.append((len(r["lots"]), r["tier"] != "amx_screen_pass", -r["median_m"], key))
    sites = []
    for *_, key in sorted(survivors):
        matches = [group for group in sites if any(polys[key].intersects(polys[k]) for k in group)]
        if matches:
            matches[0].append(key)
            for group in matches[1:]:
                matches[0].extend(group)
                sites.remove(group)
        else:
            sites.append([key])
    data = dict(
        scope=dict(
            unique_cells=len({k for t in towns.values() for k in t["detail"]}),
            qualified_cells=len(
                {k for t in towns.values() for k, v in t["detail"].items() if v["stop"] == "qualified"}
            ),
            qualified_hits=sum(t["funnel"]["cells"].get("qualified", 0) for t in towns.values()),
            root_stops=dict(
                sum((Counter(t["funnel"]["root_stops"]) for t in towns.values()), Counter())
            ),
            assembly_stops=dict(sum((Counter(t["funnel"]["stops"]) for t in towns.values()), Counter())),
        ),
        screen_groups=sites,
        vintage=a.VINTAGE,
        towns=towns,
        windows=win,
        queue=rank(towns),
        control=controls,
        lot_columns=["fude", "地番区域", "地番", "area_m2", "checks"],
        direct_km_columns="strip public public airline airline major town town town 50k 100k".split(),
        invalid_osm=read(W / "invalid.json"),
        ownership="unknown",
        assessed_value="unknown",
        registry="hold",
        story_regen_pending=True,
        gifu=dict(
            host="gis-gifu.jp/gifu/Map?mid=7",
            utc="2026-12-31T08:08:03Z",
            status="timeout",
            timeout_seconds=25,
        ),
    )
    return data, pins


def check(data, pins, folder=SHARDS):
    # The exact canonical digest binds every nested field, even in variable
    # length per-tile and per-district maps. Also validate domain invariants.

    require(
        hashlib.sha256(encode(data).encode()).hexdigest() == pins["payload_sha256"],
        "unexpected AMX evidence",
    )
    towns = data["towns"]
    require(
        len([c for c in towns if c[:2] in belt.prefs]) == 145 and not set(towns) & set(belt.arcs), "N03"
    )
    require(data["queue"] == rank(towns), "rank")
    require(data["control"] == read("tests/fixtures/honshu_picks.json")["amx"]["control"], "AMX")
    require(data["registry"] == "hold" and data["story_regen_pending"] is True, "information only")
    require(
        sum(len(t["detail"]) for t in towns.values())
        == sum(sum(t["funnel"]["cells"].values()) for t in towns.values()),
        "cell counts",
    )

    expected = windows()
    require(set(data["windows"]) == set(expected) and len(expected) == 19, "window IDs")
    for site, w in data["windows"].items():
        diagnosis, g, missing = expected[site]
        require(
            w["code"] == diagnosis["code"] and w["missing"] == missing and w["cells"] == mesh(g), site
        )
        require(w["stops"] == Counter(towns[w["code"]]["detail"][k]["stop"] for k in w["cells"]), site)
    require(
        {p.name for p in folder.iterdir()} == {t["evidence"] for t in towns.values() if "evidence" in t},
        "shards",
    )
    for code, t in towns.items():
        t = shard(code, t, folder)
        if t.get("roots"):
            classify_band(t)
        require(t["funnel"] == summarize(t), code)
        require(
            t.get("screens", {})
            == {
                str(i): dict(**r, parcels=[t["lots"][k][:4] for k in r["lots"]])
                for i, r in enumerate(t.get("assemblies", []))
                if r.get("tier")
            },
            code,
        )
        qualified = set()
        for key, row in t["detail"].items():
            require(all(row[k] == v for k, v in snow_fields(row["cm"]).items()), key)
            require(
                row["stop"]
                in {
                    "road",
                    "national",
                    "snow",
                    "snow_unknown",
                    "gis_unavailable",
                    "dem_gap",
                    "relief",
                    "qualified",
                },
                key,
            )
            if row["stop"] == "qualified":
                require(
                    row["cm"] >= 161.3 and row["road_m"] <= 1000 and row["dem5a"]["span_m"] >= 145, key
                )
                qualified.add(key)
        require(qualified == set(t.get("counts", {})), code)
        if not qualified:
            continue
        for count in t["counts"].values():
            total = count["numbered"] + count["other"]
            require(count["other"] == sum(count["other_by_district"].values()), code)
            require(count["other_share"] == (count["other"] / total if total else None), code)
        links = set()
        for key, root in t["roots"].items():
            i = int(key)
            require(root["area_m2"] == t["lots"][i][3] and t["lots"][i][2], key)
            if root["stop"] == "grow":
                require(
                    t["lots"][i][4]["role"] == "base"
                    and [i] in [t["assemblies"][j]["lots"] for j in root["links"]],
                    key,
                )
                links.update(root["links"])
        require(links == set(range(len(t["assemblies"]))), code)
        require(
            t.get("deferred_indexes", [])
            == [i for i, r in enumerate(t["assemblies"]) if r["first_stop"] == "deferred_budget"],
            code,
        )
        for row in t["assemblies"]:
            ids = row["lots"]
            require(1 <= len(ids) <= 5 and sorted(set(ids)) == ids, ids)
            require(
                row["vintage"] == a.VINTAGE
                and row["needs_moj2026"] == code
                and len(row["direct_km"]) == 11,
                code,
            )
            for i in ids:
                d = t["lots"][i][4]
                require(
                    d["role"] in ("base", "ski_through")
                    and not s.rules.national(d["a13_depth"], d["gis_depth"], d["contract"], 0),
                    i,
                )
                require(
                    not s.rules.resort_land(d["resort"])
                    and not (d["buildings"] and d["residential_m2"]),
                    i,
                )
            require(
                not set(row).intersection(
                    {
                        "site",
                        "owner",
                        "registry",
                        "packet",
                        "access",
                        "story",
                        "card",
                        "id",
                        "order",
                        "deck_rank",
                    }
                ),
                "AMX export",
            )
            stop = row["first_stop"]
            require(
                stop
                in {
                    "boundary_review",
                    "no_dem1a",
                    "deferred_budget",
                    "relief_prescreen",
                    "unresolved_near_miss",
                    "disconnected_relief",
                    "low_outside_base",
                    "relief",
                    "road",
                    "snow_fail_g02_22",
                    "snow_unverified_g02_22",
                    "return_bound",
                    "return",
                    "steep",
                    "needs_moj2026",
                },
                stop,
            )
            if stop == "boundary_review":
                require(
                    row["usable_m2"] == 0 and row["reason"] == "no_usable_area_after_public_clip", stop
                )
            if stop == "no_dem1a":
                require("coverage" in row, stop)
            if stop == "return_bound":
                require(len(row["grid_m"]) == 5 and max(row["grid_m"]) == row["p25_upper_m"] < 135, stop)
            require(("tier" in row) == (stop == "needs_moj2026"), stop)
            if "tier" in row:
                tier, misses = s.rules.vertical(row["relief_m"], row["median_m"], row["p25_m"])
                require(
                    tier != "fail" and row["tier"] == "amx_screen_" + tier and row["misses"] == misses,
                    stop,
                )
                require(
                    row["low_on_base"] and row["road_m"] <= 1000 and row["snow_g02_22_v2"] == "pass",
                    stop,
                )
    for code, names in pins["new_dem1a"].items():
        require(len(names) <= 6000 and set(names) <= pins["dem"].keys(), code)


def public_check():
    check(s.inputs.cached_payload(OUT), read(PINS))


def verify(pins):
    for tile, h in pins["amx"].items():
        z, x, y = map(int, tile.split("/"))
        require(z == 14 and s.sha(a.mvt(x, y)) == h, tile)
    for name, h in pins["dem"].items():
        key = tuple(map(int, Path(name).stem.split("-")[-3:]))
        require(s.sha(a.existing(key)) == h, name)


def publish():

    folder = W / "stage"
    folder.mkdir(exist_ok=True)
    data, pins = build(folder)
    pins["payload_sha256"] = hashlib.sha256(encode(data).encode()).hexdigest()
    verify(pins)
    save(data, pins, folder)


def save(data, pins, folder):
    check(data, pins, folder)
    SHARDS.mkdir(exist_ok=True)
    for p in folder.iterdir():
        (SHARDS / p.name).write_bytes(p.read_bytes())
    write(ROOT / PINS, pins)
    write(ROOT / OUT, s.inputs.stamped(OUT, data))
    import snowrecon_honshu_reopen as reopen

    reopen.publish()


def regressions():
    import subprocess

    require(a.control()[0] == read("tests/fixtures/honshu_picks.json")["amx"]["control"], "Tsukioka AMX")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/snowrecon_honshu_reopen.py"), "dry-run"], check=True
    )


def cleanup():
    public_check()
    data = read(OUT)
    pins = read(PINS)
    keep = set()
    for code, t in data["towns"].items():
        survivors = list(t.get("screens", {}).values())
        if survivors:
            town, _ = a.restore(code)
            for row in survivors:
                g = sh.union_all([town.usable(i) for i in row["lots"]])
                keep.update(a.NAME(k) for k in s.keys(g, 17))
    for p in a.DEM.glob("*.png"):
        n = p.name
        if n in pins["dem"] and n not in keep:
            if p.is_file() and not p.is_symlink() and s.sha(p) == pins["dem"][n]:
                p.unlink()


if __name__ == "__main__":
    import argparse, subprocess

    steps = dict(
        control=regressions,
        towns=towns,
        cells=candidates,
        layers=layers,
        census=census,
        northern=northern_windows,
        akita=akita_layers,
        check=public_check,
        cleanup=cleanup,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=[*steps, "grow", "fine", "publish", "measure"])
    parser.add_argument("--code")
    args = parser.parse_args()
    if args.step not in ("check", "control"):
        setup()
    if args.step in steps:
        steps[args.step]()
    elif args.step in ("grow", "fine"):
        require(args.code in read(W / "scope.json"), "unknown town")
        (grow if args.step == "grow" else fine)(args.code)
    elif args.step == "measure":
        jobs = []
        for path in sorted(W.glob("*.inventory")):
            inv = read(path)
            if inv["rows"]:
                detail = read(W / (path.stem + ".screen"))
                jobs.append(
                    (-max(v["cm"] for v in detail.values() if v["stop"] == "qualified"), path.stem)
                )
        for _, code in sorted(jobs):
            for step in ("grow", "fine"):
                subprocess.run([sys.executable, __file__, step, "--code", code], check=True)
    elif args.step == "publish":
        regressions()
        publish()
