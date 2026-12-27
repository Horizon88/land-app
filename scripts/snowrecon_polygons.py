#!/usr/bin/env python3
"""Build lightweight SnowRecon plot and cadastral polygon files for Plot Swipe.

Reads committed outlines plus the candidate GeoJSON scans and writes:
  docs/snowrecon_plots.geojson    verified outlines (incomplete MT units use markers)
  docs/snowrecon_parcels.geojson  nearby cadastral parcels for neighbour context

Only public location fields are kept. Owner names and registry personal data
are never copied.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
import json
import math
import os
import re
import sys

import shapely
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union

if __package__:
    from .shards import Store
else:
    from shards import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
DATA = os.path.join(ROOT, "data")

PII_KEY_PARTS = (
    "owner", "holder", "氏名", "所有", "taxpayer", "phone", "email",
    "address", "登記", "lien",
)

# Candidate scans attached for this change. Paths can be overridden on argv.
DEFAULT_SCANS = {
    "rankoshi": os.environ.get("SNOWRECON_RN_GEOJSON", ""),
    "furano": os.environ.get("SNOWRECON_FN_GEOJSON", ""),
    "multiparcel": os.environ.get("SNOWRECON_MP_GEOJSON", ""),
    "north44": os.environ.get("SNOWRECON_N44_GEOJSON", ""),
}


def load(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if Path(path).name == "snowrecon_legacy.json":
        data.pop("_inputs", None)
    return data


def round_coords(obj, nd=6):
    if isinstance(obj, (int, float)):
        return round(float(obj), nd)
    if isinstance(obj, (list, tuple)):
        return [round_coords(x, nd) for x in obj]
    return obj


def clean_geom(geom):
    if not geom or "coordinates" not in geom:
        return None
    coords = round_coords(geom["coordinates"])
    if geom["type"] == "MultiLineString":
        # A closed ring can be valid even when the endpoints coincide.
        coords = [line for line in coords if any(pt != line[0] for pt in line)]
        if not coords:
            raise ValueError("all linework collapsed after rounding")
    return {"type": geom["type"], "coordinates": coords}


def pii_hits(props):
    hits = []
    for k in props or {}:
        lk = str(k).lower()
        if any(p in lk for p in PII_KEY_PARTS):
            hits.append(k)
    return hits


def feature(geom, props):
    g = clean_geom(geom)
    if not g:
        return None
    return {"type": "Feature", "properties": props, "geometry": g}


def add_plot(plots, pid, geom, label, deck):
    if not pid or pid in plots:
        return
    ft = feature(geom, {"id": pid, "label": label or pid, "deck": deck})
    if ft:
        plots[pid] = ft


def add_parcel(parcels, geom, props):
    ft = feature(geom, props)
    if ft:
        parcels.append(ft)


def scan_rankoshi(path, plots, parcels):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        kind = props.get("kind")
        if kind == "candidate" and props.get("id"):
            add_plot(plots, props["id"], ft.get("geometry"), props["id"], "rankoshi")
        elif kind == "parcel":
            cand = props.get("candidate") or ""
            chiban = props.get("chiban") or ""
            label = " ".join(x for x in (cand, chiban) if x).strip() or cand or "parcel"
            add_parcel(parcels, ft.get("geometry"), {
                "id": cand, "label": label, "kind": "parcel", "chiban": chiban,
            })
        elif kind == "reference" and props.get("id"):
            add_plot(plots, props["id"], ft.get("geometry"), props["id"], "multiparcel")


def scan_furano(path, plots, parcels):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        pid = props.get("id")
        if pid:
            add_plot(plots, pid, ft.get("geometry"), pid, "furano")


def scan_multiparcel(path, plots, parcels):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        kind = props.get("kind")
        if kind == "assembly" and props.get("id"):
            add_plot(plots, props["id"], ft.get("geometry"), props["id"], "multiparcel")
        elif kind == "parcel":
            assembly = props.get("assembly") or ""
            chiban = props.get("chiban") or ""
            label = " ".join(x for x in (assembly, chiban) if x).strip() or assembly or "parcel"
            add_parcel(parcels, ft.get("geometry"), {
                "id": assembly, "label": label, "kind": "parcel", "chiban": chiban,
            })


def scan_north44(path, plots, parcels):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        pid = props.get("id")
        if pid:
            add_plot(plots, pid, ft.get("geometry"), pid, "north44")


def scan_outlines(path, plots):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        pid = props.get("id")
        if not pid:
            continue
        deck = "montana" if str(pid).startswith("MT-") else "japan"
        add_plot(plots, pid, ft.get("geometry"), pid, deck)


def scan_mt_parcels(path, parcels):
    # mt_parcels.apply publishes the top 150 listings. Different listings
    # can refer to the same parcel, so count listing codes, not parcel IDs.
    features = load(path).get("features") or []
    if len(features) != 150:
        raise ValueError(f"incomplete Montana inventory: expected 150 listings, got {len(features)}")
    cache = load(os.path.join(DATA, "mt_parcels.json"))
    # The overlay is a snapshot of the ranked cache. Live listing shards
    # change between scans and cannot establish membership of this snapshot.
    ranked = sorted((url for url, row in cache.items() if "terrain" in row),
                    key=lambda url: -cache[url]["score"])
    expected = {url: cache[url] for url in ranked[:150]}
    codes = set()
    for ft in features:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        # Never publish the listing name or URL.
        parcel = str(props.get("parcel") or "").strip()
        code = str(props.get("code") or "").strip()
        url = props.get("url")
        source = expected.pop(url, None)
        if not source or not code or code in codes or not parcel or parcel != source["parcel"]["id"]:
            raise ValueError("unexpected, duplicate or incomplete Montana listing or parcel")
        # mt_parcels.apply copies the cached geometry verbatim. Check it
        # before rounding coordinates or assembling multi-parcel units.
        if not (ft.get("geometry") or {}).get("coordinates") or ft["geometry"] != source.get("geom"):
            raise ValueError("Montana boundary does not match its cached listing")
        codes.add(code)
        add_parcel(parcels, ft.get("geometry"), {
            "id": code,
            "label": parcel,
            "kind": "mt-parcel",
            "code": code,
            "parcel": parcel,
        })


def scan_jp_parcels(path, parcels):
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        chiban = props.get("chiban") or ""
        place = props.get("place") or props.get("area") or ""
        label = " ".join(x for x in (place, chiban) if x).strip() or "parcel"
        add_parcel(parcels, ft.get("geometry"), {
            "id": "",
            "label": label,
            "kind": "jp-parcel",
            "chiban": chiban,
        })


def publish_pair(plots, parcels):
    outputs = [(Path(DOCS) / "snowrecon_plots.geojson", plots),
               (Path(DOCS) / "snowrecon_parcels.geojson", parcels)]
    with ExitStack() as cleanup:
        staged = []
        for path, features in outputs:
            tmp = path.with_suffix(".geojson.tmp")
            with tmp.open("x", encoding="utf-8") as f:
                cleanup.callback(tmp.unlink, missing_ok=True)
                json.dump({"type": "FeatureCollection", "features": features}, f,
                          ensure_ascii=False, separators=(",", ":"))
            staged.append(tmp)

        # Each replace is atomic on its own. Only the first destination
        # needs a rollback link while the second replacement is outstanding.
        first, second = (path for path, _ in outputs)
        backup = first.with_suffix(".geojson.bak") if first.exists() else None
        if backup:
            os.link(first, backup)
        try:
            os.replace(staged[0], first)
        except OSError:
            if backup:
                backup.unlink()
            raise
        try:
            os.replace(staged[1], second)
        except OSError:
            if backup:
                os.replace(backup, first)
            else:
                first.unlink()
            raise
        if backup:
            backup.unlink()
    for path, features in outputs:
        print(f"wrote {path}  features={len(features)}  bytes={path.stat().st_size}")


def listings():
    # Use the published snapshot, never a local mirror or orphaned shard.
    store = Store(DOCS)
    with store.locked():
        manifest = store.manifest()
        if not manifest or not {"Japan", "USA"} <= manifest["countries"].keys():
            raise ValueError("incomplete SnowRecon shard manifest")
        rows = store.read_parts(manifest, want={"Japan", "USA"})
    result = {r["snowrecon_id"]: r for r in rows
              if r.get("deck") != "resort-belt" or r.get("resolution")  # Exclude terrain markers.
              if str(r.get("rb", "")).startswith("src:snowrecon") and r.get("snowrecon_id")}
    if not result:
        raise ValueError("no published SnowRecon listings")
    west = Path(DOCS) / "snowrecon_v2.json"
    if west.exists():
        for row in load(west)["rows"]:
            result[row["snowrecon_id"]] = dict(row, cf="USA")
    return result


def public_parcel(ft, ids):
    props = ft["properties"]
    if props["kind"] == "parcel" and props["id"] not in ids:
        return False
    # The general Japanese cadastral layer has no candidate IDs.
    place = props["label"].lower()
    chiban = str(props.get("chiban") or "").strip()
    if ("岩内町" in place or "iwanai" in place) and re.match(r"^331(?:$|[-－番])", chiban):
        return False
    return True


def validate_geometry(ft, *, scan):
    props = ft["properties"]
    geom = ft["geometry"]
    if geom["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"expected polygon for {props['id']}")
    polygon = shape(geom)
    if polygon.is_empty or not polygon.area > 0:
        raise ValueError(f"empty polygon for {props['id']}")
    if not polygon.is_valid:
        # Some committed cadastral rings touch after six-decimal rounding.
        # Only repair negligible rounding defects in these existing sources.
        repaired = shape(clean_geom(mapping(polygon.buffer(0))))
        if scan or not repaired.is_valid or not math.isclose(repaired.area, polygon.area, rel_tol=1e-6):
            raise ValueError(f"invalid polygon for {props['id']}")
        ft["geometry"] = mapping(repaired)


def area_m2(geom, lat):
    return geom.area * 111320 ** 2 * math.cos(math.radians(lat))


def validate_scan(pid, geom, row):
    # North44's published areas differ from the local projection by up to 1.9%.
    if not math.isclose(area_m2(geom, row["lat"]), row["m2"], rel_tol=0.02):
        raise ValueError(f"scan area disagrees with listing for {pid}")
    # Listings use either an interior point or a centroid rounded to five
    # decimals. For concave or multipart plots that centroid can be outside.
    point = Point(row["lon"], row["lat"])
    if not geom.covers(point) and geom.centroid.distance(point) > 0.00001:
        raise ValueError(f"scan location disagrees with listing for {pid}")


def validate_coverage(plots, parcels, listed):
    actual = defaultdict(Counter)
    lots = defaultdict(list)
    for pid, ft in plots.items():
        scan = ft["properties"]["deck"] not in ("montana", "japan")
        validate_geometry(ft, scan=scan)
        if ft["properties"]["deck"] == "honshu":
            if shape(ft["geometry"]).bounds[3] > 41.4:
                raise ValueError(f"outside Honshu: {pid}")
        elif ft["properties"]["deck"] in ("resort-belt","hokkaido-batch"):
            validate_scan(pid, shape(ft["geometry"]), dict(listed[pid], m2=listed[pid]["area_m2"]))
        elif scan:
            validate_scan(pid, shape(ft["geometry"]), listed[pid])
    for ft in parcels:
        props = ft["properties"]
        candidate = props["kind"] == "parcel"
        validate_geometry(ft, scan=candidate)
        if candidate:
            actual[props["id"]][str(props["chiban"])] += 1
            lots[props["id"]].append(shape(ft["geometry"]))
    # RN and MP listings enumerate the required cadastral numbers. Check the
    # multiset per candidate so one duplicate cannot hide a missing lot.
    for pid, row in listed.items():
        if not pid.startswith(("RN-", "MP-")):
            continue
        match = re.search(r"(single|\d+) parcels?: ([^·]+)", row.get("desc", ""))
        if not match:
            raise ValueError(f"cannot verify parcel inventory for {pid}")
        count = 1 if match[1] == "single" else int(match[1])
        expected = Counter(part.split()[-1] for part in match[2].strip().split(", "))
        if sum(expected.values()) != count or actual[pid] != expected:
            raise ValueError(f"incomplete parcel coverage for {pid}")
        # Six-decimal rounding can leave slivers along shared edges. Check
        # both missing and excess area against the full parcel union.
        boundary = shape(plots[pid]["geometry"])
        footprint = unary_union(lots[pid])
        if boundary.symmetric_difference(footprint).area > footprint.area * 1e-4:
            raise ValueError(f"boundary disagrees with constituent parcels for {pid}")


def matches_unit(geom, row):
    # Local equirectangular area is sufficient to reject a partial outline
    # or a much larger property returned under the same cadastral number.
    area = area_m2(geom, row["lat"])
    return (geom.is_valid and math.isclose(area, row["m2"], rel_tol=0.01)
            and geom.covers(Point(row["lon"], row["lat"])))


def resolve_japan_lots(plots, parcels, listed, *, faces_by_id=None):
    # Fresh AMX lookups already stitch the unique containing face across tiles.
    if faces_by_id is not None:
        for pid in list(plots):
            faces = faces_by_id[pid]
            if len(faces) == 1:
                geometry = clean_geom(mapping(faces[0]))
                if matches_unit(shape(geometry), listed[pid]):
                    plots[pid]["geometry"] = geometry
                    continue
            del plots[pid]
        return

    # The legacy outlines for these single lots are displaced. Require
    # an unambiguous cadastral match, including the district and lot number.
    named = {
        "B03": "磯谷郡蘭越町 字立川 7",
        "PF-022": "磯谷郡蘭越町 字清水 136-1",
        "E01-02": "磯谷郡蘭越町 字水上 250-1",
    }
    for pid, label in named.items():
        if pid not in plots:
            continue
        matches = [ft for ft in parcels if ft["properties"]["kind"] == "jp-parcel"
                   and ft["properties"]["label"] == label]
        if len(matches) != 1 or not matches_unit(shape(matches[0]["geometry"]), listed[pid]):
            raise ValueError(f"cannot verify named parcel for {pid}")
        plots[pid]["geometry"] = matches[0]["geometry"]

    for pid, ft in list(plots.items()):
        if ft["properties"]["deck"] != "japan" or pid in named:
            continue
        row = listed[pid]
        # Ski areas and multi-lot units are not individual cadastral faces.
        if pid.startswith(("SR-", "HR-N")) or "+" in row["name"]:
            if not matches_unit(shape(ft["geometry"]), row):
                del plots[pid]
            continue
        # A plausible area and even an interior pin cannot rule out a
        # displaced legacy outline. Rebuild from the local cadastral lines.
        path = Path(DOCS) / "snowrecon_neighbors" / f"{pid}.geojson"
        if path.is_file():
            lines = shapely.from_geojson(path.read_bytes())
            edges = shapely.get_parts(unary_union(lines))
            faces = shapely.get_parts(shapely.polygonize(edges))
            point = Point(row["lon"], row["lat"])
            lots = faces[shapely.contains(faces, point)]
            if len(lots) == 1:
                geometry = clean_geom(mapping(lots[0]))
                if matches_unit(shape(geometry), row):
                    ft["geometry"] = geometry
                    continue
        del plots[pid]  # no unambiguous match, display a marker


def assemble_mt_units(plots, parcels, listed):
    by_number = defaultdict(list)
    for ft in parcels:
        if ft["properties"]["kind"] == "mt-parcel":
            by_number[ft["properties"]["parcel"]].append(shape(ft["geometry"]))
    if not by_number:
        raise ValueError("missing Montana parcel inventory")
    for pid in list(plots):
        if not pid.startswith("MT-U"):
            continue
        row = listed[pid]
        # A complete source outline can span lots absent from the nearby
        # parcel overlay. Never replace it with just the available subset.
        if matches_unit(shape(plots[pid]["geometry"]), row):
            continue
        numbers = re.findall(r"\b\d{2}-\d{4}-\d{2}-\d-\d{2}-\d{2}\b", row["name"])
        lots = []
        for number in numbers:
            candidates = by_number[number.replace("-", "") + "0000"]
            if not candidates or any(not g.equals(candidates[0]) for g in candidates[1:]):
                break
            lots.append(candidates[0])
        if len(lots) == len(numbers) == row["name"].count("+") + 1 and len(lots) >= 2:
            unit = clean_geom(mapping(unary_union(lots)))
            if matches_unit(shape(unit), row):
                plots[pid]["geometry"] = unit
                continue
        # An absent feature selects the listing marker in Plot Swipe.
        del plots[pid]


def legacy_match(record, row):
    # Count before filtering by area. An overlapping second lot is a veto.
    if record["count"] != 1:
        return None
    geom = shape(record["geometry"])
    point = Point(row["lon"], row["lat"])
    if geom.geom_type not in ("Polygon", "MultiPolygon") or row["m2"] <= 0:
        return None
    geometry = clean_geom(mapping(geom))
    for candidate in (geom, shape(geometry)):
        if not candidate.is_valid or not candidate.contains(point):
            return None
        if abs(area_m2(candidate, row["lat"]) - row["m2"]) > row["m2"] * 0.10:
            return None
    return geometry


def promote_legacy(plots, listed):
    for pid, record in load(Path(DATA) / "snowrecon_legacy.json").items():
        if pid in plots or pid not in listed:
            continue
        geometry = legacy_match(record, listed[pid])
        if geometry:
            deck = "montana" if pid.startswith("MT-U") else "japan"
            add_plot(plots, pid, geometry, pid, deck)
            plots[pid]["properties"]["verifiedParcel"] = True


def resolve_scans(argv):
    scans = dict(DEFAULT_SCANS)
    # Optional positional overrides: rn fn mp n44
    keys = ["rankoshi", "furano", "multiparcel", "north44"]
    for i, key in enumerate(keys):
        if i + 1 < len(argv) and argv[i + 1]:
            scans[key] = argv[i + 1]
    return scans


def main(argv):
    scans = resolve_scans(argv)
    plots = {}
    parcels = []

    outlines = os.path.join(DATA, "snowrecon_outlines.geojson")
    scan_outlines(outlines, plots)

    missing = [k for k, p in scans.items() if not p or not os.path.isfile(p)]
    if missing:
        print("candidate scans not provided:", ", ".join(missing), file=sys.stderr)
        print("pass paths: snowrecon_polygons.py RN.geojson FN.geojson MP.geojson N44.geojson", file=sys.stderr)
        print("existing docs/snowrecon_*.geojson left unchanged", file=sys.stderr)
        return 1

    try:
        listed = listings()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"cannot verify published inventory: {exc}", file=sys.stderr)
        return 1

    scan_rankoshi(scans["rankoshi"], plots, parcels)
    scan_furano(scans["furano"], plots, parcels)
    scan_multiparcel(scans["multiparcel"], plots, parcels)
    scan_north44(scans["north44"], plots, parcels)

    scan_jp_parcels(os.path.join(DOCS, "jp_parcels.geojson"), parcels)

    # The western and Honshu publishers generate their own geometry.
    # Preserve their full precision and verify them against the published rows.
    separate = {pid for pid, row in listed.items() if row.get("deck") in ("orid", "ruby", "honshu", "resort-belt", "hokkaido-batch")}
    if separate:
        for ft in load(Path(DOCS) / "snowrecon_plots.geojson")["features"]:
            pid = ft["properties"]["id"]
            if pid in separate:
                plots[pid] = dict(type="Feature", geometry=ft["geometry"],
                                  properties=dict(id=pid, label=pid, deck=listed[pid]["deck"]))
    plots = {pid: ft for pid, ft in plots.items() if pid in listed}
    missing_ids = sorted(listed.keys() - plots.keys())
    if missing_ids:
        print("missing polygons:", ", ".join(missing_ids[:40]), file=sys.stderr)
        return 1
    parcels = [ft for ft in parcels if public_parcel(ft, listed)]
    try:
        scan_mt_parcels(os.path.join(DOCS, "mt_parcels.geojson"), parcels)
        validate_coverage(plots, parcels, listed)
        assemble_mt_units(plots, parcels, listed)
        resolve_japan_lots(plots, parcels, listed)
        promote_legacy(plots, listed)
    except (OSError, ValueError, KeyError, TypeError, IndexError, shapely.errors.GEOSException) as exc:
        print(f"cannot verify SnowRecon geometry: {exc}", file=sys.stderr)
        return 1

    try:
        publish_pair(list(plots.values()), parcels)
    except OSError as exc:
        print(f"cannot publish SnowRecon geometry: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
