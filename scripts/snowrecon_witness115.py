"""Verify recorded classes at the longest interior witness for each crossed parcel."""

from snowrecon_o19_115 import *


def check():
    stage("witnesses")
    walk = read(D / "walk.json")
    pts = {}
    for seg, line in zip(walk, lines()):
        for q in seg["parts"]:
            if len(q["parcels"]) != 1:
                continue
            label = q["parcels"][0]["lot"]
            if label in pts and q["length_m"] <= pts[label][0]:
                continue
            point = transform(
                inv, transform(xy, line).interpolate((q["start_m"] + q["end_m"]) / 2)
            )
            pts[label] = (q["length_m"], point)
    url, *fields = r.idaho.SOURCE["MT"]
    out = {}
    ref = identity(ids[-1])
    for label, (_, p) in pts.items():
        if label in out:
            continue
        rows = request(
            "DNRC point class",
            dict(
                f="geojson",
                geometry=f"{p.x},{p.y}",
                geometryType="esriGeometryPoint",
                spatialRel="esriSpatialRelIntersects",
                inSR=4326,
                outFields=",".join(" ".join(fields).split()) + ",PropType",
                returnGeometry="false",
            ),
        )
        if len(rows) != 1:
            continue
        a = rows[0]["properties"]
        who = r.idaho.identity("MT", a)
        status = category(who, ref)
        out[label] = dict(exempt=a.get("PropType") == "Exempt Property", status=status)
        print(label, out[label], flush=True)
        save(D / "witnesses.json", out)
    clean("witnesses")


def resolve():
    rows = read(D / "walk.json")
    evidence = read(D / "witnesses.json")
    for segment in rows:
        for part in segment["parts"]:
            assert len(part["parcels"]) == 1
            parcel = part["parcels"][0]
            status = evidence[parcel["lot"]]["status"]
            part.pop("recorded_comparison", None)
            parcel["status"] = status
            part["status"] = status
            part["source"] = "DNRC"
            if status == "other_owner" and part.get("public_map_m", 0) > 0:
                part["status"] = "unknown"
                part["source"] = "DNRC / MSDI conflict"
    save(D / "walk.json", rows)
    print(
        [
            (
                k,
                sum(
                    p["length_m"] for s in rows for p in s["parts"] if p["status"] == k
                ),
            )
            for k in ["same_block", "public", "other_owner", "unknown"]
        ]
    )


if __name__ == "__main__":
    check()
    resolve()
