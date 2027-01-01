"""Preselect separated 240 m reference windows before examining state elevations."""

import itertools, io, zipfile, struct, zlib
import numpy as np
import rasterio as rio
from scipy.spatial.distance import cdist
from snowrecon_dossier101 import W, D, read, save, setup, clean, r, sh, transform
from pyproj import Transformer
import snowrecon_rank_mt61 as base
import snowrecon_native97 as native

path = W / "products"


def select(step=240):
    polys = read(W / "carbon/polys")
    d = {}
    with rio.open(path / "us1.tif") as ds:
        mask = ds.read_masks(1) > 0
        tr = Transformer.from_crs(ds.crs, 4326, always_xy=True).transform
        for g, x in polys:
            if step < 240 and "2023" not in x["ProjectName"]:
                continue
            poly = sh.from_wkb(g)
            sh.prepare(poly)
            choices = {}
            for i, j in itertools.product(
                range(0, ds.width - 240, step), range(0, ds.height - 240, step)
            ):
                if not mask[j : j + 240, i : i + 240].all():
                    continue
                b = ds.window_bounds(rio.windows.Window(i, j, 240, 240))
                p = transform(tr, sh.box(*b))
                if not poly.covers(p):
                    continue
                for letter, y in [("a", 45), ("b", 45.125)]:
                    for num, u in [(3, -109.375), (2, -109.25)]:
                        if sh.box(u, y, u + 0.125, y + 0.125).covers(p):
                            choices.setdefault("45109" + letter + str(num), []).append(
                                dict(
                                    bounds=b,
                                    offset=[i, j],
                                    quad="45109" + letter + str(num),
                                )
                            )
            print(x["ProjectName"], {k: len(v) for k, v in choices.items()}, flush=True)
            d[x["ProjectName"]] = choices
    save(path / ("choices" if step == 240 else "dense"), d)


def member(project, q):
    from concurrent.futures import ThreadPoolExecutor

    url = base.BASE + q + ".zip"
    target = path / (project + q + ".tif")
    if target.exists():
        return target
    size = int(native.size(url).headers["Content-Length"])
    end = (path / q).read_bytes()
    entry = next(
        x
        for x in zipfile.ZipFile(io.BytesIO(end)).infolist()
        if x.filename.startswith(project + "/") and x.filename.endswith("_HFDEM.tif")
    )
    offset = entry.header_offset + size - len(end)

    def part(start, count):
        span = f"{start}-{start+count-1}"
        return native.chunk(
            "GET", url, dict(Range="bytes=" + span), count, f"bytes {span}/{size}"
        )[1]

    head = part(offset, 1024)
    length, extra = struct.unpack_from("<HH", head, 26)
    assert (
        head[30 : 30 + length].decode() == entry.filename and entry.compress_type == 8
    )
    start = offset + 30 + length + extra
    dec = zlib.decompressobj(-15)
    step = 4 * 2**20
    crc = 0
    assert r.guard() - entry.file_size >= 6 * 2**30
    with ThreadPoolExecutor(6) as pool, target.with_suffix(".tmp").open("wb") as out:
        for buf in pool.map(
            lambda i: part(start + i, min(step, entry.compress_size - i)),
            range(0, entry.compress_size, step),
        ):
            data = dec.decompress(buf)
            crc = zlib.crc32(data, crc)
            out.write(data)
    assert (
        dec.eof
        and crc == entry.CRC
        and target.with_suffix(".tmp").stat().st_size == entry.file_size
    )
    target.with_suffix(".tmp").replace(target)
    return target


def evaluate(dense=False):
    setup("second" if dense else "products")
    base.W = path
    evidence = {}
    for project, options in read(path / ("dense" if dense else "choices")).items():
        choices = [item for v in options.values() for item in v]
        controls = []
        if len(choices) > 1:
            xy = [c["offset"] for c in choices]
            dist = cdist(xy, xy)
            dist[
                np.max(np.abs(np.array(xy)[:, None] - np.array(xy)[None, :]), axis=2)
                < 240
            ] = 0
            assert dist.max() > 0
            for i in np.unravel_index(dist.argmax(), dist.shape):
                c = choices[i]
                member(project, c["quad"])
                controls.append(base.paired(project, c))
        evidence[project] = dict(
            candidates=len(choices),
            controls=controls,
            accepted=base.independent(controls),
        )
        print(project, evidence[project], flush=True)
        save(D / ("second.json" if dense else "controls.json"), evidence)


def close():
    evidence = read(D / "controls.json")
    for k, v in read(D / "second.json").items():
        v["coarse_grid_candidates"] = evidence[k]["candidates"]
        evidence[k] = v
    assert all(not x["accepted"] for x in evidence.values())
    save(D / "controls.json", evidence)
    (D / "second.json").unlink()
    rows = read(D / "windows.json")
    for x in rows.values():
        assert (
            not x["valid"]
            and x["missing"]
            and x["lpc"]
            and all("Phase6_D24" in u for u in x["lpc"])
        )
        x.update(
            status="pending_lidar_final",
            reason="Phase 5 has no valid native cells or matching point cloud. No alternative has two accepted controls.",
            controls="controls.json",
        )
    save(D / "windows.json", rows)
    for stage in ["carbon", "second", "products"]:
        setup(stage)
        for item in r.log["requests"]:
            if "msl.mt.gov" in item["url"] and "range" in item:
                item["source"] = "MSDI quad archive"
        save(r.LOG, r.log)
        clean(stage)


if __name__ == "__main__":
    select()
    evaluate()
    select(30)
    evaluate(True)
    close()
