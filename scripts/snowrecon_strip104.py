"""County-complete geometry only. Never fill a missing parcel with an envelope."""

from snowrecon_remainder104 import (
    Counter,
    D,
    ThreadPoolExecutor,
    W,
    a,
    d,
    defaultdict,
    edge,
    np,
    permitted_footprint,
    read,
    save,
    sh,
    stage,
    sys,
    transform,
    u,
)
from snowrecon_batch104 import lru_cache
from snowrecon_west104 import pickle, terrain


@lru_cache(None)
def indexes(st):
    forest = sh.STRtree(
        list(terrain.parts(sh.from_wkb((W / st / "edge").read_bytes())))
    )
    layers = {
        k: u.index(sh.from_wkb(np.load(W / st / (k + ".npy"), allow_pickle=True)))
        for k in ("pad", "tribal")
    }
    folder = W / (st + "-sma")
    layers["sma"] = u.index(
        [sh.from_wkb((folder / str(i)).read_bytes()) for i in read(folder / "ids")]
    )
    return forest, layers


def load(path):
    with path.open("rb") as h:
        return pickle.load(h)


def build(code):
    dst = W / code
    report = read(D / (code + "-coverage.json"))
    st = report["state"]
    tree, layers = indexes(st)
    data = load(dst / "lots")
    counts = Counter()
    groups = defaultdict(list)
    lots = {}
    for oid, (pid, grp, g) in data.items():
        p = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
        if not p.area:
            counts["no area"] += 1
            continue
        gap = p.distance(tree.geometries[tree.nearest(p)])
        if gap > 1000:
            counts["outside"] += 1
            continue
        i = code + "-" + str(oid)
        lots[i] = dict(p=p, group=grp, pid=pid, dist=gap)
        x, y = p.centroid.coords[0]
        groups[int(x // 8500), int(y // 8500)].append(i)

    def group(ids):
        area = sh.box(*sh.total_bounds([lots[i]["p"] for i in ids])).buffer(2).envelope
        masks = {k: edge.clip(t, area) for k, t in layers.items()}
        for m in masks.values():
            sh.prepare(m)
        for i in ids:
            item = lots[i]
            p = item["p"]
            if any(m.covers(p) for m in masks.values()) and p.buffer(-5).area:
                item.update(q=sh.Polygon(), nf_m=None)
                continue
            q = p
            details = {}
            for k, m in masks.items():
                if not m.intersects(p):
                    continue
                overlap = p.intersection(m)
                if not overlap.area:
                    continue
                # A surviving core certifies a width >5 m without bisecting on the entire strip.
                if (
                    overlap.buffer(-2.50001, quad_segs=128).area
                    or p.buffer(-5.00001, quad_segs=128).intersection(overlap).area
                ):
                    details[k] = dict(over_limit=True)
                    q = edge.polygon(q.difference(m))
                else:
                    _, stats = permitted_footprint(p, {k: m})
                    details.update(stats)
                    if not a.m.permitted(stats):
                        q = edge.polygon(q.difference(m))
            item.update(
                q=q,
                sources=details,
                nf_m=q.distance(tree.geometries[tree.nearest(q)]) if q.area else None,
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(group, groups.values()))
    kept = {i: x for i, x in lots.items() if x["nf_m"] is not None}
    counts.update(
        strip=len(lots),
        remaining=len(kept),
        public_removed=len(lots) - len(kept),
        within12=sum(x["nf_m"] <= 12 for x in kept.values()),
    )
    with (dst / "private").open("wb") as h:
        pickle.dump(kept, h)
    report.update(status="processed", counts=counts)
    save(D / (code + "-coverage.json"), report)
    print(code, counts, flush=True)


def peaks(st):
    lots = {
        i: x
        for file in sorted((W / st).glob("[45]*"))
        if (W / file.name / "private").exists()
        for i, x in load(W / file.name / "private").items()
        if x["nf_m"] <= 12
    }
    tree, _ = indexes(st)
    plan = terrain.tiles(lots)
    out = {}
    missing = set()
    for tile, ids in sorted(plan.items()):
        name = st + tile
        result = W / st / (tile + ".max")
        if not result.exists():
            stage(name)
            geos = {i: transform(edge.ll, lots[i]["q"]) for i in ids}
            try:
                file = terrain.fill.source(tile, geos.values())
                with edge.rio.open(file) as ds:
                    save(
                        result,
                        {i: terrain.measure(ds, g, tree) for i, g in geos.items()},
                    )
            except OSError as e:
                print(tile, str(e)[:80], flush=True)
                missing.update(ids)
            finally:
                d.clean(name)
        if not result.exists():
            continue
        print(st, tile, len(ids), flush=True)
        for i, x in read(result).items():
            if x and (
                i not in out
                or (x["high_m"], -x["cell_gap_m"])
                > (out[i]["high_m"], -out[i]["cell_gap_m"])
            ):
                out[i] = x
    reasons = Counter()
    for i, x in lots.items():
        peak = out.setdefault(i, {})
        if i in missing or "high_m" not in peak:
            reason = "unresolved terrain"
        elif peak["cell_gap_m"] > 5:
            reason = "cell beyond 5 m"
        else:
            fit = peak["floor_triage"] = terrain.fill.provisional(
                sh.Point(peak["lon"], peak["lat"])
            )
            reason = (
                "n below 5"
                if fit["n"] < 5
                else (
                    "unresolved provisional"
                    if fit["provisional_m"] is None
                    else "ranked"
                )
            )
        peak["reason"] = reason
        reasons[reason] += 1
    save(D / (st + "-corners.json"), out)
    print(st, reasons, flush=True)


if __name__ == "__main__":
    for st in sys.argv[1:]:
        if st.startswith("peak"):
            peaks(st[4:])
            continue
        for file in sorted((W / st).glob("[45]*")):
            if (W / file.name / "lots").exists() and not (
                W / file.name / "private"
            ).exists():
                build(file.name)
