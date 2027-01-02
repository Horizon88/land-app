from screen128 import *
import rasterio as rio, numpy as np, math
from rasterio.warp import reproject, Resampling


def grids(parts):
    tiles = defaultdict(dict)
    outputs = {}
    for k, g in parts.items():
        x, y, X, Y = [
            fn(v / 10) * 10
            for fn, v in zip(
                [math.floor, math.floor, math.ceil, math.ceil],
                sp.upper_extent(g).bounds,
            )
        ]
        if (X - x) * (Y - y) > 800000000:
            continue
        z = np.full(((Y - y) // 10, (X - x) // 10), np.nan, "float32")
        t = rio.transform.from_origin(x, Y, 10, 10)
        outputs[k] = z, t
        ll = transform(edge.ll, sh.box(x, y, X, Y).buffer(100))
        for tile in edge.terrain_files(ll):
            tiles[tile][k] = dict(tiles=[tile], boxes=ll.bounds)
    ledger = load("tiles") if (m.D / "tiles.json").exists() else []
    for tile, jobs in tiles.items():
        assert m.stamp()["free_kib"] >= 6 * 2**20
        record = dict(tile=tile, start=m.stamp(), layouts=list(jobs))
        ledger.append(record)
        name = "USGS_13_" + tile + ".tif"
        src = next(
            (
                root / name
                for root in (old.v.c.DEM, old.v.a.W / "dem")
                if (root / name).exists()
            ),
            None,
        )
        record["cached"] = bool(src)
        own = m.W / tile / name
        try:
            if src is None:
                m.W.joinpath("jobs").write_text(json.dumps(jobs))
                old.v.W = m.W
                # A deleted sparse tile cannot reuse a previous range completion log.
                if not own.exists():
                    (m.W / (tile + ".log")).unlink(missing_ok=True)
                with run.live(), patch.object(
                    old.v, "guard", lambda: m.stamp()["free_kib"] * 1024
                ):
                    old.v.acquire(jobs, tile)
                src = own
            record["fetched"] = m.stamp()
            with rio.open(src) as ds:
                for k in jobs:
                    z, t = outputs[k]
                    reproject(
                        rio.band(ds, 1),
                        z,
                        dst_crs=5070,
                        dst_transform=t,
                        dst_nodata=np.nan,
                        init_dest_nodata=False,
                        resampling=Resampling.bilinear,
                    )
            record["used"] = m.stamp()
        except Exception as ex:
            import traceback

            traceback.print_exc()
            record["error"] = type(ex).__name__
            print(tile, type(ex).__name__, flush=True)
        finally:
            if own.exists() and not own.is_symlink():
                own.unlink()
                record["deleted"] = m.stamp()
            m.save("tiles", ledger)
    return outputs


def test_grid(g, z, t, fit):
    missing = int(np.count_nonzero(~np.isfinite(z)))
    if missing:
        return dict(status="incomplete terrain", missing=missing)
    result = dict(status="no connected descent", drop_m=None)
    for path in sp.paths(z, t, private=g, source_sha256=sp.source_hash(g)):
        d = path["drop_m"]
        rank = gate.shortlist(d, old.p.cal)
        if result["drop_m"] is None:
            result.update(
                drop_m=d,
                rank_m=rank["rank_m"],
                p90_m=d * old.p.cal["p90"],
                status="below shortlist",
            )
        if not rank["keep"]:
            break
        upper = gate.upper(z, t, path["cells"][0], fit["floor_m"], provisional=True)
        result["status"] = "upper short"
        if "upper" not in result or (upper.get("upper_m") or 0) > (
            result["upper"].get("upper_m") or 0
        ):
            result["upper"] = upper
        if upper["keep"]:
            result.update(
                status="shortlist",
                kept_m=d,
                upper=upper,
                line=sh.geometry.mapping(
                    sh.LineString(gate.rt.coords(t, path["cells"], z.shape))
                ),
            )
            break
    return result


def process():
    coarse = load("coarse") if (m.D / "coarse.json").exists() else {}
    coarse = {k: v for k, v in coarse.items() if v["status"] != "incomplete terrain"}
    parts = {
        i: sh.from_wkb(v) for i, v in read(m.W / "qualified").items() if i not in coarse
    }
    print("starting", len(parts), flush=True)
    outputs = grids(parts)
    results = coarse
    for k, (z, t) in outputs.items():
        if not np.isfinite(z).all():
            results[k] = dict(
                status="incomplete terrain", missing=int(np.sum(~np.isfinite(z)))
            )
        else:
            results[k] = test_grid(parts[k], z, t, load("layouts")[k]["pre"])
        print(k, results[k]["status"], results[k].get("drop_m"), flush=True)
        m.save("coarse", results)


if __name__ == "__main__":
    process()
