"""Southern Tohoku AMX screen, pending 2026 MOJ and 2025 forest GIS."""

import gzip, hashlib, sys, zipfile
from tempfile import TemporaryDirectory
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import requests
import shapely as sh
import snowrecon_honshu_amx_belt as m

a, s, b = m.a, m.s, m.b
read, write, require = m.read, m.write, m.require
W = m.W.parent / "honshu-amx-south"
OUT = "docs/snowrecon_honshu_amx_south.json"
PINS = "scripts/snowrecon_honshu_amx_south_sources.json"
PREFS = ("06", "04", "07")


def setup():
    m.W = W
    m.setup()
    b.CACHE = W
    s.DIRS.extend([W, m.closed.CACHE])
    s.DIRS.append(m.north)
    b.CODES = set()
    b.borders.cache_clear()


def source(name, folder):
    path = W / name
    if not path.exists():
        cached = next((d / name for d in s.DIRS if (d / name).is_file()), None)
        if cached:
            path.symlink_to(cached.resolve())
        else:
            require(a.disk() > 5.5 * 2**20, "disk")
            url = b.MLIT + folder + "/" + name
            print(url, flush=True)
            r = requests.get(url, timeout=45)
            r.raise_for_status()
            tmp = path.with_suffix(".part")
            tmp.write_bytes(r.content)
            require(zipfile.is_zipfile(tmp), name)
            tmp.replace(path)
    digest = s.sha(path)
    require(s.KNOWN.get(name, digest) == digest, name)
    s.KNOWN[name] = digest
    return digest


def inputs():
    groups = {}
    pins = {}
    for p in PREFS:
        for layer in ("N03", "A13", "A12", "A10", "A11", "A15"):
            base, folder = (
                ("N03-20260101", "N03/N03-2026")
                if layer == "N03"
                else (layer + "-15", layer + "/" + layer + "-15")
            )
            name = f"{base}_{p}_GML.zip"
            pins[name] = source(name, folder)
        names, _ = b.borders(p)
        b.CODES = {"06201"} if p == "06" else {c for c in names if c and c.startswith(p)}
        b.borders.cache_clear()
        polys = b.borders(p)[1]
        require(set(polys) == b.CODES, p)
        for code, g in polys.items():
            groups[code] = dict(name=names[code], cells=m.mesh(g))
        print(p, len(polys), flush=True)
    write(W / "towns.json", groups)
    for name in ("W01-14.zip", "W09-05.zip"):
        pins[name] = source(name, None)
    for tile in sorted({k[:4] for t in groups.values() for k in t["cells"]}):
        for e in ("G02-22", "G02-12"):
            name = f"{e}_{tile}-jgd_GML.zip"
            pins[name] = source(name, "G02/" + e)
    write(W / "archives.json", pins)


def cells():
    s.KNOWN.update(read(W / "archives.json"))
    groups, table = m.snow()
    roads = m.road_index("tohoku")
    items = {}
    for code, t in groups.items():
        rows = items[code] = {}
        for k in t["cells"]:
            cm = table.get(k)
            if (cm or 0) < 161.3:
                continue
            g = s.climate.mesh_cell(k)
            u = s.core.to_metres(g, 32654)
            road = u.distance(roads.geometries[roads.nearest(u)])
            stop = (
                "road"
                if road > 1000
                else "national" if s.overlap(g, s.layer(code[:2], "08")).covers(g) else "pending"
            )
            rows[k] = dict(cm=cm, road_m=road, stop=stop)
    write(W / "candidates.json", items)
    need = sorted(
        {
            tile
            for rows in items.values()
            for k, r in rows.items()
            if r["stop"] == "pending"
            for tile in s.keys(a.margin(k), 15)
        }
    )
    write(W / "need5.json", need)
    print(len(need), Counter(r["stop"] for rows in items.values() for r in rows.values()), flush=True)
    m.belt.acquire(need)


def layers():
    # Reuse #499's regional OSM reader with the pinned Tohoku extract.
    path = m.north / "tohoku.pbf"
    alias = W / "chubu.pbf"
    if not alias.exists():
        alias.symlink_to(path.resolve())
    require(alias.resolve() == path.resolve(), "Tohoku extract")
    pins = {"chubu.pbf": {"sha256": read(s.SOURCES)["sha256"][path.name]}}
    masks = {
        c: sh.box(
            *sh.total_bounds([s.climate.mesh_cell(k) for k, v in rows.items() if v["stop"] == "pending"])
        ).buffer(0.06)
        for c, rows in read(W / "candidates.json").items()
        if any(v["stop"] == "pending" for v in rows.values())
    }
    with patch.object(m.belt, "W", W), patch.object(m.belt, "pins", pins), patch.object(
        m.belt, "prefs", (*PREFS, "06")
    ), patch.object(b, "borders", lambda p: ({}, {c: g for c, g in masks.items() if c.startswith(p)})):
        m.belt.layers()


def census():
    a.ALLOW_RANGES = True
    items = read(W / "candidates.json")
    towns = read(W / "towns.json")
    order = []
    for c, values in items.items():
        require(m.screen_one(c, values), f"incomplete DEM5A acquisition {c}")
        eligible = [(-v["cm"], v["road_m"]) for v in values.values() if v["stop"] == "qualified"]
        if eligible:
            order.append((*min(eligible), c))
    for _, _, c in sorted(order):
        if (W / (c + ".inventory")).exists():
            continue
        row = dict(name=towns[c]["name"], detail=items[c])
        a.ranges({c: row})
        a.inventory(c, row)


class SouthTown(m.ScreenTown):
    def lot(self, i):
        # Only the A13 boundary can be tested. No placeholder GIS result
        # is exported or used as evidence of clearance.
        if i not in self.info:
            d = super().lot(i)
            # Retain even sub-10% intersections as resort holds in this lane.
            if d.get("resort", 0) > 0:
                d["role"] = "resort_land"
            elif d.get("buildings", 0) or d.get("residential_m2", 0):
                d["built_on_review"] = True
            for field in ("gis_m2", "gis_depth", "contract"):
                d.pop(field, None)
            d["kokuyu2025"] = "pending_reopen"
        return self.info[i]

    def usable(self, i):
        g = self.gs[i]
        return g.difference(s.overlap(g, s.layer(self.pref, "08"))) if self.lot(i)["a13_m2"] else g


def configure(code):
    b.CACHE = W
    b.CODES = set(read(W / "towns.json"))
    b.borders.cache_clear()
    s.KNOWN.update(read(W / "archives.json"))
    s.raw_snow = lambda: {}
    s.snow = m.lru_cache(None)(s.snow)


def pending_forest(*args):
    return dict(overlap_m2=None, depth_upper_m=None, contract_10m=None)


def a13_only(depth, modern, contract, protection):
    require(modern is None and contract is None and protection == 0, "A13 only")
    if depth is None:
        return "boundary_unknown"
    if depth > 5:
        return "national_depth"
    return None


def measure(code, step):
    # #539 selects a regional road tree by its own town prefixes.
    roads = m.road_index
    with patch.object(s.g, "national", pending_forest), patch.object(
        s.rules, "national", a13_only
    ), patch.object(m, "configure_town", configure), patch.object(
        m, "ScreenTown", SouthTown
    ), patch.object(
        a, "ScreenTown", SouthTown
    ), patch.object(
        m, "road_index", lambda region: roads("tohoku")
    ):
        (m.grow if step == "grow" else m.fine)(code)


def seeds():
    return {v["id"]: v for v in read(m.closed.OUT)["seeds"] if v["pref"] in ("04", "07")}


def windows(towns):
    result = {}
    for key, seed in seeds().items():
        g = m.closed.window(seed["point"])
        keys = set(m.mesh(g))
        stops = Counter()
        root_stops = Counter()
        codes = {}
        best = None
        for code, t in towns.items():
            cells = sorted(keys.intersection(t["detail"]))
            if not cells:
                continue
            indexes = []
            roots = []
            if t.get("roots"):
                inv = read(W / (code + ".inventory"))
                hits = {i for i, (_, w, _) in enumerate(inv["rows"]) if g.intersects(sh.from_wkb(w))}
                roots = sorted(i for i in hits if str(i) in t["roots"])
                root_stops.update(t["roots"][str(i)]["stop"] for i in roots)
                for j, r in enumerate(t["assemblies"]):
                    if hits.isdisjoint(r["lots"]):
                        continue
                    indexes.append(j)
                    stops[r.get("tier", r["first_stop"])] += 1
                    if "median_m" in r:
                        item = (
                            r.get("tier") == "amx_screen_pass",
                            bool(r.get("tier")),
                            r["median_m"],
                            code,
                            j,
                        )
                        best = max(best, item) if best else item
            codes[code] = dict(cells=cells, root_indexes=roots, assembly_indexes=indexes)
        cell_stops = Counter(towns[c]["detail"][k]["stop"] for c, d in codes.items() for k in d["cells"])
        reason = (
            "measured"
            if best
            else (
                "no_complete_return"
                if stops
                else "no_intersecting_assembly" if cell_stops["qualified"] else "no_qualifying_cell"
            )
        )
        result[key] = dict(
            name=seed["sources"][0]["name"],
            coverage=codes,
            cell_stops=cell_stops,
            root_stops=root_stops,
            assembly_stops=stops,
            reason=reason,
            best=list(best[-2:]) if best else None,
        )
    return result


@m.lru_cache(1)
def graph():
    import numpy as np
    from scipy.spatial import cKDTree

    path = m.north / "station.npz"
    require(s.sha(path) == read(s.SOURCES)["sha256"][path.name], "Morioka")
    with np.load(path) as d:
        xy = np.column_stack([d["x"], d["y"]])
        origin = d["station"].tolist()
        return (
            cKDTree(xy * [0.77, 1]),
            xy,
            d["distance"],
            origin,
            m.closed.distance(origin, xy[int(d["start"])]),
        )


def morioka(xy):
    import math

    tree, nodes, d, station, start = graph()
    i = tree.query([0.77 * xy[0], xy[1]])[1]
    snap = m.closed.distance(xy, nodes[i])
    reason = (
        "snap_over_1km"
        if max(start, snap) > 1000
        else "unreachable" if not math.isfinite(d[i]) else None
    )
    return dict(
        directed_km=None if reason else float(d[i]) / 1000,
        reason=reason,
        snap_m=snap,
        station_snap_m=start,
        great_circle_km=m.closed.distance(station, xy) / 1000,
    )


def snow(cm):
    v = m.snow_fields(cm)
    del v["hokuriku_shinetsu"]
    return v


def rank(towns):
    rows = m.rank(towns)
    for r in rows:
        r["evidence"] = Path(OUT).name + "#/towns/" + r["code"]
    priority = ["screen", "no_dem1a", "unresolved_near_miss", "remaining"]
    for r in rows:
        if r["no_dem1a"] and r["priority"] != "screen":
            r["priority"] = "no_dem1a"
    return sorted(
        rows,
        key=lambda r: (priority.index(r["priority"]), -(r["max_cm"] or 0), -r["qualified"], r["code"]),
    )


def scope(towns):
    totals = {
        k: dict(sum((Counter(t["funnel"][k]) for t in towns.values()), Counter()))
        for k in ("cells", "root_stops", "stops")
    }
    totals.update(
        {
            k: sum(t["funnel"][k] for t in towns.values())
            for k in ("numbered_hits", "other_hits", "numbered_unique", "roots", "assemblies")
        }
    )
    totals["unique_qualified"] = len(
        {k for t in towns.values() for k, v in t["detail"].items() if v["stop"] == "qualified"}
    )
    return totals


def groups(polys, towns):
    sites = []
    for key in sorted(polys, key=lambda k: (len(towns[k[0]]["assemblies"][k[1]]["lots"]), k)):
        joined = [group for group in sites if any(polys[key].intersects(polys[k]) for k in group)]
        for group in joined:
            sites.remove(group)
        sites.append([key] + [v for group in joined for v in group])
    return [[list(k) for k in group] for group in sites]


SHARDS = m.ROOT / OUT[:-5]


def build(folder):
    control, tiles = a.control()
    pins = dict(
        source=s.inputs.PARCEL_SOURCES["amx2024"],
        sources=read(W / "archives.json"),
        amx={f"14/{x}/{y}": s.sha(a.mvt(x, y)) for x, y in tiles},
        dem={},
        new_dem1a={},
    )
    for name, digest in pins["sources"].items():
        require(s.sha(W / name) == digest, name)
    for p in (
        m.north / "tohoku.pbf",
        m.north / "station.npz",
        Path("/tmp/hbnew/tohoku.npy"),
        W / "ski.json",
        W / "buildings.json",
        W / "invalid.json",
    ):
        pins["sources"][p.name] = s.sha(p)
    pins["sources"].update(s.SKI)
    for k in read(W / "need5.json"):
        pins["dem"][a.NAME(k)] = s.sha(a.existing(tuple(k)))
    for p in a.DEM.glob("*.png"):
        pins["dem"][p.name] = s.sha(p)
    towns = read(W / "towns.json")
    table = read(W / "snow.json")
    polys = {}
    for code, t in towns.items():
        rows = t["detail"] = read(W / (code + ".screen"))
        for k in t.pop("cells"):
            cm = table.get(k)
            r = rows.setdefault(k, dict(stop="snow_unknown" if cm is None else "snow"))
            r.update(snow(cm), kokuyu2025="pending_reopen")
        if a.tilekeys(t):
            m.inventory_row(code, t, pins, polys)
            m.classify_band(t)
            if t["assemblies"]:
                inv = read(W / (code + ".inventory"))
                gs = sh.from_wkb([v[1] for v in inv["rows"]])
                for r in t["assemblies"]:
                    r.pop("regional_v2", None)
                    r["kokuyu2025"] = "pending_reopen"
                    if code[:2] in ("04", "07"):
                        r["morioka"] = morioka(sh.union_all(gs[r["lots"]]).centroid.coords[0])
                del inv, gs
            for r in t["roots"].values():
                r["kokuyu2025"] = "pending_reopen"
            t["no_dem1a_indexes"] = [
                j for j, r in enumerate(t["assemblies"]) if r["first_stop"] == "no_dem1a"
            ]
        t["funnel"] = m.summarize(t)
    polys = {(k.split("/")[0], int(k.split("/")[1])): v for k, v in polys.items()}
    data = dict(
        towns=towns,
        scope=scope(towns),
        control=control,
        windows=windows(towns),
        queue=rank(towns),
        screen_groups=groups(polys, towns),
        invalid_osm=read(W / "invalid.json"),
        vintage=a.VINTAGE,
        registry="hold",
        ownership="unknown",
        assessed_value="unknown",
        resort_affiliation="unknown",
        boundary="A13 08 only",
        kokuyu2025="pending_reopen",
        lot_columns=["fude", "地番区域", "地番", "area_m2", "checks"],
        direct_km_columns="strip public public airline airline major town town town 50k 100k".split(),
    )
    for code, t in towns.items():
        if not t.get("lots"):
            continue
        evidence = {k: t.pop(k) for k in ("lots", "roots", "edges", "assemblies")}
        path = folder / (code + ".json.gz")
        with path.open("wb") as f:
            with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=5) as stream:
                stream.write(m.encode(evidence).encode())
        t.update(evidence=path.name, sha256=s.sha(path))
        del evidence
    return data, pins


def digest(data):
    return hashlib.sha256(m.encode(data).encode()).hexdigest()


def check(data, pins, folder=SHARDS):
    require(digest(data) == pins["payload_sha256"], "unexpected south evidence")
    towns = data["towns"]
    require(data["control"] == read("tests/fixtures/honshu_picks.json")["amx"]["control"], "AMX control")
    require(
        set(towns) == set(pins["municipalities"])
        and Counter(c[:2] for c in towns) == {"04": 39, "06": 1, "07": 59}
        and "06201" in towns,
        "N03",
    )
    require(
        data["registry"] == "hold"
        and data["ownership"] == "unknown"
        and data["kokuyu2025"] == "pending_reopen",
        "holds",
    )
    require(scope(towns) == data["scope"] and rank(towns) == data["queue"], "funnel")
    require(set(data["windows"]) == set(seeds()), "resorts")
    eligible = set()
    require(
        {p.name for p in folder.iterdir()} == {t["evidence"] for t in towns.values() if "evidence" in t},
        "shards",
    )
    for c, t in towns.items():
        t = m.shard(c, t, folder)
        require(t["funnel"] == m.summarize(t), c)
        qualified = set()
        for k, v in t["detail"].items():
            require(
                v["kokuyu2025"] == "pending_reopen" and all(v[f] == z for f, z in snow(v["cm"]).items()),
                k,
            )
            require(
                v["stop"]
                in ("snow_unknown", "snow", "road", "national", "dem_gap", "relief", "qualified"),
                k,
            )
            if v["stop"] == "qualified":
                require(v["cm"] >= 161.3 and v["road_m"] <= 1000 and v["dem5a"]["span_m"] >= 145, k)
                qualified.add(k)
            elif v["stop"] in ("snow_unknown", "snow"):
                require((v["cm"] or 0) < 161.3, k)
        require(qualified == set(t.get("counts", {})), c)
        for r in t.get("counts", {}).values():
            require(sum(r["other_by_district"].values()) == r["other"], c)
        if not qualified:
            continue
        links = set()
        for key, r in t["roots"].items():
            require(r["kokuyu2025"] == "pending_reopen" and t["lots"][int(key)][2], key)
            if r["stop"] == "grow":
                require([int(key)] in [t["assemblies"][j]["lots"] for j in r["links"]], key)
                links.update(r["links"])
            if r["stop"] in ("unresolved_near_miss", "relief_prescreen"):
                require(r["stop"] == m.belt.coarse_stop(r["span_m"] or 0), key)
        require(links == set(range(len(t["assemblies"]))), c)
        for stop, field in [("no_dem1a", "no_dem1a_indexes"), ("deferred_budget", "deferred_indexes")]:
            require(
                t.get(field, [])
                == [i for i, r in enumerate(t["assemblies"]) if r["first_stop"] == stop],
                c,
            )
        for j, r in enumerate(t["assemblies"]):
            ids = r["lots"]
            require(1 <= len(ids) <= 5 and len(set(ids)) == len(ids), c)
            require(
                r["kokuyu2025"] == "pending_reopen"
                and r["needs_moj2026"] == c
                and r["vintage"] == a.VINTAGE
                and len(r["direct_km"]) == 11,
                c,
            )
            require(
                not set(r)
                & {
                    "owner",
                    "id",
                    "card",
                    "site",
                    "registry",
                    "packet",
                    "access",
                    "story",
                    "order",
                    "deck_rank",
                },
                c,
            )
            if c != "06201":
                require("morioka" in r, c)
            for i in ids:
                d = t["lots"][i][4]
                require(
                    d["role"] in ("base", "ski_through")
                    and d["resort"] == 0
                    and d["a13_depth"] <= 5
                    and d["park"] == 0
                    and d["land"] in ("none", "notice")
                    and not (d["buildings"] and d["residential_m2"]),
                    c,
                )
                require(d["role"] != "base" or not d["protected"], c)
            stop = r["first_stop"]
            require(
                stop
                in {
                    "relief_prescreen",
                    "unresolved_near_miss",
                    "no_dem1a",
                    "deferred_budget",
                    "boundary_review",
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
            if stop in ("relief_prescreen", "unresolved_near_miss"):
                require(stop == m.belt.coarse_stop(r["span_m"]), c)
            if stop == "no_dem1a":
                require("coverage" in r, c)
            if stop == "deferred_budget":
                require("reason" in r, c)
            require(("tier" in r) == (stop == "needs_moj2026"), c)
            if "tier" in r:
                tier, misses = s.rules.vertical(r["relief_m"], r["median_m"], r["p25_m"])
                require(
                    tier != "fail"
                    and r["tier"] == "amx_screen_" + tier
                    and misses == r["misses"]
                    and r["low_on_base"]
                    and r["road_m"] <= 1000
                    and r["snow_g02_22_v2"] == "pass",
                    c,
                )
                eligible.add((c, j))
    require(eligible == {tuple(k) for g in data["screen_groups"] for k in g}, "site groups")
    for c, tiles in pins["new_dem1a"].items():
        require(len(tiles) <= 6000 and set(tiles) <= pins["dem"].keys(), c)


def public_check():
    check(s.inputs.cached_payload(OUT), read(PINS))


def publish():
    import snowrecon_honshu_reopen as reopen

    m.regressions()
    with TemporaryDirectory(dir=W) as tmp:
        folder = Path(tmp)
        data, pins = build(folder)
        pins["municipalities"] = sorted(data["towns"])
        pins["payload_sha256"] = digest(data)
        m.verify(pins)
        check(data, pins, folder)
        SHARDS.mkdir(exist_ok=True)
        for p in folder.iterdir():
            p.replace(SHARDS / p.name)
    print(data["scope"], flush=True)
    write(m.ROOT / PINS, pins)
    write(m.ROOT / OUT, s.inputs.stamped(OUT, data))
    reopen.publish()


def cleanup():
    public_check()
    pins = read(PINS)
    data = read(OUT)
    retain = set()
    for code, t in data["towns"].items():
        t = m.shard(code, t, SHARDS)
        if any(r.get("tier") for r in t.get("assemblies", [])):
            inv = read(W / (code + ".inventory"))
            for r in t["assemblies"]:
                if r.get("tier"):
                    for i in r["lots"]:
                        for z in (15, 17):
                            retain.update(a.NAME(k) for k in s.keys(sh.from_wkb(inv["rows"][i][1]), z))
    for p in a.DEM.glob("*.png"):
        if not p.is_symlink() and p.name not in retain and pins["dem"].get(p.name) == s.sha(p):
            p.unlink()


if __name__ == "__main__":
    import argparse, subprocess

    steps = dict(
        control=m.regressions,
        inputs=inputs,
        cells=cells,
        layers=layers,
        census=census,
        check=public_check,
        publish=publish,
        cleanup=cleanup,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=[*steps, "grow", "fine", "measure"])
    parser.add_argument("--code")
    args = parser.parse_args()
    if args.step not in ("check", "control"):
        setup()
    if args.step in steps:
        steps[args.step]()
    elif args.step == "measure":
        jobs = []
        for path in W.glob("*.inventory"):
            if read(path)["rows"]:
                jobs.append(
                    (
                        *min(
                            (-v["cm"], v["road_m"])
                            for v in read(path.with_suffix(".screen")).values()
                            if v["stop"] == "qualified"
                        ),
                        path.stem,
                    )
                )
        for _, _, code in sorted(jobs):
            for step, ext in [("grow", ".growth"), ("fine", ".fine")]:
                if not (W / (code + ext)).exists():
                    subprocess.run([sys.executable, __file__, step, "--code", code], check=True)
    else:
        require(args.code in read(W / "towns.json"), "N03")
        measure(args.code, args.step)
