"""Screen connected one-to-three-lot layouts using the frozen S2-P traces."""

import sys, json, re
from unittest.mock import patch
from pathlib import Path
from snowrecon_corners97 import (
    US,
    r,
    read,
    save,
    geometry,
    edge,
    f,
    b,
    transform,
    sh,
    D,
    W,
    paths,
    prior,
    query,
)
import snowrecon_search_gate2_private as sp

a = f.a
r.LOG = D / "field-requests.json"
r.log = (
    read(r.LOG)
    if r.LOG.exists()
    else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
)


def blocks():
    for x in read(W / "top"):
        file = W / ("ring" + x["corner"])
        if file.exists():
            yield x, read(file)


def polygons():
    return {i: geometry(v) for x, g in blocks() for i, v in g["records"].items()}


def tail_layers():
    global W
    old = W
    W = old / "tail"
    W.mkdir(exist_ok=True)
    r.LOG = D / "tail-requests.json"
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
    )
    layers(
        {i: p for i, p in source_polys(old).items() if i not in read(old / "MT.geo")}
    )


def source_polys(folder):
    return {
        i: geometry(v)
        for path in folder.glob("ring*")
        for i, v in read(path)["records"].items()
    }


def layers(selected=None):
    from requests import Response

    a.W = a.OUT = W
    (W / "MT.work").mkdir(exist_ok=True)

    def checked(url, params, **kw):
        response = Response()
        response._content = r.get("Public boundary", url, params, limit=48 * 2**20)
        if not response._content:
            raise OSError("boundary unavailable")
        response.status_code = 200
        return response

    def lookup(url, **params):
        d = r.data("Public inventory", url, dict(f="json", **params))
        if d is None:
            raise OSError("inventory unavailable")
        return d

    geo = {}
    inventory = {}
    for i, p in (selected or polygons()).items():
        private, pad = a.private("MT", p)
        geo[i] = dict(original=p.wkb_hex, private=private.wkb_hex)
        inventory[i] = dict(pad=pad)
    save(W / "MT.geo", geo)
    save(W / "MT-inventory.json", inventory)
    with patch.object(a.m, "query", lookup), patch.object(a.rb, "checked", checked):
        for i in geo:
            try:
                a.layer_check(("MT", i))
            except Exception as e:
                print(i, type(e).__name__, str(e)[:60], flush=True)
                if r.log["requests"][-1]["http"] in (401, 403) or isinstance(
                    e, RuntimeError
                ):
                    raise


def controls():
    return read(f.OUT / "field.json")["controls"]


def screen():
    r.LOG = D / "operating-requests.json"
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
    )
    ids = sorted(polygons())
    refs = {i for x in controls()[:2] for i in x["lots"]}
    fields = "PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,Subdivision,TotalValue,TotalBuildingValue"
    records = {}
    for chunk in a.chunks(sorted(set(ids) | refs), 45):
        d = r.data(
            "Rule 10 checks",
            a.URL["MT"] + "/query",
            dict(
                f="json",
                where="PARCELID IN (" + ",".join(map(repr, chunk)) + ")",
                outFields=fields,
                returnGeometry="false",
            ),
        )
        records.update(
            {x["attributes"]["PARCELID"]: x["attributes"] for x in d["features"]}
        )
    operators = r.idaho.old.operating()
    tuples = {i: r.idaho.identity("MT", z) for i, z in records.items()}
    reference = {tuples[i] for i in refs if all(tuples[i])}
    areas = list(r.idaho.maps())
    operating = set()
    counts = []
    for name, p in areas:
        if not p.area or not re.search(
            "Big Sky Resort|Moonlight Basin|Yellowstone Club|Bridger Bowl",
            name or "",
            re.I,
        ):
            continue
        url, *cols = r.idaho.SOURCE["MT"]
        rows = r.spatial(
            "Operating comparison",
            url,
            ",".join(" ".join(cols).split()),
            transform(edge.ll, p).bounds,
        )
        assert rows is not None
        pairs = [
            r.idaho.identity("MT", z)
            for g, z in rows
            if transform(edge.xy, g).intersection(p).area > 0
        ]
        operating.update(pair for pair in pairs if all(pair))
        counts.append(
            dict(
                area=name, intersections=len(pairs), complete=sum(all(y) for y in pairs)
            )
        )
    save(D / "operating.json", counts)
    tree = sh.STRtree([p for label, p in areas])
    details = {}
    for i, p in polygons().items():
        z = records[i]
        match = tuples[i] in reference or tuples[i] in operating
        exact = tuples[i][0] in operators
        inside = any(p.intersection(areas[j][1]).area > 0 for j in tree.query(p))
        sub = bool(
            re.search(
                "YELLOWSTONE CLUB|MOONLIGHT|BIG SKY RESORT|SKI RESORT",
                z["Subdivision"] or "",
                re.I,
            )
        )
        details[i] = dict(
            control_tuple=match,
            operating_name_hit=exact,
            inside=inside,
            subdivision_trigger=sub,
            built=z["PropType"] == "Improved Property",
            high_value=(z["TotalValue"] or 0) >= 1000000
            or (z["TotalBuildingValue"] or 0) >= 500000,
            land=(
                f.gate.EXCLUDED
                if i in refs or match or exact or inside
                else "unresolved"
            ),
        )
    save(D / "land.json", details)


def layouts():
    polygons0 = polygons()
    data = {}
    for folder in [W, W / "tail"]:
        for file in (folder / "MT.work").glob("*.land"):
            data[file.stem] = read(file)
    save(
        D / "boundary.json",
        {
            i: dict(
                sources=x["sources"],
                sma_forest_m=x["sma_forest_m"],
                previous=sorted(prior()[i]),
            )
            for i, x in data.items()
        },
    )
    private = {i: sh.from_wkb(x["private"]) for i, x in data.items()}
    land = read(D / "land.json")
    old = f.previous()
    for x in read(f.OUT / "field.json")["layouts"].values():
        if "measurement" in x:
            old[b.key(x["lots"])] = ["site91/field.json"]
    for x in read(US / "sweetgrass/close.json")["layouts"].values():
        old[b.key(x["lots"])] = ["sweetgrass/close.json"]
    lines = [(x, transform(edge.xy, line)) for x, line in paths()]
    index = sh.STRtree([g for x, g in lines])
    rows = {}
    shapes = {}
    links = {}
    for block, group in blocks():
        root = block["corner"]
        adj = links[root] = group["links"]
        graph = {
            i: {j for j, v in vs.items() if v["reason"] == "same group" and j in adj}
            for i, vs in adj.items()
        }
        roads = None
        for ids in f.gate.same_owner(graph, dict.fromkeys(graph, 1), [root]):
            if len(ids) > 3:
                continue
            key = b.key(ids)
            excluded = any(land[i]["land"] == f.gate.EXCLUDED for i in ids)
            x = rows[key] = dict(
                block=block["id"],
                lots=ids,
                land=f.gate.EXCLUDED if excluded else "unresolved",
                claim=False,
                promote=False,
                prior=old.get(key, []),
            )
            if not set(ids) <= set(private):
                x.update(
                    reason="pending public boundary",
                    missing=sorted(set(ids) - set(private)),
                )
                continue
            p = sh.union_all([private[i] for i in ids])
            if p.is_empty:
                x["reason"] = "no private area"
                continue
            parts = sorted(sh.get_parts(p), key=lambda z: -z.area)
            x["fragments_m2"] = [z.area for z in parts[1:]]
            p = parts[0]
            connected = all(p.intersection(private[i]).area > 0 for i in ids)
            ll = transform(edge.ll, p)
            shapes[key] = sh.geometry.mapping(ll)
            fit = x["fit"] = b.prev.fit(p)
            x["source_sha256"] = sp.source_hash(p)
            if roads is None:
                full = transform(edge.ll, sh.union_all([polygons0[i] for i in graph]))
                roads = f.n.roads(full, full.centroid.x)
            x["road_m"] = (
                transform(f.n.w.projector(full.centroid.x)[0], ll).distance(roads)
                if roads is not None
                else None
            )
            hits = []
            for ix in index.query(p, predicate="intersects"):
                v, line = lines[ix]
                if v["selection"] == "top 40":
                    continue
                outside = line.difference(p).length
                hits.append(
                    dict(
                        id=v["id"],
                        outside_m=outside,
                        drop_m=v["drop_m"],
                        upper_m=v["upper_m"],
                        high_m=v["high_m"],
                        above_m=(
                            v["high_m"] - fit["floor_m"]
                            if fit["floor_m"] is not None
                            else None
                        ),
                    )
                )
            hits.sort(key=lambda z: (z["outside_m"], -z["drop_m"]))
            x["traces"] = hits
            viable = [
                v
                for v in hits
                if v["outside_m"] == 0
                and v["upper_m"] >= 50
                and (v["above_m"] or 0) >= 150
            ]
            reason = "queued"
            if excluded:
                reason = f.gate.EXCLUDED
            elif x["prior"]:
                reason = "previously measured or cited"
            elif not connected:
                reason = "disconnected after clip"
            elif not all(a.m.permitted(data[i]["sources"]) for i in ids):
                reason = "boundary review"
            elif fit["status"] != "qualified":
                reason = fit["status"]
            elif not hits or hits[0]["outside_m"] > 0:
                reason = "no complete new S2-P trace"
            elif not viable:
                reason = "S3 below floor plus 150 m"
            elif x["road_m"] is None:
                reason = "pending road data"
            elif x["road_m"] > f.gate.us.CFG["road_limit_m"]:
                reason = "road beyond 1000 m"
            else:
                x["best"] = viable[0]
            x["reason"] = reason
    save(D / "neighbours.json", links)
    eligible = sorted(
        (i for i, x in rows.items() if x["reason"] == "queued"),
        key=lambda i: (
            -rows[i]["best"]["drop_m"],
            rows[i]["road_m"] if rows[i]["road_m"] is not None else 1e9,
            len(rows[i]["lots"]),
            i,
        ),
    )
    # First compare the best road-reaching layout of each block.
    leaders = {}
    for i in eligible:
        leaders.setdefault(rows[i]["block"], i)
    eligible.sort(key=lambda i: i not in leaders.values())
    jobs = {}
    for i in eligible:
        if len(jobs) >= 15:
            rows[i]["reason"] = "outside native limit"
            continue
        k = edge.bid("MT", rows[i]["lots"])
        rows[i]["grid"] = k
        jobs[k] = f.n.row(k, sh.geometry.shape(shapes[i]))
    save(W / "jobs", jobs)
    save(W / "shapes", shapes)
    save(W / "layouts", rows)
    from collections import Counter

    print(len(data), len(rows), Counter(x["reason"] for x in rows.values()), flush=True)


def travel():
    b.W = W
    b.travel()


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
