"""Join the survey, pinned publications and the unchanged gate measurements."""

from snowrecon_r150_land import *
import re


def public_evidence(d):
    rows = {f.name[4:]: read(f) for f in sorted(T.glob("src-*"))}
    if not rows:
        return read(inp.R150)["sources"]
    for k, v in rows.items():
        v["status"] = (
            "No route-specific confirmation found"
            if v.get("http") == 200
            else "not found"
        )
        if "/web/" in v["url"]:
            v["snapshot"] = v["url"].split("/web/")[1][:14]
        if "pages" in v:
            assert not v["hits"]
            v["status"] = "No recognition or change keyword match in extracted text"
    for k, title in {
        "bylaw4218236": "赤井川村の村道、農業用道路、林道等目的別敷地取扱要綱",
        "bylaw4218248": "赤井川村道路認定基準",
        "bylaw4218325": "村内道路粁程表",
    }.items():
        assert title in (T / ("body-" + k)).read_text()
        rows[k]["title"] = title
    return rows


def build():
    d = data()
    audit = read(T / "land")
    a4 = read(T / "a4")
    cats = read(T / "cat")
    router = read(T / "routes")
    gate = d["choices"]["c"]["paths"]["approach"][-1]
    pin = read(inp.R147)["roads"]
    keys = sorted(
        {
            k
            for x in d["choices"].values()
            for k in road_keys(x["point"], x["road"]["radius"])
        }
    )
    assert all(digest(rd.file(k)) == pin[k] for k in keys)
    rows = list(features(keys))
    tree = sh.STRtree([x[-1] for x in rows])
    confirmed = [(g, k, i, p) for k, i, p, g in rows if few.b.scan.public_rdcl(p)]
    choices = {}
    for k, oldrow in d["choices"].items():
        x = router["routes"][k].pop("gate")
        line = x["line"]
        for segment in x["segments"]:
            piece = project(sh.LineString(line[segment["start"] : segment["end"] + 1]))
            segment["metres"] = piece.length
            segment["matches"] = []
            for j in sorted(tree.query(piece, predicate="dwithin", distance=10)):
                key, index, p, g = rows[j]
                segment["matches"].append(
                    dict(
                        key=key,
                        index=index,
                        metres=g.distance(piece),
                        eligible=bool(few.b.scan.public_rdcl(p)),
                        **{
                            i: p.get(i)
                            for i in ("rdCtg", "state", "rnkWidth", "lfSpanTo")
                        }
                    )
                )
        pt = project(sh.Point(oldrow["point"]))
        g, key, index, p = min(confirmed, key=lambda a: pt.distance(a[0]))
        assert pt.distance(g) == oldrow["road"]["m"]
        x["total"] = x["metres"] + sum(x["connectors"])
        x["target"] = gate
        x["connectorStatus"] = "unknown"
        choices[k] = dict(
            base=oldrow["base"],
            point=oldrow["point"],
            evidence=dict(m=pt.distance(g), road=p["rdCtg"], source=key, index=index),
            access=x,
            cat=cats[k],
            **{n: oldrow[n] for n in ("median", "p25", "snow", "grade", "votes")},
            paths={
                n: l
                for n, l in oldrow["paths"].items()
                if n in ("lift", "descent", "runout")
            }
        )
    for dests in router["routes"].values():
        for item in dests.values():
            if "line" in item:
                item["pathDigest"] = hashlib.sha256(
                    json.dumps(item.pop("line")).encode()
                ).hexdigest()
                item["ways"] = [z["way"] for z in item.pop("segments")]
    fee = source.D / "fees"
    assert digest(fee) == d["pins"]["fees"]["sha256"]
    text = fee.read_text()
    assert "330円" in text and "360円" in text
    assert not any(x[2] for x in audit["resort"]["areas"])
    out = dict(
        **audit,
        a4=a4,
        choices=choices,
        facilities=router,
        sources=public_evidence(d),
        rdcl={k: pin[k] for k in keys},
        status="road review",
        registry="pending",
        gate="fail",
        previous=d["prior"],
        **{
            i: d[i]
            for i in (
                "id",
                "lots",
                "config",
                "travel",
                "km",
                "view",
                "area",
                "skiPoints",
                "pins",
                "archive",
                "neighbours",
            )
        }
    )
    dump(inp.R150, inp.stamped(inp.R150, out))
    private(out["counts"])


if __name__ == "__main__":
    build()
