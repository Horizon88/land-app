"""Reject non-unit source grids before the unmodified USGS identity replay."""

from snowrecon_remainder104 import (
    D,
    ThreadPoolExecutor,
    edge,
    f,
    json,
    meter,
    native,
    read,
    save,
    stage,
    transform,
)
from snowrecon_west104 import digest


def select():
    folder = stage("cascade")
    jobs = read(folder / "jobs")

    def products(item):
        i, job = item
        dst = folder / (i + ".catalog")
        if dst.exists():
            return
        if (folder / (i + ".json")).exists():
            save(dst, read(folder / (i + ".json")))
            return
        epsg, p, inv = f.gate.rt.project(job)
        area = transform(inv, p.buffer(500).envelope)
        for attempt in range(3):
            blob = meter.fetch(
                "USGS TNM",
                f.gate.rt.TNM,
                dict(
                    bbox=",".join(map(str, area.bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                    outputFormat="JSON",
                ),
            )
            if not blob or not blob.startswith(b"{"):
                continue
            data = json.loads(blob)
            if data["total"] == len(data["items"]):
                save(dst, sorted({v["downloadURL"] for v in data["items"]}))
                return
        raise OSError(i)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(products, jobs.items()))
    matrix = {}
    path = D / "west-products.json"
    info = read(path) if path.exists() else {}
    for i in jobs:
        urls = read(folder / (i + ".catalog"))
        for url in urls:
            if url in info:
                continue
            assert url.startswith("https://prd-tnm.s3.amazonaws.com/")
            size = int(native.size(url).headers["Content-Length"])
            header = native.chunk(
                "GET",
                url,
                {"Range": "bytes=0-524287"},
                524288,
                f"bytes 0-524287/{size}",
            )[1]
            sample = folder / "header.tif"
            with sample.open("wb") as stream:
                stream.write(header)
                stream.truncate(size)
            with edge.rio.open(sample) as ds:
                info[url] = dict(
                    crs=str(ds.crs),
                    res=list(ds.res),
                    unit=ds.res == (1, 1),
                    sha256=digest(header),
                )
                print(url.split("/")[-1], ds.res, flush=True)
            sample.unlink()
            save(path, info)
        save(folder / (i + ".json"), [url for url in urls if info[url]["unit"]])
        matrix[i] = urls
    save(D / "west-catalog.json", matrix)


if __name__ == "__main__":
    select()
