from intersect import getlots, exclude, areas
from screen70 import land
from bound import clipped, boundary
from layers import call
from grid import project
from shapely.ops import transform
from snowrecon_ak_matsu_land import geometry
import edges, shapely as sh, numpy as np, json, gzip
from pathlib import Path
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

W = edges.W = Path(".west/nv78")
W.mkdir(parents=True, exist_ok=True)
D = Path("data/nv78")


def read(f):
    return json.load(gzip.open(f) if str(f).endswith(".gz") else open(f))


def write(f, r):
    with gzip.open(f, "wt") if str(f).endswith(".gz") else open(f, "w") as out:
        json.dump(r, out, separators=(",", ":"), allow_nan=False)


def paths(s):
    q = {(i["x"], i["y"]): i["area"] for i in read(f"data/gate74d/{s}-queue.json.gz")}
    for base in [f"74d/{s}"] + [f"76d/{i}" for i in range(12)]:
        for j, l in enumerate(gzip.open(f"data/gate{base}-paths.jsonl.gz")):
            r = json.loads(l)
            if not r["tile"].startswith("locked-" + s + "-"):
                continue
            x, y = map(int, r["tile"].split("-")[-2:])
            a = np.array(r["cells"])
            line = sh.LineString(
                np.c_[x - 995 + 10 * (a % 1000), y + 8995 - 10 * (a // 1000)]
            )
            area = q[x, y]
            assert (
                r["drop_m"] * 0.9306833983331612 >= 150
                and abs(r["rank_m"] - r["drop_m"] * 0.7617123451188657) < 1e-6
            )
            yield dict(
                ref=f"{base}:{j+1}",
                area="Toiyabe" if area.startswith("Toiyabe") else area,
                rank=r["rank_m"],
                tile=r["tile"],
                line=line,
                cited=bool(r.get("ledger_hits")),
            )


def padtrees():
    g = list(land("NV"))
    return [
        sh.STRtree(sh.get_parts([p for m, p in g if not nf or m == "USFS"]))
        for nf in (False, True)
    ]


def local(tree, rect, code=32611):
    b = transform(project(code, 5070), rect.buffer(50)).envelope
    return sh.make_valid(transform(project(5070, code), clipped(tree, b)))


def check(line, p):
    return [
        not p.covers(sh.Point(line.coords[-1])),
        line.difference(p).length / line.length,
    ]


def eligible(pair):
    return pair[0] or pair[1] >= 0.5


def padcheck():
    by = defaultdict(list)
    for r in paths("NV"):
        by[r["tile"]].append(r)
    print(len(by), flush=True)
    tree = padtrees()[0]
    done = []
    for k, rows in by.items():
        p = local(tree, sh.box(*sh.total_bounds([r["line"] for r in rows])))
        sh.prepare(p)
        for r in rows:
            r["pad"] = check(r.pop("line"), p)
            done.append(r)
    print(len(done), Counter(r["area"] for r in done if eligible(r["pad"])))
    write(W / "pad.gz", done)


def sma(job):
    k, rows = job
    f = W / (k + ".sma.gz")
    if f.exists():
        return
    rect = sh.box(*sh.total_bounds([r["line"] for r in rows])).buffer(100).envelope
    try:
        d = call(
            "sma",
            where="1=1",
            outFields="ADMIN_AGENCY_CODE",
            geometry=",".join(map(str, rect.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=32611,
            outSR=32611,
            spatialRel="esriSpatialRelIntersects",
            returnGeometry="true",
        )
        polygons = [
            (
                a["attributes"]["ADMIN_AGENCY_CODE"],
                sh.make_valid(geometry(a["geometry"])).intersection(rect).wkb_hex,
            )
            for a in d["features"]
        ]
        assert polygons
        write(f, polygons)
    except Exception as ex:
        print(k, type(ex).__name__, str(ex)[:80], flush=True)


def shortlist():
    groups = defaultdict(list)
    index = {a["ref"]: a for a in read(W / "pad.gz")}
    for r in paths("NV"):
        a = index[r["ref"]]
        assert r["ref"] == a["ref"]
        if eligible(a["pad"]):
            groups[r["tile"]].append(r)
    return groups


def classify():
    tree = padtrees()[0]
    data = {a["ref"]: a for a in read(W / "pad.gz")}
    for k, rows in shortlist().items():
        f = W / (k + ".sma.gz")
        if not f.exists():
            print("missing", k)
            continue
        parts = [(m, sh.from_wkb(h)) for m, h in read(f)]
        pad = local(tree, sh.box(*sh.total_bounds([r["line"] for r in rows])))
        pub = sh.union_all([pad] + [g for m, g in parts if m not in ("PVT", "UND")])
        for r in rows:
            v = data[r["ref"]]
            v["union"] = check(r["line"], pub)
            v["off"] = eligible(v["union"])
    for r in data.values():
        if not eligible(r["pad"]):
            r["off"] = False
    print(
        Counter(a["area"] for a in data.values() if a.get("off")),
        Counter(a.get("off") for a in data.values()),
    )
    write(W / "nv.gz", data)


def utah():
    used = set()
    for base in ["74d/UT"] + [f"76d/{i}" for i in range(12)]:
        for k, v in read(f"data/gate{base}-windows.json.gz").items():
            if "-UT-" in k:
                for a in v.get("probes", []):
                    if a.get("line") and a.get("upper", {}).get("keep"):
                        used.add(
                            (k, round(a["rank_m"], 7), len(a["line"]["coordinates"]))
                        )
    top = sorted(
        (
            r
            for r in paths("UT")
            if not r["cited"]
            and (r["tile"], round(r["rank"], 7), len(r["line"].coords)) not in used
        ),
        key=lambda r: -r["rank"],
    )[:40]
    return top


def parcel(job):
    s, k, rows = job
    dest = W / (k + ".hits.gz")
    if dest.exists():
        return
    rect = sh.box(*sh.total_bounds([r["line"] for r in rows])).buffer(5).envelope
    try:
        cs = (
            ["NV"]
            if s == "NV"
            else [c for c, g in areas().items() if g.intersects(rect)]
        )
        assert cs
        lots = [a for c in cs for a in getlots(s, c, rect.bounds)]
        hits = {}
        for r in rows:
            hits[r["ref"]] = [
                [c, i, v, p.wkb_hex] for c, i, v, p in lots if p.intersects(r["line"])
            ]
        write(dest, hits)
    except Exception as ex:
        print(k, type(ex).__name__, str(ex)[:70], flush=True)


def query(s):
    by = defaultdict(list)
    if s == "NV":
        data = read(W / "nv.gz")
        rows = [r for r in paths(s) if data[r["ref"]].get("off")]
    else:
        areas()
        rows = utah()
        write(
            W / "ut.gz",
            {r["ref"]: {k: v for k, v in r.items() if k != "line"} for r in rows},
        )
    for r in rows:
        by[r["tile"]].append(r)
    print(len(rows), len(by), flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(parcel, [(s, k, v) for k, v in by.items()]))


if __name__ == "__main__":
    padcheck()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(sma, shortlist().items()))
    classify()
    assert all("off" in r for r in read(W / "nv.gz").values())
    query("NV")
    query("UT")
