"""Replay the exact lidar windows and enumerate all recorded contact edges."""

from follow import *
from measure import nw, roads, np, rasterio


def anchors():
    prior = read(OLD / "reported.json")["rows"]
    previous = read(Path("data/ut72/review.json"))
    cards = read(Path("data/ut71/cards.json"))
    adj = read(Path("data/ut72/contacts.json"))
    labels = read(Path("data/ut72/affiliation.json"))["lots"]
    blocks = {i: v["block"] for i, v in labels.items()}
    roots = {"16-021-0001", "16-021-0002"}
    graph = {k: set() for k in blocks}
    for k in roots:
        graph[k].update(roots - {k})
    for v in adj["Cache"]:
        if not v["private"]:
            continue
        for root, c in v["contacts"].items():
            if c["connected"]:
                graph[root].add(v["parcel"])
                graph[v["parcel"]].add(root)
    groups = gate.same_owner(graph, blocks, roots)
    assert [list(i) for i in groups] == read(OLD / "reported.json")["cache_groups"]
    old669 = read(Path("docs/snowrecon_us/us72/cache.json"))["lots"]
    assert set(old669) == set(read(OLD / "citations.json")["cache669"])
    assert len({r["block"] for r in old669.values()}) == 1
    report = dict(
        cache_groups=groups,
        cache669={k: dict(block=v["block"], kind=v["kind"]) for k, v in old669.items()},
        layouts={},
        neighbours=adj,
    )
    g = grid.load(grid.W / "blocks.gz")
    for k, r in prior.items():
        c, lot = k.split("|")
        if c not in ("Davis", "Cache"):
            continue
        p = sh.union_all([shape(g[c + "|" + i]) for i in lot.split("+")])
        poly = sh.make_valid(transform(grid.inv, p))
        fit = gate.site_fit(poly)
        assert fit == r["fit"]
        v = dict(
            fit=fit,
            basis=r["basis"],
            land=r["land"],
            travel=r["getting_there_km"],
            native_missing=r["native_missing"],
        )
        report["layouts"][k] = v
        if v["native_missing"]:
            v["old"] = v["new"] = "pending_lidar"
            continue
        if k in cards:
            folder = grid.W / ("104" if c == "Davis" else "115")
            info = cards[k]["grid"]
        else:
            folder = Path(".west/ut72/101")
            info = previous["follow"][k]["grid"]
        x, _, _, y = info["bounds"]
        t = nw.measure(
            folder,
            k,
            poly,
            np.load(folder / "block.npy", mmap_mode="r"),
            rasterio.transform.from_origin(x, y, 1, 1),
            roads(p),
        )
        assert (
            t["gates"] == r["gates"] and t["return_m"] == r["inputs"]["return_15_25_m"]
        )

        def verdict(flag):
            return gate.decision(
                r["inputs"],
                fit,
                lots=r["lots"],
                native_verified=True,
                land=r["land"],
                cat_clear=t["routes"]["cat"]["clear"],
                descent_clear=t["routes"]["return"]["clear"],
                discretion_with_steep_review=flag,
            )

        v.update(
            old=verdict(False),
            new=verdict(True),
            return_m=t["return_m"],
            shortfall_m=150 - t["return_m"],
            exposure=t["exposure"],
            steep_pct=t["steep_pct"],
            longest_m=t["steep_max_run_m"],
            safe=r["safe"],
        )
    save(D / "anchors.json", report)


if __name__ == "__main__":
    anchors()
