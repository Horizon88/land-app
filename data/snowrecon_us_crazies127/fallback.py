from native127 import *
import re


def fill():
    if read(W / "grid0.info")["missing"]:
        olddata = {s: read(W / ("grid0." + s)) for s in ["json", "info", "identity"]}
        save(W / "grid0.first", olddata)
        urls = set(
            subprocess.check_output(
                [
                    "rg",
                    "--no-filename",
                    "-o",
                    r'https://prd-tnm.s3.amazonaws.com/[^" ]{1,145}USGS_1M_12_x51y507_MT_Statewide_Phase3_2021_B21.tif',
                    "docs/snowrecon_us",
                    "data",
                    "-g",
                    "*.json",
                ],
                text=True,
            ).splitlines()
        )
        assert len(urls) == 1
        for suffix in ("", ".info", ".identity", ".npy"):
            path = W / ("grid0" + suffix)
            if path.exists():
                src.clean(path)
        save(W / "grid0.json", sorted(urls))
    if not (W / "grid2.json").exists():
        # Query official project index using the projected bounds of the missing window.
        import xml.etree.ElementTree as ET
        from math import floor, ceil

        shape = sh.geometry.shape(read(W / "shapes")["319|base"])
        epsg, g, _ = mt.rt.project(mt.f.n.row("grid2", shape))
        x, y, X, Y = g.buffer(65).bounds
        assert (
            epsg == 32612
            and floor(x / 1e4) == floor(X / 1e4)
            and ceil(y / 1e4) == ceil(Y / 1e4)
        )
        prefix = (
            read(W / "grid1.json")[0].split(".com/")[1].split("USGS_")[0]
            + f"USGS_1M_12_x{floor(x/1e4)}y{ceil(Y/1e4)}_"
        )
        base = "https://prd-tnm.s3.amazonaws.com/"
        body = r.get("USGS project index", base, {"list-type": "2", "prefix": prefix})
        if body:
            urls = [
                base + k.text
                for k in ET.fromstring(body).findall(".//{*}Key")
                if k.text.endswith(".tif")
            ]
            if urls:
                save(W / "grid2.json", urls)
        if not (W / "grid2.json").exists():
            e.products()
    acquire()


if __name__ == "__main__":
    fill()
