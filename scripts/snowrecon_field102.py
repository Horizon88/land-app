"""Three-hop neighbourhoods, operating comparisons and private terrain."""

from snowrecon_terrain102 import load, s
from snowrecon_edge102 import P, W, a, c, edge, query, r, read, save, sh, transform, u
from snowrecon_park102 import D, US, d
from collections import Counter
import sys, numpy as np
from snowrecon_sweep100 import field, f, sp, native
import snowrecon_paths100 as paths
from unittest.mock import patch
import re, ctypes, subprocess

F = W / "field"


def init():
    s.D = D
    s.ROOT = W
    s.setup("field")


def rings():
    top = read(D / "blocks.json")[:20]
    save(F / "top", top)
    if not (F / "classified").exists():
        data = load()
        save(
            F / "classified",
            {
                x["corner"]: dict(
                    geometry=sh.geometry.mapping(
                        transform(edge.ll, data[x["corner"]]["p"])
                    )
                )
                for x in top
            },
        )
    c.rings()
    save(D / "neighbours.json", {x["corner"]: g["links"] for x, g in field.blocks()})
    restore()


def screen():
    r.LOG = D / "operating-requests.json"
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
    )
    ids = sorted(field.polygons())
    refs = {i for x in field.controls()[:2] for i in x["lots"]}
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
    url, *cols = r.idaho.SOURCE["MT"]
    moon = query(
        "Moonlight references",
        url + "/query",
        where="UPPER(Subdivision) LIKE '%MOONLIGHT BASIN%'",
        outFields=",".join(" ".join(cols).split()),
        returnGeometry="false",
    )
    assert not moon.get("exceededTransferLimit")
    pairs = [r.idaho.identity("MT", x["attributes"]) for x in moon["features"]]
    reference.update(pair for pair in pairs if all(pair))
    mt = a.state("MT")
    sh.prepare(mt)
    areas = [(name, p) for name, p in r.idaho.maps() if mt.intersects(p)]
    operating = set()
    counts = [
        dict(
            area="Moonlight subdivision",
            intersections=len(pairs),
            complete=sum(all(y) for y in pairs),
        )
    ]
    for name, p in areas:
        if not p.area:
            counts.append(dict(area=name, status="no operating polygon"))
            continue
        url, *cols = r.idaho.SOURCE["MT"]
        rows = r.spatial(
            "Operating comparison",
            url,
            ",".join(" ".join(cols).split()),
            transform(edge.ll, p).bounds,
        )
        if rows is None:
            counts.append(dict(area=name, status="unresolved"))
            continue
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
    blocked = set(refs)
    for checks in [
        read(US / "site91/field.json")["checks"],
        read(US / "corners97/land.json"),
        read(US / "sweep100/land.json"),
    ]:
        blocked.update(i for i, x in checks.items() if x["land"] == f.gate.EXCLUDED)
    details = {}
    for i, p in field.polygons().items():
        z = records[i]
        match = tuples[i] in reference or tuples[i] in operating
        exact = tuples[i][0] in operators
        inside = any(p.intersection(areas[j][1]).area > 0 for j in tree.query(p))
        sub = bool(
            re.search(
                "YELLOWSTONE CLUB|MOONLIGHT|BIG SKY RESORT|SKI RESORT|SKI VILLAGE|SKI CLUB",
                z["Subdivision"] or "",
                re.I,
            )
        )
        details[i] = dict(
            control_tuple=match,
            operating_name_hit=exact,
            inside=inside,
            subdivision_trigger=sub,
            built=z["PropType"] == "Improved Property"
            or (z["TotalBuildingValue"] or 0) > 0,
            high_value=(z["TotalValue"] or 0) >= 1000000
            or (z["TotalBuildingValue"] or 0) >= 500000,
            land=(
                f.gate.EXCLUDED
                if i in blocked or match or exact or inside or sub
                else "unresolved"
            ),
        )
    save(D / "land.json", details)


def restore():
    """Replay #668's neighbourhood ledger with fresh geometry only."""
    top = read(D / "blocks.json")[:20]
    save(F / "top", top)
    links = read(D / "neighbours.json")
    ids = sorted(set().union(*(v.keys() for v in links.values())))
    geo = {}
    for chunk in a.chunks(ids, 40):
        res = c.query(
            "Lot replay",
            where="PARCELID IN (" + ",".join(map(repr, chunk)) + ")",
            outFields="PARCELID",
        )
        geo.update(
            {
                v["properties"]["PARCELID"]: dict(geometry=v["geometry"])
                for v in res["features"]
            }
        )
    # Fetch all vertices in the same coordinate system, at the same precision.
    # Mixing the strip's 5070 output with DNRC 4326 can shift a shared line by a metre.
    for i in links:
        records = {j: geo[j] for j in links[i]}
        save(F / ("ring" + i), dict(records=records, links=links[i]))
    assert field.polygons().keys() == set(ids)


def permitted_footprint(p, public):
    """Measure against the original lot on each source. Never buffer across gaps."""
    raw = p
    details = {}
    for k, m in public.items():
        overlap = p.intersection(m)
        details[k] = dict(
            area_m2=overlap.area,
            depth_m=edge.ob.overlap(p, overlap)["max_depth_m"] if overlap.area else 0,
            width_m=a.m.width(overlap) if overlap.area else 0,
        )
        if not a.m.permitted({k: details[k]}):
            raw = edge.polygon(raw.difference(m))
    return raw, details


def layers():
    init()
    masks = {
        k: u.index(sh.from_wkb(np.load(P / (k + ".npy"), allow_pickle=True)))
        for k in ("pad", "tribal")
    }
    sma = W / "sma"
    info = query(
        "SMA agency",
        u.SMA + "/query",
        objectIds=",".join(map(str, read(sma / "ids"))),
        returnGeometry="false",
        outFields="OBJECTID,ADMIN_AGENCY_CODE",
    )
    features = {
        z["attributes"]["OBJECTID"]: sh.from_wkb(
            (sma / str(z["attributes"]["OBJECTID"])).read_bytes()
        )
        for z in info["features"]
    }
    assert set(features) == set(read(sma / "ids"))
    masks["sma"] = u.index(list(features.values()))
    forest = u.index(
        [
            features[z["attributes"]["OBJECTID"]]
            for z in info["features"]
            if z["attributes"]["ADMIN_AGENCY_CODE"] == "USFS"
        ]
    )
    folder = F / "MT.work"
    folder.mkdir(exist_ok=True)
    counties = f.n.county_shapes()
    geo = field.polygons()
    for block, g in field.blocks():
        area = sh.union_all([geo[i] for i in g["records"]]).envelope.buffer(10).envelope
        ll = transform(edge.ll, area).envelope.buffer(0.025)
        for code, (_, q) in counties.items():
            if not q.intersects(ll):
                continue
            name = f"tl_2025_{code}_roads.zip"
            if not (F / name).exists():
                if (f.n.w.CACHE / name).exists():
                    (F / name).symlink_to(f.n.w.CACHE / name)
                else:
                    body = r.get(
                        "Census roads",
                        "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name,
                        limit=40 * 2**20,
                    )
                    if body:
                        (F / name).write_bytes(body)
        if all((folder / (i + ".land")).exists() for i in g["records"]):
            continue
        state = r.spatial(
            "State", a.b.STATE, "OBJECTID", transform(edge.ll, area).bounds
        )
        assert state is not None
        public = {k: edge.clip(t, area) for k, t in masks.items()}
        public["state"] = sh.union_all([transform(edge.xy, p) for p, z in state])
        nf = edge.clip(forest, area.buffer(2000).envelope)
        for i in g["records"]:
            raw, details = permitted_footprint(geo[i], public)
            save(
                folder / (i + ".land"),
                dict(
                    private=raw.wkb_hex,
                    sources=details,
                    sma_forest_m=raw.distance(nf) if raw.area and nf.area else None,
                ),
            )
        print(block["rank"], flush=True)


def layouts():
    init()
    f.n.county_shapes()
    with patch.object(f.n.w, "CACHE", F):
        field.layouts()
    field.travel()


def terrain():
    init()
    lib = s.W / "upper.so"
    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-O3",
            "-shared",
            "-fPIC",
            "-isysroot",
            "/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk",
            "scripts/snowrecon_gate74.cpp",
            "-o",
            lib,
        ],
        check=True,
    )
    upper = ctypes.CDLL(str(lib)).upper74
    upper.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 3 + [ctypes.c_void_p]
    upper.restype = None
    rows = read(s.W / "layouts")
    prior = {
        **read(US / "corners97/layouts.json"),
        **read(US / "sweep100/layouts.json"),
    }
    excluded = f.gate.EXCLUDED
    for k, x in rows.items():
        x.pop("grid", None)
        x.pop("best", None)
        if k in prior:
            x["prior"] = sorted(
                set(x["prior"])
                | set(read(D / "citations.json")["lots"].get(x["lots"][0], []))
            )
            if "measurement" in prior[k] and x["land"] != excluded:
                x["reason"] = "previously measured or cited"
        if x["reason"] in (
            excluded,
            "disconnected after clip",
            "no private area",
            "pending public boundary",
            "previously measured or cited",
        ):
            continue
        p = max(
            sh.get_parts(
                sh.union_all(
                    [sh.from_wkb(a.land("MT", i)["private"]) for i in x["lots"]]
                )
            ),
            key=lambda z: z.area,
        )
        assert sp.source_hash(p) == x["source_sha256"]
        file = s.W / (k + ".trace")
        if not file.exists():
            save(file, paths.check(p, x["fit"]["floor_m"], upper))
        v = x["screen"] = read(file)
        if x["reason"] != "boundary review":
            x["reason"] = (
                x["fit"]["status"]
                if x["fit"]["status"] != "qualified"
                else (
                    "below S2-P threshold"
                    if not v["eligible_starts"]
                    else (
                        "no qualifying upper terrain"
                        if not v["s3_starts"]
                        else (
                            "pending road data"
                            if x["road_m"] is None
                            else (
                                "road beyond 1000 m"
                                if x["road_m"] > f.gate.us.CFG["road_limit_m"]
                                else "queued"
                            )
                        )
                    )
                )
            )
        print(k, x["reason"], v["max_drop_m"], v["s3_starts"], flush=True)
    queue = sorted(
        (k for k, x in rows.items() if x["reason"] == "queued"),
        key=lambda k: (
            -rows[k]["screen"]["best"]["rank_m"],
            rows[k]["road_m"],
            len(rows[k]["lots"]),
            k,
        ),
    )
    first = {}
    for k in queue:
        first.setdefault(rows[k]["block"], k)
    queue.sort(key=lambda k: k not in first.values())
    jobs = {}
    shapes = read(s.W / "shapes")
    for k in queue:
        x = rows[k]
        if len(jobs) >= 12:
            x["reason"] = "outside native limit"
            continue
        i = x["grid"] = edge.bid("MT", x["lots"])
        jobs[i] = f.n.row(i, sh.geometry.shape(shapes[k]))
    save(s.W / "jobs", jobs)
    save(s.W / "layouts", rows)
    print("native", len(jobs), Counter(x["reason"] for x in rows.values()), flush=True)


def measure():
    init()
    native.run()
    # A failed catalog call may be covered by a successful enclosing search.
    rows = read(F / "measured")
    jobs = read(F / "jobs")
    for x in rows.values():
        if "products" in x:
            continue
        k = x["grid"]
        crs, p, _ = f.gate.rt.project(jobs[k])
        for other in rows.values():
            if not other.get("products"):
                continue
            ref, q, _ = f.gate.rt.project(jobs[other["grid"]])
            if crs == ref and q.envelope.covers(p.envelope):
                save(F / (k + ".json"), other["products"])
                break
    if any("OSError" in x["reason"] for x in rows.values()) and not any(
        y["http"] in (401, 403) for y in r.log["requests"]
    ):
        native.run()


def handoff():
    out = {}
    for k, x in read(F / "measured").items():
        polys = {
            i: transform(edge.ll, sh.from_wkb(a.land("MT", i)["private"]))
            for i in x["lots"]
        }
        p = sh.union_all(list(polys.values()))
        cases = {}
        for key, url in [("historic", r.st.HIST), ("acquisitions", r.st.MLRS)]:
            rows = r.spatial(key, url, "PAT_NR,CSE_DISP", p.bounds)
            cases[key] = (
                [
                    dict(
                        area_m2=transform(edge.xy, g.intersection(p)).area,
                        status=z["CSE_DISP"],
                        patent=bool(z.get("PAT_NR")),
                    )
                    for g, z in rows
                    if g.intersection(p).area
                ]
                if rows is not None
                else "unresolved"
            )
        out[k] = dict(
            recorded_class=next(
                y["recorded_class"] for y in read(F / "top") if y["id"] == x["block"]
            ),
            cases=cases,
            easement=d.easement(polys),
            samples=r.sale(polys),
            availability="unresolved",
            winter_access="unresolved",
            deed_limits="unresolved",
            indirect_control=x["land"],
            travel_km=read(F / "travel")[k],
            result=x["reason"],
        )
        save(D / "handoff.json", out)


if __name__ == "__main__":
    init()
    for op in sys.argv[1:]:
        globals()[op]()
