"""Offline native replay. Run after the Run 153 footprint and control builders."""

from snowrecon_r154_audit import *

previous = read(inp.R154)
incomplete = [
    i for i, x in previous["results"].items() if x["cause"] == "incomplete coverage"
]


def prepare():
    control_result = control()
    assert control_result == previous["tsukioka"]
    controls()
    first()
    inventory()
    cells153()
    sample()
    save("gs155", footprints())


def isolation(gs):
    tree = sh.STRtree(
        [
            *windows().geometries,
            *(local(sh.Point(x["point"])) for x in read(T / "seeds")["seeds"]),
        ]
    )
    gaps = {}
    for i in incomplete:
        g = local(gs[i])
        gaps[i] = g.distance(tree.geometries[tree.nearest(g)]) - 2000
    held8 = {i: v for i, v in gaps.items() if v <= 0}
    census = read(T / "r4_census")
    hashes = set()
    for i in incomplete:
        if i in held8:
            continue
        c = census if i.startswith("H") else north153
        hashes.update(c["ids"][j] for j in c["groups"][int(i[1:])])
    held = json.loads(
        pinned(
            "c80bf453abdb4f8dcc4988e3e0889076fe6c3640",
            "docs/snowrecon_b71_r7_ledger.json",
        )
    )["cover"]["lots"]
    assert not hashes.intersection(held)
    return dict(
        seedCommit=S["publishedLane6"],
        bufferM=2000,
        clearanceM=gaps,
        excluded=held8,
        lotHashes=sorted(hashes),
        intersection=[],
    )


def missing(g, x):
    raw, tf, _ = source(g, x["keys"])
    inside = r3.geometry_mask(
        [core.to_metres(g, 3857)], raw.shape, tf, invert=True, all_touched=True
    )
    void = inside & ~np.isfinite(raw)
    pixels = int(inside.sum())
    assert (pixels - int(void.sum())) / pixels == x["fit"]["coverage"]
    w, t, e, b = m.lidar.tile_bounds(g, 17)
    counts = void.reshape(b - t + 1, 256, e - w + 1, 256).sum(axis=(1, 3))
    gaps = {f"17/{w+j}/{t+i}": int(counts[i, j]) for i, j in zip(*np.nonzero(counts))}
    assert set(gaps) <= set(x["keys"])
    return dict(pixels=pixels, missingPixels=gaps)


def replay_all():
    gs = load("gs155")
    zone = isolation(gs)
    assert (
        read(T / "controls") == previous["controls"]
        and read(T / "bounds") == previous["bounds"]
    )
    assert control() == previous["tsukioka"]
    rows = {}
    for i in ["T145", "H1946", "H9862", "H12631"] + incomplete:
        x = baseline["results"][i]
        for k in x["keys"]:
            assert path(k).exists() and digest(path(k)) == baseline["pins"][k], k
        if i in zone["excluded"]:
            z = previous["results"][i]
            rows[i] = dict(
                status="unresolved",
                cause="lane 8 reservation",
                **{k: z[k] for k in ("towns", "coverage", "empty", "keys")},
            )
            continue
        if i == "T145":
            assert measure(gs[i], x["keys"])["trials"] == x["trials"]
            continue
        z = previous["results"][i]
        if i not in incomplete:
            assert endpoint_bound(gs[i], x) == z["bound"]
            continue
        trial = measure(gs[i], x["keys"])
        assert trial["fit"] == x["fit"] and not trial["trials"]
        if x.get("line"):
            assert [attempt_void(x["line"], x["keys"])] == z["samples"]
        rows[i] = dict(
            status="unresolved",
            cause="no DEM1A" if z["empty"] else "partial DEM1A",
            **missing(gs[i], x),
            **{
                k: z[k]
                for k in (
                    "towns",
                    "coverage",
                    "empty",
                    "samples",
                    "trackStatus",
                    "diagnostic",
                    "keys",
                )
            },
        )
        print(i, rows[i]["pixels"], flush=True)
    dump(T / "native155", dict(results=rows, lane8=zone))


if __name__ == "__main__":
    replay_all()
