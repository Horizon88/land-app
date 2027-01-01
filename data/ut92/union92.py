"""Positive private coverage at both state and BLM, less PAD fee, trust and other public overlaps."""

from terrain92 import *
from mask90 import polygons
from bound import clipped

for i, r in enumerate(jobs):
    r["index"] = i


def features(c):
    for _, ids in batches(c):
        file = W / (c + str(ids[0]) + ".poly.gz")
        if not file.exists():
            continue
        for k, h in read(file):
            yield k, sh.from_wkb(h)


def layers():
    sma = defaultdict(list)
    for f in Path(".west/ut71").glob("sma-*.wkb.gz"):
        for k, h in read(f)["rows"]:
            sma[k].extend(sh.get_parts(sh.from_wkb(h)))
    return [
        sh.STRtree(sh.get_parts([g for _, g in features(c)]))
        for c in ["Private", "SITLA"]
    ] + [
        sh.STRtree(sma["PVT"]),
        sh.STRtree([g for k, gs in sma.items() if k != "PVT" for g in gs]),
        sh.STRtree(edges.pad()[1]),
    ]


from land92 import subtract


def staging():
    trees = layers()

    def one(r):
        i = r["index"]
        file = W / f"base{i}.gz"
        if file.exists():
            return
        b = square(r)
        state, trust, sma, other = [clipped(t, b) for t in trees[:4]]
        pad = local(trees[-1], b, 32612)
        usable = polygons([subtract(state, trust, sma, other, pad)])
        write(
            file,
            dict(
                private=usable.wkb_hex,
                trust_m2=trust.area,
                state_private_m2=state.area,
                sma_private_m2=sma.area,
            ),
        )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, jobs))


def inventory(cs):
    keys = []
    geos = []
    for c in cs:
        for k, g in features(c):
            keys.append("UT|" + c + "|" + k)
            geos.append(g)
    return keys, sh.STRtree(geos)


def build():
    keys, tree = inventory(counties)

    def one(r):
        i = r["index"]
        dst = W / f"union-{i}"
        if dst.exists():
            return
        base = read(W / f"base{i}.gz")
        g = sh.from_wkb(base.pop("private"))
        b = square(r)
        idx = tree.query(b, predicate="intersects")
        gross = (
            polygons(
                list(sh.make_valid(sh.clip_by_rect(tree.geometries[idx], *b.bounds)))
            )
            if len(idx)
            else sh.Polygon()
        )
        result = polygons([gross.intersection(g)])
        if result.is_empty:
            result = sh.Polygon()
        assert result.is_valid
        dst.with_suffix(".wkb").write_bytes(result.wkb)
        write(
            dst,
            dict(
                base,
                index=i,
                county=r["area"],
                x=r["x"],
                y=r["y"],
                source_sha256=private.source_hash(result),
                area_m2=result.area,
                parcel_count=len(idx),
                gap_m2=g.difference(gross).area,
            ),
        )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, jobs))


if __name__ == "__main__":
    if sys.argv[-1] == "base":
        staging()
    else:
        build()
