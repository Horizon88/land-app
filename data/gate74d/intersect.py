"""Hit-test complete S3 traces against source parcels. No mask intersect."""

from windows74 import *
from screen70 import prior
from snowrecon_nv_sweep import SERVICE
from snowrecon_ak_matsu_land import geometry
from functools import lru_cache
from records import status
import re


@lru_cache(None)
def exclude(s):
    if s == "NV":
        return set(prior("NV"))
    cited = read(OUT / "citations.json")
    return (
        set(load(D / "prior.json.gz"))
        | set(cited["cache669"])
        | {
            lot
            for k in cited["reported"] + cited["additional"]
            for lot in k.split("|")[1].split("+")
        }
    )


@lru_cache(None)
def areas():
    return counties()


def getlots(s, c, bounds):
    kw = dict(
        where="1=1",
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=CRS[s],
        outSR=CRS[s],
        spatialRel="esriSpatialRelIntersects",
        returnGeometry="true",
        geometryPrecision=4,
    )
    if s == "UT":
        d = edges.query(c, outFields="PARCEL_ID,OWN_TYPE", **kw)
    else:
        d = edges.get(
            SERVICE + "/query", params=dict(f="json", outFields="APN,County", **kw)
        ).json()
        assert not d.get("exceededTransferLimit")
    for f in d["features"]:
        if not f.get("geometry"):
            continue
        a = f["attributes"]
        pid = str(a.get("PARCEL_ID") or a.get("APN") or "")
        label = c if s == "UT" else a.get("County")
        private = a.get("OWN_TYPE") == "Private" if s == "UT" else None
        yield label, pid, private, sh.make_valid(geometry(f["geometry"]))


def hit(job):
    s, dst, r = job
    if dst.exists():
        return
    trace = transform(project(4326, CRS[s]), sh.geometry.shape(r["line"]))
    regions = (
        [c for c, p in areas().items() if p.intersects(trace)] if s == "UT" else ["NV"]
    )
    results = []
    for c in regions:
        try:
            for area, k, private, p in getlots(s, c, trace.buffer(2).bounds):
                if not trace.intersects(p):
                    continue
                if not re.fullmatch(r"[A-Za-z0-9./ -]+", k) or not any(
                    x.isdigit() for x in k
                ):
                    k = None
                piece = trace.intersection(p)
                results.append(
                    dict(
                        area=area,
                        parcel=k,
                        private=private,
                        prior=k in exclude(s),
                        length_m=piece.length,
                        shape=(
                            p.wkb_hex
                            if private is not False and k and k not in exclude(s)
                            else None
                        ),
                    )
                )
        except Exception as e:
            results.append(dict(area=c, error=status(e)))
    save(dst, results)


def hits():
    for s in ["UT", "NV"]:
        for path in sorted(WORK.glob("locked-" + s + "*.summary")):
            for j, r in enumerate(read(path).get("probes", [])):
                if r["upper"]["keep"]:
                    yield s, path.with_suffix(f".hit{j}"), r


if __name__ == "__main__":
    areas()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(hit, hits()))
