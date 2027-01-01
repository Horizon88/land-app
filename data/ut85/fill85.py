from lots85 import *


def fill():
    rows, geom = inventory()
    by = defaultdict(list)
    for r in select(100):
        by[r["group"]].append(r)
    tree = sh.STRtree(edges.pad()[1])
    used = prior()
    for group, batch in by.items():
        count = sum(v["group"] == group and not v["prior"] for v in rows.values())
        for r in batch[40:]:
            if count >= 40:
                break
            if r["ref"] in rows:
                continue
            line = r.pop("line")
            r["pad"] = check(
                line, local(tree, line.envelope.buffer(100).envelope, 32612)
            )
            r["off"] = eligible(r["pad"])
            r["prior"] = []
            if r["off"]:
                hits = []
                for c, g in areas().items():
                    if not g.intersects(line):
                        continue
                    d = edges.query(
                        c,
                        where="1=1",
                        geometryType="esriGeometryPolyline",
                        geometry=json.dumps(dict(paths=[list(line.coords)])),
                        inSR=32612,
                        outSR=32612,
                        returnGeometry="true",
                        outFields="PARCEL_ID,OWN_TYPE",
                        spatialRel="esriSpatialRelIntersects",
                        geometryPrecision=4,
                    )
                    for f in d["features"]:
                        p = sh.make_valid(geometry(f["geometry"]))
                        a = f["attributes"]
                        if not p.intersects(line):
                            continue
                        i = str(a["PARCEL_ID"])
                        hits.append([c, i, a["OWN_TYPE"] == "Private", p.wkb_hex])
                        if "UT|" + c + "|" + i in used or i in exclude("UT"):
                            r["prior"].append("UT|" + c + "|" + i)
                write(
                    W / ("locked-UT-extra-" + str(len(rows)) + ".hits.gz"),
                    {r["ref"]: hits},
                )
            rows[r["ref"]] = r
            write(W / "ut.gz", rows)
            if not r["prior"]:
                count += 1
        print(group, count, flush=True)
    rows, g = inventory()
    print(len(rows), g.keys(), flush=True)
    checks(g)


if __name__ == "__main__":
    fill()
