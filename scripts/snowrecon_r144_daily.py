"""Append one public JMA snow-depth analysis (not forecast) per JST day through March."""

from pathlib import Path
import datetime as dt, json, hashlib, math, shutil, io
from concurrent.futures import ThreadPoolExecutor
import requests
from PIL import Image

ROOT = Path.home() / ".cache/snowrecon/r144"
URL = "https://www.jma.go.jp/bosai/jmatile/data/snow/"
COLORS = {
    (180, 0, 104): 200,
    (255, 40, 0): 150,
    (255, 153, 0): 100,
    (250, 245, 0): 50,
    (255, 245, 0): 50,
    (0, 65, 255): 20,
    (33, 140, 255): 5,
    (160, 210, 255): 1,
    (242, 242, 255): 0,
}


def capture():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    if today > "2027-03-31":
        return
    folder = ROOT / "daily" / today
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "index.json"
    if output.exists():
        return

    def get(path):
        assert shutil.disk_usage(folder).free > 6 * 2**30
        url = URL + path
        page = requests.get(url, timeout=20, allow_redirects=False)
        if page.status_code != 200:
            raise RuntimeError(page.status_code)
        data = page.content
        (folder / path.replace("/", "-")).write_bytes(data)
        return data, dict(url=url, sha256=hashlib.sha256(data).hexdigest())

    raw, pin = get("targetTimes.json")
    time = next(
        t["basetime"]
        for t in json.loads(raw)
        if t["validtime"] == t["basetime"] and "snowd" in t["elements"]
    )
    groups = {}
    for key, (lon, lat) in json.loads((ROOT / "points.json").read_text()).items():
        x = (lon + 180) / 360 * 1024
        y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 512
        groups.setdefault((int(x), int(y)), {})[key] = (
            int(x % 1 * 256),
            int(y % 1 * 256),
        )

    def tile(item):
        (x, y), points = item
        data, p = get(f"{time}/none/{time}/surf/snowd/10/{x}/{y}.png")
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        rows = {}
        for k, pt in points.items():
            pixel = img.getpixel(pt)
            rows[k] = dict(
                pixel=pt,
                rgba=pixel,
                lower_cm=COLORS.get(pixel[:3]) if pixel[-1] else None,
            )
        return dict(**p, rows=rows)

    with ThreadPoolExecutor(3) as pool:
        tiles = list(pool.map(tile, groups.items()))
    output.write_text(
        json.dumps(dict(day=today, utc=time, index=pin, tiles=tiles), indent=2)
    )


if __name__ == "__main__":
    capture()
