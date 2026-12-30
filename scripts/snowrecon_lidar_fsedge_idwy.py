"""Exact-footprint follow-up of #346. Run acquisition then publish in the same scratch directory."""

import gzip
import hashlib
import json

import numpy as np
import rasterio as rio
import shapely as sh
from affine import Affine
from shapely.ops import transform

import snowrecon_fs_edge_corners as f

WORK = f.ROOT / ".west/lidarfse"
OUT = f.ROOT / "data/snowrecon_us_lidar_fsedge_idwy.json"
CLAIMS = OUT.with_name("snowrecon_us_lidar_claims.json")
LANE = "LIDAR-FSEDGE-IDWY"
ORDER = (106, 122, 29, 139)


def cards():
    return {
        int(r["snowrecon_id"].split("-")[1]): r
        for s in ("id", "wy")
        for r in f.read(f.OUT / (s + ".json"))["rows"]
    }


def block(i, r):
    with gzip.open(f.OUT / (r["snowrecon_id"].split("-")[2].lower() + ".ledger.json.gz")) as stream:
        cells = json.load(stream)
    return next(
        b for c in cells if c["fit"]["cell"] == i for b in c["blocks"] if b["block_id"] == r["block_id"]
    )


def measure(r, key):
    uid = r["snowrecon_id"]
    dest = WORK / (uid + ".result")
    if dest.exists():
        return f.read(dest)
    source = f.read(WORK / (key + ".source"))
    if "reason" in source:
        empty = source.get("products") == [] and source["reason"] == "empty TNM index"
        return dict(
            status="no_lidar" if empty else "pending_retry",
            host=source["host"],
            reason=source["reason"],
            tier=r.get("tier_10m") if empty else "pending_lidar",
        )
    f.guard()
    with np.load(WORK / (key + ".npz")) as data:
        z, t = data["z"], Affine(*data["t"])
    assert hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == source["sha256"]
    epsg, p, _ = f.west.rt.project(r)
    assert source["epsg"] == epsg
    win = rio.windows.from_bounds(*p.buffer(10).bounds, t).round_offsets().round_lengths()
    grid = z[win.toslices()].astype(float)
    gt = rio.windows.transform(win, t)
    r = dict(r, state=uid.split("-")[2], return_15_25_m=r["return_m"])
    metrics, proof = f.west.measure(r, grid, gt, key == uid, WORK)
    result = f.verdict(r, metrics, grid, gt)
    result.update(metrics=metrics, proof=proof, status=result["check"]["status"])
    f.save(dest, result)
    print(uid, result["status"], metrics["return_m"], metrics["days"], flush=True)
    return result


def adjacent(r, lots):
    current = set(r["lots"])
    return sorted({k for a in current for k in lots[a]["neighbors"]} - current)


def eligible(r, lots):
    same = {k for a in r["lots"] for k in lots[a]["same"]}
    return [k for k in adjacent(r, lots) if k in same and not lots[k].get("outcome")]


def variants(i, r, lots):
    keys = eligible(r, lots)
    path = WORK / str(i)
    if not path.exists():
        ids = ",".join("'" + k.split(":")[1] + "'" for k in keys)
        data = f.query(
            "id",
            where="County='Valley' AND PARCEL_ID IN (" + ids + ")",
            outFields="PARCEL_ID,County",
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        f.save(path, data)
    features = f.read(path)["features"]
    shapes = {k: transform(f.xy, sh.geometry.shape(g)) for k, g in zip(r["lots"], r["parcel_shapes"])}
    for feat in features:
        props = feat["properties"]
        assert set(props) == {"County", "PARCEL_ID"}
        k = props["County"] + ":" + props["PARCEL_ID"]
        assert k in keys
        d = f.inspect_lot(
            dict(
                pid=props["PARCEL_ID"],
                county=props["County"],
                geometry=feat["geometry"],
                comparable=True,
                public=False,
            ),
            f.layers("id"),
        )
        assert "shape" in d and abs(d["acres"] - lots[k]["acres"]) < 0.01
        shapes[k] = sh.from_wkb(d["shape"])
    assert set(shapes) == set(keys + r["lots"])
    for k in keys:
        for remove in (r["lots"] if len(r["lots"]) == 5 else [None]):
            group = sorted(set(r["lots"] + [k]) - {remove})
            seen = {k}
            while True:
                more = {n for x in seen for n in lots[x]["same"] if n in group} - seen
                if not more:
                    break
                seen.update(more)
            if len(seen) != len(group):
                continue
            p = sh.union_all([sh.set_precision(shapes[x], 0.0001) for x in group])
            geo = transform(f.ll, p)
            yield dict(
                r,
                snowrecon_id="FSE-" + str(i) + "-" + f.bid("id", group),
                lots=group,
                parcel=" + ".join(x.split(":")[1] for x in group),
                lon=geo.centroid.x,
                lat=geo.centroid.y,
                geometry=sh.geometry.mapping(geo),
                road_m=f.distance(p),
                added=k,
                removed=remove,
            )


def acquire():
    f.W = WORK
    rows = cards()
    claimed = {
        lot for key, claim in f.read(CLAIMS).items() if claim["lane"] != LANE for lot in key.split("+")
    }
    for i in ORDER:
        assert claimed.isdisjoint(f.west.prior.lots(rows[i])), "Existing lidar claim"
        claimed.update(f.west.prior.lots(rows[i]))
    for i in ORDER:
        r = rows[i]
        f.save(WORK / "sites" / (r["snowrecon_id"] + ".json"), r)
        f.lidar(lambda: [[r]])
        f.retry_gaps()
        measure(r, r["snowrecon_id"])
    for i in (122, 139):
        r = rows[i]
        items = list(variants(i, r, block(i, r)["lots"]))
        f.save(WORK / (str(i) + ".variants"), items)
        print(i, len(items), flush=True)
        f.lidar(lambda: [items])
        for item in items:
            measure(item, items[0]["snowrecon_id"])


def boundary_pair():
    # The non-edge public fragment still excludes the lot in #346. Test the
    # private remainder only as a diagnostic, without lifting that exclusion.
    r = cards()[29]
    lots = block(29, r)["lots"]
    (k,) = lots[r["lots"][0]]["same"]
    assert lots[k]["outcome"] == "public_overlap"
    pid = k.split(":")[1]
    path = WORK / "wy-pair"
    if not path.exists():
        d = f.query(
            "wy",
            where=f"parcelnb='{pid}'",
            outFields="parcelnb,jurisdicti",
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        f.save(path, d)
    (feat,) = f.read(path)["features"]
    assert feat["properties"] == dict(parcelnb=pid, jurisdicti="ALBANY")
    p = f.polygon(transform(f.xy, sh.geometry.shape(feat["geometry"])))
    fee, _, tribe = f.layers("wy")
    assert not len(tribe.query(p, predicate="intersects"))
    shared = f.clip(fee, p.buffer(1).envelope)
    _, details = f.rules.public_overlap_ok(p, shared, 5, None)
    assert abs(details["overlap_m2"] - lots[k]["overlap"]["area_m2"]) < 0.1
    union = sh.union_all([p.difference(shared), transform(f.xy, sh.geometry.shape(r["geometry"]))])
    geo = transform(f.ll, union)
    group = sorted([k] + r["lots"])
    item = dict(
        r,
        snowrecon_id="FSE-29-" + f.bid("wy", group),
        lots=group,
        parcel=" + ".join(x.split(":")[1] for x in group),
        lon=geo.centroid.x,
        lat=geo.centroid.y,
        geometry=sh.geometry.mapping(geo),
        road_m=f.distance(union),
        added=k,
        removed=None,
        boundary_review=details,
    )
    f.save(WORK / "29.variants", [item])
    return item


def check_pair():
    f.W = WORK
    pair = boundary_pair()
    f.lidar(lambda: [[pair]])
    measure(pair, pair["snowrecon_id"])


def neighbor_review(i, r):
    lots = block(i, r)["lots"]
    records = {}
    same = {k for a in r["lots"] for k in lots[a]["same"]}
    for k in adjacent(r, lots):
        lot = lots.get(k, {})
        reason = (
            "outside comparable block"
            if k not in same
            else lot.get("outcome")
            or (
                "five-lot limit, core pending"
                if i == 106
                else "five-lot limit, connected swaps only" if len(r["lots"]) == 5 else "addition"
            )
        )
        records[k] = dict(reason=reason, overlap=lot.get("overlap"), tests=[])
    if i != 106:
        items = f.read(WORK / (str(i) + ".variants"))
        key = items[0]["snowrecon_id"]
        for item in items:
            result = measure(item, key)
            m = result.get("metrics", {})
            test = dict(
                id=item["snowrecon_id"],
                lots=item["lots"],
                removed=item["removed"],
                window=key,
                boundary_review=item.get("boundary_review"),
                road_m=item["road_m"],
                status=result["status"],
                misses=result.get("check", {}).get("misses"),
                reason=result.get("reason"),
            )
            if m:
                test.update(
                    {
                        k: m[k]
                        for k in (
                            "return_m",
                            "vert_above_floor_m",
                            "steep_max_run_m",
                            "days",
                            "cat_steep_cells",
                            "return_steep_cells",
                        )
                    }
                )
                test.update(
                    road_route=m["private_road"]["status"],
                    return_margin_m=m["return_m"] - f.us.CFG["minimum_return_m"],
                    capacity_margin_days=m["days"] - f.us.CFG["capacity_target_days"],
                    closes_all=not test["boundary_review"] and result["tier"] in ("pass", "steep_review"),
                )
            records[item["added"]]["tests"].append(test)
        assert all(records[k]["tests"] for k in eligible(r, lots))
    return dict(
        adjoining=records, unidentified_contacts={k: lots[k]["unidentified_neighbors"] for k in r["lots"]}
    )


def line(site):
    if site["status"] == "pending_retry":
        return (
            f"Lidar retry pending · {site['missing_cells']} missing 3 m analysis cells · {site['host']}"
        )
    if site["status"] == "no_lidar":
        return "No indexed 1 m lidar · 10 m result only"
    m = site["metrics"]
    misses = " · ".join(
        f"{gate} {-value} {'days' if gate=='capacity' else 'm'} short"
        for gate, value in site["check"]["misses"].items()
        if gate in ("capacity", "intermediate", "floor", "relief")
    )
    tests = [v for n in site["neighbors"]["adjoining"].values() for v in n["tests"]]
    summary = ""
    if tests and all(v.get("closes_all") is False for v in tests):
        summary = f" · No qualifying combination in {len(tests)} adjacent layout checks"
        if len(tests) == 1 and tests[0].get("boundary_review"):
            summary = f" · Adjacent pair {tests[0]['return_m']} m return, boundary review required"
    return (
        f"1 m lidar · proposed {site['proposed_tier'].replace('_',' ')} · {m['vert_above_floor_m']} m above floor · "
        f"return {m['return_m']} m · {m['days']} days · {m['private_road']['status']}"
        + (" · " + misses if misses else "")
        + summary
    )


def publish():
    claims = {k: v for k, v in f.read(CLAIMS).items() if v["lane"] != LANE}
    sources = {p.stem: f.read(p) for p in sorted(WORK.glob("*.source"))}
    sites = {}
    for i in ORDER:
        r = cards()[i]
        uid = r["snowrecon_id"]
        result = measure(r, uid)
        baseline = dict(relief_m=r["relief_10m"], return_m=r["return_10m"])
        if not r.get("window") or r["lidar_class"] == "pending_lidar":
            baseline.update(
                vert_above_floor_m=r["vertical_m"], days=r["days"], steep_max_run_m=r["steep_max_run_m"]
            )
        m = result.get("metrics", {})
        site = dict(
            result,
            lots=r["lots"],
            published=r["tier"],
            floor_m=r["floor_m"],
            road_m=r["road_m"],
            baseline_10m=baseline,
            delta_from_10m={k: m[k] - v for k, v in baseline.items()} if m else None,
            neighbors=neighbor_review(i, r),
            access="docs/snowrecon_us/fs-edge/access.json#plots/" + uid,
        )
        site["proposed_tier"] = site.pop("tier")
        if result["status"] == "pending_retry":
            site["missing_cells"] = sources[uid].get("retry", {}).get("missing_cells", {}).get(uid)
        if result["status"].startswith("confirmed"):
            site["due_diligence"] = dict.fromkeys(
                ["owner_type", "land_swap", "deed_limits", "easement_map", "winter_road", "sale_status"],
                "unknown",
            )
        site["line"] = line(site)
        sites[uid] = site
        lots = f.west.prior.lots(r)
        assert not any(set(lots).intersection(key.split("+")) for key in claims)
        claims["+".join(lots)] = dict(
            lane=LANE, source=str(OUT.relative_to(f.ROOT)), id=uid, status=result["status"]
        )
    meter = f.read(WORK / "meter")
    assert meter["used"] <= f.LIMIT and meter["low"] >= 5 * 2**30
    f.save(
        OUT,
        dict(
            method="USGS 3DEP 1 m COG windows on a 3 m routing grid. R0 unchanged. Tiers here are proposals only. Albany retains only relief and return at 10 m. Neighbor tests are diagnostics on separate footprints, never additional claims.",
            meter=dict(meter, limit=f.LIMIT, end=f.guard()),
            sources=sources,
            sites=sites,
        ),
    )
    CLAIMS.write_text(json.dumps(claims, indent=2) + "\n")
    for st in ("id", "wy"):
        path = f.OUT / (st + ".json")
        data = f.read(path)
        for r in data["rows"]:
            r["lidar_followup"] = sites[r["snowrecon_id"]]["line"]
        f.save(path, data)


if __name__ == "__main__":
    acquire()
    check_pair()
    publish()
