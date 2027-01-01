"""For observations without a serial, require a unique two-way polygon match."""

from refs101 import *


def run():
    rows = read(D / "comparisons.json")
    needed = [a for a in rows if a["reason"] == "missing join key"]
    assert len(needed) == 4 and all(a["area"] == "Deer Valley Resort" for a in needed)
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"') or b"Deer Valley Resort" not in line:
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        if (
            a["properties"].get("name") == needed[0]["area"]
            and a["properties"].get("status") == "operating"
        ):
            p = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
            break
    raw = snap()
    targets = [person(raw[i]) for i in PAIR]
    q = query(
        COUNTY,
        **dict(spatial(p), where="SERIAL IS NULL OR SERIAL = ''"),
        outFields="SERIAL",
        returnGeometry="true"
    )
    shapes = [
        sh.make_valid(geometry(f["geometry"]))
        for f in q["features"]
        if f.get("geometry")
    ]
    shapes = [g for g in shapes if g.intersection(p).area > 0]
    assert len(shapes) == len(needed)

    def lookup(g, u, cols):
        q = query(u, **spatial(g), outFields=cols, returnGeometry="true")
        for f in q["features"]:
            if not f.get("geometry"):
                continue
            v = sh.make_valid(geometry(f["geometry"]))
            if v.intersection(g).area >= 0.99 * max(v.area, g.area):
                yield f["attributes"]

    for g, row in zip(shapes, needed):
        row["geometry"] = len(list(lookup(g, LIR, "PARCEL_ID"))) == 1
        candidates = [
            person(a)
            for a in lookup(
                g, ROOT + "Parcels/FeatureServer/0", "Serial," + fields.split(",", 1)[1]
            )
        ]
        c = check([candidates], targets)
        row.update(
            entity=c["entity"],
            mail=c["mail"],
            available=any(v[0] for v in candidates),
            reason="no unique complete spatial comparison",
        )
        if c["complete"]:
            row.update(
                status="complete",
                reason="match" if c["entity"] or c["mail"] else "no match",
            )
    safe(rows)
    write(D / "comparisons.json", rows)
    print([(a["status"], a["geometry"], a["available"]) for a in needed])


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
