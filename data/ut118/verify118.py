"""Count valid cells on the actual required footprint before removing native ranges."""

from desk118 import *
import rasterio


def audit():
    records = m.load("results")
    for r in m.load("desk"):
        k = r["key"]
        row = records[k]
        if "grid" not in row:
            continue
        gridinfo = row["grid"]
        x, bottom, right, y = gridinfo["bounds"]
        p = sh.geometry.shape(r["geometry"])
        mask = geometry_mask(
            [p.buffer(5)],
            (y - bottom, right - x),
            n.from_origin(x, y, 1, 1),
            invert=True,
        )
        assert int(mask.sum()) == gridinfo["required"]
        filled = np.zeros_like(mask)
        for w in gridinfo["windows"]:
            prod = next(q for q in row["products"] if q["url"] == w["url"])
            if "window" not in w:
                continue
            with rasterio.open(m.W / w["url"].split("/")[-1]) as ds:
                window = rasterio.windows.Window(*w["window"])
                t = ds.window_transform(window)
                i = round(y - t.f)
                j = round(t.c - x)
                z = ds.read(1, window=window, masked=True).filled(np.nan)
                sl = np.s_[i : i + len(z), j : j + z.shape[1]]
                valid = np.isfinite(z) & mask[sl]
                prod["valid_required_cells"] = int(valid.sum())
                prod["new_required_cells"] = int((valid & ~filled[sl]).sum())
                filled[sl] |= valid
        row["valid_required_cells"] = int(filled.sum())
        assert int((mask & ~filled).sum()) == gridinfo["missing"]
        if not row["valid_required_cells"]:
            assert "endpoints" not in row
        if "endpoints" in row:
            v = row["endpoints"]["supported"] or row["endpoints"]["longest"]
            row["margin_m"] = v["start_m"] - r["available_fit"]["floor_m"]
            row["short_m"] = 150 - v["return_m"]
    m.save("results", records)


if __name__ == "__main__":
    audit()
