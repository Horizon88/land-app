"""Replay the next twelve capacity estimates at their own floors."""

import snowrecon_block115 as block
from snowrecon_onward116 import D, W, B, stage, patch, read, save, sys
from snowrecon_o19_115 import b, sh


def remaining():
    pool = [
        v for v in read(B / "candidates.json") if not v["prior"] and "replay" not in v
    ]
    assert len(pool) == 58
    return sorted(
        pool,
        key=lambda x: (-x["screen_days"], -x["vertical_m"], len(x["lots"]), x["lots"]),
    )


def prepare():
    folder = D / "basin"
    folder.mkdir(exist_ok=True)
    save(folder / "retained.json", read(B / "basin/retained.json"))
    sets = remaining()
    fits = {}
    ps = block.shapes()
    for i, row in enumerate(sets[:12], 13):
        fit = b.prev.fit(sh.union_all([ps[k] for k in row["lots"]]))
        assert (
            row["fit"] == fit
            and fit["status"] == "qualified"
            and row["start_margin_m"] >= 0
        )
        fits[i] = dict(row, status="eligible", replay=i)
    save(folder / "fits.json", fits)
    save(D / "queue.json", sets[12:])


def acquire():
    with patch.multiple(block, D=D, W=W, stage=stage):
        block.acquire()
    verify()


def verify():
    a, c = [read(folder / "basin/native.json")[0] for folder in (D, B)]
    for grid in [a, c]:
        assert grid["info"].pop("free") >= 6 * 2**30
    assert a == c


def replay():
    verify()
    with patch.multiple(block, D=D, W=W, stage=stage):
        block.replay()


def steep():
    from snowrecon_o19_115 import m, edge, transform, P

    ps = block.shapes()
    data = []
    for folder, i in [(P, 1), (P, 2), (P, 3), (B, 2)]:
        stop = read(folder / f"stop-{i}.json")
        job = m.f.n.row(
            str(i), transform(edge.ll, sh.union_all([ps[k] for k in stop["lots"]]))
        )
        with patch.multiple(m, D=D, W=W):
            raw, t, _, p, _ = m.window("basin", i, job)
        z, t = m.loop.smaller(raw, t)
        mask = m.sweep.geometry_mask([p], z.shape, t, invert=True)
        steep = m.sweep.base_angle(z)[mask] > 35
        assert float(100 * steep.mean()) == stop["terrain"]["steep_pct"]
        data.append(
            dict(
                lots=stop["lots"],
                area_m2=9 * int(mask.sum()),
                steep_m2=9 * int(steep.sum()),
                **stop["terrain"],
            )
        )
    save(D / "steep.json", data)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
