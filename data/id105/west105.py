"""Reacquire adjoining lots together. Use full raw lots for each independent source."""

from idaho105 import *
from leaders import local, padtrees, clipped, geometry, project
from intersect import SERVICE
from layers import SERVICES
import compare
from collections import Counter
from snowrecon_search_gate2 import EXCLUDED
from snowrecon_ut_blocks_finish import contact

PINS = {
    "ut85": 612,
    "ut88": 619,
    "nv90": 627,
    "nv91": 634,
    "ut92": 641,
    "ut94": 649,
    "ut97": 657,
    "ut100": 659,
}


def historical():
    for name, num in PINS.items():
        a = read(Path("data") / name / "review.json")
        for s in a["options"].values():
            old = s.get("terrain_status", s["status"])
            if old not in ("boundary review", "disconnected after clipping"):
                old = s.get("previous")
            if old in ("boundary review", "disconnected after clipping"):
                yield num, s, old, a["lots"]


def targets():
    lots = {}
    for num, s, old, table in historical():
        for i in s["parts"]:
            lots[i] = table[i]
    for name in ("ut97", "ut100"):
        lots.update(read(Path("data") / name / "review.json")["lots"])
    return lots


def county(job):
    (st, c), ids = job
    dest = W / (c + ".export")
    if dest.exists():
        return
    k = "APN" if st == "NV" else "PARCEL_ID"
    url = SERVICE if st == "NV" else edges.SOURCE.format(c.replace(" ", ""))
    matched = defaultdict(list)
    for j in range(0, len(ids), 90):
        where = (
            k
            + " IN ("
            + ",".join("'" + i.replace("'", "''") + "'" for i in ids[j : j + 90])
            + ")"
        )
        if st == "NV":
            where += " AND County='Elko'"
        q = api(
            url,
            where=where,
            outFields=k,
            outSR=32611 if st == "NV" else 32612,
            geometryPrecision=4,
            returnGeometry="true",
        )
        for f in q["features"]:
            if f.get("geometry"):
                matched[str(f["attributes"][k])].append(
                    sh.make_valid(geometry(f["geometry"]))
                )
    write(
        dest,
        {st + "|" + c + "|" + i: sh.union_all(v).wkb_hex for i, v in matched.items()},
    )
    print(c, len(matched), len(ids), flush=True)


def nv_masks(geo):
    url, col = SERVICES["sma"]

    def index(p):
        return (
            api(
                url,
                geometry=",".join(map(str, p.bounds)),
                inSR=32611,
                geometryType="esriGeometryEnvelope",
                returnIdsOnly="true",
            )["objectIds"]
            or []
        )

    with ThreadPoolExecutor(4) as pool:
        ids = set(
            i
            for res in pool.map(
                index, [geo[k] for k in targets() if k.startswith("NV")]
            )
            for i in res
        )
    print("SMA objects", len(ids), flush=True)
    by = defaultdict(list)
    for i in sorted(ids):
        file = W / ("sma105-" + str(i) + ".gz")
        if not file.exists():
            (f,) = api(
                url, objectIds=str(i), outFields=col, outSR=32611, returnGeometry="true"
            )["features"]
            write(
                file,
                [f["attributes"][col], sh.make_valid(geometry(f["geometry"])).wkb_hex],
            )
        k, h = read(file)
        by[k].extend(sh.get_parts(sh.from_wkb(h)))
    return {k: sh.STRtree(v) for k, v in by.items()}


def public(name, p, code, nv):
    if code == 32611:
        pieces = {k: clipped(t, p.envelope.buffer(30)) for k, t in nv.items()}
        uncovered = p.difference(sh.union_all(list(pieces.values()))).area
        return (
            sh.union_all([g for k, g in pieces.items() if k not in ("PVT", "Private")]),
            uncovered,
        )
    b = p.envelope.buffer(50)
    if code == 32612:
        pieces = {k: clipped(t, b) for k, t in compare.trees(name).items()}
        if p.difference(sh.union_all(list(pieces.values()))).area < 0.1:
            return (
                sh.union_all(
                    [g for k, g in pieces.items() if k not in ("PVT", "Private")]
                ),
                0,
            )
    url, col = SERVICES[name]
    d = api(
        url,
        geometry=",".join(map(str, b.bounds)),
        geometryType="esriGeometryEnvelope",
        outFields=col,
        inSR=code,
        outSR=code,
        returnGeometry="true",
    )
    parts = [
        (f["attributes"][col], sh.make_valid(geometry(f["geometry"])).intersection(b))
        for f in d["features"]
    ]
    if p.difference(sh.union_all([g for k, g in parts])).area >= 0.1:
        raise ValueError("incomplete coverage")
    return sh.union_all([g for k, g in parts if k not in ("PVT", "Private")]), 0


def geos():
    return {k: sh.from_wkb(h) for f in W.glob("*.export") for k, h in read(f).items()}


def run():
    by = defaultdict(set)
    for key, r in targets().items():
        s, c, i = key.split("|")
        by[s, c].add(i)
        by[s, c].update(
            j["parcel"]
            for j in r["neighbours"]
            if j.get("county") == c and j.get("parcel")
        )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(county, [(k, sorted(v)) for k, v in by.items()]))
    geo = geos()
    print("missing", set(targets()) - geo.keys(), flush=True)
    nv = nv_masks(geo)
    pad = {"NV": padtrees()[0], "UT": sh.STRtree(edges.pad()[1])}
    compare.W = Path(".west/ut71")
    from functools import lru_cache

    compare.trees = lru_cache(None)(compare.trees)
    for layer in SERVICES:
        compare.trees(layer)

    def screen(k):
        path = W / (k + ".details")
        if path.exists() or k not in geo:
            return
        p = geo[k]
        code = 32611 if k.startswith("NV") else 32612
        z = transform(project(code, 5070), p)
        d = permitted_footprint(
            z, {"pad": clipped(pad[k[:2]], z.envelope.buffer(100))}
        )[1]
        for name in SERVICES:
            if code == 32611 and name == "state":
                continue
            mask, uncovered = public(name, p, code, nv)
            d.update(permitted_footprint(p, {name: mask})[1])
            if code == 32611:
                d[name]["uncovered_m2"] = uncovered
        write(path, d)

    for k in targets():
        screen(k)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
