"""Whole-lot base and no-clear protection forest screening."""
from collections import Counter, defaultdict
import json
import os
from pathlib import Path

import numpy as np
import shapely as sh

import snowrecon_inputs as inputs
import snowrecon_batch as b
import snowrecon_forest as forest

PROVEN = "伊達市 小樽市 登別市 室蘭市 白老町 余市町 札幌市 古平町 神恵内村 泊村 積丹町".split()
TOWN_SECONDS = 45 * 60
LANE = "base+skithrough"
GATES = ("coverage", "road", "floor", "relief", "return", "steep", "cat", "tbar")
PREVIEW = "美瑛町 上富良野町 富良野市 中富良野町".split()
TOWNS = "留寿都村 洞爺湖町 壮瞥町 伊達市 赤井川村 仁木町 ニセコ町 倶知安町 蘭越町 真狩村 喜茂別町 京極町".split() + PREVIEW + "共和町 小樽市 幌加内町 枝幸町".split()


def roles(lots, restricted, farm, public):
    # restricted = 08 + 10 (+ mapped prefectural), public = 08 + mapped prefectural.
    clear, blocked = b.filter_lots(lots, restricted, farm)
    _, excluded = b.filter_lots(lots, public, sh.STRtree([]))
    return clear, sorted(set(blocked) - set(excluded))


def outside_indices(lots, tree):
    """Apply the same strict whole-parcel margin to both roles before growth."""
    if not lots:
        return []
    crs = b.core.local_crs(sh.box(*sh.total_bounds(lots)))
    projected = b.core.to_metres(lots, crs)
    layers = b.core.to_metres(tree.geometries, crs)
    # Split multipart source features into indexable pieces for distance queries.
    parts = sh.get_parts(layers)
    parts = [p if p.is_valid else p.buffer(0) for p in parts if not p.is_empty]
    blocked = set(sh.STRtree(parts).query(projected, predicate="dwithin", distance=forest.MARGIN_M)[0])
    return [i for i in range(len(lots)) if i not in blocked]


def outside_rows(rows, tree, stats):
    if any(not h for _, _, h in rows):
        raise ValueError("A13 clearance requires pinned MOJ XML")
    lots = [g for g, _, _ in rows]
    keep = outside_indices(lots, tree)
    stats.update(moj=len(rows), outside=len(keep))
    if (b.ROOT / b.DOYU_POLYGONS).exists():
        polygons = forest.load_doyu()[0][0]
        if any(len(polygons.query(lots[i], predicate="intersects")) for i in keep):
            raise ValueError("道有林 polygon contradicts outside A13")
    return [rows[i] for i in keep]


def contained(base, lift, track):
    return lift is not None and base.covers(lift) and (track is None or base.covers(track))


def assemblies(rows, indices, public, stats, *, name, outside=False, preview=False):
    restricted, farm, _, _, _, strips = indices
    lots = [g for g, _, _ in rows]
    if any(not h for _, _, h in rows):
        raise ValueError("BST requires pinned MOJ XML")
    clear, ski = roles(lots, restricted, farm, public)
    old = sh.STRtree([sh.geometry.shape(f["geometry"]).buffer(0)
                      for f in b.read("docs/snowrecon_plots.geojson")["features"]])
    def eligible(i):
        g = lots[i]
        return b.status(g, indices) in ("none", "notice") and not any(
            b.scan.substantial_overlap(g, old.geometries[j]) for j in old.query(g))
    clear = [i for i in clear if eligible(i)]
    ski = [i for i in ski if eligible(i)]
    gs = [lots[i] for i in clear]
    edges = b.graph(gs, strips)
    groups = b.scan.components(clear, edges)
    downhill = defaultdict(set)
    for i, j in edges:
        downhill[clear[i]].add(clear[j])
        downhill[clear[j]].add(clear[i])
    ids = clear + ski
    links = defaultdict(set)
    for i, j in b.graph([lots[k] for k in ids], strips, minimum=30):
        if j >= len(clear):
            links[ids[i]].add(ids[j])
            if i >= len(clear):
                links[ids[j]].add(ids[i])
    stats.update(parcels=len(rows), clear=len(clear), protection=len(ski))
    if not ids:
        return
    areas = dict(zip(ids, sh.area(b.core.to_metres(np.array([lots[i] for i in ids]), b.core.local_crs(lots[ids[0]])))))
    heights = {}
    def sample(keys):
        missing = sorted(set(keys) - heights.keys())
        heights.update({missing[i]: pair for i, pair in b.heights_for([lots[k] for k in missing]).items()})

    for group in groups:
        if sum(areas[i] for i in group) < 30000:
            continue
        base = sh.union_all([lots[i] for i in group])
        area = b.core.to_metres(base, b.core.local_crs(base)).area
        if area < 30000:
            continue
        stats["bases"] += 1
        if outside or preview:
            # Also try the Run 61 downhill chain entirely within the clear base.
            sample(group)
            usable = sorted(set(group) & heights.keys())
            if usable:
                neighbors = {i: downhill[i] & set(usable) for i in usable}
                for path in b.grow(usable, neighbors, heights):
                    if sum(areas[i] for i in path) >= 30000:
                        stats["base_only"] += 1
                        yield path, []
                        if not preview:
                            break
        if preview:
            # Ski-through is outside the three-switch search.
            continue
        frontier = set().union(*(links[i] for i in group))
        frontier = {i for i in frontier if areas[i] <= 3 * area}
        if not frontier:
            continue
        stats["adjacent"] += 1
        # Start downhill at each forest contact, keeping the best uphill
        # extension per connected component. DEM5A orders growth only.
        sample(group + list(frontier))
        usable = set(group) & heights.keys()
        neighbors = {i: downhill[i] & usable for i in usable}
        best = None
        # Report the furthest stage reached across all contacts of this base.
        sampled_contact = large_enough = within_cap = sampled_slope = False
        for start in sorted(i for i in usable if links[i]):
            sampled_contact = True
            path = list(b.grow(group, neighbors, heights, start=start, minimum=0))[-1]
            size = sum(areas[i] for i in path)
            if size < 30000:
                continue
            large_enough = True
            top = max(heights[i][1] for i in path)
            pending = set().union(*(links[i] for i in path))
            added, used = [], 0
            while pending and len(added) < 10:
                pending = {i for i in pending if used + areas[i] <= 3 * size} - set(added)
                sample(pending)
                within_cap |= bool(pending)
                sampled_slope |= any(i in heights for i in pending)
                higher = [i for i in pending if i in heights and heights[i][1] > top]
                if not higher:
                    break
                nxt = max(higher, key=lambda i: (heights[i][1], -i))
                added.append(nxt)
                used += areas[nxt]
                top = heights[nxt][1]
                pending.update(links[nxt])
                score = top - heights[path[-1]][0]
                if best is None or score > best[0]:
                    best = score, path, added.copy()
        if best:
            yield best[1:]
        else:
            if not sampled_contact:
                reason = "no_contact_height"
            elif not large_enough:
                reason = "chain_under_3ha"
            elif not within_cap:
                reason = "area_cap"
            elif not sampled_slope:
                reason = "no_slope_height"
            else:
                reason = "no_higher_slope"
            stats[reason] += 1
            print("Ungrown", name, "base", stats["bases"], reason, flush=True)


def public_index(mask):
    parts = forest.load_kind(b.japan.CACHE / forest.ZIPS["Hokkaido"], "kokuyu", mask, simplify=False)
    if (b.ROOT / b.DOYU_POLYGONS).exists():
        parts.extend(sh.geometry.shape(f["geometry"]) for f in b.read(b.DOYU_POLYGONS)["features"])
    return sh.STRtree(parts)


def windows(names, *, northern=False, resumed=False):
    if northern:
        if len(set(names)) != len(names) or set(names) - set(b.NORTHERN):
            raise ValueError("expected unique northern municipalities")
        return list(b.windows(b.TARGET, b.NORTH_KINDS, northern=names))
    if resumed and names == PROVEN:
        return list(b.windows(b.TARGET, b.NORTH_KINDS, resumed=names))
    if len(names) != len(set(names)) or set(names) - set(TOWNS):
        raise ValueError("expected unique BST municipalities")
    if resumed:
        if set(names) - set(b.BELT_TOWNS):
            raise ValueError("expected priority belt municipalities")
        return list(b.windows(b.TARGET, b.NORTH_KINDS, resumed=names))
    selected = {}
    for kwargs in ({}, {"verify": b.VERIFY_TOWNS[:6]}, {"preview": PREVIEW}):
        for w in b.windows(b.TARGET, b.KINDS, **kwargs):
            if w[0] in names:
                if w[0] == "幌加内町":
                    # Asahikawa MOJ archive retains the pre-transfer code.
                    w[-1][:] = ["01439"]
                selected[w[0]] = w
    return [selected[n] for n in names]


def resume_input(*, pipeline=False):
    """Allow the grid and target digests to advance only from reviewed v2 inputs."""
    import snowrecon_inputs as inputs
    import snowrecon_opportunity as opportunity

    opportunity.check_products()
    data = b.read(inputs.BATCH)
    expected = inputs.stamp(inputs.dependencies(inputs.BATCH))
    expected.update(inputs.tile_stamps(data))
    changed = {k for k, v in expected.items() if data["_inputs"].get(k) != v}
    old = {
        inputs.GRID: "073b59e56214e2713a000d40d7d243554cf5da418b0fdca1abe0801f0a772224",
        inputs.TARGETS: "e2769087afb27a97cd174c4e79410777cea7d2cf22d9cfe7a5ebc9c303d119e9",
    }
    if pipeline:
        old = {
            inputs.GRID: "29d3fb16742bf3a8fc82c3ce9b625721034c523c7c17d82089d49283a194c47f",
            inputs.TARGETS: "8a942d6e0cbbf24372fc2a77fe4809556419bcc412e74af2239ffc7db149ab62",
            "scripts/snowrecon_moj2026.json": "f9cea9dc14a7972fd5007024a4a074b1d4deb3c31f9de580aeacd74b8c291173",
        }
    if changed and (changed != old.keys() or any(data["_inputs"].get(k) != v for k, v in old.items())):
        raise ValueError(f"stale batch inputs: {changed}")
    return inputs.payload(inputs.BATCH, data)


def parcel_keys(name, lots):
    return {(name, p["所在"], p["地番"]) for p in lots}


def policy_hold(result, policy):
    """Classify a hold only after the shared policy verdict."""
    from snowrecon_inputs import ready
    if ready(result, policy):
        return None
    if result.get("return_mode") == "graded" and policy.get("return_graded") is not True:
        return "graded_only"
    return "policy_hold"


def run(names, *, audit=None, northern=False, resumed=False, pipeline=False, outside=False):
    import signal
    from concurrent.futures import ProcessPoolExecutor
    from snowrecon_inputs import cached_payload, BATCH

    def expire(*_):
        raise TimeoutError("municipality exceeded 45 minutes")

    signal.signal(signal.SIGALRM, expire)
    if pipeline and (outside or not resumed or names != PROVEN or audit is not None):
        raise ValueError("Run 80 requires the complete resumed cohort")
    complete_belt = resumed and names == b.BELT_TOWNS
    if audit is None:
        data = resume_input(pipeline=pipeline) if resumed else cached_payload(BATCH)
        if pipeline:
            policy = inputs.policy()
            from snowrecon_inputs import parcel_refs
            occupied = set().union(*(parcel_keys(r["municipality"], parcel_refs(r)) for r in data["plots"].values()))
    if outside:
        ws = list(b.windows(b.TARGET, b.KINDS, outside=names))
    else:
        ws = windows(names, resumed=True) if resumed else windows(names, northern=northern)
    funnel = {name: Counter(cells=0) for name in names}
    if not ws:
        for name in names:
            print(name, b.json.dumps(funnel[name]))
        print("BST published", 0)
        return
    from snowrecon_inputs import RDCL
    tiles = {}
    results = []
    with ProcessPoolExecutor(3) as pool:
        pending = {w[0]: (w, pool.submit(b.load_window, w)) for w in ws}
        if outside:
            # All returned shapes are whole and confined to their N03 municipality.
            mask = sh.union_all([w[3].envelope.buffer(.005) for w in ws])
            envelope = forest.load_envelope(b.japan.CACHE / forest.ZIPS["Hokkaido"], mask)
        else:
            mask = sh.union_all([w[2].envelope.buffer(.05) for w in ws])
        sh.prepare(mask)
        indices, public, pistes = b.layers(mask), public_index(mask), b.ski_index()
        for name, stats in funnel.items():
            if name not in pending:
                print(name, b.json.dumps(stats))
                continue
            w, future = pending.pop(name)
            signal.alarm(TOWN_SECONDS)
            stats["cells"] = len(w[1])
            rows = future.result()
            if outside:
                print(name, "MOJ", len(rows), flush=True)
                rows = outside_rows(rows, envelope, stats)
                print(name, "outside", len(rows), flush=True)
            for path, added in assemblies(rows, indices, public, stats, name=name, **({"outside": True} if outside else {})):
                lower, upper = [rows[i] for i in path], [rows[i] for i in added]
                if audit is not None:
                    audit(name, stats["bases"], lower, upper, indices, pistes)
                    continue
                if pipeline:
                    keys = parcel_keys(name, [p for _, p, _ in lower+upper])
                    if keys & occupied:
                        stats["shared_parcel"] += 1
                        continue
                result = evaluate(name, lower, upper, indices, pistes, stats, road_tiles=tiles, outside=outside)
                if result and pipeline:
                    hold = policy_hold(result, policy)
                    if hold:
                        stats[hold] += 1
                        continue
                    occupied.update(keys)
                if result:
                    results.append(result)
            print(name, b.json.dumps(stats), flush=True)
            signal.alarm(0)
            b.lidar.dem._raw.clear()
    if audit is not None:
        return
    complete_north = northern and names == b.NORTHERN
    from snowrecon_opportunity import OUTSIDE_TOWNS
    complete_outside = outside and names == OUTSIDE_TOWNS
    if complete_outside:
        data["outside"] = funnel
    if complete_north:
        data["northern"] = funnel
    if pipeline:
        data["sources"]["targets"] = b.TARGET_SHA

    if resumed and not (complete_belt or pipeline):
        print("BST diagnostic only", len(results))
        return
    if complete_belt:
        data["belt_resume"] = funnel
        data["sources"]["targets"] = b.TARGET_SHA
    published = 0
    if results:
        from snowrecon_bst_publish import publish
        if any(row.get("road_src") == "gsi_rdcl" for row in results):
            manifest = b.read(RDCL)
            manifest.update(tiles)
            (b.ROOT / RDCL).write_text(b.json.dumps(dict(sorted(manifest.items())), indent=1)+"\n")
        published = publish(data, results)
    elif complete_north or complete_belt or complete_outside or pipeline:
        # No additions. Keep the other decks and all published outlines intact.
        from snowrecon_inputs import stamped
        (b.ROOT / BATCH).write_text(
            b.json.dumps(stamped(BATCH, data), ensure_ascii=False, allow_nan=False, indent=1) + "\n"
        )
    print("BST published", published)
    return funnel


def evaluate(name, lower, upper, indices, pistes, stats, *, trim=None, road_tiles=None, component=None, reserve=None,
             outside=False, review=None, policy=None):
    # Trim uses the parent's active snow calibration and can retain measurements
    # for registry-only assemblies without issuing them an HB identity.
    registry = trim["lane"] == "verify-doyu" if trim is not None else (name in b.VERIFY_TOWNS and not outside)
    parts = [g for g, _, _ in lower + upper]
    base = sh.union_all(parts[:len(lower)])
    ski = sh.union_all(parts[len(lower):])
    union = sh.union_all(parts)
    crs = b.core.local_crs(union)
    local = b.core.to_metres(base, crs)
    area = b.core.to_metres(ski, crs).area
    stats["grown"] += 1
    if component is not None:
        role_ok = not upper and not outside
    else:
        role_ok = (0 if outside else 1) <= len(upper) <= 10
    if not role_ok or local.area < 30000 or area > 3 * local.area or b.seam_overlap(parts, crs):
        stats["geometry"] += 1
        return
    if b.ski_overlap(union, pistes) or b.status(union, indices) not in ("none", "notice"):
        stats["blocked"] += 1
        return
    evidence = {}
    b.lidar.prefetch(union)
    metrics = b.lidar.verify(union, graded=b.graded_return, graded_within=base, evidence=evidence)
    if review is not None:
        review.update(metrics=metrics, geometry=union)
    if trim is not None:
        trim.update({k: metrics[k] for k in ("coverage_ratio", "relief_1a", "graded_3m", "graded_5m",
                                              "dem1a_sha256")})
        if metrics.get("return_msr"):
            trim.update(median=metrics["return_msr"]["median"], p25=metrics["return_msr"]["p25"],
                        steep=metrics["steep_msr"]["median"])
    # Bounded scenarios certify ski-through assemblies only. Component trims
    # need a complete DEM1A surface and must follow the component gates below.
    if (component is None and (trim is None or trim["region"])
            and b.lidar.MIN_COVERAGE <= metrics["coverage_ratio"] < 1 and
            inputs.policy().get("accept_bounded_voids") is True):
        bounds = {}
        report = b.lidar.verify_bounded(union, base, name, indices[4], evidence=bounds,
                                        **({"region": trim["region"]} if trim is not None else {}))
        if b.lidar.bounded_pass(report):
            metrics, evidence, low, top, distance, cat, lift = bounds["low"]
            metrics.update(coverage_ratio=report["coverage_ratio"], bounded=report)
            mode = "graded" if evidence.get("return_track") else "natural"
            failure = b.terrain_failure(dict(metrics, lane=LANE, return_mode=mode))
            # Both bounded scenarios ran all gates. Count the accepted prefix
            # just as the full-coverage path does, before any registry hold.
            stop = {"track": "return", "pending": "coverage"}.get(failure, failure)
            for gate in GATES:
                if gate == stop:
                    return
                stats[gate] += 1
            if failure:
                raise ValueError(f"unknown bounded terrain stop: {failure}")
            if registry:
                stats["registry"] += 1
                return
            from snowrecon_bst_publish import make_row
            return make_row(name, lower, upper, union, base, ski, low, top, distance,
                            cat, lift, metrics, evidence, indices, outside=outside)
    if name in b.BELT_TOWNS and os.getenv("SNOWRECON_BST_EVIDENCE"):
        # Optional local geometry for aerial checks. Never export XML attributes.
        path = Path(os.environ["SNOWRECON_BST_EVIDENCE"]) / f'{name}-{stats["bases"]}.json'
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(dict(base=sh.geometry.mapping(base), ski=sh.geometry.mapping(ski),
                                        metrics=metrics), allow_nan=False))
    if outside or name in b.NORTHERN:
        print("Terrain", name, stats["bases"], "coverage", metrics["coverage_ratio"],
              "relief", metrics["relief_1a"], "return", (metrics["return_msr"] or {}).get("median"),
              "p25", (metrics["return_msr"] or {}).get("p25"), flush=True)
    if metrics["terrain_basis"] != "dem1a":
        stats["pending"] += 1
        ratio = metrics["coverage_ratio"]
        reason = "partial_coverage" if ratio < 1 else "empty_diagnosis"
        stats[reason] += 1
        print("Pending", name, "base", stats["bases"], reason, "coverage_ratio", ratio, flush=True)
        return
    stats["coverage"] += 1
    grid, dst, inside, mask = (evidence[k] for k in ("grid", "dst", "inside", "grade_mask"))
    if not mask.any() or (upper and grid[mask].max() >= grid[inside].max()):
        stats["not_uphill"] += 1
        return
    def point(index):
        y, x = np.unravel_index(index, grid.shape)
        return list(b.core.transformer(crs, 4326)(*(dst * (x + .5, y + .5))))
    low = point(np.where(mask, grid, np.inf).argmin())
    top = point(np.where(inside, grid, -np.inf).argmax())
    distance, road = b.access(low, indices[4])
    # New searches fetch only tiles capable of changing the access gate.
    # Historical OSM-only checks pass no manifest.
    rdcl = None
    if road_tiles is not None:
        mask = b.scan.zone(sh.Point(low), min(1000, distance) + 5)
        candidate = b.access(low, b.scan.gsi_road_index(mask, manifest=road_tiles), details=True)
        if candidate and candidate["distance_m"] < distance:
            rdcl = candidate
            distance, road = rdcl["distance_m"], rdcl["point"]
    if review is not None:
        review.update(low=low, road=distance)
    if trim is not None:
        trim["road_m"] = round(distance, 2)
    if distance > 1000:
        return
    stats["road"] += 1
    if trim is not None:
        region = trim["region"]
        version = policy.get("regions", {}).get(region) if policy is not None else None
        options = {"version": version} if version else {}
        if policy and policy.get("mesh_src") == "G02-22":
            options["source"] = trim["floor_src"] = policy["mesh_src"]
        floor = b.floor(name, low, region=region, **options) if region else None
        trim["floor"] = floor
    else:
        floor = b.floor(name, low, **(dict(region="Kamikawa", version="v2") if name in PREVIEW else {}))
    if floor != "pass":
        return
    stats["floor"] += 1
    if metrics["relief_1a"] < 150:
        print("Below relief", name, "base", stats["bases"], "relief_1a", metrics["relief_1a"], flush=True)
        return
    stats["relief"] += 1
    if not b.lidar.natural_pass(metrics["return_msr"]) and (
            (metrics["graded_1a"] or 0) < 150 or (component is not None and not component["graded"])):
        return
    stats["return"] += 1
    if metrics["sustained_1a"]:
        return
    stats["steep"] += 1
    if reserve and not reserve(cat_window(road, top, crs)):
        stats["limit"] += 1
        return
    cat = cat_route(road, top, crs)
    if trim is not None:
        trim["cat"] = bool(cat and cat["feasible"])
    if not cat or not cat["feasible"]:
        stats["cat_no_data" if cat is None else "cat_infeasible"] += 1
        return
    stats["cat"] += 1
    lift = lift_line(local, grid, dst, crs, road)
    if review is not None:
        review.update(cat=cat, road_point=road, top=top, evidence=evidence, lift=lift)
    if trim is not None:
        trim["tbar"] = bool(lift)
    if not inputs.lift_pass(bool(lift), inputs.policy() if policy is None else policy):
        return
    stats["tbar"] += 1
    track = evidence.get("return_track")
    if ((lift and not base.covers(lift[1])) or
            (track and not base.covers(sh.geometry.shape(track["geometry"])))):
        raise ValueError("construction outside base")
    if component is not None:
        component.update(low=low, top=top, distance=distance, cat=cat, lift=lift, metrics=metrics, evidence=evidence)
        return component
    if registry:
        # Measurements only. Do not expose unconfirmed lots.
        from snowrecon_bst_publish import anchors
        view = b.scan.resort_view(union, anchors())
        print("Withheld", name, b.json.dumps(dict(base_ha=local.area / 10000, skithru_ha=area / 10000,
              base_count=len(lower), skithru_count=len(upper), road_m=distance, cat_km=cat["cat_route_km"],
              lift_m=lift[0]["tbar_len_m"] if lift else None, **metrics, **view)), flush=True)
        stats["registry"] += 1
        return
    from snowrecon_bst_publish import make_row
    row = make_row(name, lower, upper, union, base, ski, low, top, distance, cat, lift, metrics, evidence, indices, outside=outside)
    if rdcl:
        row.update(road_src="gsi_rdcl", rdCtg=rdcl["rdCtg"])
        row["routes"]["road"] = rdcl
    return row


def cat_window(road, top, crs):
    line = b.core.to_metres(sh.LineString([road, top]), crs)
    return b.core.from_metres(line.envelope.buffer(500), crs)


def cat_route(road, top, crs, *, fill=None):
    # #78 road/summit window with the original 500 m routing margin.
    line = b.core.to_metres(sh.LineString([road, top]), crs)
    window = cat_window(road, top, crs)
    b.lidar.prefetch(window)
    raw, src, *_ = b.lidar.surface(window)
    if fill is not None:
        src_xy, heights = fill
        x, y = (~src) * src_xy
        i, j = np.floor(y).astype(int), np.floor(x).astype(int)
        keep = (i >= 0) & (j >= 0) & (i < len(raw)) & (j < raw.shape[1])
        raw[i[keep], j[keep]] = heights[keep]
    grid, dst, _ = b.lidar.resample(window, raw, src, 3)
    def coords(i, j):
        return list(b.core.transformer(crs, 4326)(*(dst * (j + .5, i + .5))))
    ends = [tuple(reversed(tuple(map(int, (~dst) * xy)))) for xy in line.coords]
    return b.routes.measure(grid, *ends, 3, 25, coords)


def lift_line(local, grid, dst, crs, road, *, fixed_base=False, diagnose=False):
    import snowrecon_tbar as tbar
    def height(xy):
        x, y = (~dst) * (xy[..., 0], xy[..., 1])
        return tbar.map_coordinates(grid, [y - .5, x - .5], order=1, cval=np.nan)
    access = b.core.transformer(4326, crs)(*road)
    if diagnose:
        _, details = tbar.search(local, height, access, fixed_base=fixed_base, diagnose=True)
        if "xy" in details:
            details["line"] = np.column_stack(b.core.transformer(crs, 4326)(*np.array(details.pop("xy")).T)).tolist()
        return details
    result = tbar.search(local, height, access, fixed_base=fixed_base)
    if result:
        metrics, xy, z = result
        ll = np.column_stack(b.core.transformer(crs, 4326)(*xy.T))
        return tbar.record(None, True, "DEM1A", **metrics), sh.LineString(np.column_stack((ll, z)))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--objective", choices=("default", "preview"), default="default")
    parser.add_argument("--towns")
    args = parser.parse_args()
    if args.objective == "preview":
        import snowrecon_preview_search as search
        search.run()
    else:
        if not args.towns:
            parser.error("provide --towns for default BST")
        run(args.towns.split(","))
