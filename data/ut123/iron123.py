"""Sample the archived native product on the original aligned analysis grid."""

from lane123 import *
import native121 as native, rasterio as rio, numpy as np
from rasterio.warp import reproject, Resampling


def run():
    a = read("docs/snowrecon_us/weber-capacity/UT-IRON-D-0316-0319-0000.json")
    keys = [k.split("|")[-1] for k in read("data/ut121/backlog.json")["iron"]]
    lines = [a["layouts"][k]["traces"]["return_line"] for k in keys]
    assert all(q == lines[0] for q in lines)
    line = f.transform(f.grid.xy, f.sh.LineString(lines[0]))
    src = next(
        r for r in a["dem"]["windows"] if r["added_3m"] and "x32y416" in r["url"]
    )
    x, _, _, y = a["dem"]["bounds"]
    rec = dict(url=src["url"], cached_bytes=0, start=m.stamp(), layouts=keys)
    with native.tiles(rec) as window:
        path = window(src["url"], 0, 131071)
        with rio.open(path) as ds:
            l, b, r, t = line.buffer(15).bounds
            w = (
                rio.windows.from_bounds(l, b, r, t, ds.transform)
                .round_offsets()
                .round_lengths()
            )
            bh, bw = ds.block_shapes[0]
            todo = [
                native.n.mosaic.span(ds, i, j)
                for i in range(w.col_off // bw, (w.col_off + w.width - 1) // bw + 1)
                for j in range(w.row_off // bh, (w.row_off + w.height - 1) // bh + 1)
            ]
        list(native.Serial().map(lambda span: window(src["url"], *span), todo))
        with rio.open(path) as ds:
            assert ds.res == (1, 1) and ds.crs.to_epsg() == 26912
            raw = ds.read(1, window=w, masked=True).filled(np.nan)
            source = rio.windows.Window(*src["window"])
            grid = np.full((source.height, source.width), np.nan, dtype="float32")
            i = w.row_off - source.row_off
            j = w.col_off - source.col_off
            grid[i : i + w.height, j : j + w.width] = raw
            x, b, r, y = a["dem"]["bounds"]
            z = np.full(((y - b) // 3, (r - x) // 3), np.nan, dtype="float32")
            reproject(
                grid,
                z,
                src_transform=ds.window_transform(source),
                src_crs=ds.crs,
                dst_transform=rio.transform.from_origin(x, y, 3, 3),
                dst_crs=32612,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            heights = [
                float(z[round((y - Y) / 3 - 0.5), round((X - x) / 3 - 0.5)])
                for X, Y in (line.coords[0], line.coords[-1])
            ]
            rec.update(
                heights=heights,
                drop_m=heights[0] - heights[1],
                floor_m=a["fit"]["floor_m"],
                margin_m=heights[0] - a["fit"]["floor_m"],
                used=m.stamp(),
            )
    assert not path.exists()
    rec.update(deleted=m.stamp(), identity="unresolved", brian_head="unresolved")
    print(heights, rec["drop_m"], rec["margin_m"], flush=True)
    assert all(rec["drop_m"] == a["layouts"][k]["return_m"] for k in keys)
    m.save("iron", rec)


if __name__ == "__main__":
    with live(), patch.object(native, "m", m), patch.object(
        native.n.lidar, "get", requests.get
    ), patch.object(native.n.lidar, "W", m.W):
        run()
