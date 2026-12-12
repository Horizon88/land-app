"""Slope-angle photo for every SnowRecon card, same frame as the close aerial.

Slope comes from a DEM. Japan uses GSI DEM5A tiles where they exist and the
10 m mesh (the published DEM10B layer, dem_png) everywhere else. Montana uses
AWS terrain tiles in Terrarium encoding, which are built from USGS 3DEP.
The shading sits semi-transparent on the close aerial: nothing under 25
degrees, then yellow-green, orange, red, purple, and near-black. The public
snapshot has a point, not a polygon, so the plot is a marker at that point.

    python3 scripts/snowrecon_slope.py
    python3 scripts/snowrecon_merge.py

Each JPEG stays under 400 KB. Re-running skips files already written.
"""
import io, json, math, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from snowrecon_aerial import LIMIT, OUT_DIR, SNAPSHOT, bbox, save_jpeg, tile_xy

UA = "land-app snowrecon slope"
W_KM, H_KM = 0.35, 0.22
Z = 15
GSI = "https://cyberjapandata.gsi.go.jp/xyz/{layer}/{z}/{x}/{y}.png"
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Hard classes, semi-transparent so the aerial still shows through.
BANDS = (
    (25, 30, (186, 206, 40, 145)),
    (30, 35, (240, 148, 28, 165)),
    (35, 40, (214, 40, 36, 175)),
    (40, 45, (142, 36, 186, 185)),
    (45, 91, (28, 0, 36, 210)),
)


def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(0.35 * (i + 1))
    raise last


_raw = {}
_lock = threading.Lock()


def raw_tile(url):
    with _lock:
        if url in _raw:
            return _raw[url]
    try:
        data = fetch(url, tries=3)
    except Exception:
        data = None
    with _lock:
        _raw[url] = data
    return data


def png_array(url):
    data = raw_tile(url)
    if not data:
        return None
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))


def decode_gsi(arr):
    r = arr[:, :, 0].astype(np.int32)
    g = arr[:, :, 1].astype(np.int32)
    b = arr[:, :, 2].astype(np.int32)
    x = (r << 16) + (g << 8) + b
    elev = np.where(x >= 8388608, (x - 16777216) * 0.01, x * 0.01).astype(np.float64)
    elev[(r == 128) & (g == 0) & (b == 0)] = np.nan
    return elev


def decode_terrarium(arr):
    r = arr[:, :, 0].astype(np.float64)
    g = arr[:, :, 1].astype(np.float64)
    b = arr[:, :, 2].astype(np.float64)
    return r * 256.0 + g + b / 256.0 - 32768.0


def window(lat, lon, z):
    minlon, minlat, maxlon, maxlat = bbox(lat, lon, W_KM, H_KM)
    x0, y_top = tile_xy(maxlat, minlon, z)
    x1, y_bot = tile_xy(minlat, maxlon, z)
    tx0, ty0 = math.floor(x0) - 1, math.floor(y_top) - 1
    tx1, ty1 = math.floor(x1) + 1, math.floor(y_bot) + 1
    return tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot


def stitch(urls_for_tile, tx0, ty0, tx1, ty1, decode):
    h = (ty1 - ty0 + 1) * 256
    w = (tx1 - tx0 + 1) * 256
    elev = np.full((h, w), np.nan, np.float64)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            arr = png_array(urls_for_tile(tx, ty))
            if arr is None:
                continue
            block = decode(arr)
            y0, x0 = (ty - ty0) * 256, (tx - tx0) * 256
            elev[y0 : y0 + 256, x0 : x0 + 256] = block
    return elev


def japan_elev(lat, lon):
    tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot = window(lat, lon, Z)
    elev = np.full(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), np.nan)
    fill_dem10(elev, tx0, ty0, tx1, ty1)
    fine = stitch(
        lambda tx, ty: GSI.format(layer="dem5a_png", z=Z, x=tx, y=ty),
        tx0, ty0, tx1, ty1, decode_gsi,
    )
    use = np.isfinite(fine)
    elev[use] = fine[use]
    return elev, (x0, y_top, x1, y_bot, tx0, ty0)


def quad_from_z14(arr, tx, ty):
    """256px of a z=15 tile from the matching half of a z=14 DEM, nearest."""
    e = decode_gsi(arr)
    r0, c0 = (ty % 2) * 128, (tx % 2) * 128
    src = e[r0 : r0 + 128, c0 : c0 + 128]
    return np.repeat(np.repeat(src, 2, axis=0), 2, axis=1)


def fill_dem10(elev, tx0, ty0, tx1, ty1):
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            arr = png_array(GSI.format(layer="dem_png", z=Z - 1, x=tx // 2, y=ty // 2))
            if arr is None:
                continue
            up = quad_from_z14(arr, tx, ty)
            y0, x0 = (ty - ty0) * 256, (tx - tx0) * 256
            block = elev[y0 : y0 + 256, x0 : x0 + 256]
            miss = ~np.isfinite(block)
            block[miss] = up[miss]
            elev[y0 : y0 + 256, x0 : x0 + 256] = block


def montana_elev(lat, lon):
    tx0, ty0, tx1, ty1, x0, y_top, x1, y_bot = window(lat, lon, Z)
    elev = stitch(
        lambda tx, ty: TERRARIUM.format(z=Z, x=tx, y=ty),
        tx0, ty0, tx1, ty1, decode_terrarium,
    )
    if np.isfinite(elev).mean() < 0.5:
        # Drop a zoom and expand each parent tile into the z=15 grid.
        elev[:] = np.nan
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                arr = png_array(TERRARIUM.format(z=Z - 1, x=tx // 2, y=ty // 2))
                if arr is None:
                    continue
                e = decode_terrarium(arr)
                r0, c0 = (ty % 2) * 128, (tx % 2) * 128
                up = np.repeat(np.repeat(e[r0 : r0 + 128, c0 : c0 + 128], 2, 0), 2, 1)
                y0, x0p = (ty - ty0) * 256, (tx - tx0) * 256
                elev[y0 : y0 + 256, x0p : x0p + 256] = up
    return elev, (x0, y_top, x1, y_bot, tx0, ty0)


def slope_deg(elev, lat, z):
    m = 156543.03392 * math.cos(math.radians(lat)) / (2 ** z)
    gy, gx = np.gradient(elev, m)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def colorize(slope):
    rgba = np.zeros(slope.shape + (4,), np.uint8)
    finite = np.isfinite(slope)
    for lo, hi, col in BANDS:
        m = finite & (slope >= lo) & (slope < hi)
        rgba[m] = col
    return rgba


def crop_resize(arr, frame, out_wh):
    x0, y_top, x1, y_bot, tx0, ty0 = frame
    left = int(round((x0 - tx0) * 256))
    top = int(round((y_top - ty0) * 256))
    right = int(round((x1 - tx0) * 256))
    bottom = int(round((y_bot - ty0) * 256))
    left = max(0, min(left, arr.shape[1] - 2))
    top = max(0, min(top, arr.shape[0] - 2))
    right = max(left + 2, min(right, arr.shape[1]))
    bottom = max(top + 2, min(bottom, arr.shape[0]))
    chip = arr[top:bottom, left:right]
    im = Image.fromarray(chip, "RGBA")
    return im.resize(out_wh, Image.Resampling.BILINEAR)


def legend(draw, font):
    rows = [
        ("< 25°", None),
        ("25–30", BANDS[0][2]),
        ("30–35", BANDS[1][2]),
        ("35–40", BANDS[2][2]),
        ("40–45", BANDS[3][2]),
        ("45°+", BANDS[4][2]),
    ]
    pad, sw, gap = 8, 16, 4
    line = 18
    tw = max(draw.textlength(t, font=font) for t, _ in rows)
    box_w = int(pad * 2 + sw + 6 + tw)
    box_h = int(pad * 2 + line * len(rows) - gap)
    x, y = 12, 12
    draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=6, fill=(10, 14, 18, 210))
    for i, (text, col) in enumerate(rows):
        yy = y + pad + i * line
        if col is None:
            draw.rectangle((x + pad, yy + 2, x + pad + sw, yy + 2 + sw), outline=(220, 220, 220), width=1)
        else:
            draw.rectangle((x + pad, yy + 2, x + pad + sw, yy + 2 + sw), fill=col[:3])
        draw.text((x + pad + sw + 6, yy), text, font=font, fill=(240, 240, 240))


def marker(draw, w, h):
    cx, cy, r = w // 2, h // 2, 8
    draw.ellipse((cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), fill=(0, 0, 0))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255))
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(20, 20, 20))


def one(plot):
    pid = plot["id"]
    path = os.path.join(OUT_DIR, f"{pid}-slope.jpg")
    near = os.path.join(OUT_DIR, f"{pid}-near.jpg")
    if os.path.isfile(path) and os.path.getsize(path) > 8000:
        return pid, "skip", os.path.getsize(path)
    if not os.path.isfile(near):
        raise RuntimeError(f"{pid} missing close aerial")
    lat, lon = float(plot["lat"]), float(plot["lon"])
    if plot["country"] == "Japan":
        elev, frame = japan_elev(lat, lon)
    elif plot["country"] == "USA":
        elev, frame = montana_elev(lat, lon)
    else:
        raise RuntimeError(f"{pid} no DEM source")
    if np.isfinite(elev).mean() < 0.3:
        raise RuntimeError(f"{pid} DEM mostly empty")
    slope = slope_deg(elev, lat, Z)
    rgba = colorize(slope)
    base = Image.open(near).convert("RGBA")
    over = crop_resize(rgba, frame, base.size)
    out = Image.alpha_composite(base, over).convert("RGBA")
    draw = ImageDraw.Draw(out)
    font = ImageFont.truetype(FONT, 15)
    from snowrecon_outlines import decorate, load_outlines
    decorate(out, plot, "near", load_outlines())
    legend(draw, font)
    n = save_jpeg(out.convert("RGB"), path)
    return pid, "wrote", n


def main():
    plots = json.load(open(SNAPSHOT, encoding="utf-8"))["plots"]
    if len(sys.argv) > 1 and sys.argv[1] == "--ids":
        want = set(sys.argv[2].split(","))
        plots = [p for p in plots if p["id"] in want]
    wrote = skipped = failed = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(one, p) for p in plots]
        done = 0
        for fut in as_completed(futs):
            done += 1
            try:
                pid, status, n = fut.result()
            except Exception as e:
                failed += 1
                print(f"FAIL {e}", file=sys.stderr)
                continue
            wrote += status == "wrote"
            skipped += status == "skip"
            if done % 20 == 0 or done == len(plots):
                print(
                    f"{done}/{len(plots)} wrote {wrote} skipped {skipped} failed {failed}",
                    file=sys.stderr,
                )
    print(f"slope: wrote {wrote}, skipped {skipped}, failed {failed}", file=sys.stderr)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
