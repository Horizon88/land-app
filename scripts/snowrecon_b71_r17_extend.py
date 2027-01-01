"""The original 13x13 scan runs out of tiles near 3 km. Extend without reducing earlier bounds."""

from snowrecon_b71_r17_roads import *


@lru_cache(None)
def wider(pt):
    p, crs, _ = n.road.ring(tuple(pt))
    x, y = map(int, core.tile_xy(pt[1], pt[0], 16))
    rows = []
    for i, j in product(range(x - 11, x + 12), range(y - 11, y + 12)):
        key = f"16/{i}/{j}"
        low = max(0, p.distance(core.to_metres(n.road.bounds(key), crs)) - 2)
        if max(abs(x - i), abs(y - j)) == 11:
            assert low > 4000
        if low <= 4000:
            rows.append((low, key))
    return p, crs, sorted(rows)


if __name__ == "__main__":
    setup17()
    original = n.road.ring
    wide = wider

    def ring17(pt):
        with patch.object(n.road, "ring", original):
            return wide(tuple(pt))

    with patch.object(n.road, "ring", ring17):
        rows = {h: x for h, x in prior()["rings"]["rows"].items() if not x["distance"]}
        z = prove(rows, False)
        for h, r in z["rows"].items():
            if r["distance"] is None:
                r["lower"] = max(r["lower"], rows[h]["lower"])
        write(R / "extended", z)
    # A 13x13 window may omit nearer features beyond its straight edges.
    # Revalidate every secondary proof against a complete 4 km disc.
    with patch.object(n.road, "ring", ring17):
        other = prove(read(R / "other")["rows"], False)
        write(R / "finalOther", other)
        print([(h[:8], r["distance"], r["lower"]) for h, r in other["rows"].items()])
