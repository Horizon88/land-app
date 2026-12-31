"""Requery both sides of county lines and preserve contact diagnostics."""

from catalog72 import WORK, OUT, read, save, D
from rings import (
    full,
    counties,
    sh,
    query,
    geometry,
    defaultdict,
    get,
    ThreadPoolExecutor,
    status,
)
from snowrecon_ut_blocks_finish import contact
from snowrecon_top_leads import UT_CE, ce
from snowrecon_lot_flags import MS
import pyogrio
from grid import project, transform, Path

PAIRS = {
    k.split("|")[0]: k
    for k in read(D / "cards.json")
    if "+" in k and k.startswith(("Davis", "Cache"))
}
PLOW = (
    "https://gis.cachecounty.gov/arcgis/rest/services/ClassBRoads/Snow_Plow/MapServer/"
)


def footprints():
    g = full()
    return {
        c: {s: g[c + "|" + s] for s in k.split("|")[1].split("+")}
        for c, k in PAIRS.items()
    }


def near():
    county = counties()
    out = {}
    for c, parts in footprints().items():
        p = sh.union_all(list(parts.values()))
        out[c] = []
        for region, area in county.items():
            if p.distance(area) > 100:
                continue
            d = query(
                region,
                where="1=1",
                geometry=",".join(map(str, p.buffer(20).bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=32612,
                spatialRel="esriSpatialRelIntersects",
                outFields="PARCEL_ID,OWN_TYPE",
                outSR=32612,
                geometryPrecision=4,
            )
            polys = defaultdict(list)
            for j, f in enumerate(d["features"]):
                a = f["attributes"]
                pid = a["PARCEL_ID"]
                if c == region and pid in parts:
                    continue
                polys[pid, a["OWN_TYPE"] == "Private", j if not pid else None].append(
                    sh.make_valid(geometry(f["geometry"]))
                )
            for (pid, private, _), gs in polys.items():
                q = sh.union_all(gs)
                if q.distance(p) > 5:
                    continue
                out[c].append(
                    dict(
                        county=region,
                        parcel=pid,
                        private=private,
                        contacts={
                            s: contact(g, q)
                            for s, g in parts.items()
                            if g.distance(q) <= 5
                        },
                    )
                )
    save(OUT / "contacts.json", out)
    for c, v in out.items():
        print(c, [(r["county"], r["parcel"], r["private"]) for r in v])


def spatial(job):
    url, p = job
    try:
        d = get(
            url + "/query",
            params=dict(
                where="1=1",
                geometry=",".join(map(str, p.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=32612,
                spatialRel="esriSpatialRelIntersects",
                outFields="",
                returnGeometry="true",
                outSR=32612,
                f="geojson",
            ),
        ).json()
        if d.get("error"):
            return dict(error=d["error"]["code"])
        assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
            "exceededTransferLimit"
        )
        g = sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(f["geometry"]))
                for f in d["features"]
                if f["geometry"]
            ]
        )
        if not g.is_empty:
            assert sh.box(*p.bounds).intersects(g)
        return dict(
            intersection_m2=g.intersection(p).area,
            intersection_m=g.intersection(p).length,
        )
    except Exception as e:
        return dict(error=status(e))


def mapped():
    file = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    meta, _, g, _ = pyogrio.raw.read(
        file, layer="PADUS4_0Easement_State_UT", columns=[]
    )
    pad = sh.STRtree(sh.from_wkb(g))
    jobs = {}
    results = {}
    for c, parts in footprints().items():
        for s, p in {**parts, c: sh.union_all(list(parts.values()))}.items():
            pg = transform(project(32612, meta["crs"]), p)
            results[s] = dict(
                area_m2=p.area,
                pad_pct=100
                * pg.intersection(sh.union_all(pad.geometries[pad.query(pg)])).area
                / pg.area,
            )
            for src, url in [("state", UT_CE), ("nced", ce.NCED), ("building", MS)]:
                jobs[s, src] = (url, p)
            if s == "Cache":
                for i in (1, 2):
                    jobs[s, "plow" + str(i)] = (PLOW + str(i), p)
    with ThreadPoolExecutor(5) as pool:
        for (s, src), v in zip(jobs, pool.map(spatial, jobs.values())):
            results[s][src] = v
    save(
        OUT / "mapped.json",
        dict(
            sources=dict(state=UT_CE, nced=ce.NCED, building=MS, plow=PLOW),
            results=results,
        ),
    )
    print(results)


if __name__ == "__main__":
    near()
    mapped()
