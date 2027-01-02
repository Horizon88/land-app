"""Prove negative road results across the entire lot, including snow-box edges."""

from snowrecon_b71_r28_tiles import *


def negative():
    init()
    tests = {}
    for k, t in packed(SCOPE)["towns"].items():
        graph = read(D / ("graph" + k))
        ix = np.flatnonzero(np.array(graph["held"]) == 1)
        with patch.object(land, "T", D24):
            ps = v.local(land.whole(k)[np.array(t["index"])[ix]])
        bounds = {}
        for i, p in zip(ix, ps):
            w, s, e, north = v.geo(p.envelope.buffer(1550)).bounds
            a, b = map(int, core.tile_xy(north, w, 16))
            c, d = map(int, core.tile_xy(s, e, 16))
            lower = min(
                [1500.0]
                + [
                    max(0, p.distance(v.local(n.road.bounds(u))) - 2)
                    for x in range(a, c + 1)
                    for y in range(b, d + 1)
                    for u in [f"16/{x}/{y}"]
                    if u not in graph["road"] and u not in t["known"]
                ]
            )
            bounds[str(i)] = min(lower, graph["upper"][i])
        print(
            k, len(bounds), min(bounds.values()), sum(v0 <= 1000 for v0 in bounds.values()), flush=True
        )
        tests[k] = bounds
    write(D / "negative", tests)


if __name__ == "__main__":
    negative()
