from union92 import *


def fill(r):
    if (
        win.budget() < 1600 * 10**6
        and not tile(r).exists()
        and not tile(r).with_suffix(".error").exists()
    ):
        win.fetch(("UT", r))


if __name__ == "__main__":
    rows = [
        r
        for r in ranks()
        if sh.from_wkb(read(W / f"base{r['index']}.gz")["private"]).area
    ]
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        4
    ) as pool:
        list(pool.map(fill, sorted(rows, key=lambda r: r["area"] not in counties[:7])))
        list(
            pool.map(
                win.fetch,
                [
                    ("UT", r)
                    for r in jobs
                    if r["area"] == "Summit"
                    and not tile(r).exists()
                    and read(W / f"union-{r['index']}")["area_m2"]
                ],
            )
        )
