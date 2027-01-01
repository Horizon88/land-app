"""Fill only the 168 missing endpoint lots. Never write to a shared DEM."""

import math, sys, os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import snowrecon_sweep100 as s
from snowrecon_sweep100 import (
    native,
    f,
    field,
    c,
    a,
    b,
    r,
    edge,
    sh,
    transform,
    D,
    US,
    read,
    save,
    np,
    patch,
)
from rasterio.mask import mask

prev = US / "corners97"
missing = {i: x for i, x in read(prev / "peaks.json").items() if "missing" in x}
assert len(missing) == 168


def source(tile, shapes):
    name = "USGS_13_" + tile + ".tif"
    shared = edge.mt.CACHE / "dem" / name
    if shared.exists():
        return shared
    file = s.W / name

    url = edge.mt.AWS + tile + "/" + name
    size = (
        file.stat().st_size
        if file.exists()
        else int(native.size(url).headers["Content-Length"])
    )
    tmp = file.with_suffix(".part")
    if file.exists():
        file.replace(tmp)
    with tmp.open("r+b" if tmp.exists() else "w+b") as out:
        out.truncate(size)

        def piece(pair):
            start, end = pair
            k = tmp.with_suffix("." + str(start) + "-" + str(end))
            if k.exists():
                return
            headers = dict(
                Range=f"bytes={start}-{end-1}", **{"Accept-Encoding": "identity"}
            )
            _, buf = native.chunk(
                "GET", url, headers, end - start, f"bytes {start}-{end-1}/{size}"
            )
            assert os.pwrite(out.fileno(), buf, start) == len(buf)
            k.touch()

        piece((0, 524288))
        pieces = set()
        with edge.rio.open(tmp) as ds:
            assert (
                ds.block_shapes[0][1] < ds.width and abs(ds.res[0] * 10800 - 1) < 0.001
            )
            h, w = ds.block_shapes[0]
            for g in shapes:
                window = edge.rio.features.geometry_window(ds, [g])
                for y in range(
                    int(window.row_off // h),
                    math.ceil((window.row_off + window.height) / h),
                ):
                    for x in range(
                        int(window.col_off // w),
                        math.ceil((window.col_off + window.width) / w),
                    ):
                        off = int(
                            ds.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0
                        )
                        length = int(
                            ds.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0
                        )
                        if length:
                            pieces.add((off, off + length))
        ranges = []
        have = [
            tuple(map(int, x.suffix[1:].split("-")))
            for x in s.W.glob(file.stem + ".[0-9]*")
        ]
        for start, end in sorted(pieces):
            if any(lo <= start and end <= hi for lo, hi in have):
                continue
            if (
                ranges
                and start - ranges[-1][1] < 1000
                and end - ranges[-1][0] < 6 * 2**20
            ):
                ranges[-1] = (ranges[-1][0], end)
            else:
                ranges.append((start, end))
        print(tile, len(ranges), sum(y - x for x, y in ranges), flush=True)
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(piece, ranges))
    tmp.replace(file)
    return file


def provisional(pt):
    fit = f.gate.site_fit(pt)
    floor = fit["floor_m"]
    if floor is None and fit["n"] >= 5:
        us = f.gate.us
        with patch.object(
            us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
        ):
            reg = us.sl.fit(us.floor(pt.y, pt.x, 60)["stations"])
        if (reg.get("slope") or 0) > 0:
            floor = (us.D_STAR - reg["intercept"]) / reg["slope"]
    return dict(**fit, provisional_m=floor)


def fill():
    s.setup("mt")
    lots = s.W / "lots"
    if not lots.exists():
        old = read(prev / "lots.json")
        rows = {}
        for chunk in a.chunks(sorted(missing), 40):
            d = c.query(
                "Unresolved MT lots",
                where="PARCELID IN (" + ",".join(map(repr, chunk)) + ")",
                outFields="PARCELID,PropType",
            )
            for x in d["features"]:
                i = x["properties"]["PARCELID"]
                assert x["properties"]["PropType"] in (
                    "Vacant Land",
                    "Improved Property",
                )
                rows[i] = dict(geometry=x["geometry"], nf_m=old[i]["nf_m"])
        assert rows.keys() == missing.keys()
        save(lots, rows)
    polygons = {i: sh.geometry.shape(x["geometry"]) for i, x in read(lots).items()}
    tiles = defaultdict(dict)
    for i, p in polygons.items():
        l, y0, h, y1 = p.bounds
        for lat in range(math.floor(y0), math.ceil(y1)):
            for lon in range(math.floor(l), math.ceil(h)):
                tiles[f"n{lat+1}w{-lon}"][i] = p
    tree = c.forest()
    maxima = defaultdict(list)
    for tile, geos in sorted(tiles.items()):
        file = source(tile, geos.values())
        with edge.rio.open(file) as ds:
            for i, g in geos.items():
                z, t = mask(ds, [g], crop=True, filled=False, indexes=1)
                if not z.count():
                    continue
                y, x = np.unravel_index(z.argmax(), z.shape)
                pt = sh.Point(t * (x + 0.5, y + 0.5))
                center = transform(edge.xy, pt)
                cell = transform(edge.xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
                gap = cell.distance(tree.geometries[tree.nearest(cell)])
                maxima[i].append(
                    dict(
                        tile=tile,
                        high_m=float(z.max()),
                        lat=pt.y,
                        lon=pt.x,
                        cell_gap_m=gap,
                        center_gap_m=center.distance(
                            tree.geometries[tree.nearest(center)]
                        ),
                    )
                )
    result = {}
    for i in sorted(missing):
        if not maxima[i]:
            result[i] = dict(status="no_10m_window", reason="no valid cell centre")
            continue
        x = result[i] = min(maxima[i], key=lambda m: (-m["high_m"], m["cell_gap_m"]))
        x["status"] = "beyond 5 m"
        if x["cell_gap_m"] <= 5:
            fit = x["fit"] = provisional(sh.Point(x["lon"], x["lat"]))
            x["status"] = (
                "under five stations"
                if fit["n"] < 5
                else "no positive fit" if fit["provisional_m"] is None else "rank"
            )
    save(D / "peaks.json", result)
    from collections import Counter

    print(Counter(x["status"] for x in result.values()), flush=True)
    c.groups()


def rank():
    s.setup("mt")
    peaks = read(D / "peaks.json")
    lots = read(s.W / "classified")
    geo = {i: c.geometry(x) for i, x in lots.items()}
    rows = []
    for ids in c.components(lots, geo):
        corners = [i for i in ids if peaks[i]["status"] == "rank"]
        if not corners:
            continue
        height = lambda i: peaks[i]["high_m"] - peaks[i]["fit"]["provisional_m"]
        high = max(corners, key=height)
        area = sh.union_all([geo[i] for i in ids]).area
        rows.append(
            dict(
                id=edge.bid("MT", ids),
                lots=ids,
                corner=high,
                area_m2=area,
                above_m=height(high),
                product=area * height(high),
                recorded_class=lots[high]["recorded_class"],
                known=bool(lots[high]["group"]),
            )
        )
    rows.sort(key=lambda x: -x["product"])
    top = [x for x in rows if x["known"]][:10]
    for j, x in enumerate(top):
        x["rank"] = j + 1
    save(D / "blocks.json", rows)
    save(s.W / "top", top)
    print(
        "ranked",
        len(rows),
        [(x["corner"], round(x["above_m"])) for x in top],
        flush=True,
    )
    c.rings()


def checks():
    s.setup("mt")
    assert len(list(field.blocks())) == len(read(s.W / "top"))
    if not (D / "land.json").exists():
        save(D / "operating-requests.json", r.log)
        field.screen()
        save(D / "mt-requests.json", r.log)
        (D / "operating-requests.json").unlink()
    s.setup("mt")
    field.layers()
    field.layouts()
    field.travel()


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
