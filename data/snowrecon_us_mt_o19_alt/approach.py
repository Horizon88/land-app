"""Overlay only parcel identifiers on the routed TIGER chain. Do not infer rights."""

from screen_alt import D, key, WORK, read, t, sh, query, guarded
from evidence import Q, roads, transform, prerequisite
from affiliation import envelope
from shapely.ops import substring
from concurrent.futures import ThreadPoolExecutor
import math

COUNTY = "https://services2.arcgis.com/5nOJDDRnnsbCKWWP/arcgis/rest/services/Roads_Publicly_Maintained/FeatureServer/0"


def main():
    prerequisite(read(D / "rule10.json"))
    p = read(WORK / "MT-O19.path")
    fwd, inv = roads.a.proj(32612)
    lines = [transform(fwd, sh.LineString(s["line"])) for s in p["segments"]]
    whole = sh.union_all(lines)
    boxes = [
        transform(inv, substring(line, start, min(start + 750, line.length)).buffer(1))
        for line in lines
        for start in range(0, math.ceil(line.length), 750)
    ]
    with ThreadPoolExecutor(3) as pool:
        keys = sorted(set.union(*pool.map(envelope, boxes)))
    ledger = []
    for j in range(0, len(keys), 80):
        batch = keys[j : j + 80]
        fs = query(
            f="geojson",
            objectIds=",".join(map(str, batch)),
            outFields="PARCELID",
            outSR=4326,
            returnGeometry="true",
        )["features"]
        assert len(fs) == len(batch)
        for f in fs:
            poly = transform(fwd, sh.make_valid(sh.geometry.shape(f["geometry"])))
            if poly.intersects(whole):
                ledger.append((poly, f["properties"]["PARCELID"]))
    county = t.query(Q, COUNTY, "FID", transform(inv, whole.envelope.buffer(15)).bounds)
    band = sh.union_all([transform(fwd, g).buffer(12) for g, _ in t.features(county)])
    segments = []
    for line, s in zip(lines, p["segments"]):
        cuts = {0, line.length}
        for poly, _ in ledger:
            for xy in sh.get_coordinates(line.intersection(poly.boundary)):
                cuts.add(line.project(sh.Point(xy)))
        for a, b in zip(sorted(cuts), sorted(cuts)[1:]):
            through = sorted(
                {
                    i
                    for poly, i in ledger
                    if i
                    and i != "99999999999999999"
                    and poly.covers(line.interpolate((a + b) / 2))
                }
            )
            segments.append(
                dict(
                    length_m=b - a,
                    parcel_ids=through,
                    rights="unknown",
                    winter=s["source"] or "unknown",
                )
            )
    assert abs(sum(s["length_m"] for s in segments) - p["length_m"]) < 0.01
    src = p["sources"][0]
    t.save(
        D / "approach.json",
        dict(
            layout=key,
            date=t.DAY,
            county=COUNTY,
            county_road_within_12m=(
                None if county.get("error") else whole.intersection(band).length
            ),
            county_winter="unknown",
            MDT=src["url"],
            where=src["query"]["where"],
            nearest_m=p["nearest_published_plowed_m"],
            road_length_m=p["length_m"],
            gap_m=p["boundary_gap_m"],
            intervals=segments,
        ),
    )


if __name__ == "__main__":
    main()
