"""Same Montana mapped-area join as the Sweet Grass controls."""

from collect66 import *
import affiliation as a
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run():
    scope = {str(r): list(read(WORK / f"{r}.blocks")) for r in MT}
    ids = sorted({i for lots in scope.values() for i in lots if i.isdigit()})
    records = a.query(
        where="PARCELID IN (" + ",".join(map(repr, ids + PICKS)) + ")",
        outFields=fields,
        returnGeometry="false",
    )["features"]
    candidates = {
        f["attributes"]["PARCELID"]: identity(f["attributes"]) for f in records
    }
    assert set(candidates) == set(ids + PICKS)
    polys = list(map(sh.geometry.shape, read(WORK / "areas")))
    union = sh.union_all(polys)
    sh.prepare(union)

    def fetch(batch):
        features = a.query(
            f="geojson",
            objectIds=",".join(map(str, batch)),
            outFields=fields,
            outSR=4326,
            returnGeometry="true",
        )["features"]
        assert len(features) == len(batch)
        return [
            (v["properties"]["PARCELID"], identity(v["properties"]))
            for v in features
            if union.intersects(sh.make_valid(sh.geometry.shape(v["geometry"])))
        ]

    with ThreadPoolExecutor(4) as pool:
        keys = sorted(set.union(*pool.map(a.envelope, polys)))
        members = [
            item
            for part in pool.map(
                fetch, [keys[j : j + 80] for j in range(0, len(keys), 80)]
            )
            for item in part
        ]
    inside = {i for i, v in members}
    ref = {
        v for v in [v for _, v in members] + [candidates[k] for k in PICKS] if any(v)
    }
    result = {
        i: dict(inside=i in inside, comparison=match(v, ref))
        for i, v in candidates.items()
    }
    save(
        D / "reference.json",
        dict(polygons=len(polys), parcels=len(members), pairs=len(ref), lots=result),
    )
    print(
        len(members),
        len(ref),
        [
            i
            for i, v in result.items()
            if v["inside"] or v["comparison"].startswith("match")
        ],
    )


if __name__ == "__main__":
    run()
