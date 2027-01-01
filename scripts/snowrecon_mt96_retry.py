"""Use the verified enclosing DEM for smaller footprints. Check the expanded windows independently."""

from snowrecon_mt96 import D, site, stage, f, save, read, sh, transform, base, native
from concurrent.futures import ThreadPoolExecutor
import json, re


def retry():
    folder = stage("options")
    jobs = read(folder / "jobs")
    # Derive nominal 10 km tile footprints from the verified USGS product IDs.
    tiles = []
    for url in site["products"]:
        match = re.search(r"1M_12_x(\d+)y(\d+)_", url)
        if match:
            x, y = (int(n) * 10000 for n in match.groups())
            tiles.append(sh.box(x, y - 10000, x + 10000, y))
    covered = sh.union_all(tiles)

    def products(pair):
        i, job = pair
        dst = folder / (i + ".json")
        if dst.exists():
            return
        epsg, p, inv = f.gate.rt.project(job)
        # A north extension stays on the same x48/y505 native product.
        # Require the standard pixel identity and missing-cell checks on every window.
        if sh.box(*site["native"]["bounds"]).covers(p.buffer(55)) or covered.covers(
            p.buffer(55)
        ):
            save(dst, site["products"])
            return
        for pad in [500, 510, 550]:
            area = transform(inv, p.buffer(pad).envelope)
            blob = base.meter.fetch(
                "USGS TNM extended",
                f.gate.rt.TNM,
                dict(
                    bbox=",".join(map(str, area.bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            )
            if blob and blob.startswith(b"{"):
                data = json.loads(blob)
                if data.get("total") and data["total"] == len(data["items"]):
                    save(dst, sorted({v["downloadURL"] for v in data["items"]}))
                    return

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(products, jobs.items()))
    native.run()
    rows = read(folder / "layouts")
    rows.update(read(folder / "measured"))
    save(D / "options.json", rows)


if __name__ == "__main__":
    retry()
