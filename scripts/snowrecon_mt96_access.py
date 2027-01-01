"""Approach evidence and per-lot land map overlays."""

from snowrecon_mt96 import (
    D,
    US,
    stage,
    lots,
    ids,
    read,
    save,
    r,
    edge,
    sh,
    transform,
    patch,
    base,
)
import sys
from snowrecon_county_roads import EXTRA, w, a


def parcels():
    g = lots()
    return sh.union_all([g[i] for i in ids])


def road():
    w.WORK = stage("roads")
    fwd, inv = a.proj(32612)
    p = transform(fwd, transform(edge.ll, parcels()))
    bounds = transform(inv, p.buffer(15000).envelope).bounds
    url, where, cols = w.LAYERS["MDT"]
    mdt = r.spatial("MDT", url, cols, bounds, where)
    assert mdt

    def archive(code):
        name = f"tl_2025_{code}_roads.zip"
        cache = w.a.mt.CACHE / name
        if cache.exists():
            return cache
        file = w.WORK / name
        if not file.exists():
            file.write_bytes(base.meter.fetch("TIGER", w.TIGER + name))
        return file

    with patch.object(w, "archive", archive):
        rows, logs = w.roads(bounds, fwd)
    network = w.approach(
        rows,
        p,
        [transform(fwd, g) for g, z in mdt],
        dict(
            name="MDT",
            role="maintenance",
            status="checked",
            hits=len(mdt),
            url=url,
            query=dict(where=where, bounds=bounds),
        ),
        inv,
    )
    print(
        network["destination"],
        network["length_m"],
        len(network["segments"]),
        flush=True,
    )
    save(w.WORK / "path", network)
    all_lines = sh.union_all([sh.LineString(x["line"]) for x in network["segments"]])
    bands = {}
    for layer in ["gallatin", "mt_roads"]:
        url, cols = EXTRA[layer]
        data = r.spatial(layer, url, cols, all_lines.envelope.buffer(0.0003).bounds)
        if not data:
            continue
        bands[layer] = [(transform(fwd, g), v) for g, v in data]
    bands["MDT"] = [(transform(fwd, g), v) for g, v in mdt]
    for segment in network["segments"]:
        line = transform(fwd, sh.LineString(segment["line"]))
        segment["evidence"] = {}
        for layer, data in bands.items():
            field = {
                "gallatin": "MAINTENANCE",
                "mt_roads": "Access",
                "MDT": "CC_LOS_ID",
            }[layer]
            groups = {}
            for g, z in data:
                if line.distance(g) > 12:
                    continue
                label = str(z.get(field) or "unknown")
                groups.setdefault(label, []).append(g.buffer(12))
            segment["evidence"][layer] = {
                k: line.intersection(sh.union_all(v)).length for k, v in groups.items()
            }
        segment["winter"] = (
            "published service" if segment["source"] == "MDT" else "unresolved"
        )
    save(D / "roads.json", network)
    print(
        [{k: v for k, v in x.items() if k != "line"} for x in network["segments"]],
        flush=True,
    )


def land():
    stage("title")
    g = lots()
    p = parcels()
    bounds = transform(edge.ll, p.buffer(15)).bounds
    layers = read(US / "site93/park-title.json")["inputs"]
    out = {}
    for k, (url, cols) in dict(
        NCED=r.ce_source(),
        MT=r.c.maps()["mtlegacy"],
        PAD=r.c.maps()["pad"],
        **{i: (layers[i]["url"], layers[i]["fields"]) for i in ["exchange", "plss"]},
        ROW=(layers["row"]["url"], "CSE_DISP"),
        historic=(r.st.HIST, "PAT_NR,CSE_DISP"),
        acquisitions=(r.st.MLRS, "PAT_NR,CSE_DISP"),
    ).items():
        hits = r.spatial(
            k, url, cols, bounds, "Category='Easement'" if k == "PAD" else "1=1"
        )
        if hits is None:
            out[k] = dict(status="unresolved")
            continue
        pieces = [(transform(edge.xy, q).intersection(p), z) for q, z in hits]
        mask = sh.union_all([q for q, z in pieces if q.area])
        info = dict(
            status="checked",
            features=len(hits),
            intersections=sum(q.area > 0 for q, z in pieces),
            area_m2=mask.area,
            by_lot={i: mask.intersection(g[i]).area for i in ids},
        )
        if k in ["NCED", "MT", "PAD"] and mask.area:
            info["geometry"] = sh.geometry.mapping(transform(edge.ll, mask))
        if k in ["historic", "acquisitions", "ROW"]:
            info["cases"] = [
                dict(
                    status=z.get("CSE_DISP"),
                    area_m2=q.area,
                    patent=bool(z.get("PAT_NR")) if k != "ROW" else None,
                )
                for q, z in pieces
                if q.area
            ]
        out[k] = info
        save(D / "title.json", out)
    save(D / "title.json", out)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
