"""Save static aerial photos for every SnowRecon plot.

Plot Swipe used to append live Esri World Imagery exports beside the terrain
picture. iPhone Safari's advanced privacy protections block that third-party
host, so photo 2 and photo 3 showed a broken image. This script writes the
same two frames (a close view and a wider view) into docs/img/snowrecon/ as
JPEGs the page loads from its own origin.

Japan (Hokkaido and Iwate) uses GSI seamless aerial photos
(https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/), which the Geospatial
Information Authority of Japan publishes for reuse. Montana uses NAIP imagery
from the USGS National Map, which is a US government work. Each file is kept
under 400 KB.

    python3 scripts/snowrecon_aerial.py
    python3 scripts/snowrecon_merge.py

Re-running skips files that are already present.
"""
import io, json, math, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SNAPSHOT = os.path.join(ROOT, "data", "snowrecon_winners.json")
OUT_DIR = os.path.join(ROOT, "docs", "img", "snowrecon")
UA = "land-app snowrecon aerial"
LIMIT = 400 * 1024
# Close view ~350 m wide, wider view ~1.6 km. Same frames the live fallback used.
FRAMES = (("near", 0.35, 0.22, 18), ("far", 1.6, 1.0, 16))
GSI = "https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg"
NAIP = (
    "https://imagery.nationalmap.gov/arcgis/rest/services/"
    "USGSNAIPImagery/ImageServer/exportImage"
)


def bbox(lat, lon, w_km, h_km):
    dx = (w_km / 2) / (111.32 * math.cos(math.radians(lat)))
    dy = (h_km / 2) / 110.57
    return lon - dx, lat - dy, lon + dx, lat + dy


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise last


_tiles = {}
_tile_lock = threading.Lock()


def gsi_tile(z, x, y):
    key = (z, x, y)
    with _tile_lock:
        if key in _tiles:
            return _tiles[key]
    url = GSI.format(z=z, x=x, y=y)
    try:
        raw = fetch(url, tries=3)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        im = None
    with _tile_lock:
        _tiles[key] = im
    return im


def gsi_frame(lat, lon, w_km, h_km, zoom):
    minlon, minlat, maxlon, maxlat = bbox(lat, lon, w_km, h_km)
    x0, y_top = tile_xy(maxlat, minlon, zoom)
    x1, y_bot = tile_xy(minlat, maxlon, zoom)
    tx0, ty0 = math.floor(x0), math.floor(y_top)
    tx1, ty1 = math.floor(x1), math.floor(y_bot)
    if tx1 - tx0 > 8 or ty1 - ty0 > 8:
        raise RuntimeError(f"tile window too large z={zoom}")
    canvas = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (18, 22, 26))
    missing = 0
    total = 0
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            total += 1
            im = gsi_tile(zoom, tx, ty)
            if im is None:
                missing += 1
                continue
            canvas.paste(im, ((tx - tx0) * 256, (ty - ty0) * 256))
    if total and missing / total > 0.5:
        raise RuntimeError("most GSI tiles missing")
    left = int(round((x0 - tx0) * 256))
    top = int(round((y_top - ty0) * 256))
    right = int(round((x1 - tx0) * 256))
    bottom = int(round((y_bot - ty0) * 256))
    if right - left < 32 or bottom - top < 32:
        raise RuntimeError("crop too small")
    return canvas.crop((left, top, right, bottom))


def naip_frame(lat, lon, w_km, h_km):
    minlon, minlat, maxlon, maxlat = bbox(lat, lon, w_km, h_km)
    q = (
        f"bbox={minlon:.6f},{minlat:.6f},{maxlon:.6f},{maxlat:.6f}"
        "&bboxSR=4326&imageSR=4326&size=960,600&format=jpg&f=image"
        "&interpolation=RSP_Bilinear"
    )
    raw = fetch(NAIP + "?" + q)
    if not raw.startswith(b"\xff\xd8") or len(raw) < 8000:
        raise RuntimeError(f"NAIP reply is not a photo ({len(raw)} bytes)")
    return Image.open(io.BytesIO(raw)).convert("RGB")


def save_jpeg(im, path):
    im = im.convert("RGB")
    if im.width != 960 or im.height != 600:
        im = im.resize((960, 600), Image.Resampling.LANCZOS)
    chosen = None
    for q in (82, 74, 66, 58, 50, 42, 34):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
        chosen = buf.getvalue()
        if len(chosen) <= LIMIT:
            break
    else:
        smaller = im.resize((720, 450), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        smaller.save(buf, "JPEG", quality=50, optimize=True, progressive=True)
        chosen = buf.getvalue()
    if len(chosen) > LIMIT:
        raise RuntimeError(f"{len(chosen)} bytes exceeds {LIMIT}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(chosen)
    return len(chosen)


def one(plot, kind, w_km, h_km, zoom):
    pid = plot["id"]
    path = os.path.join(OUT_DIR, f"{pid}-{kind}.jpg")
    if os.path.isfile(path) and os.path.getsize(path) > 8000:
        return pid, kind, "skip", os.path.getsize(path)
    lat, lon = float(plot["lat"]), float(plot["lon"])
    try:
        if plot["country"] == "Japan":
            im = gsi_frame(lat, lon, w_km, h_km, zoom)
        elif plot["country"] == "USA":
            im = naip_frame(lat, lon, w_km, h_km)
        else:
            raise RuntimeError(f"no aerial source for {plot['country']}")
        n = save_jpeg(im, path)
    except Exception as e:
        raise RuntimeError(f"{pid} {kind}: {e}") from e
    return pid, kind, "wrote", n


def main():
    limit = None
    if len(sys.argv) > 1 and sys.argv[1] == "--limit":
        limit = int(sys.argv[2])
    plots = json.load(open(SNAPSHOT, encoding="utf-8"))["plots"]
    if limit:
        plots = plots[:limit]
    jobs = []
    for p in plots:
        for kind, w, h, z in FRAMES:
            jobs.append((p, kind, w, h, z))
    wrote = skipped = failed = 0
    failures = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(one, *job) for job in jobs]
        done = 0
        for fut in as_completed(futs):
            done += 1
            try:
                pid, kind, status, n = fut.result()
            except Exception as e:
                failed += 1
                failures.append(str(e))
                print(f"FAIL {e}", file=sys.stderr)
                continue
            if status == "wrote":
                wrote += 1
            else:
                skipped += 1
            if done % 20 == 0 or done == len(jobs):
                print(f"{done}/{len(jobs)} wrote {wrote} skipped {skipped} failed {failed}", file=sys.stderr)
    print(f"aerial: wrote {wrote}, skipped {skipped}, failed {failed}", file=sys.stderr)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
