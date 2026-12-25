"""Refresh the 27 legacy point lookups. Run from the repo root before polygon generation."""
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mapbox_vector_tile
import requests
from pmtiles.reader import Reader
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union

from snowrecon_inputs import stamped
from snowrecon_outlines import MT_QUERY, PMTILES, mvt_shape, xyz
from snowrecon_polygons import listings

OUTPUT = Path("data/snowrecon_legacy.json")
UNITS = """MT-U03 MT-U04 MT-U05 MT-U12 MT-U14 MT-U15 MT-U16 MT-U17 MT-U18
MT-U20 MT-U21 MT-U23 MT-U24 MT-U25 MT-U27 MT-U28 MT-U29 NT1-12 NT2-05v
PF-012 PF-221 PF-234 PF-241 PF-243 W1-03 W5-07 W7-02""".split()


def read_range(offset, size):
    response = requests.get(PMTILES, timeout=45, headers={
        "Range": f"bytes={offset}-{offset + size - 1}"})
    response.raise_for_status()
    if response.status_code != 206 or len(response.content) != size:
        raise ValueError("incomplete AMX response")
    return response.content


def tile(reader, x, y):
    raw = reader.get(14, x, y)
    if raw is None:
        return
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.decompress(raw)
    # ring_ll expects screen coordinates, with y increasing southward.
    layer = mapbox_vector_tile.decode(raw, default_options={"y_coord_down": True})["fude"]
    if layer["extent"] != 4096:
        raise ValueError("unexpected AMX scale")
    for ft in layer["features"]:
        yield ft["properties"], mvt_shape(ft["geometry"], 14, x, y)


def japan(point):
    reader = Reader(read_range)
    x, y = xyz(point.y, point.x, 14)
    center = list(tile(reader, x, y))
    hits = [(key, g) for key, g in center if g.contains(point)]
    if len(hits) != 1:
        return [g for _, g in hits]
    key, _ = hits[0]
    if not key.get("地番") or not key.get("地番区域"):
        raise ValueError("missing lot identity")
    # Buffered tiles overlap. Follow the same lot until the union fits
    # strictly inside the fetched window. Never measure a clipped fragment.
    pieces = [g for k, g in center if k == key]
    for radius in range(1, 6):
        for u in range(x-radius, x+radius+1):
            for v in range(y-radius, y+radius+1):
                if max(abs(u-x), abs(v-y)) == radius:
                    pieces.extend(g for k, g in tile(reader, u, v) if k == key)
        lot = unary_union(pieces)
        west, south, east, north = lot.bounds
        left, top = xyz(north, west, 14)
        right, bottom = xyz(south, east, 14)
        if max(x-left, right-x, y-top, bottom-y) <= radius:
            return [lot]
    raise ValueError("incomplete AMX parcel")


def montana(point):
    response = requests.get(MT_QUERY, timeout=45, params=dict(
        f="geojson", geometry=f"{point.x},{point.y}", geometryType="esriGeometryPoint",
        spatialRel="esriSpatialRelIntersects", inSR=4326, outSR=4326, returnGeometry="true"))
    response.raise_for_status()
    data = response.json()
    if data.get("exceededTransferLimit"):
        raise ValueError("truncated Montana response")
    return [shape(ft["geometry"]) for ft in data["features"]]


def lookup(pid, row):
    point = Point(row["lon"], row["lat"])
    candidates = montana(point) if pid.startswith("MT-") else japan(point)
    hits = [g for g in candidates if g.contains(point)]
    result = {"count": len(hits)}
    if len(hits) == 1:
        result["geometry"] = mapping(hits[0])
    return result


if __name__ == "__main__":
    rows = listings()
    with ThreadPoolExecutor(5) as pool:
        results = dict(zip(UNITS, pool.map(lambda pid: lookup(pid, rows[pid]), UNITS)))
    OUTPUT.write_text(json.dumps(stamped(OUTPUT.as_posix(), results), separators=(",", ":")) + "\n")
