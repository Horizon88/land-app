"""Rank HB only. Run with a trusted V2 model directory and Shapely >=2.1."""
import hashlib
import json
import math
import os
from contextlib import contextmanager
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError

import shapely as sh

from snowrecon_core import tile_xy
from snowrecon_dem import GSI, fetch
from snowrecon_inputs import BATCH, PLOTS, ROOT, ready, stamped
from snowrecon_resorts import GEOD, batch_views
import snowrecon_snowline as snow

# JMA observation area codes for Iburi, Shiribeshi and Kamikawa.
AREAS = {"21": "伊達市 壮瞥町 洞爺湖町", "16": "仁木町 赤井川村 小樽市 留寿都村 喜茂別町 ニセコ町 蘭越町 倶知安町 共和町", "12": "美瑛町 富良野市 上富良野町 中富良野町"}
ASSUMPTIONS = dict(riders=12, laps_per_day=6, track_width_m=8, usable_share=.5)
METRICS = ("connected_ac", "ski_m", "route_drop_m")


def nearest(town, centroid, stations):
    prefix = next((k for k, towns in AREAS.items() if town in towns.split()), None)
    if prefix is None:
        raise ValueError(f"No JMA observation area configured for {town}")
    choices = []
    for key, st in stations.items():
        if key.startswith(prefix) and st["elems"][5] == "1":
            lon, lat = [st[k][0] + st[k][1]/60 for k in ("lon", "lat")]
            km = GEOD.inv(centroid.x, centroid.y, lon, lat)[2]/1000
            if km <= 30:
                choices.append((km, key))
    return min(choices, default=(None, None))


def series(key, station, model, folder):
    """Full DJFM observation window of V2 storms.measure. Never change the model cache."""
    meta = model / "cache" / (key + ".meta")
    if meta.exists():
        kind, block = json.loads(meta.read_bytes())
    else:
        page = snow.fetch("pref"+key[:2], snow.JMA+"select/prefecture.php?prec_no="+key[:2])
        kind, block = re.search(r"viewPoint\('([as])','(\d+)','" + re.escape(station["kjName"]) + "'", page).groups()
    (folder / meta.name).write_text(json.dumps([kind, block]))
    for winter in range(2016, 2027):
        for month in (12, 1, 2, 3):
            year = winter - (month == 12)
            name = f"{key}-{year}-{month}"
            path = model / "cache" / name
            if not path.exists():
                url = (snow.JMA + f"view/daily_{kind}1.php?prec_no={key[:2]}&block_no={block}"
                       f"&year={year}&month={month}&day=&view=")
                snow.fetch(name, url)
                path = snow.CACHE / name
            (folder / name).write_bytes(path.read_bytes())
    digest = hashlib.sha256()
    for path in sorted(folder.glob(key+"*")):
        digest.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def benchmark(terrain, model):
    ref = next(r for r in json.loads((model/"rerank_hokkaido.json").read_bytes())["candidates"] if r["id"] == "T84")
    poly = sh.from_wkb(json.loads((model/"cache/shapes").read_bytes())["T84"])
    actual = terrain.measure("T", {}, poly)
    pairs = {k: [ref["terrain"][k], actual.get(k)] for k in METRICS}
    return dict(id="T84", metrics=pairs, passed=all(b is not None and abs(b-a) <= .01*a for a,b in pairs.values()))


def japan_terrain(terrain, poly):
    result = terrain.measure("JP", {}, poly)
    if result.get("coverage", 0) >= .9:
        return result
    # Supply missing GSI tiles in the native directory layout, keeping the
    # reference model and its original terrain cache read-only.
    west, south, east, north = poly.bounds
    left, top = map(int, tile_xy(north, west, 15))
    right, bottom = map(int, tile_xy(south, east, 15))
    original = terrain.S
    try:
        terrain.S = snow.CACHE / "hb"
        terrain.tile.cache_clear()
        for layer in ("dem5a_png", "dem5b_png", "dem5c_png", "dem_png"):
            scale = 2 if layer == "dem_png" else 1
            z = 14 if scale == 2 else 15
            for x in range(left//scale, right//scale+1):
                for y in range(top//scale, bottom//scale+1):
                    path = terrain.S / f"google-earth/build/cache/dem/{layer}/{z}/{x}/{y}.png"
                    if not path.exists():
                        path.parent.mkdir(exist_ok=True, parents=True)
                        try:
                            path.write_bytes(fetch(GSI.format(layer=layer, z=z, x=x, y=y)))
                        except HTTPError as exc:
                            if exc.code != 404:
                                raise
                            path.touch()
        return terrain.measure("JP", {}, poly)
    finally:
        terrain.S = original
        terrain.tile.cache_clear()


def capacity(passed, terrain, poly, score, weather):
    if not passed or not weather.get("observed_pairs"):
        return None
    result = japan_terrain(terrain, poly)
    if result.get("coverage", 0) >= .9:
        return score.capacity(result, weather).get("days_without_refill")


@contextmanager
def model_directory(model):
    # V2 resolves its sibling data relative to the working directory.
    cwd = Path.cwd()
    os.chdir(model)
    sys.path.insert(0, str(model))
    try:
        yield
    finally:
        sys.path.pop(0)
        os.chdir(cwd)


def weather_data(model, lots, rows):
    import score, storms, terrain
    if any(score.cfg[k] != v for k, v in ASSUMPTIONS.items()):
        raise ValueError("V2 capacity assumptions changed")
    check = benchmark(terrain, model)
    print("Japan V2", check, flush=True)
    stations = json.loads((model/"cache/jma").read_bytes())
    measured = {}
    with TemporaryDirectory() as tmp:
        storms.C = Path(tmp)
        for pid, row in rows.items():
            km, key = nearest(row["municipality"], lots[pid].centroid, stations)
            if key and key not in measured:
                digest = series(key, stations[key], model, storms.C)
                measured[key] = storms.measure(key), digest
            weather, digest = measured.get(key, ({}, None))
            days = capacity(check["passed"], terrain, lots[pid], score, weather)
            interval = weather.get("mean_days")
            yield pid, dict(station_id=key, station=stations[key]["enName"] if key else None,
                            station_km=round(km, 3) if key else None, series_sha256=digest,
                            observed_pairs=weather.get("observed_pairs"), storm_days=interval,
                            capacity_days=days, lasts_to_refill=days >= interval if days is not None and interval is not None else None,
                            model_test=check, assumptions=ASSUMPTIONS)


def gate(row, policy):
    if ready(row, policy):
        return "verified"
    # A labelled exception describes the outstanding approval, never grants it.
    if row.get("lane") and ready(row, dict(policy, return_graded=True, allow_skithrough=True,
                                            regions={"Kamikawa": "v2"})):
        return "lane"
    return "pending"


def order(item):
    pid, row = item
    p = row["planner"]
    median = (row.get("return_msr") or {}).get("median")
    return (("verified", "lane", "pending").index(p["gate"]), not p["nearby_view"],
            p["resort_km"] // 5, p["storm_days"] is None,
            (True, False, None).index(p["lasts_to_refill"]),
            -median if median is not None else math.inf, row["road_m"], pid)


def verify(rows, lots, policy):
    from snowrecon_inputs import validate_planner
    manifest = json.loads((ROOT/"scripts/snowrecon_batch_stations.json").read_bytes())
    for rank, (pid, row) in enumerate(sorted(rows.items(), key=order), 1):
        p = row["planner"]
        validate_planner(p, manifest)
        km, key = nearest(row["municipality"], lots[pid].centroid, manifest["stations"])
        if not lots[pid].covers(sh.geometry.Point(*p["observer"][:2])):
            raise ValueError("observer outside HB outline " + pid)
        if (row["planner_rank"] != rank or p["gate"] != gate(row, policy)
                or p["station_id"] != key or p["station_km"] != (round(km, 3) if key else None)):
            raise ValueError("invalid planner evidence " + pid)


def main(model):
    if tuple(map(int, sh.__version__.split(".")[:2])) < (2, 1):
        raise RuntimeError("V2 terrain requires Shapely >=2.1 (Python >=3.10)")
    from snowrecon_inputs import dependencies, stamp
    data = json.loads((ROOT/BATCH).read_bytes())
    previous = data.pop("_inputs")
    for key, digest in stamp(dependencies(BATCH)).items():
        if previous.get(key) != digest and key != "scripts/snowrecon_batch_stations.json":
            raise ValueError("stale batch input " + key)
    rows = data["plots"]
    lots = {f["properties"]["id"]: sh.geometry.shape(f["geometry"])
            for f in json.loads((ROOT/PLOTS).read_bytes())["features"]
            if f["properties"]["deck"] == "hokkaido-batch"}
    if lots.keys() != rows.keys():
        raise ValueError("HB outline mismatch")
    policy = json.loads((ROOT/"scripts/snowrecon_policy.json").read_bytes())
    views = batch_views(lots)
    with model_directory(model):
        results = dict(weather_data(model, lots, rows))
    for pid, weather in results.items():
        row = rows[pid]
        row["planner"] = dict(views[pid], **weather, gate=gate(row, policy))
    for rank, (pid, row) in enumerate(sorted(rows.items(), key=order), 1):
        row["planner_rank"] = rank
        print(rank, pid, row["planner"]["gate"])
    verify(rows, lots, policy)
    (ROOT/BATCH).write_text(json.dumps(stamped(BATCH, data), ensure_ascii=False, allow_nan=False, indent=1)+"\n")
    print("Run snowrecon_handoff_audit.py next to refresh the audit and ranked CSV.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
