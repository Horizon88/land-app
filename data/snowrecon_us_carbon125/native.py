"""N1 needs a wider, three-window grid. Read only required TIFF ranges in series."""

from collect import *
import numpy as np, rasterio as rio
from unittest.mock import patch
from contextlib import contextmanager

a = t.native.reader()


def request(url, span):
    i, j = span
    r = get(url, tag="N1", headers={"Range": f"bytes={i}-{j}"})
    assert r.status_code == 206 and len(r.content) == j - i + 1
    return r.content, int(r.headers["Content-Range"].split("/")[-1])


def acquire():
    if (W / "wide.npy").exists() and (W / "grid").exists():
        assert a.digest(np.load(W / "wide.npy")) == read(W / "grid")["sha256"]
        return
    grid = t.native.carbon()
    grid["bounds"][2] = 370482
    records = grid["windows"]
    for rec in records:
        rec["window"][2] = 4381
    url = records[0]["url"].replace("x36y461", "x37y461")
    records.append(dict(url=url, window=[0, 0, 488, 2264]))

    @contextmanager
    def serial(*args):
        class Worker:
            map = staticmethod(map)

        yield Worker()

    ledger = []
    z = None
    with patch("concurrent.futures.ThreadPoolExecutor", serial), patch.object(
        a, "request", request
    ):
        for r in records:
            path = W / r["url"].split("/")[-1]
            print(path.name, flush=True)
            raw, tr = a.grid(dict(grid, windows=[r]))
            if z is None:
                z = raw
            else:
                np.copyto(z, raw, where=np.isnan(z))
            ledger.append(
                dict(
                    tile=path.name,
                    events=["fetched", "used"],
                    valid=int(np.isfinite(raw).sum()),
                )
            )
            path.unlink()
            path.with_suffix(".ranges").unlink()
            ledger[-1]["events"].append("deleted")
            save(D / "tiles.json", ledger)
    assert a.digest(z[:, :3462]) == old["native"]["sha256"]
    np.save(W / "wide.npy", z)
    save(W / "grid", dict(grid, sha256=a.digest(z)))
    save(D / "grid.json", read(W / "grid"))


if __name__ == "__main__":
    acquire()
