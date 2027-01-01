"""Filter the buffered inventory against exact NF edges. Clip lots separately."""

from snowrecon_edge102 import P, W, c, edge, query, read, save, setup, sh, u
import json, sys, numpy as np
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import pickle


def parts(line):
    for p in sh.get_parts(line):
        xy = sh.get_coordinates(p)
        for i in range(0, len(xy) - 1, 12):
            yield sh.LineString(xy[i : i + 13])


def cut(lots, masks):
    # Never union adjacent private lots. The spatial index is over masks only.
    result = {}
    for key, p in lots.items():
        for mask in masks:
            if mask.intersects(p):
                p = edge.polygon(p.difference(mask))
                if not p.area:
                    break
        result[key] = p
    return result


def prepare():
    meta, _, geo, cols = edge.pyogrio.raw.read(
        f"/vsizip/{edge.mt.CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name", "Unit_Nm"],
    )
    fields = dict(zip(meta["fields"], cols))
    names = fields["Unit_Nm"]
    selected = (fields["Mang_Name"] == "USFS") & np.array(
        ["National Forest" in str(x) for x in names]
    )
    print("NF", names[selected], flush=True)
    line = sh.union_all(sh.make_valid(sh.from_wkb(geo[selected]))).boundary
    (P / "nf").write_bytes(line.wkb)
    save(P / "names", sorted(set(names[selected])))
    # Include all NF edges, including any suppressed by a shared edge with non-forest USFS land.
    residual = line.difference(sh.from_wkb((P / "edge").read_bytes()))
    print("residual", residual.length, flush=True)
    (P / "residual").write_bytes(residual.wkb)


def build():
    t = sh.STRtree(list(parts(sh.from_wkb((P / "nf").read_bytes()))))
    masks = [
        u.index(sh.from_wkb(np.load(P / (k + ".npy"), allow_pickle=True)))
        for k in ("pad", "tribal")
    ]
    sma = W / "sma"
    masks.append(
        u.index([sh.from_wkb((sma / str(i)).read_bytes()) for i in read(sma / "ids")])
    )
    print("masks", list(map(lambda x: len(x.geometries), masks)), flush=True)
    data = {}
    groups = defaultdict(list)
    counts = Counter()
    for file in sorted(P.glob("*.lots")):
        batch = read(file)
        gs = sh.from_geojson([json.dumps(x[4]) if x[4] else None for x in batch])
        for (oid, pid, grp, cls, _), g in zip(batch, gs):
            counts["inventory"] += 1
            if g is None or not g.area:
                counts["missing_shape"] += 1
                continue
            p = edge.polygon(g)
            dist = p.distance(t.geometries[t.nearest(p)])
            if dist > 1000:
                counts["outside"] += 1
                continue
            key = pid or f"object-{oid}"
            if key in data:
                counts["duplicate"] += 1
                key = f"object-{oid}"
            data[key] = dict(pid=pid, group=grp, recorded_class=cls, dist=dist, p=p)
            x, y = p.centroid.coords[0]
            groups[int(x // 10000), int(y // 10000)].append(key)
    print("groups", len(groups), len(data), counts, flush=True)
    assert counts["inventory"] == len(read(P / "ids"))

    def process(ids):
        box = sh.box(*sh.total_bounds([data[i]["p"] for i in ids])).buffer(1).envelope
        clipped = [edge.clip(tree, box) for tree in masks]
        for g in clipped:
            sh.prepare(g)
        for i, q in cut({i: data[i]["p"] for i in ids}, clipped).items():
            x = data[i]
            x["q"] = q
            x["nf_m"] = q.distance(t.geometries[t.nearest(q)]) if q.area else None

    with ThreadPoolExecutor(6) as pool:
        for i, _ in enumerate(pool.map(process, groups.values())):
            if not i % 300:
                print(i, flush=True)
    print(
        "eligible",
        sum(x["nf_m"] is not None and x["nf_m"] <= 5 for x in data.values()),
        flush=True,
    )
    with (P / "private").open("wb") as out:
        pickle.dump(data, out)
    save(P / "counts", counts)


def verify():
    setup("strip")
    line = sh.from_wkb((P / "residual").read_bytes())
    found = set()
    for paths in edge.batches(line):
        geo = json.dumps(
            dict(paths=paths, spatialReference=dict(wkid=5070)), separators=(",", ":")
        )
        batch = query(
            "NF residual",
            c.url,
            "POST",
            geometry=geo,
            geometryType="esriGeometryPolyline",
            inSR=5070,
            distance=1001,
            units="esriSRUnit_Meter",
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
            where="PropType IN ('Improved Property','Vacant Land')",
        )
        found.update(batch["objectIds"] or [])
    print("additional", len(found - set(read(P / "ids"))), flush=True)
    assert found <= set(read(P / "ids"))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
