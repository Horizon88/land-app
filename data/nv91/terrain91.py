"""Fetch missing locked USGS 1/3 arc-second cores only. Preserve shared inputs."""

from union90 import *
import windows74 as win
import snowrecon_search_gate2_private as private
import rasterio, numpy as np
import sys

sys.path.insert(0, "data/gate74d")
import scan

D = Path("data/nv91")
archive = read("data/nv90/review.json")
win.WORK = W


def tile(r):
    p = win.dest("NV", r)
    shared = Path(".west/d74") / p.name
    return shared if shared.exists() else p


def fetch(r):
    if not tile(r).exists() and archive["windows"][r["order"]]["area_m2"]:
        win.fetch(("NV", r))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        3
    ) as pool:
        list(pool.map(fetch, queue))
