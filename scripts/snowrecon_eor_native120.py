"""Direct USGS native range reads, shared 3 m endpoint policy."""

from snowrecon_eor_land120 import *
from snowrecon_grant_native118 import utm, Transformer, rio, geometry_mask, np
from snowrecon_stops110 import stops, route_grid
import snowrecon_neighbour_evidence as n
from snowrecon_id83 import travel
import hashlib

inv = Transformer.from_crs(26911, 4326, always_xy=True).transform


@lru_cache(None)
def landmap(code):
    return {k: sh.from_wkb(v) for k, v in read(W / ("land" + code)).items()}


def polygon(row):
    return sh.union_all([landmap(row["code"])[k] for k in row["lots"]])


def catalog(row):
    bbox = transform(fs.ll, polygon(row).buffer(12)).bounds
    d = get(
        "https://tnmaccess.nationalmap.gov/api/v1/products",
        "TNM " + row["id"],
        dict(
            bbox=",".join(map(str, bbox)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        ),
    )
    assert len(d["items"]) == d["total"]
    return [
        dict(
            url=v["downloadURL"],
            valid_metadata=v.get("validCellCount"),
            bounds=v["boundingBox"],
        )
        for v in d["items"]
    ]


def fetch(url, a, b):
    assert url.startswith("https://prd-tnm.s3.amazonaws.com/") and "USGS_1M_11_" in url
    p = D / "disk.json"
    log = read(p)
    guard = df()
    size = b - a + 1
    if (
        guard["free"] < 6 * 2**30
        or size + sum(x["bytes"] for x in log["requests"]) > 2**30
    ):
        raise RuntimeError("meter")
    if any(
        x.get("status") in (401, 403, 429)
        and x.get("host") == "prd-tnm.s3.amazonaws.com"
        for x in log["requests"]
    ):
        raise RuntimeError("held host")
    row = dict(
        guard,
        kind="native 1 m",
        bytes=0,
        url=url,
        host="prd-tnm.s3.amazonaws.com",
        span=[a, b],
    )
    log["requests"].append(row)
    try:
        with requests.get(
            url,
            headers={"Range": f"bytes={a}-{b}"},
            stream=True,
            allow_redirects=False,
            timeout=60,
        ) as res:
            row["status"] = res.status_code
            if res.status_code != 206:
                raise RuntimeError("range unavailable")
            assert res.headers["Content-Range"].startswith(f"bytes {a}-{b}/")
            buf = res.raw.read(size)
            row["bytes"] = len(buf)
            assert len(buf) == size
            return int(res.headers["Content-Range"].split("/")[-1]), buf
    finally:
        save(p, log)


def tile(v, p):
    u = v["url"]
    path = W / u.split("/")[-1]
    if not path.exists():
        size, buf = fetch(u, 0, 262143)
        with path.open("wb") as f:
            f.truncate(size)
            f.write(buf)
    ledger = W / (path.name + ".spans")
    done = read(ledger) if ledger.exists() else []
    with rio.open(path) as src:
        assert (
            src.crs.to_epsg() == 26911 and src.res == (1, 1) and src.nodata is not None
        )
        spans = []
        clip = p.envelope.buffer(12)
        if not clip.intersects(sh.box(*src.bounds)):
            return None
        for (y, x), win in src.block_windows(1):
            if not clip.intersects(sh.box(*src.window_bounds(win))):
                continue
            off = int(src.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
            size = int(src.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
            if (
                off
                and size
                and not any(a <= off and off + size - 1 <= b for a, b in done)
            ):
                spans.append((off, off + size - 1))
    ranges = []
    for a, b in sorted(spans):
        if ranges and a - ranges[-1][1] < 135000 and b - ranges[-1][0] < 8000000:
            ranges[-1][1] = b
        else:
            ranges.append([a, b])
    with path.open("r+b") as f:
        for a, b in ranges:
            _, buf = fetch(u, a, b)
            f.seek(a)
            f.write(buf)
            f.flush()
            done.append([a, b])
            save(ledger, done)
    return path


def grid(row):
    p = transform(utm, polygon(row))
    x, y, X, Y = p.bounds
    left = 3 * np.floor((x - 9) / 3)
    top = 3 * np.ceil((Y + 9) / 3)
    t = rio.transform.from_origin(left, top, 1, 1)
    z = np.full((int(top - y) + 10, int(X - left) + 10), np.nan, dtype="float32")
    mask = geometry_mask([p], z.shape, t, invert=True)
    for v in row["products"]:
        if v["valid_metadata"] == 0:
            continue
        path = tile(v, p)
        if path is None:
            continue
        with rio.open(path) as src:
            assert src.transform.a == 1 and src.transform.e == -1
            col, r = (~src.transform) * (left, top)
            v["alignment_m"] = max(abs(round(col) - col), abs(round(r) - r))
            assert v["alignment_m"] < 0.001
            if not np.isfinite(z).any():
                t = src.window_transform(
                    rio.windows.Window(round(col), round(r), z.shape[1], z.shape[0])
                )
                mask = geometry_mask([p], z.shape, t, invert=True)
            a = src.read(
                1,
                window=rio.windows.Window(round(col), round(r), z.shape[1], z.shape[0]),
                boundless=True,
                masked=True,
            ).filled(np.nan)
            v["valid"] = int(np.isfinite(a[mask]).sum())
            # Adjacent USGS tiles overlap. Preserve first valid sample on the original lattice.
            np.copyto(z, a, where=~np.isfinite(z))
    return z, t, p, mask


def measure(row):
    z, t, p, mask = grid(row)
    row.update(
        valid=int(np.isfinite(z[mask]).sum()),
        cells=int(mask.sum()),
        transform=list(t)[:6],
    )
    if not row["valid"]:
        return "no_valid_product"
    if not np.isfinite(z[geometry_mask([p.buffer(5)], z.shape, t, invert=True)]).all():
        return "incomplete native coverage"
    row["sha256"] = hashlib.sha256(z[mask].tobytes()).hexdigest()
    floor = row["fit"]["floor_m"]
    row.update(max_m=float(z[mask].max()), min_m=float(z[mask].min()))
    a, b = route_grid(z, t, 26911)
    geo = transform(inv, p)
    roads = n.roads(geo, geo.centroid.x)
    if roads is None:
        return "road cache missing"
    result = row["stops"] = stops(a, b, p, roads, floor)
    for key in ["longest", "inside", "closest", "best"]:
        r = result[key]
        if r:
            r.update(
                start_m=float(a.flat[r["start_cell"]]),
                margin_m=float(a.flat[r["start_cell"]]) - floor,
            )
    best = result["longest"]
    if result["above_within"]:
        return "further gates required"
    if best is None:
        return "no return"
    if best["drop_m"] < 145:
        return "return short"
    if best["margin_m"] < 0:
        return "start below floor"
    if best["road_m"] > 1000:
        return "road review"
    return "discretion review"


def run(rows, name):
    out = []
    for r in rows:
        assert r["fit"]["status"] == "qualified"
        row = {k: r[k] for k in ("code", "id", "lots", "fit")}
        out.append(row)
        try:
            cache = W / (row["id"] + ".tnm")
            if not cache.exists():
                save(cache, catalog(row))
            row["products"] = read(cache)
            row["outcome"] = measure(row) if row["products"] else "no_valid_product"
        except (requests.RequestException, RuntimeError) as ex:
            row["outcome"] = str(ex) if type(ex) == RuntimeError else type(ex).__name__
        save(D / (name + ".json"), out)
        print(row["id"], row["outcome"], row.get("valid"), flush=True)
    if rows:
        trips = travel({r["id"]: transform(fs.ll, polygon(r)) for r in rows})
        for r in out:
            r["travel"] = trips[r["id"]]
        save(D / (name + ".json"), out)


def prior():
    rows = [
        dict(r, code=k, id="P" + "-".join(r["lots"]))
        for k in COUNTIES
        for r in load("reported", k)
        if r["status"] == "qualified"
    ]
    run(rows, "priority")


if __name__ == "__main__":
    prior()
