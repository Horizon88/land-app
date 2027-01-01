"""UGRC standard parcels, mutual 99% area threshold. Only anonymous comparisons leave memory."""

from refs101 import *
from shapely.ops import transform
from pyproj import Transformer

metric = Transformer.from_crs(4326, 32612, always_xy=True).transform


def run():
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if line.startswith(b'{"geometry"') and b"Deer Valley Resort" in line:
            a = json.loads(line.rstrip(b",\n\r"))
            if (
                a["properties"].get("name") == "Deer Valley Resort"
                and a["properties"].get("status") == "operating"
            ):
                p = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
                break
    out = dict(operating=a["properties"]["id"], sources=[], observations=[])
    q = query(
        COUNTY,
        **dict(spatial(p), where="SERIAL IS NULL OR SERIAL = ''"),
        outFields="SERIAL",
        returnGeometry="true"
    )
    gs = [
        sh.make_valid(geometry(f["geometry"]))
        for f in q["features"]
        if f.get("geometry")
    ]
    gs = [g for g in gs if g.intersection(p).area > 0]
    assert len(gs) == 4
    raw = snap()
    targets = [person(raw[i]) for i in PAIR]
    for g in gs:
        x = transform(metric, g)
        row = dict(area_m2=x.area, intersections=[], status="unresolved", errors=[])
        found = []
        for c in ["Summit", "Wasatch"]:
            url = LIR.replace("_LIR", "").replace("Summit", c)
            if url not in out["sources"]:
                out["sources"].append(url)
            try:
                q = query(
                    url, **spatial(g), outFields="PARCEL_ID", returnGeometry="true"
                )
            except Exception as e:
                row["errors"].append([c, status(e)])
                continue
            for f in q["features"]:
                if not f.get("geometry"):
                    continue
                v = transform(metric, sh.make_valid(geometry(f["geometry"])))
                area = v.intersection(x).area
                if not area:
                    continue
                row["intersections"].append(
                    dict(
                        county=c,
                        m2=area,
                        parcel_m2=v.area,
                        source_share=area / x.area,
                        target_share=area / v.area,
                    )
                )
                if area >= 0.99 * max(x.area, v.area):
                    found.append((c, f["attributes"]["PARCEL_ID"]))
        row["linked"] = len(found) == 1 and bool(found[0][1]) and not row["errors"]
        if row["linked"] and found[0][0] == "Summit":
            fs = query(
                COUNTY,
                where=clause("SERIAL", [found[0][1]]),
                outFields=fields,
                returnGeometry="false",
            )["features"]
            r = check([[person(f["attributes"]) for f in fs]], targets)
            if r["complete"]:
                row["status"] = "match" if r["entity"] or r["mail"] else "no match"
        out["observations"].append(row)
        print(row["errors"], row["linked"], len(row["intersections"]), flush=True)
    safe(out)
    write(Path("data/id102/deer.json"), out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
