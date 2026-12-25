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
import json, os, sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from snowrecon_aerial import OUT_DIR, SNAPSHOT, save_jpeg

from snowrecon_dem import Z, japan_elev, montana_elev, slope_deg

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Hard classes, semi-transparent so the aerial still shows through.
BANDS = (
    (25, 30, (186, 206, 40, 145)),
    (30, 35, (240, 148, 28, 165)),
    (35, 40, (214, 40, 36, 175)),
    (40, 45, (142, 36, 186, 185)),
    (45, 91, (28, 0, 36, 210)),
)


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
