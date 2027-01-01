"""Continue #612 in rank order, replacing all prior hits, retaining source gaps."""

from batch88 import *
import next85
from datetime import date
from functools import lru_cache


def pending():
    return {k for k, a in base["options"].items() if "cap" in a["status"]}


@lru_cache(None)
def previous():
    return (
        next85.prior()
        | set(base["lots"])
        | {i for r in base["traces"].values() for i in r.get("lots", [])}
    )


def shortlist():
    tree = sh.STRtree(edges.pad()[1])
    out = defaultdict(list)
    for row in next85.select(200):
        if row["ref"] in base["traces"]:
            continue
        group = row["group"]
        if len(out[group]) >= 100:
            continue
        line = row.pop("line")
        pad = check(line, local(tree, line.envelope.buffer(100).envelope, 32612))
        row.update(pad=pad, off=eligible(pad), line=line.wkb_hex)
        out[group].append(row)
    write(W / "pool.gz", out)
    print(
        [(k, len(v), sum(a["off"] for a in v[:40])) for k, v in out.items()], flush=True
    )


def query(line):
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
            if not p.intersects(line):
                continue
            a = f["attributes"]
            i = str(a["PARCEL_ID"])
            if not re.fullmatch("[a-zA-Z0-9./ -]+", i) or not any(
                x.isdigit() for x in i
            ):
                i = None
            key = "UT|" + c + "|" + i if i else None
            prior = bool(key and (key in previous() or i in exclude("UT")))
            hits.append(
                dict(
                    key=key,
                    private=a["OWN_TYPE"] == "Private",
                    prior=prior,
                    length_m=p.intersection(line).length,
                    shape=(
                        p.wkb_hex
                        if key and not prior and a["OWN_TYPE"] == "Private"
                        else None
                    ),
                )
            )
    return hits


def resume():
    for group, pool in read(W / "pool.gz").items():
        count = 0
        for row in pool:
            if count >= 40:
                break
            path = W / ("trace-" + row["ref"].replace("/", "-"))
            if not path.exists():
                line = sh.from_wkb(row.pop("line"))
                row["hits"] = []
                if row["off"]:
                    guard()
                    try:
                        row["hits"] = query(line)
                    except Exception as ex:
                        row["error"] = "pending_retry (services1.arcgis.com) " + status(
                            ex
                        )
                row["prior"] = any(v["prior"] for v in row["hits"])
                write(path, row)
            if not read(path)["prior"]:
                count += 1
        print(group, count, flush=True)


def inventory88():
    rows = {}
    shapes = defaultdict(set)
    for path in sorted(W.glob("trace-*")):
        r = read(path)
        for hit in r["hits"]:
            h = hit.pop("shape")
            if h:
                shapes[hit["key"]].add(h)
        r["lots"] = [v["key"] for v in r["hits"] if v["key"]]
        rows[r["ref"]] = r
    return rows, {
        k: sh.union_all([sh.from_wkb(h) for h in parts]) for k, parts in shapes.items()
    }


if __name__ == "__main__":
    if not (W / "pool.gz").exists():
        shortlist()
