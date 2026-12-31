"""Route gap to the closest TIGER road with public parcel geometry only."""

from iron import WORK, guarded, hand, iron, flags, source, sh, n, t, D, patch, requests
from diligence import chain, transform
from shapely.ops import nearest_points


def main():
    file = WORK / "tl_2025_49021_roads.zip"
    if not file.exists():
        r = guarded(
            "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + file.name, timeout=70
        )
        r.raise_for_status()
        file.write_bytes(r.content)
    ids = hand[iron]["terrain_only"].split("+")
    raw = flags.query(
        source["source"],
        ["PARCEL_ID"],
        "PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")",
        True,
    )["features"]
    g = {
        i: sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(f["geometry"]))
                for f in raw
                if f["properties"]["PARCEL_ID"] == i
            ]
        )
        for i in ids
    }
    out = {}
    for k in source["unions"]:
        p = sh.union_all([g[i] for i in k.split("+")])
        project, inv, _ = n.w.projector(p.centroid.x)
        site = transform(project, p)
        with n.w.fiona.open(
            "zip://" + str(file.resolve()), include_fields=["MTFCC"]
        ) as ds:
            lines = sh.union_all(
                [
                    transform(project, sh.geometry.shape(f.geometry))
                    for f in ds.filter(bbox=p.envelope.buffer(0.05).bounds)
                    if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                ]
            )
        a, b = nearest_points(site, lines)
        box = transform(inv, sh.LineString([a, b]).buffer(5)).bounds
        parcels = flags.query(
            source["source"],
            ["PARCEL_ID"],
            "1=1",
            True,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, box)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        assert not parcels.get("properties", {}).get("exceededTransferLimit")
        ledger = {}
        for f in parcels["features"]:
            i = f["properties"]["PARCEL_ID"]
            if i:
                ledger.setdefault(i, []).append(
                    transform(project, sh.make_valid(sh.geometry.shape(f["geometry"])))
                )
        out[k] = chain(site, lines, {i: sh.union_all(v) for i, v in ledger.items()})
    t.save(D / "crossings.json", out)


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
