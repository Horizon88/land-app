"""Bitterroot and northern-border follow-up. Use the merged M1 module matching #584."""

import gzip
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import snowrecon_id74 as old
import snowrecon_park77 as park
import snowrecon_west79 as west
from snowrecon_id74 import m
from snowrecon_west79 import a, b, edge, gate, np, read, save, sh, transform

W = Path(os.environ["SNOW_NEIGHBOUR_WORK"])
DOC = west.DOC.parent / "bitterroot80"
r = b.r
r.W = b.W = a.W = west.W = b.n.WORK = b.rb.W = a.e.WORK = W
PIN = "0105f9648868dce15ed3caf315d675a05dd22e5d"
SHA = "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"


def pinned(ref, file):
    return subprocess.check_output(["git", "show", ref + ":" + file])


def base(file):
    return json.loads(pinned("6b099baf", "docs/snowrecon_us/id76/" + file + ".json"))


def inventory():
    initial = base("index")
    print(initial["screened"], initial["remaining"], len(initial["partial"]))
    queue = json.loads(pinned("235af032", "docs/snowrecon_us/id79/review.json"))["rows"]
    assert len(queue) == 519
    save(DOC / "excluded.json", sorted(queue))
    save(DOC / "initial.json", initial)


def controls():
    west.DOC = DOC
    west.controls()


def init():
    assert hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest() == SHA
    b.init()
    b.n.WORK = W
    b.n.LIMIT = 2**31
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    b.rb.disk()


def schedule():
    regions = {"ID": transform(edge.xy, m.counties()["Idaho"])}
    with patch.dict(west.SCOPE, MT=["Ravalli"]):
        regions["MT"] = west.counties("MT")["Ravalli"]
    nodes = []
    d = read(a.OUT / "MT.json")
    for i, j, k in d["nodes"]:
        if d["fits"][k]["floor_m"] is not None:
            nodes.append((i * 2000, j * 2000, "MT", k))
    fits = []
    for x, y, n, rsq, f, _ in read(m.OUT / "nodes.json")["nodes"]:
        if n >= 6 and rsq >= 0.4 and f is not None:
            nodes.append((x, y, "ID", len(fits)))
            fits.append({"n": n, "r2": rsq, "floor_m": f})
    save(W / "IDfits", fits)
    save(W / "nodes", nodes)
    for st, g in regions.items():
        save(W / (st + ".region"), {"region": g.wkb_hex})
    region = sh.union_all(list(regions.values()))
    jobs = {}
    for i in range(
        math.floor(region.bounds[0] / 12000), math.ceil(region.bounds[2] / 12000)
    ):
        for j in range(
            math.floor(region.bounds[1] / 12000), math.ceil(region.bounds[3] / 12000)
        ):
            box = sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000)
            if box.intersects(region):
                jobs[f"{i}_{j}"] = list(
                    edge.terrain_files(transform(edge.ll, box.buffer(3000).envelope))
                )
    save(W / "schedule", jobs)
    print(
        len(jobs),
        Counter(t for ts in jobs.values() for t in ts if not r.source(t).exists()),
    )
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            "-shared",
            "-fPIC",
            "scripts/snowrecon_gate74.cpp",
            "-o",
            str(W / "scan.so"),
        ],
        check=True,
    )


def setup():
    with patch.dict(a.STATES, clear=True, MT="30"):
        r.setup()
    r.regions["ID"] = sh.from_wkb(read(W / "ID.region")["region"])
    r.fits["ID"] = read(W / "IDfits")
    sh.prepare(r.regions["ID"])


def scan():
    from concurrent.futures import ProcessPoolExecutor

    jobs = [
        (k, v)
        for k, v in read(W / "schedule").items()
        if all(r.source(t).exists() for t in v)
    ]
    assert len(jobs) == len(read(W / "schedule"))
    print(len(jobs), flush=True)
    with ProcessPoolExecutor(4, initializer=setup) as ex:
        list(ex.map(r.scan, jobs))


def acquire(batch):
    import requests

    root = W / batch
    root.mkdir(exist_ok=True)
    b.rb.W = b.n.WORK = root
    if not (root / "bytes").exists():
        (root / "bytes").write_text("0")
    for k in {
        "east": "n46w116 n47w116",
        "west": "n46w117 n47w117 n45w116 n45w117",
        "border": "n50w117 n50w118 n50w116 n49w118",
    }[batch].split():
        dest = r.source(k)
        if dest.exists():
            continue
        url = edge.mt.AWS + k + "/" + dest.name
        free = b.rb.disk()
        h = requests.head(url, timeout=60)
        h.raise_for_status()
        size = int(h.headers["Content-Length"])
        assert (
            free - size >= 5 * 2**30
            and int((root / "bytes").read_text()) + size <= 2**31
        )
        tmp = dest.with_suffix(".part")
        tmp.touch()

        def piece(start, k=k, size=size, url=url, tmp=tmp, h=h):
            done = root / f"{k}.{start}"
            if done.exists():
                return
            end = min(start + 8 * 2**20, size)
            assert b.rb.disk() >= 5 * 2**30 + 8 * 2**20
            b.n.locked_reserve(end - start)
            with requests.get(
                url,
                headers={
                    "Range": f"bytes={start}-{end - 1}",
                    "If-Match": h.headers["ETag"],
                },
                timeout=100,
                stream=True,
            ) as res:
                assert (
                    res.status_code == 206
                    and res.headers["Content-Range"]
                    == f"bytes {start}-{end - 1}/{size}"
                )
                with tmp.open("r+b") as f:
                    f.seek(start)
                    for chunk in res.iter_content(65536):
                        f.write(chunk)
                    assert f.tell() == end
            done.touch()

        with ThreadPoolExecutor(6) as ex:
            list(ex.map(piece, range(0, size, 8 * 2**20)))
        tmp.replace(dest)
        save(
            root / (k + ".json"), {"url": url, "etag": h.headers["ETag"], "size": size}
        )
        print(k, size, flush=True)


mt_surfaces = a.surfaces


@lru_cache(None)
def surfaces(st):
    if st == "MT":
        return park.bitterroot(), mt_surfaces(st)[1]
    file = edge.mt.CACHE / "payette/PADUS4_0_State_ID_GDB.zip"
    meta, _, g, c = edge.pyogrio.raw.read(
        f"/vsizip/{file}/PADUS4_0_StateID.gdb",
        layer="PADUS4_0Fee_State_ID",
        columns=["Own_Type", "Mang_Name", "Unit_Nm"],
    )
    f = dict(zip(meta["fields"], c))
    nf = (f["Mang_Name"] == "USFS") & np.isin(
        f["Unit_Nm"],
        [
            "Bitterroot National Forest",
            "Nezperce National Forest",
            "Clearwater National Forest",
        ],
    )
    return tuple(
        sh.STRtree(sh.get_parts(sh.from_wkb(g[mask])))
        for mask in [nf, f["Own_Type"] != "PVT"]
    )


def lines():
    pts = list(park.points().values())
    prior = read(park.OUT / "corridors.json")
    for st in ("MT", "ID"):
        nf, pub = surfaces(st)
        data = {}
        selected = {}
        for path in sorted((W / "windows").iterdir()):
            for v in read(path)["paths"]:
                if v["state"] != st:
                    continue
                k = v["id"]
                x, y = map(int, path.name.split("_"))
                idx = np.asarray(v.pop("line"))
                p = sh.LineString(
                    np.column_stack(
                        (
                            x * 12000 - 2995 + 10 * (idx % 1800),
                            y * 12000 + 14995 - 10 * (idx // 1800),
                        )
                    )
                )
                v.update(gate.shortlist(v["drop_m"], r.CAL["corridor"]["calibration"]))
                bottom = sh.Point(p.coords[-1])
                v.update(
                    bottom=list(bottom.coords[0]),
                    length_m=p.length,
                    edge_cells=int(
                        min(
                            (idx % 1800).min(),
                            (idx // 1800).min(),
                            1799 - (idx % 1800).max(),
                            1799 - (idx // 1800).max(),
                        )
                    ),
                )
                data[k] = v
                if st == "MT" and min(q.distance(bottom) for q in pts) <= 10000:
                    v.update(reason="#579" if k in prior else "inside GNIS circle")
                    continue
                v["outside_m"] = p.difference(a.clip(pub, p)).length
                if v["outside_m"] == 0:
                    v.update(reason="PAD public")
                    continue
                v["gap_m"] = p.distance(nf.geometries[nf.nearest(p)])
                v.update(reason="parcel lookup")
                selected[k] = list(p.coords)
        print(
            st,
            len(data),
            Counter(v["reason"] for v in data.values()),
            Counter(int(data[k]["gap_m"] // 1000) for k in selected).most_common(8),
            flush=True,
        )
        save(W / (st + ".lines"), selected)
        save(W / (st + ".rows"), data)


def replay_border():
    state = transform(edge.xy, sh.union_all(list(m.counties().values())))
    sh.prepare(state)
    last = base("index")["partial"]
    initial = {(d["x"], d["y"]): d for d in base("batch4")["windows"]}
    stats = []
    with (
        patch.object(old, "tile", r.source),
        patch.object(old, "study", lambda: state),
        patch.object(old, "OUT", DOC),
        patch.object(m.u, "disk_sample", b.rb.disk),
    ):
        for v in last:
            box = initial[v["x"], v["y"]]
            z, t = old.window(box)
            mask = a.b.a.geometry_mask([state], z.shape, t, invert=True)
            missing = ~np.isfinite(z)
            core = np.s_[200:-200, 200:-200]
            old.scan(box)
            old.reduce_paths(box)
            d = read(old.pathfile(box).with_suffix(".max"))
            stats.append(
                dict(
                    **v,
                    tiles=box["tiles"],
                    new_missing=int(missing.sum()),
                    inside_id_missing=int((missing & mask).sum()),
                    core_id_cells=int(mask[core].sum()),
                    core_id_missing=int((missing & mask)[core].sum()),
                    origins=d["count"],
                    bottoms=len(d["maxima"]),
                    status="partial" if missing.any() else "complete",
                )
            )
            print(stats[-1], flush=True)
    save(DOC / "border.json", stats)


def retry():
    import requests

    result = {}
    paths = json.loads(pinned("6b099baf", "docs/snowrecon_us/id76/terrain.geojson"))[
        "features"
    ]
    for c in ["Blaine", "Valley"]:
        dest = W / (c + ".retry")
        if not dest.exists():
            url = m.source(c)[0]
            lines = [
                f["geometry"]["coordinates"]
                for f in paths
                if f["properties"]["county"] == c
            ]
            d = {"url": url, "paths": len(lines), "attempts": 1}
            try:
                b.rb.disk()
                with requests.post(
                    url + "/query",
                    data={
                        "f": "json",
                        "geometry": json.dumps({"paths": lines}),
                        "geometryType": "esriGeometryPolyline",
                        "inSR": 4326,
                        "spatialRel": "esriSpatialRelIntersects",
                        "returnIdsOnly": "true",
                        "where": "1=1",
                    },
                    timeout=60,
                ) as res:
                    b.n.locked_reserve(len(res.content))
                    res.raise_for_status()
                    ids = res.json()["objectIds"]
                    d.update(
                        status="returned",
                        count=len(ids or []),
                        followup="parcel review pending" if ids else "no intersection",
                    )
            except (OSError, ValueError, KeyError) as e:
                d.update(status="pending_retry", error=type(e).__name__)
            save(dest, d)
        result[c] = read(dest)
    save(DOC / "retry.json", result)


def configure():
    a.URL["ID"] = m.source("Idaho")[0]
    (W / "ID.work").mkdir(exist_ok=True)


original = a.getlots


def lots(st, ids):
    if st == "MT":
        yield from original(st, ids)
        return
    data = a.post(
        st,
        f="geojson",
        objectIds=",".join(map(str, ids)),
        outFields="OBJECTID,Parcel_ID,PS_PAR_15,PID,ML_OWNR_NM,NotforPublic,SMA",
        outSR=4326,
        geometryPrecision=9,
    )
    assert len(data["features"]) == len(ids)
    for f in data["features"]:
        v = f["properties"]
        withheld = str(v["NotforPublic"]).lower() in {"1", "true", "y", "yes"}
        token = edge.ob.normalize(v["ML_OWNR_NM"] or "")
        public = bool(m.adapter.PUBLIC.search(token))
        yield (
            str(v["OBJECTID"]),
            ("" if withheld else str(v["Parcel_ID"] or v["PS_PAR_15"] or "").strip()),
            "county",
            ((token,) if token and not withheld else ()),
            public,
            f["geometry"],
        )


def parcels():
    configure()
    from snowrecon_dd_mt import classify

    for st in ("MT", "ID"):
        lines = read(W / (st + ".lines"))
        folder = W / (st + ".queries")
        folder.mkdir(exist_ok=True)
        tasks = []
        for box in sorted({k.split(".")[0] for k in lines}):
            for j, batch in enumerate(
                a.chunks(sorted(k for k in lines if k.startswith(box + ".")), 15)
            ):
                tasks.append((folder / (box + "." + str(j)), batch))

        def query(task, st=st, lines=lines):
            path, batch = task
            if path.exists():
                return
            try:
                d = a.post(
                    st,
                    geometry=json.dumps(
                        {
                            "paths": [lines[k] for k in batch],
                            "spatialReference": {"wkid": 5070},
                        },
                        separators=(",", ":"),
                    ),
                    geometryType="esriGeometryPolyline",
                    inSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                    returnIdsOnly="true",
                )
                assert not d.get("exceededTransferLimit")
                save(path, {"ids": sorted(d["objectIds"] or []), "keys": batch})
            except (ValueError, OSError, KeyError) as e:
                save(path, {"error": type(e).__name__, "keys": batch, "ids": []})

        with ThreadPoolExecutor(4) as ex:
            list(ex.map(query, tasks))
        ids = sorted({i for path, _ in tasks for i in read(path)["ids"]})
        print(
            st,
            len(lines),
            len(ids),
            Counter(read(p).get("error") for p, _ in tasks),
            flush=True,
        )
        cache = W / (st + ".lots")
        cache.mkdir(exist_ok=True)

        def get(batch, st=st, cache=cache):
            for i, pid, kind, token, pub, g in lots(st, batch):
                ok = edge.valid_id(pid) and pid != "99999999999999999"
                reason = (
                    "no verified parcel key"
                    if not ok
                    else "public or non-private"
                    if pub
                    or st == "MT"
                    and kind not in ("Vacant Land", "Improved Property")
                    else "identity unknown"
                    if not token
                    else "candidate"
                )
                save(
                    cache / i,
                    {
                        "pid": pid if ok else None,
                        "reason": reason,
                        "recorded_class": classify(token[0]) if token else "unknown",
                        "geom": g,
                    },
                )

        with ThreadPoolExecutor(3) as ex:
            list(
                ex.map(
                    get, a.chunks([i for i in ids if not (cache / str(i)).exists()], 60)
                )
            )


def assess():
    prior = park.prev.scope()
    held = {v["pid"] for v in read(park.DOC / "report.json")["ledger"].values()}
    for st in ("MT", "ID"):
        nf, _pub = surfaces(st)
        rows = read(W / (st + ".rows"))
        lines = read(W / (st + ".lines"))
        shapes = {}
        records = {}
        ranked = {}
        for path in (W / (st + ".lots")).iterdir():
            v = records[path.name] = read(path)
            g = v.pop("geom")
            if not g:
                v.update(reason="no geometry")
                continue
            p = shapes[path.name] = edge.polygon(
                transform(edge.xy, sh.geometry.shape(g))
            )
            v.update(area_m2=p.area, forest_m=p.distance(nf.geometries[nf.nearest(p)]))
            if v["reason"] != "candidate":
                continue
            cites = [k for k, ids in prior.items() if v["pid"] in ids]
            if v["pid"] in held:
                cites.append("#579")
            if cites:
                v.update(reason="earlier ledger", citations=cites)
            elif v["forest_m"] > 5:
                v.update(reason="forest gap")
        for path in sorted((W / (st + ".queries")).iterdir()):
            d = read(path)
            for key in d["keys"]:
                v = rows[key]
                if "error" in d:
                    v.update(reason="pending_retry", error=d["error"])
                    continue
                p = sh.LineString(lines[key])
                hits = {}
                for oid in d["ids"]:
                    i = str(oid)
                    if i not in shapes or not shapes[i].intersects(p):
                        continue
                    hit = p.intersection(shapes[i])
                    rec = records[i]
                    hits[i] = {
                        "length_m": hit.length,
                        "bottom": shapes[i].covers(sh.Point(p.coords[-1])),
                        "reason": rec["reason"],
                    }
                    if rec["reason"] == "candidate" and hit.length > 0:
                        ranked[i] = max(ranked.get(i, (0, "")), (v["rank_m"], key))
                v.update(
                    reason="parcel checked" if hits else "no parcel intersection",
                    hits=hits,
                )
        print(
            st, Counter(v["reason"] for v in records.values()), len(ranked), flush=True
        )
        order = sorted(ranked, key=ranked.get, reverse=True)
        save(
            W / (st + ".audit"), {"records": records, "order": ranked, "ranked": order}
        )
        save(W / (st + ".all"), {i: {"original": shapes[i].wkb_hex} for i in order})
        save(W / (st + ".done"), rows)


states = {"MT": "30", "ID": "16"}


def focused():
    from contextlib import ExitStack

    configure()
    stack = ExitStack()
    for ctx in (
        patch.dict(a.STATES, states, clear=True),
        patch.dict(west.SCOPE, states, clear=True),
        patch.object(a, "getlots", lots),
        patch.object(b, "forest", lambda st: surfaces(st)[0]),
        patch.object(a, "surfaces", surfaces),
    ):
        stack.enter_context(ctx)
    return stack


def presort():
    with focused():
        save(W / "citations", {})
        for st in states:
            save(W / (st + ".ranked"), read(W / (st + ".audit"))["ranked"])
        west.presort()
        for st in states:
            ranked = read(W / (st + ".ranked"))
            fit = read(W / (st + ".presort"))
            g = read(W / (st + ".all"))
            roots = [
                i
                for i in ranked
                if fit[i]["status"] in ("qualified", "floor_near_miss")
            ]
            print(st, len(roots), flush=True)
            save(W / (st + ".roots"), roots)
            save(W / (st + ".geo"), {i: g[i] for i in roots})


def idl():
    from collections import defaultdict

    clusters = defaultdict(dict)
    for i, v in read(W / "ID.geo").items():
        p = sh.from_wkb(v["original"])
        clusters[(int(p.centroid.x // 15000), int(p.centroid.y // 15000))][i] = p

    def one(task):
        key, group = task
        dest = W / ("idl-{}-{}".format(*key))
        if dest.exists() and set(read(dest)) == set(group):
            return
        bounds = transform(edge.ll, sh.union_all(list(group.values())).envelope)
        area, forest = m.boundary(m.u.IDL, "MGMT_AGNCY", bounds)
        out = {}
        for i, p in group.items():
            cut = p.intersection(area)
            out[i] = {
                "check": {
                    "area_m2": cut.area,
                    "depth_m": edge.ob.overlap(p, cut)["max_depth_m"]
                    if cut.area
                    else 0,
                    "width_m": a.m.width(cut) if cut.area else 0,
                },
                "cut": cut.wkb_hex,
                "forest": sh.clip_by_rect(forest, *p.buffer(20).bounds).wkb_hex,
            }
        save(dest, out)
        print(key, len(out), (W / "bytes").read_text(), flush=True)

    with patch.object(m.u, "disk_sample", b.rb.disk), ThreadPoolExecutor(3) as ex:
        list(ex.map(one, clusters.items()))


def merge_layers():
    for path in W.glob("idl-*"):
        for i, v in read(path).items():
            dest = W / "ID.work" / (i + ".land")
            if not dest.exists():
                continue
            d = read(dest)
            if "idl" in d["sources"]:
                continue
            p = sh.from_wkb(d["private"]).difference(sh.from_wkb(v["cut"]))
            d["sources"]["idl"] = v["check"]
            idl_forest = sh.from_wkb(v["forest"])
            sma = sh.from_wkb(d["forest"])
            d["private"] = p.wkb_hex
            d["sma_forest_m"] = (
                p.distance(sma) if not p.is_empty and not sma.is_empty else None
            )
            d["idl_forest_m"] = (
                p.distance(idl_forest)
                if not p.is_empty and not idl_forest.is_empty
                else None
            )
            save(dest, d)


def ak():
    raw = pinned("5675ee29", "data/nv78/kenai.json.gz")
    data = json.loads(gzip.decompress(raw))
    assert data["sha256"] == SHA
    rows = {
        k: v
        for k, v in data["inventory"].items()
        if gate.floor_status(v) == "qualified"
    }
    assert len(rows) == 1281
    save(
        DOC / "kenai.json",
        {
            "source": "#584 @5675ee29 data/nv78/kenai.json.gz",
            "catalog": data["source"],
            "sha256": hashlib.sha256(raw).hexdigest(),
            "rows": rows,
        },
    )


def archive():
    jobs = read(W / "schedule")
    stats = {
        k: dict(
            tiles=v,
            **{i: t for i, t in read(W / "windows" / k).items() if i != "paths"},
        )
        for k, v in jobs.items()
    }
    assert all(v["cells"] == 1440000 for v in stats.values())
    save(DOC / "windows.json", stats)
    for st in states:
        d = read(W / (st + ".done"))
        with gzip.GzipFile(str(DOC / (st + ".json.gz")), "wb", mtime=0) as f:
            f.write(json.dumps(d, separators=(",", ":")).encode())
        print(
            st,
            Counter(v["reason"] for v in d.values()),
            sum(
                any(h["reason"] == "candidate" for h in v.get("hits", {}).values())
                for v in d.values()
            ),
        )
    save(
        DOC / "citations.json",
        {
            "scope": park.prev.scope(),
            "gnis": read(park.DOC / "report.json")["private"],
            "prior": "park77/report.json and ravalli75/report.json",
        },
    )


def select():
    layouts = read(W / "layouts")
    shapes = read(W / "shapes")
    rank = {}
    blocked = set(read(DOC / "excluded.json"))
    cited = {"+".join(sorted(v)) for v in park.prev.scope().values()}
    for st in states:
        data = read(W / (st + ".audit"))
        for k, v in layouts.items():
            if v["state"] != st:
                continue
            key = "+".join(v["lots"])
            assert key not in blocked and key not in cited
            if v["reason"] not in ("queued", "reserve"):
                continue
            v["reason"] = "reserve"
            if v["fit"]["status"] != "qualified":
                continue
            label = v["grid"]
            v["s2_rank_m"] = max(
                data["order"][i][0] for i in v["objects"] if i in data["order"]
            )
            rank[label] = max(
                rank.get(label, (False, False, 0)),
                (st == "MT", len(v["lots"]) > 1, v["s2_rank_m"]),
            )
    jobs = {}
    for label in sorted(rank, key=rank.get, reverse=True)[:10]:
        keys = [
            k
            for k, v in layouts.items()
            if v["grid"] == label and v["reason"] == "reserve"
        ]
        for k in keys:
            layouts[k]["reason"] = "queued"
        p = sh.union_all([sh.geometry.shape(shapes[k]) for k in keys])
        jobs[label] = b.n.row(label, p)
        print(label, keys, rank[label], flush=True)
    save(W / "layouts", layouts)
    save(W / "jobs", jobs)
    west.metadata()


def native():
    import snowrecon_ravalli75 as v

    v.W = a.e.WORK = W
    v.acquire()


def screen():
    import csv
    import io
    import re

    import snowrecon_mt59_screen as cad
    import snowrecon_us72 as cats
    from snowrecon_dd_mt import classify

    configure()
    ref = cats.operating()
    maps = W / "maps"
    maps.mkdir(exist_ok=True)
    geo = {
        i: transform(edge.ll, sh.from_wkb(v["original"]))
        for st in states
        for i, v in {**read(W / (st + ".all")), **read(W / (st + ".geo"))}.items()
    }
    with patch.object(m, "W", maps):
        if not (maps / "shapes").exists():
            m.footprints()
        gaps = m.operating(geo)
    lookup = {}
    meta = {}
    for st in states:
        url = cats.ut.IRS.replace("_ut.", "_" + st.lower() + ".")
        b.rb.disk()
        response = b.rb.checked(url, timeout=60)
        response.raise_for_status()
        csv_rows = list(csv.DictReader(io.StringIO(response.content.decode("latin1"))))
        meta[st] = {
            "url": url,
            "rows": len(csv_rows),
            "sha256": hashlib.sha256(response.content).hexdigest(),
        }
        for row in csv_rows:
            for key in [cad.normalize(row["NAME"]), cats.postal(row)]:
                if key:
                    lookup.setdefault(key, set()).add(cats.category(row, ref))
    results = {}
    for st in states:
        ids = sorted(set(read(W / (st + ".all"))) | set(read(W / (st + ".geo"))))
        fields = (
            "OBJECTID,"
            + cad.fields
            + ",Subdivision,TotalValue,TotalBuildingValue,PropType"
            if st == "MT"
            else "OBJECTID,ML_OWNR_NM,PS_MAIL_A1,PS_MAIL_A2,PS_MAIL_CT,PS_MAIL_ST,PS_MAIL_ZP,PS_TOT_VAL,PS_IMP_VAL,PS_LEGAL_1"
        )
        for group in a.chunks(ids, 60):
            features = a.post(
                st, objectIds=",".join(group), outFields=fields, returnGeometry="false"
            )["features"]
            assert len(features) == len(group)
            for f in features:
                v = f["attributes"]
                i = str(v["OBJECTID"])
                if st == "MT":
                    who, addr = cad.identity(v)
                    if addr:
                        addr = (addr[0], *addr[1].split(), addr[2], addr[3])
                    value = v["TotalValue"]
                    improved = (v["TotalBuildingValue"] or 0) > 0 or v[
                        "PropType"
                    ] == "Improved Property"
                    desc = v["Subdivision"]
                else:
                    who = cad.normalize(v["ML_OWNR_NM"] or "")

                    def joined(fields, v=v):
                        return " ".join(str(v[k] or "") for k in fields).strip()

                    addr = cats.ut.tuple_key(
                        joined(["PS_MAIL_A1", "PS_MAIL_A2"]),
                        joined(["PS_MAIL_CT", "PS_MAIL_ST"]),
                        v["PS_MAIL_ZP"],
                    )
                    value = v["PS_TOT_VAL"]
                    improved = (
                        float(v["PS_IMP_VAL"]) > 0
                        if v["PS_IMP_VAL"] is not None
                        else None
                    )
                    desc = v["PS_LEGAL_1"]
                hits = sorted(lookup.get(who, set()) | lookup.get(addr, set()))
                flag = bool(
                    re.search(
                        r"\b(ski|resort|club|chalets?)\b", desc or "", re.IGNORECASE
                    )
                )
                g = gaps[i]
                results[i] = {
                    "recorded_class": classify(
                        v["OwnerName" if st == "MT" else "ML_OWNR_NM"] or ""
                    ),
                    "improved": improved,
                    "high_value": float(value) >= 1000000
                    if value is not None
                    else None,
                    "subdivision": bool(desc) if st == "MT" else None,
                    "description_flag": flag,
                    "operating_name": who in ref,
                    "irs_categories": hits,
                    "tuple_available": bool(addr),
                    "map": g,
                    "land": gate.land_status(
                        inside=g.get("overlap_m2", 0) > 0,
                        near=g["trigger"] or flag or who in ref,
                        irs_category="ski_or_club" if "ski_or_club" in hits else None,
                    ),
                }
    save(W / "screen", {"lots": results, "irs": meta, "maps": read(maps / "pins")})
    print(Counter(v["land"] for v in results.values()))


def measure():
    import snowrecon_ravalli75 as v

    v.W = W
    a.e.setup()

    def queued(path):
        d = read(path)
        if path == W / "layouts":
            return {k: t for k, t in d.items() if t["reason"] == "queued"}
        if path == W / "jobs":
            return {k: t for k, t in d.items() if (W / k / "block.info").exists()}
        return d

    def valid_project(fn, g):
        p = transform(fn, g)
        return p if p.is_valid else sh.make_valid(p)

    with (
        focused(),
        patch.object(v, "read", queued),
        patch.object(a, "transform", valid_project),
    ):
        v.measure()
        if len(queued(W / "jobs")) == 10:
            west.evidence()


def dispatch():
    DOC.mkdir(exist_ok=True)
    assert hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest() == SHA
    if sys.argv[1] == "controls":
        controls()
        return
    init()
    if sys.argv[1] in {"east", "west", "border"}:
        acquire(sys.argv[1])
    elif sys.argv[1] == "native":
        import snowrecon_ravalli75 as v

        jobs = read(W / "jobs")

        def subset(path):
            if path == W / "jobs":
                return dict(list(jobs.items())[int(sys.argv[2]) :: 2])
            return read(path)

        with patch.object(v, "read", subset):
            native()
    else:
        choices = {
            f.__name__: f
            for f in (
                inventory,
                schedule,
                scan,
                lines,
                parcels,
                assess,
                presort,
                rings,
                idl,
                merge_layers,
                plans,
                select,
                screen,
                measure,
                verify,
                retry,
                blaine,
                archive,
                ak,
                replay_border,
                publish,
            )
        }
        choices[sys.argv[1]]()


def blaine():
    paths = json.loads(pinned("6b099baf", "docs/snowrecon_us/id76/terrain.geojson"))[
        "features"
    ]
    (f,) = [f for f in paths if f["properties"]["status"] == "pending_retry"]
    p = transform(edge.xy, sh.geometry.shape(f["geometry"]))
    d = read(DOC / "retry.json")
    row = d["Blaine"]
    if row["status"] != "returned":
        return
    with patch.object(m.u, "disk_sample", b.rb.disk):
        try:
            res = m.post(
                row["url"],
                f="geojson",
                geometry=json.dumps({"paths": [f["geometry"]["coordinates"]]}),
                geometryType="esriGeometryPolyline",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                outFields=m.adapter.fields("Blaine"),
                outSR=4326,
            )
        except (OSError, ValueError) as e:
            row.update(followup="pending_retry", failure=type(e).__name__)
        else:
            hits = []
            for feature in res["features"]:
                rec, _ = m.adapter.sanitize("Blaine", feature)
                poly = transform(
                    edge.xy, sh.make_valid(sh.geometry.shape(feature["geometry"]))
                )
                hits.append(
                    {"public": rec["public"], "length_m": p.intersection(poly).length}
                )
            row.update(
                followup="private review pending"
                if any(not v["public"] for v in hits)
                else "no private parcel verified",
                intersections=hits,
            )
    d["Valley"]["followup"] = "all prior lines covered by PAD-US"
    save(DOC / "retry.json", d)


def verify():
    import snowrecon_easement_labels as ce

    configure()
    report = {}
    for k, v in read(W / "layouts").items():
        if (
            v["reason"] != "queued"
            or read(W / (k + ".final"))["reason"] != "discretion"
        ):
            continue
        st = v["state"]
        p = sh.union_all(
            [sh.from_wkb(read(W / (st + ".geo"))[i]["original"]) for i in v["objects"]]
        )
        q = transform(edge.ll, p)
        d = report[k] = {
            "PAD-US": ce.pinned_pad(st, q),
            "label": "not_verifiable",
            "terms": "unknown",
        }
        b.rb.disk()
        try:
            res = b.rb.checked(
                ce.ce.NCED + "/query",
                params={
                    "f": "geojson",
                    "geometry": ",".join(map(str, q.bounds)),
                    "geometryType": "esriGeometryEnvelope",
                    "inSR": 4326,
                    "outSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects",
                    "where": "1=1",
                    "outFields": "unique_id",
                },
                timeout=60,
            )
            res.raise_for_status()
            body = res.json()
            assert not body.get("exceededTransferLimit")
            area = p.intersection(
                sh.union_all(
                    [
                        transform(
                            edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"]))
                        )
                        for f in body["features"]
                    ]
                )
            ).area
            d["NCED"] = {
                "url": ce.ce.NCED,
                "overlap_m2": area,
                "pct": 100 * area / p.area,
            }
        except (OSError, KeyError, ValueError) as e:
            d["NCED"] = {"url": ce.ce.NCED, "error": type(e).__name__}
        rows = a.post(
            st,
            geometry=",".join(map(str, transform(edge.ll, p.buffer(6)).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )
        data = list(lots(st, rows["objectIds"]))
        root = next(t for i, _, _, t, _, _ in data if i in v["objects"])
        nearby = []
        for i, pid, _, token, pub, g in data:
            if i in v["objects"]:
                continue
            lot = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
            gap = p.distance(lot)
            if gap <= 5:
                nearby.append(
                    {
                        "pid": pid if edge.valid_id(pid) else None,
                        "same": bool(root and token == root),
                        "public": pub,
                        "gap_m": gap,
                        "shared_m": p.boundary.intersection(lot.boundary).length,
                        "area_m2": p.intersection(lot).area,
                    }
                )
        d["within_5m"] = nearby
    save(DOC / "verify.json", report)


def rings():
    with focused():
        west.rings()
        west.land()


def plans():
    with focused():
        west.plan()
        west.travel()


def publish():
    configure()
    layouts = read(W / "layouts")
    ledger = read(W / "ledger")
    travel = read(W / "travel")
    checks = read(W / "screen")
    flags = checks.pop("lots")
    # A 25 m line buffer by itself cannot establish resort containment.
    # Check the underlying operating features and keep exact source IDs.
    triggers = {i for i, v in flags.items() if v["map"]["trigger"]}
    polygons = [
        sh.from_wkb(v["g"]) for v in read(W / "maps/shapes") if v["kind"] == "ski_areas"
    ]
    runs = {}
    with (Path.home() / ".cache/snowrecon/honshu-retry/runs.geojson").open("rb") as src:
        for line in src:
            if not line.startswith(b'{"geometry"') or b'"nordic"' not in line:
                continue
            feature = json.loads(line.strip().rstrip(b","))
            attrs = feature["properties"]
            if (
                attrs["status"] == "operating"
                and "nordic" in attrs["uses"]
                and feature["geometry"]
            ):
                runs[attrs["id"]] = sh.force_2d(sh.geometry.shape(feature["geometry"]))
    for i in triggers:
        p = transform(
            edge.ll, sh.from_wkb(read(W / (ledger[i]["state"] + ".geo"))[i]["original"])
        )
        sh.prepare(p)
        if any(p.intersection(g).area > 0 for g in polygons if p.intersects(g)):
            continue
        direct = sorted(key for key, g in runs.items() if p.intersects(g))
        flags[i].update(
            land="operating land review",
            basis="trail or lift proximity, 25 m buffer",
            nordic_runs=direct,
        )
    near = {}
    prior = read(west.DOC / "report.json")["layouts"]["MT-847C2E2DD83EEFA5"]
    near["MT-847C2E2DD83EEFA5"] = {
        "source": "#591",
        "lots": prior["lots"],
        "fit": prior["fit"],
        "return_m": prior["lidar"]["return_m"],
        "margin_m": prior["lidar"]["margin_m"],
        "status": "floor_near_miss",
        "getting_there_km": prior["getting_there_km"],
    }
    for i, v in ledger.items():
        v.update(getting_there_km=travel[i], rule10=flags[i])
        if v["state"] == "ID" and "sources" in v:
            v.update(idl_m=a.land("ID", i)["idl_forest_m"])
    save(DOC / "neighbours.json", ledger)
    for st in states:
        audit = read(W / (st + ".audit"))
        for i, v in read(W / (st + ".presort")).items():
            rec = audit["records"][i]
            rec.update(
                presort=v,
                getting_there_km=travel[i],
                rule10=flags[i],
                expanded=i in ledger,
            )
            if v["status"] == "floor_near_miss":
                near[st + "." + i] = {
                    "source": "PAD-only presort",
                    "lots": [rec["pid"]],
                    "fit": v["fit"],
                    "status": v["status"],
                    "getting_there_km": travel[i],
                }
        save(DOC / (st + "-parcels.json"), audit)
    handoff = {}
    verify_data = read(DOC / "verify.json")
    for k, v in layouts.items():
        screening = [flags[i] for i in v["objects"]]
        statuses = {q["land"] for q in screening}
        land = (
            gate.EXCLUDED
            if gate.EXCLUDED in statuses
            else "operating land review"
            if "operating land review" in statuses
            else "unresolved"
        )
        v.update(
            getting_there_km=travel[k], rule10=screening, land=land, outcome=v["reason"]
        )
        if v.get("fit", {}).get("status") == "floor_near_miss":
            near[k] = {
                "source": "clipped footprint",
                "lots": v["lots"],
                "fit": v["fit"],
                "status": "floor_near_miss",
                "getting_there_km": travel[k],
            }
        if v["reason"] == "queued":
            v.update(read(W / (k + ".final")))
            v["outcome"] = west.adjudicate(
                v, land, [ledger[i]["sources"] for i in v["objects"]]
            )
            handoff[k] = {
                "lots": v["lots"],
                "recorded_classes": [q["recorded_class"] for q in screening],
                "deed_or_exchange": "unknown",
                "easement": verify_data.get(k, "unknown"),
                "winter_road": "unknown",
                "sale_status": "unknown",
                "affiliation": land,
                "outcome": v["outcome"],
                "getting_there_km": travel[k],
            }
            l = v["lidar"]
            if -5 <= l["margin_m"] < 0:
                near[k] = {
                    "source": "native 1 m",
                    "lots": v["lots"],
                    "fit": v["fit"],
                    "status": v["outcome"],
                    "return_m": l["return_m"],
                    "margin_m": l["margin_m"],
                    "getting_there_km": travel[k],
                }
        if land == gate.EXCLUDED:
            v["outcome"] = land
    save(DOC / "near.json", near)
    save(DOC / "handoff.json", handoff)
    order = sorted(
        layouts,
        key=lambda k: (
            layouts[k]["land"] == gate.EXCLUDED,
            layouts[k]["land"] == "operating land review",
            "lidar" not in layouts[k],
            -layouts[k].get("lidar", {}).get("return_m", 0),
        ),
    )
    save(DOC / "report.json", {k: layouts[k] for k in order})
    runs = {}
    for label in ["east", "west", "border", "survey"]:
        root = W if label == "survey" else W / label
        runs[label] = {
            "meter": int((root / "bytes").read_text()),
            "free_min": min(map(int, (root / "disk").read_text().split())),
            "sources": [read(p) for p in sorted(root.glob("n*.json"))],
        }
        assert runs[label]["meter"] <= 2**31 and runs[label]["free_min"] >= 5 * 2**30
    save(
        DOC / "run.json",
        dict(
            date="2026-12-31",
            pin=PIN,
            sha256=SHA,
            grids=read(W / "grids"),
            parcel_sources={st: a.URL[st] for st in states},
            idl=m.u.IDL,
            sma=park.SMA,
            state=a.b.STATE,
            runs=runs,
            **checks,
        ),
    )
    print(Counter(v["outcome"] for v in layouts.values()), len(near))


if __name__ == "__main__":
    dispatch()
