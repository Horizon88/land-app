"""Geometry-only z14 parcel sources. Never persist a source archive or XML."""
import gzip
import io
import json
import re
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from pyproj import Transformer
from shapely.geometry import Polygon, mapping, shape

from snowrecon_inputs import PARCEL_SOURCES, parcel_source
from snowrecon_shard import encode


@lru_cache(None)
def projection(zone):
    return Transformer.from_crs(6668 + zone, 4326, always_xy=True)


def polygons(stream, *, labels=False):
    """Read MOJ GM surfaces referenced by parcels. Plane X is north, Y east."""
    points, curves, surfaces = {}, {}, {}
    project = None
    for event, e in ET.iterparse(stream, events=("start", "end")):
        if event == "start":
            e.tag = e.tag.rsplit("}", 1)[-1]
            continue
        if e.tag == "座標系":
            match = re.fullmatch(r"公共座標(\d+)系", e.text or "")
            if not match:
                return
            zone = int(match[1])
            if not 1 <= zone <= 19:
                raise ValueError("unknown plane zone")
            project = projection(zone)
        elif e.tag == "GM_Point":
            points[e.attrib["id"]] = (float(e.findtext(".//Y")), float(e.findtext(".//X")))
            e.clear()
        elif e.tag == "GM_Curve":
            line = []
            for column in e.iter("GM_PointArray.column"):
                ref = column.find(".//GM_PointRef.point")
                line.append(points[ref.attrib["idref"]] if ref is not None else
                            (float(column.findtext(".//Y")), float(column.findtext(".//X"))))
            if not line:
                line = curves[e.find("GM_OrientablePrimitive.primitive").attrib["idref"]]
            if e.findtext("GM_OrientablePrimitive.orientation") == "-":
                line = line[::-1]
            curves[e.attrib["id"]] = line
            e.clear()
        elif e.tag == "GM_Surface":
            rings = []
            for ring in e.iter("GM_Ring"):
                coords = []
                for ref in ring.iter("GM_CompositeCurve.generator"):
                    line = curves[ref.attrib["idref"]]
                    if coords and coords[-1] != line[0]:
                        raise ValueError("disconnected curve")
                    coords.extend(line[1:] if coords else line)
                if not coords or coords[0] != coords[-1]:
                    raise ValueError("open surface")
                rings.append(coords)
            surfaces[e.attrib["id"]] = rings
            e.clear()
        elif e.tag == "筆":
            ref = e.find("形状")
            if project and ref is not None:
                rings = [list(zip(*project.transform(*zip(*ring), errcheck=True)))
                         for ring in surfaces[ref.attrib["idref"]]]
                g = Polygon(rings[0], rings[1:])
                if not g.is_valid:
                    g = g.buffer(0)
                if not g.is_empty:
                    if labels:
                        place = e.findtext("所在") or "".join(
                            e.findtext(k) or "" for k in ("大字名", "丁目名", "小字名", "予備名"))
                        yield g, {"所在": place, "地番": e.findtext("地番") or ""}
                    else:
                        yield g
            e.clear()


def archive_polygons(raw, *, labels=False):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if entry.filename.lower().endswith(".zip"):
                yield from archive_polygons(archive.read(entry), labels=labels)
            elif entry.filename.lower().endswith(".xml"):
                with archive.open(entry) as stream:
                    yield from polygons(stream, labels=labels)


def tile_path(cache, key, source=None):
    name = source or parcel_source()["name"]
    prefix = {"amx2024": "amx", "mojxml": "mojxml-2026"}[name]
    return cache / (prefix + "-%s-%s.json" % key)


def tile(reader, x, y, cache):
    """Only AMX legacy joins use transient properties. XML parcels are whole."""
    if parcel_source()["name"] == "mojxml":
        for g in cached(cache, (x, y)):
            yield {}, g
    else:
        yield from amx_tile(reader, x, y)


def cached(cache, key, source=None):
    return [shape(g) for g in json.loads(tile_path(cache, key, source).read_bytes())]


def fude(cache, key):
    from pmtiles.reader import Reader
    path = tile_path(cache, key)
    if parcel_source()["name"] == "amx2024" and not path.exists():
        rows = [mapping(g.buffer(0)) for _, g in amx_tile(Reader(read_range), *key) if g]
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as out:
            out.write(encode(rows))
        Path(out.name).replace(path)
    return cached(cache, key)


def read_range(offset, size):
    import requests
    response = requests.get(PARCEL_SOURCES["amx2024"]["url"], timeout=45, headers={
        "Range": f"bytes={offset}-{offset + size - 1}"})
    response.raise_for_status()
    if response.status_code != 206 or len(response.content) != size:
        raise ValueError("incomplete AMX response")
    return response.content


def amx_tile(reader, x, y):
    import mapbox_vector_tile
    from snowrecon_outlines import mvt_shape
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
