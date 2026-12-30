"""Recheck direct neighbours of two Montana sites, holding the published R0 floor fixed."""

import json
from unittest.mock import patch
import numpy as np
from itertools import combinations
from shapely.ops import transform
import shapely as sh
import snowrecon_fs_edge_mt as mt
from snowrecon_fs_edge_corners import read, save
import snowrecon_fs_edge_mt_dd as dd

e = mt.edge
W = e.ROOT / ".west/mt-neighbours"
IDS = ("FSE-34-MT-26204E9DEC3F3986", "FSE-41-MT-8D1F445629539F15")
OUT = e.ROOT / "data/snowrecon_us_neighbour_lidar_msla_meagher.json"
DECK = mt.OUT / "mt.json"


def targets():
    claims = read(mt.CLAIMS)
    cards = {r["snowrecon_id"]: r for r in read(DECK)["rows"]}
    for uid in IDS:
        lots = {k.split(":")[1] for k in cards[uid]["lots"]}
        hits = [c["id"] for k, c in claims.items() if lots.intersection(k.split("+"))]
        assert hits == [uid]
    return [cards[k] for k in IDS]


def adjacent(r):
    seeds = set(r["lots"])
    box = sh.geometry.shape(r["geometry"]).buffer(0.0001).bounds
    args = dict(
        inSR=4326, geometryType="esriGeometryEnvelope", geometry=",".join(map(str, box))
    )
    n = e.query("mt", **args, returnCountOnly="true")["count"]
    ids = e.query("mt", **args, returnIdsOnly="true")["objectIds"]
    assert len(set(ids)) == len(ids) == n
    objs = {}
    names = {}
    try:
        features = list(e.parcel("mt", sorted(ids), True))
    except (RuntimeError, AssertionError, KeyError):
        # Re-query only public fields when the comparison field is unavailable.
        with patch.object(e, "basis", return_value="contiguity"):
            features = list(e.parcel("mt", sorted(ids), False))
    for v, t in features:
        k = v["county"] + ":" + v["pid"]
        if not v["geometry"]:
            continue
        assert k not in objs
        objs[k] = v
        names[k] = t
    g = {k: e.polygon(sh.geometry.shape(v["geometry"])) for k, v in objs.items()}
    graph = e.ob.edges(g)
    touching = set.union(*(graph[k] for k in seeds)) - seeds
    basis = objs[min(seeds)]["basis"]
    if basis == "same_owner" and not all(names[k] for k in seeds):
        basis = "contiguity"
    if basis == "same_owner" and len({names[k] for k in seeds}) != 1:
        raise ValueError("Seed comparison changed")
    details = {}
    for k in sorted(touching | seeds):
        v = objs[k]
        d = e.inspect_lot(
            dict(v, basis=basis, comparable=bool(names[k]) or basis == "contiguity"),
            e.layers("mt"),
        )
        d["same_owner"] = bool(
            basis == "same_owner" and names[k] and names[k] == names[min(seeds)]
        )
        d["shared_m"] = {
            j: transform(e.xy, g[j].intersection(g[k])).length
            for j in sorted(graph[k] & seeds)
        }
        if basis == "same_owner" and not d["same_owner"]:
            d.setdefault("outcome", "different_owner")
        details[k] = d
    print(
        r["area"],
        n,
        [(k, v["same_owner"], v.get("outcome")) for k, v in details.items()],
        flush=True,
    )
    return dict(rows=details, query_count=n)


def layouts(r, d):
    seeds = set(r["lots"])
    usable = {
        k: sh.from_wkb(v["shape"]) for k, v in d["rows"].items() if not v.get("outcome")
    }
    # Published private shapes already have their reviewed public strips removed.
    for k, g in zip(r["lots"], r["parcel_shapes"]):
        if k not in usable and d["rows"][k].get("outcome") == "unverified_strip_class":
            usable[k] = transform(e.xy, sh.geometry.shape(g))
            d["rows"][k]["shape"] = usable[k].wkb_hex
    assert seeds <= usable.keys()
    road = {k: e.distance(p) for k, p in usable.items()}
    for size in range(6 - len(seeds)):
        for add in combinations(sorted(usable.keys() - seeds), size):
            keys = sorted(seeds.union(add))
            p = sh.union_all([usable[k] for k in keys])
            geo = transform(e.ll, sh.set_precision(p, 0.0001))
            uid = "FSE-" + r["snowrecon_id"].split("-")[1] + "-" + e.bid("mt", keys)
            lot = min(keys, key=road.get)
            yield dict(
                snowrecon_id=uid,
                lots=keys,
                road_lot=lot,
                road_m=road[lot],
                floor_m=r["floor_m"],
                geometry=sh.geometry.mapping(geo),
                lon=geo.centroid.x,
                lat=geo.centroid.y,
                acres=p.area / 4046.8564224,
            )


def prep():
    rows = targets()
    mt.W = W
    mt.configure()
    for r in rows:
        uid = r["snowrecon_id"]
        p = W / (uid + ".lots")
        if not p.exists():
            save(p, adjacent(r))
        inventory = read(p)
        batch = list(layouts(r, inventory))
        save(p, inventory)
        assert batch[0]["snowrecon_id"] == uid
        print(uid, len(batch), flush=True)
        save(W / (uid + ".batch"), batch)


def batches():
    return [read(W / (uid + ".batch")) for uid in IDS]


def reserve():
    claims = read(mt.CLAIMS)
    reserved = {lot: c["id"] for key, c in claims.items() for lot in key.split("+")}
    for batch in batches():
        uid = batch[0]["snowrecon_id"]
        for r in batch:
            for k in r["lots"]:
                pid = k.split(":")[1]
                if pid in reserved:
                    if reserved[pid] != uid:
                        raise ValueError("Other claim " + pid)
                else:
                    claims[pid] = dict(
                        lane="NEIGHBOUR-LIDAR-MISSOULA-MEAGHER",
                        id=uid,
                        source=str(OUT.relative_to(e.ROOT)),
                        status="reserved",
                    )
                    reserved[pid] = uid
    mt.CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")


def measure():
    prep()
    reserve()
    with patch.object(e.west.prior, "LIMIT", 2**31):
        e.lidar(batches)
    for batch in batches():
        uid = batch[0]["snowrecon_id"]
        info = read(W / (uid + ".source"))
        if info.get("reason"):
            continue
        with np.load(W / (uid + ".npz")) as g:
            z, t = g["z"], e.Affine(*g["t"])
        assert e.hashlib.sha256(z.astype("<f4").tobytes()).hexdigest() == info["sha256"]
        for row in batch:
            e.guard()
            dest = W / (row["snowrecon_id"] + ".result")
            if dest.exists():
                continue
            epsg, p, _ = e.west.rt.project(row)
            assert epsg == info["epsg"]
            win = (
                e.rio.windows.from_bounds(*p.buffer(10).bounds, t)
                .round_offsets()
                .round_lengths()
            )
            grid = z[win.toslices()].astype(float)
            gridt = e.rio.windows.transform(win, t)
            metrics, _ = e.west.measure(row, grid, gridt, False, W)
            verdict = e.verdict(row, metrics, grid, gridt)
            save(dest, dict(metrics=metrics, **verdict))
            print(dest.name, metrics["return_m"], verdict["tier"], flush=True)


def winter():
    w = dd.dd.winter
    w.WORK = W / "winter"
    w.init()
    for batch in batches():
        for row in batch:
            e.guard()
            uid = row["snowrecon_id"]
            path = W / (uid + ".winter")
            if path.exists():
                continue
            p, bounds, fwd, inv = w.frame(row)
            info, lines = w.source("MDT", bounds)
            if not lines:
                raise RuntimeError(info)
            roads, logs = w.w.roads(bounds, fwd)
            route = w.route_for(
                roads,
                p,
                [transform(fwd, sh.geometry.shape(g)) for g in lines],
                info,
                inv,
            )
            print(uid, route["nearest_published_plowed_m"], flush=True)
            save(
                path,
                dict(sources=[info, *logs], route=route, easements=dd.local_pad(row)),
            )


def regression():
    """Repeat published grid windows separately to distinguish resampling drift."""
    cards = targets()
    sources = read(mt.INFO / "report.json")["sources"]
    meter = e.Meter()
    vars(meter).update(read(W / "meter"))
    for card in cards:
        uid = card["snowrecon_id"]
        dest = W / (uid + ".regression")
        if dest.exists():
            continue
        if read(W / (uid + ".source")).get("reason"):
            save(
                dest,
                dict(status="pending_retry", host=read(W / (uid + ".source"))["host"]),
            )
            continue
        ref = next(v for v in sources.values() if uid in v["layouts"])
        epsg, p, inv = e.west.rt.project(card)
        # Recreate the outer 3 m aligned window from the recorded source bounds.
        bounds = sh.box(*ref["bounds"]).buffer(-25.5)
        q = dict(card, geometry=sh.geometry.mapping(transform(inv, bounds)))
        info = {}
        try:
            with e.west.prior.gateway(meter) as register:
                surface = e.west.prior.surface(
                    q, ref["products"], register, info, buffer_m=24, private_only=True
                )
        finally:
            save(W / "meter", vars(meter))
        assert info["bounds"] == ref["bounds"]
        if isinstance(surface, str):
            raise ValueError(surface)
        z, t = surface
        win = (
            e.rio.windows.from_bounds(*p.buffer(10).bounds, t)
            .round_offsets()
            .round_lengths()
        )
        grid = z[win.toslices()]
        gridt = e.rio.windows.transform(win, t)
        m, _ = e.west.measure(card, grid, gridt, False, W)
        values = dict(
            vertical_m=m["vert_above_floor_m"],
            return_m=m["return_m"],
            relief_m=m["relief_m"],
            days=m["days"],
            steep_max_run_m=m["steep_max_run_m"],
        )
        print(uid, values, flush=True)
        assert all(v == card[k] for k, v in values.items())
        save(dest, dict(metrics=values, window=info))


def connectors():
    """A reachable road elsewhere on the lot need not reach the winter approach."""
    rt = e.west.rt
    for batch in batches():
        uid = batch[0]["snowrecon_id"]
        if read(W / (uid + ".source")).get("reason"):
            continue
        with np.load(W / (uid + ".npz")) as src:
            z, t = src["z"].astype(float), e.Affine(*src["t"])
        for row in batch:
            e.guard()
            key = row["snowrecon_id"]
            dest = W / (key + ".link")
            if dest.exists():
                continue
            winter_route = read(W / (key + ".winter"))["route"]
            m = read(W / (key + ".result"))["metrics"]
            if winter_route["boundary_gap_m"] or not m["return_line"]:
                save(
                    dest,
                    dict(
                        status="gap or no return", gap_m=winter_route["boundary_gap_m"]
                    ),
                )
                continue
            crs, p, inv = rt.project(row)
            fwd = e.Transformer.from_crs(4326, crs, always_xy=True).transform
            goal = sh.Point(fwd(*winter_route["road_start"]))
            start = next(
                k
                for k in row["lots"]
                if sh.from_wkb(read(W / (uid + ".lots"))["rows"][k]["shape"]).distance(
                    sh.Point(e.xy(*winter_route["road_start"]))
                )
                < 0.01
            )

            def idx(pt):
                return np.ravel_multi_index(
                    e.rio.transform.rowcol(t, *fwd(*pt)), z.shape
                )

            begin = idx(m["return_line"]["polyline"][-1])
            mask = e.geometry_mask([p], z.shape, t, invert=True)
            # The road start is on the boundary. Its pixel centre may fall
            # outside. Use the nearest interior centre within one diagonal.
            ij = e.rio.transform.rowcol(t, *goal.coords[0])
            candidates = []
            for y in range(ij[0] - 2, ij[0] + 3):
                for x in range(ij[1] - 2, ij[1] + 3):
                    if not mask[y, x]:
                        continue
                    line = sh.LineString([t * (x + 0.5, y + 0.5), goal.coords[0]])
                    if line.length <= t.a * 2**0.5 and p.buffer(1e-7).covers(line):
                        candidates.append(
                            (line.length, np.ravel_multi_index((y, x), z.shape))
                        )
            if not candidates:
                save(dest, dict(status="unverified", lot=start))
                continue
            _, end = min(candidates)
            path = rt.ascent(rt.links(z, mask, p, t), z, begin, end, 25)
            line = rt.describe(path, z, t, p, inv)
            gap = sh.LineString([rt.coords(t, end, z.shape), goal.coords[0]])
            ok = bool(line and p.buffer(1e-7).covers(gap))
            save(
                dest,
                dict(
                    status="connected" if ok else "unverified",
                    lot=start,
                    route=line,
                    last_gap_m=gap.length,
                ),
            )
            print(key, start, ok, flush=True)


def measured(row):
    key = row["snowrecon_id"]
    a = read(W / (key + ".winter"))
    route = a["route"]
    pad = a["easements"]
    v = {k: x for k, x in row.items() if k != "geometry"}
    v.update(
        nearest_published_plowed_m=route["nearest_published_plowed_m"],
        boundary_gap_m=route["boundary_gap_m"],
        approach=[
            {k: s[k] for k in ("source", "class", "length_m")}
            for s in route["segments"]
        ],
        road_start=route.get("road_start"),
        sources=a["sources"],
        easement_pct=pad["pad"]["percent"],
        easements=pad,
        dd=dict(
            owner_type="unknown",
            deed_limits="unknown",
            exchange="unknown",
            sale_status="unknown",
            legal_access="unknown",
            winter="MDT segment only. Local approach unknown.",
        ),
    )
    path = W / (key + ".result")
    if not path.exists():
        return dict(
            v, proposed_tier="pending_retry", reason="USGS lidar window unavailable"
        )
    result = read(path)
    m = result["metrics"]
    for name in ("cat", "tracked", "return_line"):
        if m.get(name):
            m[name].pop("grade_deg", None)
    if m["private_road"].get("route"):
        m["private_road"]["route"].pop("grade_deg", None)
    link = read(W / (key + ".link"))
    if link.get("route"):
        link["route"].pop("grade_deg", None)
    return dict(v, proposed_tier=result.pop("tier"), winter_connector=link, **result)


def improvement(base, v):
    if (
        v["proposed_tier"] not in ("pass", "steep_review", "discretion")
        or "metrics" not in base
    ):
        return []
    changes = []
    if len(v["lots"]) < len(base["lots"]):
        changes.append("fewer lots")
    if v["metrics"]["return_m"] > base["metrics"]["return_m"]:
        changes.append("longer return")
    if base["check"]["steep_review"] and not v["check"]["steep_review"]:
        changes.append("steep review cleared")
    if (
        v["road_m"] < base["road_m"]
        and v["metrics"]["private_road"]["status"] == "road cell reached"
    ):
        changes.append("nearer road")
    if (
        v["winter_connector"]["status"] == "connected"
        and v["plow_change_m"] is not None
        and v["plow_change_m"] < 0
    ):
        changes.append("shorter approach")
    return changes


def card(parent, row, v, lots):
    m = v["metrics"]
    link = v["winter_connector"]

    def at(pt):
        point = sh.Point(e.xy(*pt))
        return min(
            row["lots"], key=lambda k: sh.from_wkb(lots[k]["shape"]).distance(point)
        )

    road = link.get("lot", row["road_lot"])
    same = all(lots[k]["same_owner"] for k in row["lots"])
    return dict(
        row,
        road_lot=road,
        area=parent["area"],
        site_reference=parent["snowrecon_id"],
        block_id=parent["block_id"],
        tier="block_improvement",
        proposed_tier=v["proposed_tier"],
        passed=False,
        representative=False,
        lidar_class=v["check"]["status"],
        same_owner=same,
        parcel=" + ".join(lots[k]["pid"] for k in row["lots"]),
        parcel_shapes=[
            sh.geometry.mapping(transform(e.ll, sh.from_wkb(lots[k]["shape"])))
            for k in row["lots"]
        ],
        strips=[
            dict(parcel=lots[k]["pid"], **lots[k]["overlap"])
            for k in row["lots"]
            if lots[k].get("overlap")
        ],
        m2=row["acres"] * 4046.8564224,
        vertical_m=m["vert_above_floor_m"],
        relief_m=m["relief_m"],
        return_m=m["return_m"],
        days=m["days"],
        tracked=bool(m["tracked"]),
        cat_line=m["cat"]["polyline"],
        descent=m["return_line"]["polyline"],
        upper_lot=at(m["cat"]["polyline"][-1]),
        return_lot=at(m["return_line"]["polyline"][-1]),
        road_status=m["private_road"]["status"],
        steep_max_run_m=m["steep_max_run_m"],
        check=v["check"],
        shortfall=v["check"]["shortfall"],
        lidar_followup=f"{len(row['lots'])} lots · Alternative, same site · {v['nearest_published_plowed_m']} m to published plowing ({-v['plow_change_m']} m closer). Entry on {road}.",
        dd_date="2026-12-30",
        dd_lines=[
            f"PAD-US easement {v['easement_pct']}% · terms unknown",
            "Owner type, exchanges, deed limits and sale status unknown.",
            "Local winter service and legal access unknown. MDT evidence covers the destination only.",
        ],
        compare_layouts=[dict(id=parent["snowrecon_id"], label="Original site")],
    )


def publish():
    packet = read(DECK)
    cards = {v["snowrecon_id"]: v for v in packet["rows"]}
    alternatives = []
    sites = {}
    for batch in batches():
        uid = batch[0]["snowrecon_id"]
        parent = cards[uid]
        inventory = read(W / (uid + ".lots"))
        lots = inventory["rows"]
        results = [measured(row) for row in batch]
        base = results[0]
        improved = []
        for row, v in zip(batch, results):
            a, b = v["nearest_published_plowed_m"], base["nearest_published_plowed_m"]
            v["plow_change_m"] = a - b if a is not None and b is not None else None
            v["improvements"] = improvement(base, v)
            if v["improvements"]:
                improved.append(card(parent, row, v, lots))
        improved.sort(
            key=lambda c: (
                len(c["lots"]),
                next(
                    v["nearest_published_plowed_m"]
                    for v in results
                    if v["snowrecon_id"] == c["snowrecon_id"]
                ),
            )
        )
        for v in lots.values():
            v.pop("shape", None)
        status = (
            "block_improvement"
            if improved
            else (
                "pending_retry"
                if any(r["proposed_tier"] == "pending_retry" for r in results)
                else (
                    "no_better_layout" if len(results) > 1 else "no_eligible_neighbours"
                )
            )
        )
        sites[uid] = dict(
            inventory=inventory,
            layouts=results,
            status=status,
            source=read(W / (uid + ".source")),
            regression=read(W / (uid + ".regression")),
        )
        if improved:
            best = next(
                v for v in results if v["snowrecon_id"] == improved[0]["snowrecon_id"]
            )
            label = "Same-owner" if improved[0]["same_owner"] else "Contiguity only"
            parent["lidar_followup"] = (
                f"{label} alternative · {len(best['lots'])} lots · {-best['plow_change_m']} m closer to published plowing. Local access unverified."
            )
            parent["compare_layouts"] = [
                dict(
                    id=r["snowrecon_id"],
                    label=f"{len(r['lots'])} lots · add "
                    + " + ".join(
                        k.split(":")[1] for k in r["lots"] if k not in parent["lots"]
                    ),
                )
                for r in improved
            ]
            alternatives.extend(improved)
    packet["improvements"] = alternatives
    write_outputs(packet, sites)


def write_outputs(packet, sites):
    save(DECK, packet)
    claims = read(mt.CLAIMS)
    for k, c in claims.items():
        if c["lane"] == "NEIGHBOUR-LIDAR-MISSOULA-MEAGHER":
            c["status"] = (
                "measured"
                if all(
                    v["proposed_tier"] != "pending_retry"
                    for v in sites[c["id"]]["layouts"]
                )
                else "pending_retry"
            )
    mt.CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")
    save(
        OUT,
        dict(
            date="2026-12-30",
            basis=(
                "same_owner"
                if all(
                    v["basis"] == "same_owner"
                    for site in sites.values()
                    for v in site["inventory"]["rows"].values()
                )
                else "contiguity"
            ),
            registry=e.ob.co.DNRC + "/query",
            resolution_m=1,
            analysis_grid_m=3,
            meter=dict(read(W / "meter"), limit=2**31, end=e.guard()),
            sites=sites,
        ),
    )


if __name__ == "__main__":
    measure()
    winter()
    connectors()
    regression()
    publish()
