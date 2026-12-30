"""Bounded direct-neighbour comparison at the four published R0 sites."""

from unittest.mock import patch
from itertools import combinations
from functools import lru_cache
import numpy as np
import shapely as sh
from shapely.ops import transform
import snowrecon_fs_edge_mt as mt
import snowrecon_fs_edge_ornvut as a
from snowrecon_fs_edge_corners import read, save

e = mt.edge
W = e.ROOT / ".west/rest"
OUT = e.ROOT / "data/snowrecon_us_neighbour_access_rest.json"
IDS = {
    "ut": ["FSE-MonteCristo-UT-17B604A7DF525E36"],
    "nv": ["NV-ELKO-7070007-7080091"],
    "mt": ["FSE-28-MT-BC5A753D7453A623", "FSE-32-MT-4143A39BE946148E"],
}


def targets():
    for st, ids in IDS.items():
        path = (
            e.ROOT / "docs/nevada/index.json" if st == "nv" else e.OUT / (st + ".json")
        )
        for r in read(path)["rows"]:
            if r["snowrecon_id"] in ids:
                if st == "nv":
                    r["lots"] = ["Elko:" + k for k in r["parcel"].split(" + ")]
                yield st, r


def adjacent(st, r):
    seeds = set(r["lots"])
    c = min(seeds).split(":")[0]
    box = sh.geometry.shape(r["geometry"]).buffer(0.00012).bounds
    args = dict(
        inSR=4326, geometryType="esriGeometryEnvelope", geometry=",".join(map(str, box))
    )
    objs, names = {}, {}
    if st == "mt":
        n = e.query(st, **args, returnCountOnly="true")["count"]
        ids = e.query(st, **args, returnIdsOnly="true")["objectIds"]
        assert len(set(ids)) == len(ids) == n
        try:
            features = list(e.parcel(st, sorted(ids), True))
        except (RuntimeError, AssertionError, KeyError):
            with patch.object(e, "basis", return_value="contiguity"):
                features = list(e.parcel(st, sorted(ids), False))
        trees = e.layers(st)
    else:
        batch = a.inventory(st, c, args)
        n = batch["count"]
        features = list(a.parcel(st, c, sorted(batch["ids"])))
        trees = a.layers(st)
    for v, t in features:
        k = a.key(v)
        if not v["geometry"]:
            raise ValueError("missing geometry")
        if k in objs:
            v["geometry"] = sh.geometry.mapping(
                sh.union_all([sh.geometry.shape(x["geometry"]) for x in [objs[k], v]])
            )
            v["ambiguous"] = True
        objs[k] = v
        names[k] = t
    g = {k: e.polygon(sh.geometry.shape(v["geometry"])) for k, v in objs.items()}
    graph = e.ob.edges(g)
    touching = set.union(*(graph[k] for k in seeds)) - seeds
    basis = objs[min(seeds)].get("basis", "contiguity")
    if basis == "same_owner" and not all(names[k] for k in seeds):
        basis = "contiguity"
    if basis == "same_owner" and len({names[k] for k in seeds}) != 1:
        raise ValueError("Seed comparison changed")
    details = {}
    for k in sorted(touching | seeds):
        v = objs[k]
        d = e.inspect_lot(
            dict(
                v,
                basis="private" if v.get("private") else basis,
                comparable=bool(names[k]) or basis == "contiguity",
            ),
            trees,
        )
        d["basis"] = basis
        d["same_owner"] = bool(
            basis == "same_owner" and names[k] and names[k] == names[min(seeds)]
        )
        d["shared_m"] = {
            j: transform(e.xy, g[j].intersection(g[k])).length
            for j in sorted(graph[k] & seeds)
        }
        if basis == "same_owner" and not d["same_owner"]:
            d.setdefault("outcome", "different_owner")
        if v.get("ambiguous"):
            d["outcome"] = "ambiguous_id"
        details[k] = d
    print(
        r["area"],
        n,
        [(k, v["same_owner"], v.get("outcome")) for k, v in details.items()],
        flush=True,
    )
    return dict(rows=details, query_count=n)


def layouts(st, r, d):
    seeds = set(r["lots"])
    usable = {
        k: sh.from_wkb(v["shape"]) for k, v in d["rows"].items() if not v.get("outcome")
    }
    # Keep the published Nevada footprint fixed for comparison. No new strip is accepted.
    for k, g in zip(r["lots"], r["parcel_shapes"]):
        if k not in usable and d["rows"][k].get("outcome") == "unverified_strip_class":
            assert d["rows"][k]["overlap"]["max_depth_m"] <= 5
            usable[k] = transform(e.xy, sh.geometry.shape(g))
            d["rows"][k]["shape"] = usable[k].wkb_hex
    assert seeds <= usable.keys()
    road = {k: e.distance(p) for k, p in usable.items()}
    for size in range(6 - len(seeds)):
        for add in combinations(sorted(usable.keys() - seeds), size):
            keys = sorted(seeds.union(add))
            p = sh.union_all([usable[k] for k in keys])
            geo = transform(e.ll, sh.set_precision(p, 0.0001))
            uid = (
                "FSE-" + r["snowrecon_id"].split("-")[1] + "-" + e.bid(st, keys)
                if add
                else r["snowrecon_id"]
            )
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
    W.mkdir(exist_ok=True, parents=True)
    mt.W = a.W = e.W = W
    e.guard()
    e.counties = a.counties
    for st, r in targets():
        if st == "mt" and "mt" not in e.SRC:
            mt.configure()
        uid = r["snowrecon_id"]
        path = W / (uid + ".lots")
        if not path.exists():
            save(path, adjacent(st, r))
        inventory = read(path)
        batch = list(layouts(st, r, inventory))
        save(path, inventory)
        print(uid, len(batch), flush=True)
        save(W / (uid + ".batch"), batch)


def batches():
    return [read(W / (r["snowrecon_id"] + ".batch")) for _, r in targets()]


def measure():
    e.W = W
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
    import snowrecon_dd_west as dd

    w = dd.winter
    work = W / "winter"
    work.mkdir(exist_ok=True)
    for st, card in targets():
        if st == "mt":
            continue
        uid = card["snowrecon_id"]
        batch = read(W / (uid + ".batch"))
        union = dict(
            state=st.upper(),
            geometry=sh.geometry.mapping(
                sh.union_all([sh.geometry.shape(v["geometry"]) for v in batch])
            ),
        )
        p, fwd, inv = dd.frame(union)
        bounds = transform(inv, p.buffer(30000).envelope).bounds
        with patch.object(w, "WORK", work), patch.object(
            w, "counties", dd.all_counties
        ):
            roads, logs = w.roads(bounds, fwd)
        features = []
        source = None
        if st == "ut":
            path = work / "udot"
            if not path.exists():
                data = dd.spatial(union, "UDOT", dd.UDOT, 30000)
                assert data.get("geometry"), data["source"]
                save(path, data)
            data = read(path)
            features = [transform(fwd, sh.geometry.shape(g)) for g in data["geometry"]]
            source = dict(data["source"], role="maintenance")
            logs.append(source)
        else:
            logs.extend(read(dd.OUT / (uid + ".json"))["winter_access"]["sources"])
        save(W / (uid + ".logs"), logs)
        matched = (
            dd.indexed_match(roads, features, w.CLASSES[:2], w.match)
            if features
            else {}
        )
        with patch.object(w, "SERVICE", {"UDOT"}), patch.object(
            w, "match", return_value=matched
        ):
            for row in batch:
                e.guard()
                path = W / (row["snowrecon_id"] + ".winter")
                if path.exists():
                    continue
                p = transform(fwd, sh.geometry.shape(row["geometry"]))
                route = w.approach(roads, p, features, source, inv)
                save(path, route)
                print(
                    path.name,
                    route["nearest_published_plowed_m"],
                    route["unverified_m"],
                    flush=True,
                )


def travel():
    import snowrecon_access as access

    d = e.ROOT.home() / ".cache/snowrecon/story/access"
    access.sources(d)
    rows = [
        [r["snowrecon_id"], r["lat"], r["lon"], r["geometry"]]
        for batch in batches()
        for r in batch
    ]
    save(W / "travel", access.build(d, [("neighbour", rows)]))


def easements():
    import snowrecon_dd_west as dd
    import snowrecon_fs_edge_mt_dd as md

    with patch.object(dd, "WORK", W):
        for (st, card), batch in zip(targets(), batches()):
            for r in batch:
                path = W / (r["snowrecon_id"] + ".pad")
                if path.exists():
                    continue
                e.guard()
                if st == "mt":
                    value = md.local_pad(r)["pad"]["percent"]
                else:
                    hits = dd.pad(dict(r, state=st.upper()))["features"]
                    p = transform(e.xy, sh.geometry.shape(r["geometry"]))
                    union = sh.union_all(
                        [
                            transform(e.xy, sh.geometry.shape(g["geometry"]))
                            for g in hits
                        ]
                    )
                    value = 100 * p.intersection(union).area / p.area
                save(path, dict(easement_pct=value))


def evaluate_access(route, st, baseline):
    # A UDOT priority designation on seasonally closed SR-39 is not proof of winter service.
    return dict(
        destination="SR-39 priority segment" if st == "ut" else route["destination"],
        nearest_published_plowed_m=None,
        plow_change_m=None,
        unplowed_m=None,
        unverified_m=route["unverified_m"],
        boundary_gap_m=route["boundary_gap_m"],
        unverified_change_m=route["unverified_m"] - baseline["unverified_m"],
        priority_route_m=route["nearest_published_plowed_m"],
        winter="seasonal_closure" if st == "ut" else "unknown",
        direct_public_road="unknown",
        segments=route["segments"],
    )


def decision(layout, base):
    if layout["status"] != "measured" or layout["tier"] not in {
        "pass",
        "steep_review",
        "discretion",
    }:
        return []
    a, b = layout["access"], base["access"]
    return [
        reason
        for reason, ok in (
            ("fewer lots", len(layout["lots"]) < len(base["lots"])),
            (
                "longer return",
                layout["metrics"]["return_m"] > base["metrics"]["return_m"],
            ),
            (
                "steep review cleared",
                base["tier"] == "steep_review" and layout["tier"] == "pass",
            ),
            (
                "nearer plowing",
                a["plow_change_m"] is not None and a["plow_change_m"] < 0,
            ),
            (
                "direct public road",
                a["direct_public_road"] is True and b["direct_public_road"] is not True,
            ),
        )
        if ok
    ]


@lru_cache(None)
def highways():
    fwd = e.Transformer.from_crs(4326, 32611, always_xy=True).transform
    with e.fiona.open(
        "zip://" + str(e.roadfile("32007")), include_fields=["MTFCC"]
    ) as roads:
        return sh.GeometryCollection(
            [
                transform(fwd, sh.geometry.shape(g.geometry))
                for g in roads
                if g.properties["MTFCC"] in ("S1100", "S1200")
            ]
        )


def direct_review(st, row):
    """Only a state route can establish road class here. Local TIGER lines lack jurisdiction."""
    import snowrecon_dd_west as dd

    p, fwd, _ = dd.frame(dict(row, state=st.upper()))
    if st == "ut":
        lines = read(W / "winter/udot")["geometry"]
        distance = min(p.distance(transform(fwd, sh.geometry.shape(g))) for g in lines)
        return dict(
            source="UDOT priority routes",
            distance_m=distance,
            direct_public_road=True if distance == 0 else "unknown",
        )
    distance = p.distance(highways())
    return dict(
        source="Elko TIGER S1100/S1200, public status unknown",
        distance_m=distance,
        direct_public_road="unknown",
    )


def publish():
    sites = {}
    ledger = {}
    e.W = W
    travel_data = read(W / "travel")["plots"]
    for (st, r), batch in zip(targets(), batches()):
        uid = r["snowrecon_id"]
        source = read(W / (uid + ".source"))
        assert source["layouts"] == [v["snowrecon_id"] for v in batch]
        inventory = read(W / (uid + ".lots"))
        for k, row in inventory["rows"].items():
            row.pop("shape", None)
            if k in r["lots"]:
                row["outcome"] = "published_seed"
            row.setdefault("outcome", "eligible")
            row.pop("max_z", None)
            if st != "mt":
                row.pop("same_owner")
        status = (
            "measured"
            if not source.get("reason")
            else (
                "no_lidar" if source["reason"] == "empty TNM index" else "pending_retry"
            )
        )
        rows = []
        logs = W / (uid + ".logs")
        for v in batch:
            key = v["snowrecon_id"]
            footprint = "+".join(sorted(k.split(":")[1] for k in v["lots"]))
            if footprint in ledger:
                raise ValueError("duplicate footprint")
            ledger[footprint] = dict(id=key, parent=uid, status=status)
            row = {k: x for k, x in v.items() if k != "geometry"}
            row.update(read(W / (key + ".pad")), status=status)
            row["getting_there_km"] = dict(
                zip(
                    ["strip", "public", "airline", "major", "town", "50k", "100k"],
                    [travel_data[key][i] / 10 for i in [1, 3, 7, 11, 13, 19, 21]],
                )
            )
            if status == "measured":
                row.update(read(W / (key + ".result")))
                row["access"] = evaluate_access(
                    read(W / (key + ".winter")), st, read(W / (uid + ".winter"))
                )
                row["access"].update(direct_review(st, v))
            else:
                row["access"] = dict(
                    reason=status,
                    nearest_published_plowed_m=None,
                    direct_public_road="unknown",
                )
            row["improvements"] = decision(row, rows[0] if rows else row)
            rows.append(row)
        outcome = (
            "no_eligible_neighbours"
            if len(rows) == 1
            else (
                "block_improvement"
                if any(v["improvements"] for v in rows)
                else "no_better_layout"
            )
        )
        if status == "pending_retry":
            outcome = status
        sites[uid] = dict(
            area=r["area"],
            published_tier=r["tier"],
            basis=inventory["rows"][r["lots"][0]]["basis"],
            parcel_source=(
                e.ob.co.DNRC
                if st == "mt"
                else a.source(st, r["lots"][0].split(":")[0])[0]
            ),
            inventory=inventory,
            layouts=rows,
            source=source,
            road_sources=read(logs) if logs.exists() else [],
            outcome=outcome,
            reason=(
                status
                if status != "measured"
                else "No longer return, cleared steep review or verified public/winter access gain."
            ),
            additional_lots=dict(
                owner_type="unknown",
                sale_status="unknown",
                deed_limits="unknown",
                exchange_limits="unknown",
                winter_service="unknown",
            ),
        )
    meter = read(W / "meter")
    meter.update(limit=2**31, end=e.guard())
    save(OUT, dict(date="2026-12-30", meter=meter, layout_claims=ledger, sites=sites))


def main():
    import snowrecon_dd_west as dd

    e.guard()
    W.mkdir(exist_ok=True, parents=True)
    if not (W / "UT.zip").exists():
        response = e.requests.get(dd.PAD_URLS["UT"], timeout=100)
        response.raise_for_status()
        (W / "UT.zip").write_bytes(response.content)
    with patch.object(e.west, "counties", e.west.counties), patch.object(
        e, "counties", e.counties
    ), patch.object(e, "query", e.query), patch.object(
        e, "SRC", e.SRC.copy()
    ), patch.object(
        e, "parcel", e.parcel
    ):
        prep()
    measure()
    winter()
    easements()
    travel()
    publish()


if __name__ == "__main__":
    main()
