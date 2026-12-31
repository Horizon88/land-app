"""Use only native-zone USGS 1 m tiles and the shared metered window reader."""

from layers66 import *
import snowrecon_exposure as e
from pathlib import Path
import subprocess

e.WORK = WORK
e.setup()


def private(r):
    return {i: sh.geometry.shape(g) for i, g in read(WORK / f"{r}.private").items()}


def approved(r):
    assert read(D / "fits.json")[SITES[r]["id"]]["floor_m"] is not None
    d = read(D / f"{r}.json")
    keys = [
        k
        for k, v in d["layouts"].items()
        if v["status"] == "eligible_for_lidar" and v["fit"]["floor_m"] is not None
    ]
    lots = set(i for k in keys for i in k.split("+"))
    assert all(
        d["lots"][i]["rule10"] == "unresolved" and d["lots"][i]["reason"] == "eligible"
        for i in lots
    )
    return lots


def acquire():
    jobs = {}
    for r in ORDER:
        lots = approved(r)
        raw = private(r)
        p = sh.union_all([raw[i] for i in sorted(lots)])
        k = f"dem{r}"
        jobs[k] = n.row(k, p)
        zone = n.w.projector(p.centroid.x)[2] % 100
        urls = [url for url in read(WORK / f"{r}.dem") if f"_1M_{zone}_" in url]
        save(WORK / f"{k}.json", urls)
        save(WORK / "jobs", jobs)
        subprocess.run(["df", "-k", "."], check=True)
        if urls:
            e.acquire(k)
        print(r, len(urls), flush=True)


if __name__ == "__main__":
    road = "tl_2025_49057_roads.zip"
    if not (WORK / road).exists():
        (WORK / road).write_bytes(
            get("https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + road).content
        )
    acquire()
