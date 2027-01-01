"""Intersect only operating polygons and count public LIR geometries, never infer ownership."""

from refs101 import *
import fiona
from pathlib import Path


def run():
    with fiona.open("zip://" + str((CACHE / "tl_2025_us_county.zip").resolve())) as ds:
        counties = {
            v.properties["NAME"]: sh.geometry.shape(v.geometry)
            for v in ds
            if v.properties["STATEFP"] == "49"
            and v.properties["NAME"] in ("Summit", "Morgan", "Wasatch")
        }
    assert len(counties) == 3
    rows = []
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        if a["properties"].get("status") != "operating":
            continue
        g = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
        if not g.area:
            continue
        for county, geom in counties.items():
            if not g.intersects(geom):
                continue
            p = g.intersection(geom)
            if not p.area:
                continue
            rows.append((county, a["properties"].get("name") or "unnamed area", p))

    def count(job):
        c, name, p = job
        url = LIR.replace("Summit", c)
        row = dict(county=c, area=name, source=url)
        if (D / "regional.json").exists():
            prior = next(
                (
                    v
                    for v in read(D / "regional.json")
                    if (v["area"], v["county"]) == (name, c)
                ),
                {},
            )
            if prior.get("status") == "geometry only":
                return prior
        try:
            q = query(url, **spatial(p), returnIdsOnly="true")
            ids = q.get("objectIds") or []
            count = 0
            for j in range(0, len(ids), 90):
                q = query(
                    url,
                    objectIds=",".join(map(str, ids[j : j + 90])),
                    outFields="PARCEL_ID",
                    returnGeometry="true",
                    outSR=4326,
                )
                count += sum(
                    1
                    for f in q["features"]
                    if f.get("geometry")
                    and sh.make_valid(geometry(f["geometry"])).intersection(p).area > 0
                )
            row.update(intersections=count, status="geometry only")
        except Exception as e:
            row.update(status=status(e))
        print(name, c, row.get("intersections"), row["status"], flush=True)
        return row

    with ThreadPoolExecutor(4) as pool:
        out = list(pool.map(count, rows))
    safe(out)
    write(D / "regional.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
