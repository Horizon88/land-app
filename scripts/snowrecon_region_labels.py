"""Move regional-map labels off the banner, the Hokkaido inset, and the scale bar.

The North 44 and Multi-Parcel regional slides draw a "where is it?" banner,
a locator inset, and a scale bar on top of the GSI English map. Ski and town
labels were placed without leaving those boxes clear, so a few names and
distances are covered. This rebuilds only the affected slides: it restores
the map under the old label, redraws the banner in its reserved corner, and
places the label in the nearest spot that misses the banner, inset, and scale.

    python3 scripts/snowrecon_region_labels.py
"""
import io
import json
import math
import os
import urllib.request

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DECKS = os.path.join(ROOT, "data", "snowrecon_decks.json")
OUT_DIR = os.path.join(ROOT, "docs", "img", "snowrecon")
UA = "land-app snowrecon region labels"
W, H = 960, 600

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_JP = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"

# Place line on the banner, read from the slides. metrics.municipality is
# only the town, not the gun+mura line the banner shows.
BANNER_PLACE = {
    "MP-02": "石狩市",
    "MP-12": "磯谷郡蘭越町",
    "MP-19": "島牧郡島牧村",
    "MP-20": "島牧郡島牧村",
    "N44-02": "幌加内町",
    "N44-04": "幌加内町",
    "N44-10": "枝幸町",
}

# Labels the review found covered. kind is "ski" (blue on white) or "town".
# place is where the new pill's top-left goes, chosen so it misses the banner,
# the inset, the scale bar, and the other labels already on that slide.
COVERED = {
    "MP-02": [("ski", "Ski: Mashike Choei Shokanbetsudake Ski Area · 17.6 km", (16, 58))],
    "MP-12": [("town", "Kuromatsunai · 23.2 km", (236, 524))],
    "MP-19": [("ski", "Ski: Suttsu Town Ski Area · 17.5 km", "left-of-banner")],
    "MP-20": [
        ("ski", "Ski: Suttsu Town Ski Area · 21.0 km", "left-of-banner"),
        ("town", "Suttsu · 22.3 km", "below-banner"),
    ],
    "N44-02": [("town", "Shibetsu · 23.0 km", "below-banner")],
    "N44-04": [("town", "Horokanai · 15.1 km", (230, 574))],
    "N44-10": [("town", "Esashi · 24.2 km", "below-banner")],
}

# Old pill rectangles to paint back to the map before the label is redrawn.
# Rectangles that cross the banner are fine: the banner is redrawn afterwards.
ERASE = {
    "MP-02": [(200, 8, 960, 72)],
    "MP-12": [(150, 512, 500, 558)],
    "MP-19": [(520, 4, 960, 84)],
    "MP-20": [(500, 4, 750, 78), (690, 68, 960, 114)],
    "N44-02": [(660, 48, 960, 124)],
    # Only the old town pill. The ski pill is removed separately and redrawn
    # above the scale bar; erasing y=570 across the ski pill clipped its border.
    "N44-04": [(145, 576, 430, 600)],
    "N44-10": [(660, 48, 960, 124)],
}


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


_tiles = {}


def fetch_tile(z, x, y):
    key = (z, x, y)
    if key in _tiles:
        return _tiles[key]
    url = f"https://cyberjapandata.gsi.go.jp/xyz/english/{z}/{x}/{y}.png"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        im = Image.open(io.BytesIO(r.read())).convert("RGB")
    _tiles[key] = im
    return im


def basemap(lat, lon, z=11, pad=40):
    """English map wider than the slide so a small centre offset still aligns."""
    width, height = W + pad * 2, H + pad * 2
    cx, cy = tile_xy(lat, lon, z)
    gx0, gy0 = cx * 256 - width / 2, cy * 256 - height / 2
    tx0, ty0 = math.floor(gx0 / 256), math.floor(gy0 / 256)
    tx1, ty1 = math.floor((gx0 + width - 1) / 256), math.floor((gy0 + height - 1) / 256)
    canvas = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (245, 242, 230))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            canvas.paste(fetch_tile(z, tx, ty), ((tx - tx0) * 256, (ty - ty0) * 256))
    left, top = int(round(gx0 - tx0 * 256)), int(round(gy0 - ty0 * 256))
    frame = canvas.crop((left, top, left + width, top + height))
    return frame, pad


def align(src, frame, pad):
    """Return a 960x600 basemap matched to src. Offset is the frame shift."""
    box = (260, 160, 720, 450)
    best = None
    for oy in range(-pad + 2, pad - 1, 2):
        for ox in range(-pad + 2, pad - 1, 2):
            crop = frame.crop((pad + ox + box[0], pad + oy + box[1], pad + ox + box[2], pad + oy + box[3]))
            diff = ImageChops.difference(src.crop(box), crop)
            score = sum(ImageStat.Stat(diff).mean) / 3
            if best is None or score < best[0]:
                best = (score, ox, oy)
    _, ox, oy = best
    fine = None
    for oy2 in range(oy - 1, oy + 2):
        for ox2 in range(ox - 1, ox + 2):
            crop = frame.crop((pad + ox2 + box[0], pad + oy2 + box[1], pad + ox2 + box[2], pad + oy2 + box[3]))
            diff = ImageChops.difference(src.crop(box), crop)
            score = sum(ImageStat.Stat(diff).mean) / 3
            if fine is None or score < fine[0]:
                fine = (score, ox2, oy2)
    score, ox, oy = fine
    if score > 16:
        raise RuntimeError(f"basemap did not line up (diff {score:.1f})")
    return frame.crop((pad + ox, pad + oy, pad + ox + W, pad + oy + H)), score


def solid_banner(src):
    px = src.load()
    dark = [[0] * W for _ in range(120)]
    for y in range(120):
        for x in range(480, W):
            r, g, b = px[x, y]
            if r < 95 and g < 95 and b < 105 and abs(r - g) < 18:
                dark[y][x] = 1
    pts = []
    for y in range(2, 108):
        for x in range(482, W - 2):
            if not dark[y][x]:
                continue
            n = 0
            for yy in range(y - 2, y + 3):
                n += sum(dark[yy][x - 2 : x + 3])
            if n >= 16:
                pts.append((x, y))
    if not pts:
        raise RuntimeError("no banner")
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    # A town pill under the banner can extend the solid block. Keep the
    # banner's own height, which is about 60px on every slide.
    y1 = min(y1, y0 + 58)
    return (x0 - 6, max(4, y0 - 4), min(W - 4, x1 + 6), y1 + 6)


def inset_box(src):
    """The locator is a black rectangle in the lower left. Stray road pixels
    must not stretch the box over the town label beside it."""
    px = src.load()
    cols = {}
    rows = {}
    for y in range(360, H - 2):
        for x in range(0, 280):
            r, g, b = px[x, y]
            if r < 28 and g < 28 and b < 28:
                cols[x] = cols.get(x, 0) + 1
                rows[y] = rows.get(y, 0) + 1
    if not cols:
        return None
    left = max((x for x in cols if x < 80), key=lambda x: cols[x], default=None)
    right = max((x for x in cols if 140 < x < 260), key=lambda x: cols[x], default=None)
    top = max((y for y in rows if y < 460), key=lambda y: rows[y], default=None)
    bottom = max((y for y in rows if y > 540), key=lambda y: rows[y], default=None)
    if None in (left, right, top, bottom) or cols[left] < 40 or cols[right] < 40:
        return None
    return (left, top, right + 2, bottom + 2)


def scale_box():
    # Every regional slide puts the 10 km bar in this corner.
    return (730, 542, W - 6, H - 4)


def intersects(a, b, pad=4):
    ax0, ay0, ax1, ay1 = a[0] - pad, a[1] - pad, a[2] + pad, a[3] + pad
    return not (ax1 < b[0] or b[2] < ax0 or ay1 < b[1] or b[3] < ay0)


def pill_size(text, font):
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tw = probe.textlength(text, font=font)
    return int(math.ceil(tw)) + 16, 26


def draw_pill(draw, box, text, kind):
    x0, y0, x1, y1 = box
    if kind == "ski":
        fill, outline, ink = (255, 255, 255), (25, 70, 160), (20, 55, 150)
        font = ImageFont.truetype(FONT, 15)
    else:
        fill, outline, ink = (255, 248, 220), (120, 96, 48), (45, 36, 12)
        font = ImageFont.truetype(FONT, 15)
    draw.rounded_rectangle((x0, y0, x1, y1), radius=7, fill=fill, outline=outline, width=1)
    draw.text((x0 + 8, y0 + 4), text, font=font, fill=ink)


def draw_banner(im, box, pid, place):
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(im)
    # Opaque. A translucent banner lets the label it is meant to reserve
    # space from show through the title.
    d.rounded_rectangle((x0, y0, x1, y1), radius=8, fill=(42, 42, 44))
    title_font = ImageFont.truetype(FONT_BOLD, 15)
    jp_font = ImageFont.truetype(FONT_JP, 14)
    lat_font = ImageFont.truetype(FONT, 14)
    d.text((x0 + 10, y0 + 6), f"{pid} · where is it?", font=title_font, fill=(255, 255, 255))
    d.text((x0 + 10, y0 + 30), place, font=jp_font, fill=(255, 255, 255))
    jp_w = d.textlength(place, font=jp_font)
    d.text((x0 + 10 + jp_w, y0 + 30), " · Hokkaido", font=lat_font, fill=(255, 255, 255))


# N44-04's ski pill ran into the scale bar (x >= 730). Lift the whole pill,
# including its blue marker, and stop it short of that bar.
SKI_REDRAW = {
    "N44-04": {
        "text": "Ski: Kokusetsu Horotachi Ski Area · 14.1 km",
        "body": (370, 546, 700, 584),
        "tail": (640, 546, 960, 598),
        "dot": (414, 561, 7),
        "at": (360, 512),
    },
}


def erase_rect(src, base, out, rect, inset):
    """Put the map back under an old pill. Inside the locator inset, copy a
    clean row of the inset instead of the regional basemap."""
    x0, y0, x1, y1 = rect
    sp, bp, op = src.load(), base.load(), out.load()
    donor_y = max(0, y0 - 10)
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            if inset and inset[0] <= x <= inset[2] and inset[1] <= y <= inset[3]:
                op[x, y] = sp[x, min(donor_y, inset[3])]
            else:
                op[x, y] = bp[x, y]


def clear_rect(base, out, rect):
    x0, y0, x1, y1 = rect
    out.paste(base.crop((x0, y0, x1, y1)), (x0, y0))


def draw_scale(draw):
    """The 10 km bar from the original N44-04 slide: gray backing, both ticks, caption.

    The left tick sits at x=757. Clearing the old ski pill had dropped the gray
    behind that tick and the first 33 px of the white line.
    """
    gray = (115, 115, 115)
    white = (255, 255, 255)
    draw.rectangle((751, 558, 946, 586), fill=gray)
    draw.line((757, 578, 941, 578), fill=white, width=3)
    draw.line((757, 571, 757, 586), fill=white, width=3)
    draw.line((940, 571, 940, 586), fill=white, width=3)
    font = ImageFont.truetype(FONT_BOLD, 16)
    draw.text((848, 562), "10 km", font=font, fill=white, anchor="ma")


def place_box(size, strategy, banner, inset, scale, occupied):
    tw, th = size
    reserved = [banner, scale]
    if inset:
        reserved.append(inset)
    # Keep labels off the plot target at the centre and off the yellow badge.
    reserved.append((430, 250, 620, 390))
    if isinstance(strategy, tuple):
        candidates = [strategy]
    elif strategy == "left-of-banner":
        candidates = [
            (banner[0] - 8 - tw, banner[1] + 8),
            (12, banner[3] + 10),
            (12, banner[3] + 10 + th + 8),
        ]
    elif strategy == "below-banner":
        candidates = [
            (banner[2] - tw, banner[3] + 8),
            (banner[0], banner[3] + 8),
            (banner[2] - tw, banner[3] + 8 + th + 6),
        ]
    else:
        raise RuntimeError(strategy)
    for x, y in candidates:
        box = (x, y, x + tw, y + th)
        if box[0] < 4 or box[1] < 4 or box[2] > W - 4 or box[3] > H:
            continue
        if any(intersects(box, r, pad=3) for r in reserved):
            continue
        if any(intersects(box, o, pad=3) for o in occupied):
            continue
        return box
    raise RuntimeError(f"no clear spot for {strategy}")


def repair(pid, card, src_path):
    src = Image.open(src_path).convert("RGB")
    frame, pad = basemap(card["lat"], card["lon"])
    base, score = align(src, frame, pad)
    banner = solid_banner(src)
    inset = inset_box(src)
    scale = scale_box()
    out = src.copy()
    for rect in ERASE[pid]:
        erase_rect(src, base, out, rect, inset)
    ski = SKI_REDRAW.get(pid)
    if ski:
        erase_rect(src, base, out, ski["body"], None)
        clear_rect(base, out, ski["tail"])
    # The banner is reserved chrome. Redraw it so text that crossed it is gone.
    draw_banner(out, banner, pid, BANNER_PLACE[pid])
    draw = ImageDraw.Draw(out)
    if ski:
        draw_scale(draw)
    font = ImageFont.truetype(FONT, 15)
    occupied = []
    if ski:
        dx, dy, radius = ski["dot"]
        draw.ellipse((dx - radius - 2, dy - radius - 2, dx + radius + 2, dy + radius + 2), fill=(255, 255, 255))
        draw.ellipse((dx - radius, dy - radius, dx + radius, dy + radius), fill=(0, 90, 210))
        box = (ski["at"][0], ski["at"][1], ski["at"][0] + pill_size(ski["text"], font)[0], ski["at"][1] + pill_size(ski["text"], font)[1])
        draw_pill(draw, box, ski["text"], "ski")
        occupied.append(box)
        occupied.append((dx - radius - 2, dy - radius - 2, dx + radius + 2, dy + radius + 2))
        for name, rect in (("banner", banner), ("scale", scale), ("inset", inset)):
            if rect and intersects(box, rect, pad=2):
                raise RuntimeError(f"{pid} ski pill still hits {name}")
        if inset:
            # The old town pill crossed the inset's lower edge. A near-white
            # sliver there is the pill, not the locator.
            ix0, iy0, ix1, iy1 = inset
            donor_y = max(iy0 + 4, iy1 - 28)
            opx = out.load()
            spx = src.load()
            bpx = base.load()
            for y in range(iy1 - 14, min(H, iy1 + 10)):
                for x in range(ix0 + 2, min(ix1 + 8, 228)):
                    r, g, b = opx[x, y]
                    if r > 245 and g > 245 and b > 245:
                        opx[x, y] = spx[x, donor_y] if y < iy1 else bpx[x, y]
    for kind, text, strategy in COVERED[pid]:
        box = place_box(pill_size(text, font), strategy, banner, inset, scale, occupied)
        draw_pill(draw, box, text, kind)
        occupied.append(box)
        # The new box must miss every reserved region.
        for name, rect in (("banner", banner), ("scale", scale), ("inset", inset)):
            if rect and intersects(box, rect, pad=2):
                raise RuntimeError(f"{pid} {text} still hits {name}")
    return out, score, banner, occupied


def _pill_pixel(rgb):
    r, g, b = rgb
    cream = r > 220 and g > 190 and b < 210 and r - b > 25
    ink = 25 < r < 110 and g < 90 and b < 70
    border = r < 45 and g < 45 and b < 45
    return cream or ink or border


def nudge_mp07(card, path):
    """Drop the Iwanai distance pill so the banner no longer covers its top-right."""
    src = Image.open(path).convert("RGB")
    frame, pad = basemap(card["lat"], card["lon"])
    base, score = align(src, frame, pad)
    out = src.copy()
    sp, bp, op = src.load(), base.load(), out.load()
    # Only the pill. Banner letters stay. Where the pill sat on the banner,
    # copy the banner from just above the pill.
    for y in range(58, 94):
        for x in range(630, 810):
            if not _pill_pixel(sp[x, y]):
                continue
            # Flat banner gray. Copying a nearby row smears the place-name glyphs.
            on_banner = x > 700 and y < 72
            op[x, y] = (75, 75, 75) if on_banner else bp[x, y]
    text = "Iwanai · 15.3 km"
    font = ImageFont.truetype(FONT, 15)
    tw, th = pill_size(text, font)
    box = (648, 76, 648 + tw, 76 + th)
    draw_pill(ImageDraw.Draw(out), box, text, "town")
    out.save(path, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"MP-07 align {score:.1f} label {box}", flush=True)


def main():
    import sys

    decks = {c["snowrecon_id"]: c for c in json.load(open(DECKS, encoding="utf-8"))["cards"]}
    want = sys.argv[1:] or list(COVERED)
    if "MP-07" in want:
        nudge_mp07(decks["MP-07"], os.path.join(OUT_DIR, "MP-07-region.jpg"))
        want = [pid for pid in want if pid != "MP-07"]
    for pid in want:
        path = os.path.join(OUT_DIR, f"{pid}-region.jpg")
        im, score, banner, boxes = repair(pid, decks[pid], path)
        # Same encoder the other SnowRecon slides use, without a 400 KB cap
        # that would resample a map full of fine contour lines.
        im.save(path, "JPEG", quality=82, optimize=True, progressive=True)
        print(f"{pid} align {score:.1f} banner {banner} labels {boxes} bytes {os.path.getsize(path)}", flush=True)


if __name__ == "__main__":
    main()
