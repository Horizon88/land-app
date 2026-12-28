"""Run 82. Research only. Writes the comparison and optional aerials, never live policy or plots."""
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh

import snowrecon_batch as batch
import snowrecon_core as core
import snowrecon_inputs as inputs
import snowrecon_lidar as lidar
import snowrecon_resorts as resorts

ROOT = Path(__file__).resolve().parents[1]


def inventory():
    import osmium
    path = batch.routes.CACHE / "osm/hokkaido.osm.pbf"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != batch.read("data/snowrecon_landuse.json")["sources"]["hokkaido.pbf"]["sha256"]:
        raise ValueError("unreviewed OSM")
    areas, _ = resorts.anchors({"kiroro": ("way", 1081650641)})
    del areas["yotei"]
    ways = osmium.FileProcessor(str(path)).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)
    ).with_filter(osmium.filter.KeyFilter("piste:type", "landuse"))
    for way in ways:
        t = way.tags
        if t.get("piste:type") == "downhill" and t.get("area") != "yes" and not way.is_closed():
            level = t.get("piste:difficulty")
            if level not in ("easy", "intermediate", "advanced") or t.get("disused") == "yes":
                continue
            line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
            for area, poly in areas.items():
                if poly.covers(line.interpolate(.5, normalized=True)):
                    crs = core.local_crs(line)
                    local = core.to_metres(line, crs)
                    yield way.id, area, level, local.coords[0], local.coords[-1], core.from_metres(local.buffer(15), crs)
        elif t.get("landuse") in ("farmland", "orchard") and way.is_closed() and len(way.nodes) >= 4:
            geom = sh.Polygon([(n.lon, n.lat) for n in way.nodes])
            if geom.is_valid and (t.get("terraced") == "yes" or t.get("crop") == "rice" or t.get("farmland") == "rice"):
                yield way.id, "farmland", "farm", None, None, geom


def pair(g, source):
    result = {}
    for name, metric in (("m0", "pixel"), ("m1", "segment30")):
        stats = lidar.msr(g, source=source, metric=metric)
        if not stats:
            return None
        ret = stats["return_msr"]
        steep = stats["steep_msr"]["median"]
        if name == "m1" and steep != result["steep"]:
            raise ValueError("steep changed")
        result.update(steep=steep)
        result[name] = dict(median=ret["median"], p25=ret["p25"], passed=lidar.natural_pass(ret))
    return result


def candidate(item):
    key, area, level, a, b, g = item
    if level == "farm" and g.area < 1e-6:
        return
    raw, tf, ratio, relief, digest, inside, _ = lidar.surface(g, masks=True)
    if ratio != 1:
        return
    if level == "farm":
        # Rice-field bench proxy: majority flat, plus at least 50 steep pixels.
        slope = np.hypot(*np.gradient(raw))/(tf.a*np.cos(np.radians(g.centroid.y)))
        if np.mean(slope[inside] < .05) < .5 or np.sum(slope[inside] > .35) < 50:
            return
        drop = None
    else:
        project = core.transformer(core.local_crs(g), 3857)
        def height(pt):
            x, y = ~tf * project(*pt)
            return raw[int(y), int(x)]
        drop = abs(float(height(a) - height(b)))
        if not np.isfinite(drop) or drop < 150:
            return
    scores = pair(g, (raw, tf, ratio, relief, digest))
    if scores:
        return dict(way=key, area=area, group=level, drop=drop, relief=relief, dem=digest, **scores)


def calibration(items):
    from concurrent.futures import ProcessPoolExecutor
    unique = {}
    for item in sorted(items):
        unique.setdefault(sh.normalize(item[-1]).wkb, item)
    with ProcessPoolExecutor(4) as pool:
        return [row for row in pool.map(candidate, unique.values(), chunksize=1) if row]


def replay_bst(run):
    from collections import Counter
    import snowrecon_bst as bst
    rows = []
    occupied = set().union(*(bst.parcel_keys(p["municipality"], inputs.parcel_refs(p))
                             for p in inputs.cached_payload(inputs.BATCH)["plots"].values()))

    def audit(town, ordinal, lower, upper, indices, pistes):
        if run == 80 and occupied & bst.parcel_keys(town, [ref for _, ref, _ in lower + upper]):
            return
        details = {}
        stats = Counter(bases=ordinal)
        bst.evaluate(town, lower, upper, indices, pistes, stats, review=details,
                     road_tiles={} if run == 80 else None)
        m = details.get("metrics", {})
        if not m.get("return_msr"):
            return
        stop = next((k for k in bst.GATES if not stats[k]), "passed")
        site = dict(run=run, town=town, row=ordinal, stop=stop,
                    median=m["return_msr"]["median"], p25=m["return_msr"]["p25"],
                    relief=m["relief_1a"], steep=m["steep_msr"]["median"],
                    graded=[m["graded_3m"], m["graded_5m"]], road=details.get("road"),
                    dem=m["dem1a_sha256"])
        if town in bst.PREVIEW and "low" in details:
            site["kamikawa"] = [batch.floor(town, details["low"], region="Kamikawa", version=v)
                                for v in ("v1", "v2")]
        if stop == "relief":
            metrics = pair(details["geometry"], lidar.surface(details["geometry"]))
            if metrics["m0"]["median"] != site["median"]:
                raise ValueError("control replay")
            site["control"] = metrics
        rows.append(site)
        print(town, ordinal, stop, flush=True)
    names = {73: batch.NORTHERN, 76: batch.BELT_TOWNS, 80: bst.PROVEN}[run]
    bst.run(names, audit=audit, northern=run == 73, resumed=run != 73)
    return rows


def replay_trim():
    import snowrecon_trim as trim
    rows = []

    def audit(pid, n, town, g, m):
        if "median" in m:
            site = dict(run=74, town=town, row=f"{pid}/{n}", stop=m["verdict"],
                        median=m["median"], p25=m["p25"], relief=m["relief_1a"], steep=m["steep"],
                        graded=[m["graded_3m"], m["graded_5m"]], road=m.get("road_m"),
                        dem=m["dem1a_sha256"])
            if m["verdict"] == "relief":
                site["control"] = pair(g, lidar.surface(g))
            rows.append(site)
    trim.screen(*trim.inventory(), review=audit)
    return rows


def replay_access():
    import snowrecon_replay as replay
    rows = []

    def audit(i, m):
        if m["median"] is not None:
            rows.append(dict(run=77, town=m["town"], row=i, stop=m["failed"],
                             median=m["median"], p25=m["p25"], steep=m["steep"],
                             graded=m["graded"], registry=m["lane"] == "verify-doyu"))
    replay.run({"road", "boundary"}, "留寿都村 壮瞥町 喜茂別町 ニセコ町 蘭越町 倶知安町 洞爺湖町 仁木町 赤井川村".split(),
               review=audit)
    return rows


def replay_components(run):
    """Repeat local searches with grading enabled, retaining even the original ski backups."""
    from collections import Counter
    import snowrecon_bst as bst
    import snowrecon_components as c
    pipeline = run == 80
    windows = bst.windows(bst.PROVEN, resumed=True) if pipeline else list(c.windows(c.TOWNS))
    budget = c.Budget(**c.LIMITS)
    results, pending = [], []

    def capture(town, kind, key, m):
        row = dict(run=run, town=town, row=key, kind=kind, dem=m["dem1a_sha256"],
                   relief=m["relief_1a"], median=m["return_msr"]["median"], p25=m["return_msr"]["p25"],
                   steep=m["steep_msr"]["median"], graded=[m["graded_3m"], m["graded_5m"]], stop="return")
        results.append(row)
        return row

    for town, rows, seeds, indices, public, pistes in c.source_data(windows, resumed=pipeline):
        if pipeline:
            rows, seeds = c.resumed_studies(town, rows, indices, public)
        if not rows:
            continue
        _, candidates, ski = c.inventory(rows, indices, public, pistes)
        studies = c.search_area(rows, candidates, indices[-1], c.neighbourhood(town, seeds))
        for _, group, g, *_ in studies:
            m, info = c.measure(g, budget, graded=True)
            if m is None:
                raise ValueError("study limit")
            if not m["return_msr"]:
                continue
            rec = capture(town, "study", c.digest(g), m)
            if c.natural(m) or (m["graded_1a"] or 0) >= 150:
                # Reserve the original inventory first. Keep whole lots and
                # their original indices so trim traversal order is unchanged.
                pending.append((rec, town, {i: rows[i] for i in group}, group, g, info, indices, pistes))
            if c.natural(m):
                continue
            for j, union in c.one_parcel(rows, group, ski, indices):
                lower = [rows[i] for i in group]
                base = sh.union_all([r[0] for r in lower])
                test, _ = c.measure(union, budget)
                if test is None:
                    raise ValueError("ski limit")
                if not test["return_msr"]:
                    continue
                source = lidar.surface(union, tile_keys=c.study_keys(union))
                test.update(lidar.graded_multi(union, graded_within=base, source=source))
                ski_row = capture(town, "ski", c.digest(union), test)
                if c.natural(test) or (test["graded_1a"] or 0) >= 150:
                    stats = Counter()
                    if bst.evaluate(town, lower, [rows[j]], indices, pistes, stats):
                        raise ValueError("review new ski assembly")
                    ski_row["stop"] = c.reason(stats)
    # Share remaining trials across graded corridors, carrying unused slots
    # forward. Otherwise the first T-bar search can starve all later studies.
    maximum = budget.components
    for i, (rec, town, rows, group, g, info, indices, pistes) in enumerate(pending):
        budget.components = budget.used + (maximum - budget.used) // (len(pending) - i)
        trials = []
        outcome, held = c.retest(town, rows, group, g, info, indices, pistes, budget, True, trials=trials)
        rec.update(stop=outcome["gate"], trials=len(trials))
        print("Retest", town, rec["row"], rec["stop"], len(trials), budget.used, len(budget.keys), flush=True)
        if held:
            raise ValueError("review new component")
        if not trials:
            continue
        trim = trials[-1]
        if "median" in trim:
            results.append(dict(run=run, town=town, row=trim["outline"], kind="trim",
                                stop=trim["gate"], median=trim["median"], p25=trim["p25"],
                                relief=trim["relief_1a"], steep=trim["steep"], road=trim.get("road_m"),
                                dem=trim["dem1a_sha256"], graded=[trim["graded_3m"], trim["graded_5m"]]))
    print("Budget", run, budget.used, len(budget.keys), flush=True)
    return results


def examples(rows):
    # Show every observed pass first, then cover each area and difficulty.
    ids = [r["way"] for r in rows if r["m0"]["passed"] or r["m1"]["passed"]]
    for group in ("easy", "intermediate", "advanced"):
        for area in ("niseko", "rusutsu", "furano", "kiroro"):
            options = [r for r in rows if r["area"] == area and r["group"] == group and r["way"] not in ids]
            if options:
                ids.append(max(options, key=lambda r: r["drop"])["way"])
    return ids[:10]


def aerial(key, g):
    from concurrent.futures import ThreadPoolExecutor
    import math
    from PIL import Image, ImageDraw
    import snowrecon_aerial as photos
    from snowrecon_bst_publish import return_outline

    source = lidar.surface(g)
    pixel, segment = {}, {}
    for method, evidence in (("pixel", pixel), ("segment30", segment)):
        lidar.msr(g, resolutions=(3,), origins=1, source=source, evidence=evidence, metric=method)
    crs = core.local_crs(g)
    outline = sh.geometry.shape(return_outline(pixel, crs, g))
    line = sh.LineString([segment["dst"] * (x+.5, y+.5) for y, x in segment["path"]])
    path = core.from_metres(line, crs)
    west, south, east, north = g.bounds
    for zoom in range(18, 12, -1):
        x, y = core.tile_xy(north, west, zoom)
        xx, yy = core.tile_xy(south, east, zoom)
        width = max(xx-x, yy-y)*1.14
        if width > 6:
            continue
        left, top = (x+xx-width)/2, (y+yy-width)/2
        keys = [(i, j) for i in range(int(left), math.ceil(left+width))
                for j in range(int(top), math.ceil(top+width))]
        with ThreadPoolExecutor(6) as pool:
            tiles = list(pool.map(lambda k: photos.gsi_tile(zoom, *k), keys))
        if all(tiles):
            break
    else:
        raise ValueError("missing aerial")
    photo = Image.new("RGB", (256*(math.ceil(left+width)-int(left)), 256*(math.ceil(top+width)-int(top))))
    for (i, j), tile in zip(keys, tiles):
        photo.paste(tile, ((i-int(left))*256, (j-int(top))*256))
    l, t = (left-int(left))*256, (top-int(top))*256
    im = photo.resize((1600, 1600), Image.Resampling.LANCZOS, box=(l,t,l+width*256,t+width*256))
    draw = ImageDraw.Draw(im, "RGBA")

    def xy(p):
        u, v = core.tile_xy(p[1], p[0], zoom)
        return (u-left)*1600/width, (v-top)*1600/width

    for poly in sh.get_parts(g):
        for ring in (poly.exterior, *poly.interiors):
            pts = list(map(xy, ring.coords))
            draw.line(pts, fill="black", width=6)
            draw.line(pts, fill="white", width=3)
    for poly in sh.get_parts(outline):
        draw.polygon(list(map(xy, poly.exterior.coords)), fill=(255,171,30,200))
    pts = list(map(xy, path.coords))
    draw.line(pts, fill="black", width=12)
    draw.line(pts, fill="#2afff6", width=7)
    out = ROOT / "docs/evidence/run82"
    out.mkdir(parents=True, exist_ok=True)
    im.resize((900, 900), Image.Resampling.LANCZOS).save(out / f"{key}.jpg", quality=87, optimize=True)


SWITCHES = ("return_graded", "Kamikawa", "allow_skithrough", "accept_a13_outside",
            "owned_access", "accept_bounded_voids")


def decision(positive, negative):
    """Use integer comparisons so the inclusive percentage boundaries are exact."""
    return (positive["n"] > 0 and negative["n"] > 0
            and 10 * positive["m0"] <= 7 * positive["n"]
            and 5 * positive["m1"] >= 4 * positive["n"]
            and 20 * (negative["m1"] - negative["m0"]) <= negative["n"])


def counts(rows):
    return dict(n=len(rows), **{m: sum(r[m]["passed"] for r in rows) for m in ("m0", "m1")})


def calibration_table(rows, historical):
    groups = {k: [r for r in rows if r["group"] == k] for k in ("easy", "intermediate", "advanced", "farm")}
    groups["relief"] = [r["control"] for r in historical if "control" in r]
    groups["positive"] = groups["easy"] + groups["intermediate"]
    groups["negative"] = groups["advanced"] + groups["farm"] + groups["relief"]
    if not all(groups.values()):
        raise ValueError("incomplete calibration")
    return {k: counts(v) for k, v in groups.items()}


def stations():
    rows = []
    for row in inputs.cached_payload(inputs.RESTATION)["rows"]:
        for a in row["attempts"]:
            if a["coverage"] != 1 or a["median"] is None:
                continue
            rows.append(dict(run=79, town=row["town"], row=f'{row["source"]}/{row["row"]}/{a["added"]}',
                             stop=a["failed"], median=a["median"], p25=a["p25"], dem=a["dem"],
                             registry=row["lane"] == "verify-doyu", owned=a["owned_access"],
                             graded=a["graded"], graded_road=a.get("graded_road_m")))
    return rows


def blockers(r, enabled):
    """Count only recorded gates. A clipped study is never an audited whole lot."""
    gates = set(r["stop"] if isinstance(r["stop"], list) else [r["stop"]])
    natural = lidar.natural_pass(r)
    graded = "return_graded" in enabled and all((x or 0) >= 150 for x in r["graded"])
    if not natural and not graded:
        gates.add("return")
    if graded:
        gates.discard("return")
        if r.get("graded_road") and max(r["graded_road"]) > 1000:
            gates.add("road")
    if r.get("kamikawa"):
        v = r["kamikawa"][int("Kamikawa" in enabled)]
        if v == "pass":
            gates.discard("floor")
        else:
            gates.add("floor")
    if r.get("steep", 0) >= inputs.STEEP_LIMIT:
        gates.add("steep")
    if r.get("relief", inputs.RETURN_MIN) < inputs.RETURN_MIN:
        gates.add("relief")
    if r.get("registry"):
        gates.add("registry")
    if r.get("owned") and "owned_access" in enabled:
        gates.discard("road")
    if r.get("kind") == "ski" or (r["run"] in (73, 74, 76, 80) and "kind" not in r):
        if "allow_skithrough" not in enabled:
            gates.add("ski")
    # No Run 75 outside assembly reached DEM1A. Bounded voids cannot
    # affect full surfaces. Neither flag overrides a measured failure.
    return gates


def scenarios(historical, policy_report):
    from collections import Counter
    results = []
    for mask in range(1 << len(SWITCHES)):
        enabled = [k for i, k in enumerate(SWITCHES) if mask & (1 << i)]
        ids = sorted(k for k, v in policy_report["plots"].items() if set(v["needed"]) <= set(enabled))
        stops = Counter()
        for r in historical:
            blocked = blockers(r, enabled)
            if not blocked or "passed" in blocked:
                raise ValueError(f'New result requires full review: {r["run"]} {r["row"]}')
            stops.update(blocked)
        results.append(dict(switches=enabled, ids=ids, verified=policy_report["baseline"] + len(ids),
                            blocked=dict(sorted(stops.items()))))
    return results


def build(rows, history):
    from collections import Counter
    policy = inputs.cached_payload(inputs.POLICY_REPORT)
    if len({r["way"] for r in rows}) != len(rows):
        raise ValueError("duplicate calibration way")
    for r in rows + [v["control"] for v in history if "control" in v]:
        for metric in ("m0", "m1"):
            if r[metric]["passed"] != lidar.natural_pass(r[metric]):
                raise ValueError("calibration gate mismatch")
    prior = inputs.cached_payload(inputs.BATCH)
    if any(r.get("coverage") for r in prior["outside"].values()):
        raise ValueError("Run 75 outside census changed")
    parents = inputs.cached_payload(inputs.TRIM)["parents"]
    history = [dict(r) for r in history]
    for r in history:
        if r["run"] == 74:
            r["registry"] = parents[r["row"].split("/")[0]]["lane"] == "verify-doyu"
    table = calibration_table(rows, history)
    if decision(table["positive"], table["negative"]):
        raise ValueError("Revisit M1 with station and gate replay before offering a switch")
    summary = {}
    for run in range(73, 81):
        group = [r for r in history if r["run"] == run]
        summary[run] = dict(rows=len(group), kinds=dict(Counter(r.get("kind", "assembly") for r in group)),
                            natural=sum(lidar.natural_pass(r) for r in group),
                            graded_only=sum(not lidar.natural_pass(r) and all((v or 0) >= 150 for v in r["graded"])
                                            for r in group))
    # Cross-check full surface populations, not only the published survivors.
    pipeline = inputs.cached_payload(inputs.PIPELINE)["towns"]
    components = inputs.cached_payload(inputs.COMPONENTS)["towns"]
    expected = {
        73: sum(r.get("coverage", 0) for r in prior["northern"].values()),
        74: sum(r["gates"]["coverage"] for r in parents.values()),
        76: sum(r.get("coverage", 0) for r in prior["belt_resume"].values()),
        80: sum(t["bst"].get("coverage", 0) for t in pipeline.values()),
    }
    for run, count in expected.items():
        if summary[run]["kinds"].get("assembly", 0) != count:
            raise ValueError(f"Run {run} assembly coverage changed")
    for run, towns in ((78, components.values()), (80, [v["components"] for v in pipeline.values()])):
        if summary[run]["kinds"]["study"] != sum(t["covered"] for t in towns):
            raise ValueError(f"Run {run} study coverage changed")
        trials = ([r.get("ski", {}) for t in towns for r in t["rows"]] if run == 78
                  else [t["ski"] for t in towns])
        covered = sum(t.get("eligible", 0) - t.get("coverage", 0) - t.get("limit", 0) for t in trials)
        if summary[run]["kinds"]["ski"] != covered:
            raise ValueError(f"Run {run} ski coverage changed")
    pictures = {}
    for way in examples(rows):
        photo = ROOT / f"docs/evidence/run82/{way}.jpg"
        pictures[str(way)] = hashlib.sha256(photo.read_bytes()).hexdigest()
    if len(pictures) != 10:
        raise ValueError("missing overlay")
    if prior["sources"]["osm"] != batch.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]:
        raise ValueError("OSM snapshot mismatch")
    return inputs.stamped(inputs.RETURN_SCALE, dict(
        osm=prior["sources"]["osm"], metric="pixel", offered=False, calibration=table, samples=rows,
        overlays=pictures, baseline=policy["verified_ids"], runs=summary, history=history,
        scenarios=scenarios(history, policy)))


def publish(rows, history):
    data = build(rows, history)
    print(data["calibration"], data["runs"], data["scenarios"][-1])
    (ROOT / inputs.RETURN_SCALE).write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False)+"\n")


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aerials", action="store_true", help="refresh ten GSI imagery examples")
    parser.add_argument("--check", action="store_true", help="offline decision and evidence verification")
    args = parser.parse_args()
    if args.check:
        product = inputs.cached_payload(inputs.RETURN_SCALE)
        expected = build(product["samples"], product["history"])
        if json.loads(json.dumps(expected)) != batch.read(inputs.RETURN_SCALE):
            raise ValueError("stale return comparison")
        print("Checked", product["calibration"], "and", len(product["scenarios"]), "policy scenarios")
        return
    items = list(inventory())
    rows = calibration(items)
    if args.aerials:
        ways = {item[0]: item[-1] for item in items}
        for key in examples(rows):
            aerial(key, ways[key])
    history = (replay_bst(73) + replay_trim() + replay_bst(76) + replay_access()
               + replay_components(78) + stations() + replay_bst(80) + replay_components(80))
    publish(rows, history)


if __name__ == "__main__":
    main()
