from dem import *


@lru_cache(None)
def readers():
    return {p.stem: rasterio.open(p) for p in W.glob("n*.tif")}


def jobs(geo):
    src = readers()
    todo = set()
    for g in geo:
        h = transform(inv, g).buffer(0.00032)
        for k in tiles(h):
            ds = src[k]
            w = ds.window(*h.bounds)
            for i in range(
                max(0, int(w.col_off // 512)),
                min(22, int((w.col_off + w.width) // 512) + 1),
            ):
                for j in range(
                    max(0, int(w.row_off // 512)),
                    min(22, int((w.row_off + w.height) // 512) + 1),
                ):
                    if h.envelope.intersects(
                        sh.box(
                            *ds.window_bounds(
                                rasterio.windows.Window(i * 512, j * 512, 512, 512)
                            )
                        )
                    ):
                        todo.add((k, *span(ds, i, j)))
    return sorted(todo)


def readpart(job):
    try:
        part(*job)
    except Exception as ex:
        print(job, type(ex).__name__, flush=True)


def run():
    todo = jobs([sh.geometry.shape(p) for p in load(W / "inside.gz").values()])
    cost = sum(b - a + 1 for _, a, b in todo if not (W / f"{_}.{a}-{b}").exists())
    print(len(todo), cost, flush=True)
    assert cost + int((W / "bytes").read_text()) < 1700000000
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(readpart, todo))


if __name__ == "__main__":
    run()
