from geom92 import *


def fix():
    c, ids = next(v for v in batches("Davis") if v[1][0] == 5716)
    f = W / (c + "5716.poly.gz")
    if not f.exists():
        rows = []
        for i in range(0, len(ids), 380):
            d = edges.query(
                c,
                objectIds=",".join(map(str, ids[i : i + 380])),
                outFields="PARCEL_ID",
                returnGeometry="true",
                geometryPrecision=4,
                outSR=32612,
            )
            for v in d["features"]:
                if not v.get("geometry") or not v["attributes"].get("PARCEL_ID"):
                    continue
                g = sh.make_valid(geometry(v["geometry"]))
                if g.area:
                    rows.append([v["attributes"]["PARCEL_ID"], g.wkb_hex])
        write(f, rows)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        fix()
