"""Park all-start replay and supplemental Montana corner windows."""

import sys, hashlib, json, shutil
from unittest.mock import patch
import numpy as np
import snowrecon_native97 as native
import snowrecon_field97 as field
import snowrecon_corners97 as c
from snowrecon_field97 import f, b, a, r, US, sh, transform, edge, read, save, sp

D = US / "sweep100"
ROOT = r.ROOT / ".west/sweep100"
park = read(US / "site93/park.json")


def setup(stage):
    global W
    W = ROOT / stage
    for p in (W, D):
        p.mkdir(parents=True, exist_ok=True)
    r.budget = 2**30
    r.LOG = D / (stage + "-requests.json")
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
    )
    for m in (c, field, native):
        m.W = W
        m.D = D
    b.W = b.idaho.b.W = b.rb.W = f.n.WORK = f.n.audit.WORK = a.e.WORK = a.W = W
    b.rb.disk = a.e.guard = f.n.guard = f.n.audit.guard = b.idaho.b.disk = r.guard
    (W / "bytes").write_text("0")


def clean(stage):
    assert W == ROOT / stage
    before = r.guard()
    shutil.rmtree(W)
    save(
        D / (stage + "-disk.json"),
        dict(before=before, after=r.guard(), removed=not W.exists()),
    )


def prepare():
    setup("park")
    ids = {x["pid"] for x in park["ledger"].values()}
    if not (W / "parcels").exists():
        d = c.query(
            "Park footprints",
            where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
            outFields="PARCELID",
        )
        save(
            W / "parcels",
            {x["properties"]["PARCELID"]: x["geometry"] for x in d["features"]},
        )
    geo = read(W / "parcels")
    assert set(geo) == ids
    field.layers({i: c.geometry(dict(geometry=g)) for i, g in geo.items()})
    parts = {i: sh.from_wkb(a.land("MT", i)["private"]) for i in ids}
    shapes = {}
    for k, x in park["layouts"].items():
        p = max(
            sh.get_parts(sh.union_all([parts[i] for i in x["lots"]])),
            key=lambda q: q.area,
        )
        assert b.prev.fit(p) == x["fit"], k
        shapes[k] = sh.geometry.mapping(transform(edge.ll, p))
    save(W / "shapes", shapes)
    job = f.n.row("park", transform(edge.ll, sh.union_all(list(parts.values()))))
    save(W / "jobs", {"park": job})
    save(W / "park.json", [x["url"] for x in park["grid"]["windows"]])
    if not (W / "park.identity").exists():
        with patch.object(native.requests, "head", native.size), patch.object(
            f.n.audit, "fetch_range", native.chunk
        ):
            b.window("park")
    assert read(W / "park.info")["sha256"] == park["grid"]["sha256"]
    assert read(W / "park.identity") == park["identity"]


def all_starts(z, t, p, floor):
    mask = f.n.audit.geometry_mask([p], z.shape, t, invert=True)
    u, v, _, grade = f.gate.rt.links(z, mask, p, t)
    slope = a.e.slope(z, 3)
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[u] & band.flat[v] & (abs(grade) >= 15) & (abs(grade) <= 25)
    lo = np.where(grade[ok] > 0, u[ok], v[ok])
    hi = np.where(grade[ok] > 0, v[ok], u[ok])
    # #604: all downhill arcs strictly decrease in elevation, so each successor
    # already has its lowest reachable endpoint when its parent is visited.
    end = np.arange(z.size)
    for j in np.argsort(z.flat[hi]):
        h, l = hi[j], lo[j]
        if z.flat[end[l]] < z.flat[end[h]]:
            end[h] = end[l]
    starts = np.unique(hi)
    drops = z.flat[starts] - z.flat[end[starts]]
    best = np.argmax(drops)
    return dict(
        starts=len(starts),
        arcs=len(hi),
        ends=len(np.unique(end[starts])),
        below_floor_starts=int(sum(z.flat[starts] < floor)),
        reaching150=int(sum(drops >= 150)),
        return_m=float(drops[best]),
        start=int(starts[best]),
        end=int(end[starts[best]]),
        start_end_sha256=hashlib.sha256(
            np.column_stack((starts, end[starts])).astype("<i8").tobytes()
        ).hexdigest(),
    )


def sweep():
    setup("park")
    full = np.load(W / "park.npy", mmap_mode="r")
    grid = read(W / "park.info")
    digest = hashlib.sha256(full.tobytes()).hexdigest()
    assert digest == grid["sha256"] == park["grid"]["sha256"] and grid["missing"] == 0
    assert read(W / "park.identity") == park["identity"]
    x, y, X, Y = grid["bounds"]
    transform0 = f.n.audit.Affine(1, 0, x, 0, -1, Y)
    rows = {}
    for k, g in read(W / "shapes").items():
        old = park["layouts"][k]
        shape = sh.geometry.shape(g)
        fit = f.gate.site_fit(shape)
        assert fit == old["fit"]
        epsg, p, _ = f.gate.rt.project(f.n.row(k, shape))
        assert epsg == grid["epsg"]
        left, bottom, right, top = p.buffer(55).bounds
        i = max(0, int((Y - top) // 3) * 3)
        j = max(0, int((left - x) // 3) * 3)
        z = full[
            i : int(np.ceil((Y - bottom) / 3)) * 3,
            j : int(np.ceil((right - x) / 3)) * 3,
        ]
        t = transform0 * f.n.audit.Affine.translation(j, i)
        small = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
        t3 = t * f.n.audit.Affine.scale(3)
        a.e.reproject(
            z,
            small,
            src_transform=t,
            src_crs=epsg,
            dst_transform=t3,
            dst_crs=epsg,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=a.e.Resampling.bilinear,
        )
        result = all_starts(small.astype(float), t3, p, fit["floor_m"])
        print(k, result["starts"], result["return_m"], flush=True)
        assert result["return_m"] == old["measurement"]["return_m"]
        rows[k] = dict(
            **result,
            offset=[i, j],
            shape=small.shape,
            floor_m=fit["floor_m"],
            fit_sha256=hashlib.sha256(
                json.dumps(fit, sort_keys=True).encode()
            ).hexdigest(),
            short_m=150 - result["return_m"]
        )
    assert set(rows) == set(park["layouts"]) and not any(
        x["reaching150"] for x in rows.values()
    )
    save(
        D / "park.json",
        dict(
            grid_sha256=digest,
            identity=park["identity"],
            pair=park["pair"],
            layouts=rows,
            decision=park["decision"],
            skipped=park["skipped"],
        ),
    )
    clean("park")


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
