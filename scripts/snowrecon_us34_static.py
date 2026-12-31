"""Static imagery corroboration only. Do not infer occupancy from pixels."""

import gzip
import hashlib
import io
import json

import numpy as np
import rasterio as rio
import requests
import shapely as sh
from rasterio.features import geometry_mask
from snowrecon_jeff_lpc import SRC, guard
from snowrecon_us34_follow import TILES, W, projected, read, save, tile_url

CATALOG = "https://planetarycomputer.microsoft.com/api/stac/v1/search?collections=naip&bbox=-115.46,40.67,-115.41,40.72&limit=25"


def fetch(url, headers=None):
    guard(5000000)
    meter = W / "imagery_bytes"
    with requests.get(url, headers=headers, timeout=45, stream=True) as r:
        if r.status_code != (206 if headers else 200):
            raise ValueError("imagery HTTP " + str(r.status_code))
        data = bytearray()
        for block in r.iter_content(65536):
            n = (int(meter.read_text()) if meter.exists() else 0) + len(block)
            if n > 180000000:
                raise RuntimeError("NAIP budget")
            meter.write_text(str(n))
            data.extend(block)
        return bytes(data)


class Ranges(io.RawIOBase):
    def __init__(self, url, size):
        self.url = url
        self.size = size
        self.pos = 0
        self.start = 0
        self.buf = b""

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.size][whence] + offset
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n < 0 or n > 8000000:
            raise ValueError("window reads only")
        end = self.size if n < 0 else min(self.size, self.pos + n)
        if end <= self.pos:
            return b""
        if self.pos < self.start or end > self.start + len(self.buf):
            self.start = self.pos
            stop = min(self.size, max(self.pos + 262144, end))
            self.buf = fetch(self.url, {"Range": f"bytes={self.pos}-{stop - 1}"})
        data = self.buf[self.pos - self.start : end - self.start]
        if len(data) != end - self.pos:
            raise ValueError("range")
        self.pos = end
        return data

    def readable(self):
        return True

    def seekable(self):
        return True


def inspect(stac):
    key = "NV023011011"
    file = W / (key + ".gz")
    if not file.exists():
        file.write_bytes(fetch(tile_url(key)))
    assert hashlib.sha256(file.read_bytes()).hexdigest() == TILES[key][1]
    lots = {
        k: projected("NV", sh.geometry.shape(v))
        for k, v in read(SRC / "elko_footprints.json").items()
    }
    pieces = {k: [] for k in lots}
    with gzip.open(file) as stream:
        for line in stream:
            g = sh.geometry.shape(json.loads(line)["geometry"])
            if not sh.box(-115.46, 40.67, -115.41, 40.72).intersects(g):
                continue
            p = projected("NV", sh.make_valid(g))
            for k, lot in lots.items():
                if lot.intersects(p):
                    pieces[k].append(p.intersection(lot))
    for lot, parts in pieces.items():
        if not parts:
            continue
        geom = sh.union_all(parts)
        print(lot, geom.area, len(parts), geom.bounds, flush=True)
        gg = projected("NV", geom.buffer(10), True)
        items = [
            t for t in stac["features"] if sh.geometry.shape(t["geometry"]).covers(gg)
        ]
        item = max(items, key=lambda t: t["properties"]["datetime"])
        a = item["assets"]["image"]
        url = a["href"]
        tok = json.loads(
            fetch("https://planetarycomputer.microsoft.com/api/sas/v1/token/naip")
        )["token"]
        signed = url + "?" + tok
        info = requests.head(signed, timeout=20)
        print(
            item["id"], info.status_code, info.headers.get("Content-Length"), flush=True
        )
        if info.status_code != 200:
            continue

        def opener(
            path, mode="rb", signed=signed, size=int(info.headers["Content-Length"])
        ):
            if not str(path).endswith("scene.tif"):
                raise FileNotFoundError()
            return Ranges(signed, size)

        with (
            rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),
            rio.open("scene.tif", opener=opener) as src,
        ):
            assert src.crs.to_epsg() == 32611 or src.crs.to_epsg() == 26911
            win = (
                rio.windows.from_bounds(*geom.buffer(12).bounds, src.transform)
                .round_offsets()
                .round_lengths()
            )
            print(src.count, src.colorinterp, win, flush=True)
            img = src.read([1, 2, 3, 4], window=win).astype(float)
            tr = src.window_transform(win)

            def metrics(poly, img=img, tr=tr):
                mask = geometry_mask([poly], img.shape[1:], tr, invert=True) & (
                    img.sum(axis=0) > 0
                )
                red, green, blue, nir = img[:, mask]
                return {
                    "pixels": int(mask.sum()),
                    "ndvi": float(np.mean((nir - red) / np.maximum(nir + red, 1))),
                    "rgb_brightness": float(np.mean((red + green + blue) / 3)),
                }

            data = {
                "image": url,
                "acquired": item["properties"]["datetime"],
                "bbox": list(gg.bounds),
                "inside": metrics(geom),
                "ring_10m": metrics(geom.buffer(10).difference(geom)),
            }
            save(W / (lot + ".naip"), data)
            from PIL import Image

            Image.fromarray(img[:3].transpose(1, 2, 0).astype("uint8")).save(
                W / (lot + ".png")
            )


def publish():
    from snowrecon_rule10_us34 import OUT, SITES, STATUS, strictest
    from snowrecon_us34_follow import decision

    path = OUT / "cards.js"
    cards = json.loads(
        path.read_text().removeprefix("export default ").strip().removesuffix(";")
    )
    for st, site in SITES.items():
        card = cards[site]
        card["sources"]["static_review"] = {
            "date": "2026-12-31",
            "permits": "not_available (USFS EDW and ArcGIS Hub)",
            "notes": "static.md",
            "lookup": "lookup.md",
        }
        if st == "NV":
            card["sources"]["static_review"].update(
                zoning="unresolved (NV GIS, state lands, Wayback)", naip=CATALOG
            )
        for lot, row in card["lots"].items():
            row["unresolved"] = [
                "Affiliation: manual registry check pending",
                "USFS special-use operating boundaries unavailable in static sources. OSM only.",
            ]
            if st == "NV":
                row["unresolved"].append(
                    "Elko zoning and recorded subdivision maps unavailable (county 403, no verified static replacement)"
                )
            if row["flags"]["footprint_m2"] > 0:
                evidence = read(W / (lot + ".naip"))
                evidence.update(
                    thumbnail=lot + ".png",
                    footprint_visible_on_NAIP="uncertain",
                    next_check="needs field check",
                )
                for k in ("ndvi", "rgb_brightness"):
                    evidence[k + "_difference"] = (
                        evidence["inside"][k] - evidence["ring_10m"][k]
                    )
                (OUT / (lot + ".png")).write_bytes((W / (lot + ".png")).read_bytes())
                row["naip"] = evidence
            row["outcome"] = decision(
                row["triggers"],
                row["operating_boundary_m"],
                row["subdivision"]["plat_hits"],
                row["community"]["destination_resort_hits"],
                row["unresolved"],
            )
        card["outcome"] = strictest(row["outcome"] for row in card["lots"].values())
        card["land_status"] = STATUS[card["outcome"]]
    path.write_text(
        "export default " + json.dumps(cards, indent=2, allow_nan=False) + ";\n"
    )


if __name__ == "__main__":
    import sys

    W.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["inspect"]:
        inspect(json.loads(fetch(CATALOG)))
    elif sys.argv[1:] == ["publish"]:
        publish()
    else:
        sys.exit("inspect | publish")
