"""Check the state 1 m DEM index for distinct same-project control opportunities."""

from catalog72 import *
from mosaic import UT
from select71 import candidates


def tiles(item):
    i, p = item
    v = get(
        UT + "/query",
        params=dict(
            f="json",
            where="TILE_INDEX LIKE '%100cm%DEM%'",
            geometry=",".join(map(str, p.buffer(5).bounds)),
            inSR=32612,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            outFields="PATH,TILE_INDEX,TILE,EXT",
            returnGeometry="false",
        ),
    ).json()
    assert not v.get("exceededTransferLimit")
    return i, [a["attributes"] for a in v["features"]]


if __name__ == "__main__":
    g = candidates()
    with ThreadPoolExecutor(4) as pool:
        records = dict(pool.map(tiles, [(k, g[k]) for i, k in pending().items()]))
    save(OUT / "state.json", records)
    for k, v in records.items():
        print(k, len(v), v[:1])
