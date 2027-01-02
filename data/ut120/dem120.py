"""Fill missing 1/3 arc-second ranges only in the lane's sparse scratch."""

from inventory120 import *
from forest117 import native, proxy as src
import dem
from contextlib import contextmanager


@contextmanager
def local():
    src.src.cache_clear()
    with patch.object(src, "W", m.W), patch.object(dem, "W", m.W), patch.object(
        dem, "get", requests.get
    ):
        yield
    src.src.cache_clear()


def span(k, a, b):
    f = m.W / (k + ".tif")
    marker = f"{k}.{a}-{b}"
    if (m.W / marker).exists():
        return
    if (grid.W / marker).exists():
        with (grid.W / f.name).open("rb") as reader, f.open(
            "r+b" if f.exists() else "wb"
        ) as writer:
            reader.seek(a)
            writer.seek(a)
            buf = reader.read(b - a + 1)
            assert len(buf) == b - a + 1
            writer.write(buf)
        (m.W / marker).touch()
    else:
        if m.load("disk")["bytes"] > 300 * 2**20:
            raise RuntimeError("native reserve")
        dem.part(k, a, b)


def fill(g):
    for k in dem.tiles(transform(grid.inv, g).buffer(0.00032)):
        span(k, 0, 32767)
    for job in native.jobs([g]):
        span(*job)
    src.src.cache_clear()
    return coarse(g)


if __name__ == "__main__":
    rows = m.load("inventory")
    bank = {c: load(c) for c in COUNTIES}
    todo = [a for a in rows if a["status"] == "missing coverage"]
    todo.sort(key=lambda a: (a["fit_status"] != "qualified", -a["area_m2"]))
    with metered(), local():
        for idx, a in enumerate(todo):
            try:
                t = fill(bank[a["county"]][a["lot"]])
                a.update(t, status="estimate", source="3DEP 1/3 arc-second")
                a.pop("reason", None)
                a.pop("missing", None)
            except Exception as ex:
                a["range_error"] = type(ex).__name__
            if idx % 20 == 0:
                print(
                    idx,
                    a["status"],
                    a.get("range_error"),
                    m.load("disk")["bytes"],
                    flush=True,
                )
                m.save("inventory", rows)
    m.save("inventory", rows)
