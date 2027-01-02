"""Use the #689 implementation on a serial native mosaic. Release each sparse product before the next."""

from blocks121 import *
import native120 as prev, requests
from pathlib import Path
from contextlib import contextmanager

b, n = f.b, f.n


@contextmanager
def tiles(row):
    current = None

    def release():
        if current:
            for p in [current, *m.W.glob(current.name + ".*")]:
                p.unlink(missing_ok=True)

    def window(url, a, z):
        nonlocal current
        path = m.W / url.split("/")[-1]
        if current != path:
            release()
            current = path
        marker = path.name + f".{a}-{z}"
        for root in [f.grid.W, Path(".west/ut72")]:
            if (root / marker).exists() and (root / path.name).is_file():
                with (root / path.name).open("rb") as src, path.open(
                    "r+b" if path.exists() else "wb"
                ) as dst:
                    src.seek(a)
                    buf = src.read(z - a + 1)
                    assert len(buf) == z - a + 1
                    dst.seek(a)
                    dst.write(buf)
                row["cached_bytes"] += len(buf)
                return path
        n.lidar.window(url, a, z)
        if a == 0:
            with path.open("rb") as reader:
                header = reader.read(8)
            if header[:4] == b"II*\x00":
                offset = int.from_bytes(header[4:8], "little")
                if offset > z:
                    size = int(
                        requests.get(url, headers={"Range": "bytes=0-7"})
                        .headers["Content-Range"]
                        .split("/")[-1]
                    )
                    assert 0 < size - offset <= 2**20
                    n.lidar.window(url, offset, size - 1)
        return path

    try:
        with patch.object(n.mosaic, "window", window):
            yield window
    finally:
        release()


def products(p, row):
    urls = sorted(set(b.products("UT", p)))
    if not urls:
        bounds = f.transform(f.grid.inv, p.buffer(65)).bounds
        row["bounds"] = bounds
        data = requests.get(
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, bounds)),
                max=100,
                outputFormat="JSON",
            ),
        ).json()
        assert data["total"] == len(data["items"])
        urls = [i["downloadURL"] for i in data["items"]]
    row["products"] = urls
    return [
        u
        for u in urls
        if u.startswith("https://prd-tnm.s3.amazonaws.com/") and u.endswith(".tif")
    ]


class Serial(prev.Serial):
    def map(self, fn, todo):
        spans = []
        for lo, hi in sorted(todo):
            if spans and lo - spans[-1][1] <= 1024 and hi - spans[-1][0] < 6000000:
                spans[-1][1] = hi
            else:
                spans.append([lo, hi])
        return map(fn, spans)


def run():
    m.validate(m.W, m.shared)
    results = m.load("results") if (m.D / "results.json").exists() else {}
    original = b.stops
    for r in m.load("layouts"):
        k = r["key"]
        if len(sys.argv) > 1 and k not in sys.argv[1:]:
            continue
        if not r["shortlist"] or k in results:
            continue
        row = results[k] = dict(cached_bytes=0, products=[])
        p = f.sh.geometry.shape(r["geometry"])
        start = m.load("disk")["bytes"]

        def capture(*args, **kw):
            row["endpoints"] = original(*args, **kw)
            return row["endpoints"]

        try:
            assert m.stamp()["free_kib"] >= 6 * 2**20
            urls = products(p, row)
            if not urls:
                row["status"] = "no eligible native grid"
                continue
            with tiles(row), patch.object(
                b, "products", return_value=urls
            ), patch.object(b, "stops", capture), patch.object(
                b, "ThreadPoolExecutor", Serial
            ):
                row.update(b.measure(k, p))
            grid = row["grid"]
            row["valid_required_cells"] = grid["required"] - grid["missing"]
            if not grid["missing"]:
                assert row["fit"] == r["fit"]
                stop = row["endpoints"]["supported"] or row["endpoints"]["longest"]
                row.update(
                    short_m=150 - stop["return_m"],
                    margin_m=stop["start_m"] - r["fit"]["floor_m"],
                    status=(
                        "Rule 10 unresolved"
                        if row["endpoints"]["supported"]
                        else "no supported stop"
                    ),
                )
        except Exception as e:
            report_error(e)
            row["status"] = "pending_lidar " + type(e).__name__
        finally:
            row["new_bytes"] = m.load("disk")["bytes"] - start
            print(
                k,
                row["status"],
                row.get("short_m"),
                row.get("margin_m"),
                row["new_bytes"],
                flush=True,
            )
            m.save("results", results)
            (m.W / k / "block.npy").unlink(missing_ok=True)


if __name__ == "__main__":
    with live(), patch.object(n.lidar, "get", requests.get), patch.object(
        n.lidar, "W", m.W
    ), patch.object(n.mosaic, "W", m.W), patch.object(b, "W", m.W), patch.object(
        prev, "m", m
    ), patch.object(
        n.measure, "roadfile", prev.roadfile
    ):
        run()
