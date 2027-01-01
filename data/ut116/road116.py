from sources116 import *


def run():
    u = WEB + "roads/priority_roads/MapServer/0"
    meta = fetch(u, params={"f": "json"}).json()
    print([a["name"] for a in meta["fields"]], flush=True)
    oid = next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
    line = sh.LineString(prior("cards")[0]["stop"]["connector"])
    rows = shapes(u, line.buffer(3000), oid)
    q = sh.union_all([g for _, g in rows])
    chain = prior("chosen-chain")
    src = identify("Weber", triple[0], None)
    assert src and all(src)
    for v in chain["parts"]:
        seg = sh.LineString([line.interpolate(v[k]) for k in ("start_m", "end_m")])
        v.update(
            county_m=None if q.is_empty else seg.distance(q),
            winter="unknown",
            road_of_record="unknown",
        )
        if v["lot"] == "unmapped":
            continue
        t = identify("Weber", v["lot"], None)
        relation = compare(src, t)
        v.update(
            current={"match": "same_block", "different": "other_owner"}.get(
                relation, "unknown"
            )
        )
    put("road", dict(url=u, features=len(rows), segments=chain["parts"]))


def exhibits():
    raw = {i: sh.from_wkb(read(W / "raw")[i]) for i in triple}
    out = []
    for v in prior("documents"):
        u = v["url"]
        try:
            r = fetch(u)
            rec = doc112.pdf(u, [i[:2] + "-" + i[2:5] + "-" + i[5:] for i in triple], r)
            rec["ocr"] = json.loads(
                subprocess.check_output([str(W / "scan"), *triple], input=r.content)
            )
        except Exception as e:
            rec = dict(url=u, error=error(e))
        out.append(rec)
        put("documents", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        if "docs" in sys.argv:
            exhibits()
        else:
            run()
