"""Recheck the three gaps without relaxing the accepted project or grid."""

from catalog72 import *
from mosaic import UT
from select71 import PRODUCTS, candidates, transform, inv


def check(i):
    k = pending()[i]
    p = candidates()[k]
    bbox = ",".join(map(str, transform(inv, p.buffer(70)).bounds))
    out = {"bbox": bbox}
    for label, dataset in [
        ("native", "Digital Elevation Model (DEM) 1 meter"),
        ("cloud", "Lidar Point Cloud (LPC)"),
    ]:
        try:
            d = get(
                PRODUCTS,
                params=dict(datasets=dataset, bbox=bbox, max=500, outputFormat="JSON"),
            ).json()
            assert not d["errors"] and len(d["items"]) == d["total"]
            out[label] = sorted({a["title"] for a in d["items"]})
        except Exception as e:
            out[label] = dict(error=type(e).__name__)
    d = get(
        UT + "/query",
        params=dict(
            f="json",
            where="1=1",
            geometry=",".join(map(str, p.buffer(10).bounds)),
            inSR=32612,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            outFields="PATH,TILE_INDEX",
            returnGeometry="false",
        ),
    ).json()
    assert not d.get("exceededTransferLimit")
    out["state"] = sorted({v["attributes"]["TILE_INDEX"] for v in d["features"]})
    print(i, str(out)[:380], flush=True)
    return k, out


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        save(OUT / "alternates.json", dict(pool.map(check, [9, 18, 19])))
