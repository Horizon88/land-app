"""Re-anchor only Carbon A. Preserve the original verified context photo."""

from survey import *
from pyproj import Geod
import snowrecon_cells120 as cells
import numpy as np
from rasterio.features import geometry_mask
from affine import Affine
import json


def update():
    folder = Path("docs/snowrecon_us/peaks120")
    maps, ledger = [read(folder / (n + ".json")) for n in ["peaks", "summits"]]
    key = "D-us-peaks118-29a31f0766ff9e93"
    record = ledger[key]
    card = maps["plots"][key]
    grid = read(W / "grid")
    x, _, _, y = grid["bounds"]
    tr = Affine(1, 0, x, 0, -1, y)
    raw = np.load(W / "wide.npy", mmap_mode="r")
    project = cells.project(4326, 32613)
    parcel = transform(project, t.shapes()["A"])
    mask = geometry_mask([parcel], raw.shape, tr, invert=True)
    r, col = map(
        int, np.unravel_index(np.where(mask, raw, -np.inf).argmax(), raw.shape)
    )
    xy = cells.project(32613, 4326)(*tr.__mul__((col + 0.5, r + 0.5)))
    assert list(xy) == read(prior / "native.json")[0]["high"]["point"]
    origin = dict(
        source="USGS WY SouthCentral 2020 · native 1 m",
        epsg=32613,
        affine=list(tr)[:6],
        cell=[r, col],
        point=xy,
        z=float(raw[r, col]),
        ties=int(((raw == raw[r, col]) & mask).sum()),
    )
    record["origin"] = card["origin"] = origin
    geod = Geod(ellps="WGS84")
    cells.W = W
    samples = []
    acquired = set()
    for n in record["alternatives"]:
        bearing, _, dist = geod.inv(*xy, *n["point"])
        n.update(bearing_deg=bearing % 360, distance_m=dist)
        for a, b in cells.tiles(sh.LineString([xy, n["point"]])):
            tile = cells.tilepath(a, b)
            if not tile.exists():
                acquired.add(tile)
                tile.write_bytes(
                    c.get(
                        f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{a}/{b}.png",
                        tag="summit profile",
                    ).content
                )
        n["profile"] = cells.profile(origin, n)
        lon, lat, _ = geod.fwd(*xy, bearing, 200)
        j, i = ~tr * project(lon, lat)
        samples.append(
            dict(
                gnis=n["gnis"],
                bearing_deg=bearing % 360,
                distance_m=dist,
                delta_200m=float(raw[int(i), int(j)] - raw[r, col]),
            )
        )
    n = record["alternatives"][0]
    assert n["gnis"] == "1588237" and n["profile"]["obstruction_m"] > 0
    card["peak"].update(n)
    card.update(
        basis="Native 1 m high cell · prepared (not yet reported)",
        reason="Elk Mountain is the nearest GNIS summit. The sampled profile is obstructed. Context photo only.",
    )
    save(E / "sector.json", samples)
    for name, data in [("peaks", maps), ("summits", ledger)]:
        (folder / (name + ".json")).write_text(
            json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n"
        )
    cleanup(acquired)
    print(n, samples)


def cleanup(acquired):
    events = []
    for tile in sorted(acquired):
        assert tile.parent == W and tile.name.startswith("t-")
        tile.unlink()
        events.append(dict(tile=tile.name, events=["fetched", "used", "deleted"]))
    save(E / "profiles.json", events)


if __name__ == "__main__":
    update()
