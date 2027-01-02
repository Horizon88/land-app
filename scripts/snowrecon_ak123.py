"""Bounded AK64 LAZ vs OPR verification. No terrain solver."""

import hashlib
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio as rio
from pyproj import CRS, Transformer
import snowrecon_jeff_lpc as lpc
from snowrecon_ak121 import D as prior, p, read, save, samples

D = prior.parent / "snowrecon_us_ak123"
W = Path("/tmp/sra123-UsaA")
FT = 1200 / 3937


def queue():
    out = []
    for area, group in read(prior / "catalog.json").items():
        blocks = read(p.US / "alaska" / f"blocks-{area}.json")["rows"]
        lots = read(Path("data/snowrecon_ak_blocks") / area / "report.json")["lots"]
        for t in group["products"]:
            if not t["selected"]:
                continue
            (center,) = t["centers"]
            (block,) = [b for b in blocks if [b["lon"], b["lat"]] == center]
            (fit,) = [f for f in group["fits"] if f["centroid"] == center]
            key = block["snowrecon_id"]
            types = {lots[i]["status"] for i in key.split("-")[2:]}
            assert len(types) == 1
            kind = types.pop()
            out.append(
                dict(
                    tile=t["tile"],
                    area=area,
                    site=key,
                    land_class=kind,
                    layout_m2=block["m2"],
                    private_m2=block["m2"] if kind == "private" else 0,
                    same_group=block["same_owner"],
                    fit=fit,
                    url=t["url"],
                    control=t["control"],
                    bytes_expected=t["bytes_available"],
                    status="pending",
                    solver_run=False,
                    lead=False,
                )
            )
    return sorted(out, key=lambda r: -r["private_m2"])


def fetch(r):
    path = W / "local.laz"
    assert not path.exists()
    data = p.get(r["tile"] + " LAZ", r["url"], binary=True, cap=r["bytes_expected"] + 1)
    assert len(data) == r["bytes_expected"]
    p.guard()
    path.write_bytes(data)
    r.update(laz_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    del data
    control = p.get(r["tile"] + " OPR", r["control"], binary=True, cap=32 * 2**20)
    p.guard()
    (W / "native.tif").write_bytes(control)
    r.update(opr_bytes=len(control), opr_sha256=hashlib.sha256(control).hexdigest())


def ground(r, centers):
    path = W / "local.laz"
    meta = json.loads(subprocess.check_output([lpc.PDAL, "info", "--metadata", path]))[
        "metadata"
    ]
    ref = meta["srs"]
    print(r["tile"], ref["proj4"], ref["units"], flush=True)
    src = CRS.from_wkt(ref["wkt"]).to_2d()
    units = ref["units"]["vertical"].lower()
    scale = {"metre": 1, "meter": 1, "us survey foot": FT, "foot": 0.3048}[units]
    r.update(points=meta["count"], srs=ref["proj4"], z_factor=scale)
    tr = Transformer.from_crs(26906, src, always_xy=True)
    x, y, X, Y = tr.transform_bounds(
        *(centers.min(axis=0) - 12), *(centers.max(axis=0) + 12)
    )
    csv = W / "ground.csv"
    pipeline = [
        str(path),
        dict(type="filters.expression", expression="Classification == 2"),
        dict(type="filters.crop", bounds=f"([{x},{X}],[{y},{Y}])"),
        dict(
            type="writers.text",
            filename=str(csv),
            order="X,Y,Z,Classification",
            keep_unspecified=False,
            precision=8,
        ),
    ]
    p.guard()
    subprocess.run(
        [lpc.PDAL, "pipeline", "--stdin"],
        input=json.dumps(pipeline).encode(),
        check=True,
    )
    pts = np.loadtxt(csv, delimiter=",", skiprows=1).reshape(-1, 4)
    assert np.all(pts[:, 3] == 2)
    pts[:, 0], pts[:, 1] = tr.transform(*pts[:, :2].T, direction="INVERSE")
    pts[:, 2] *= scale
    return pts


def stats(errors):
    return dict(
        pairs=len(errors),
        above_half_m=int(np.sum(np.abs(errors) > 0.5)),
        max_abs_m=float(np.max(np.abs(errors))) if len(errors) else None,
    )


def verify(r):
    centers = samples(r["fit"])
    pts = ground(r, centers)
    _, counts = lpc.idw(pts, centers)
    offsets = np.array(
        [(i, j) for i in range(-10, 11) for j in range(-10, 11) if i or j]
    )
    errors, aligned, cells = [], [], []
    with rio.open(W / "native.tif") as ds:
        print(ds.crs, ds.units, ds.res, flush=True)
        scale = FT if r["area"] == "matsu" else 1
        assert np.allclose(ds.res, 3 if scale == FT else 1)
        assert np.isclose(ds.crs.linear_units_factor[1], scale)
        r.update(
            control_resolution_m=ds.res[0] * scale,
            control_z_factor=scale,
            control_crs=str(ds.crs),
        )
        tr = Transformer.from_crs(26906, ds.crs, always_xy=True)
        dem = ds.read(1, masked=True).astype(float).filled(np.nan) * scale
        for center, n in zip(centers, counts):
            xy = center + offsets
            z, _ = lpc.idw(pts, xy)
            u, v = ~ds.transform * tr.transform(*xy.T)
            col, row = np.floor(u).astype(int), np.floor(v).astype(int)
            inside = (col >= 0) & (row >= 0) & (col < ds.width) & (row < ds.height)
            col, row = col[inside], row[inside]
            native = dem[row, col]
            axy = np.array(
                tr.transform(
                    *(ds.transform * (col + 0.5, row + 0.5)), direction="INVERSE"
                )
            ).T
            keep = np.max(np.abs(axy - center), axis=1) <= 10
            alt, _ = lpc.idw(pts, axy[keep])
            diff = z[inside] - native
            delta = alt - native[keep]
            diff = diff[np.isfinite(diff)]
            delta = delta[np.isfinite(delta)]
            errors.extend(diff)
            aligned.extend(delta)
            cells.append(
                dict(
                    center_26906=center.tolist(),
                    returns=int(n),
                    raw=stats(diff),
                    aligned=stats(delta),
                )
            )
    checks = dict(
        class_2=len(pts) > 0,
        density=bool(len(counts) == 14 and min(counts) > 0),
        raw=all(c["raw"]["pairs"] and not c["raw"]["above_half_m"] for c in cells),
        aligned=all(
            c["aligned"]["pairs"] and not c["aligned"]["above_half_m"] for c in cells
        ),
    )
    passed = (
        all(checks.values()) and lpc.gate(counts, errors) and lpc.gate(counts, aligned)
    )
    r.update(
        ground_points=len(pts),
        supported=int(sum(counts > 0)),
        cells=cells,
        raw=stats(errors),
        aligned=stats(aligned),
        checks=checks,
        status="laz_463" if passed else "laz_463_fail",
    )
    if passed:
        assert r["fit"]["floor_m"] is None
        r["stop"] = "no qualifying own floor"
    print(r["tile"], checks, r["supported"], r["raw"], r["aligned"], flush=True)


def history(folder):
    return list(map(json.loads, (folder / "disk.jsonl").read_text().splitlines()))


def throttled(rows, event):
    assert event["status"] == 429
    for t in rows:
        if t["status"] != "pending":
            continue
        attempted = event["kind"].startswith(t["tile"] + " ")
        t.update(
            status="pending (throttled)",
            blocked_utc=event["utc"],
            transfer="HTTP 429" if attempted else "not requested after host stop",
            laz_bytes=t.get("laz_bytes", 0),
            opr_bytes=0,
            checks=dict.fromkeys(("class_2", "density", "raw", "aligned")),
            supported=None,
            raw=None,
            aligned=None,
        )
    return rows


def run():
    if (D / "disk.jsonl").exists() and any(v.get("status") == 429 for v in history(D)):
        return
    last = [v for v in history(prior) if v.get("status") == 429][-1]
    now = datetime.fromisoformat(p.desk.df()["utc"])
    assert now.replace(minute=0, second=0, microsecond=0) > datetime.fromisoformat(
        last["utc"]
    )
    assert (now - datetime.fromisoformat(last["utc"])).total_seconds() >= last[
        "retry_after"
    ]
    D.mkdir(exist_ok=True)
    target = D / "tiles.json"
    rows = read(target) if target.exists() else queue()
    with patch.object(p, "D", D), patch.object(p, "W", W), patch.object(
        p, "region", "AK"
    ):
        if not W.exists():
            p.stage("start")
        for r in rows:
            if r["status"] != "pending":
                continue
            if any(v.get("status") == 429 for v in history(D)):
                break
            print(r["tile"], p.guard(), flush=True)
            if not (W / "local.laz").exists():
                try:
                    fetch(r)
                except OSError as exc:
                    if str(exc) != "HTTP 429":
                        raise
                    save(target, throttled(rows, history(D)[-1]))
                    p.stage(r["tile"] + " stopped")
                    break
                save(target, rows)
            assert (
                hashlib.sha256((W / "local.laz").read_bytes()).hexdigest()
                == r["sha256"]
            )
            verify(r)
            save(target, rows)
            p.stage(r["tile"] + " checked and deleted")
            if r != rows[-1]:
                time.sleep(12)
        assert sum(v.get("bytes", 0) for v in history(D)) < 2 * p.GiB


if __name__ == "__main__":
    run()
