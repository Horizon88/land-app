#!/usr/bin/env python3
"""Build lightweight SnowRecon plot and cadastral polygon files for Plot Swipe.

Reads committed outlines plus the candidate GeoJSON scans and writes:
  docs/snowrecon_plots.geojson    one feature per plot id (RN/FN/MP/N44/MT/original)
  docs/snowrecon_parcels.geojson  nearby cadastral parcels for neighbour context

Only public location fields are kept. Owner names and registry personal data
are never copied.
"""
from __future__ import annotations

import json
import os
import re
import sys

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
        return json.load(f)


def round_coords(obj, nd=6):
    if isinstance(obj, (int, float)):
        return round(float(obj), nd)
    if isinstance(obj, (list, tuple)):
        return [round_coords(x, nd) for x in obj]
    return obj


def clean_geom(geom):
    if not geom or "coordinates" not in geom:
        return None
    return {"type": geom["type"], "coordinates": round_coords(geom["coordinates"])}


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
            oaza = props.get("oaza") or ""
            label = " ".join(x for x in (cand, oaza, chiban) if x).strip() or cand or "parcel"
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
            oaza = props.get("oaza") or ""
            label = " ".join(x for x in (assembly, oaza, chiban) if x).strip() or assembly or "parcel"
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
    data = load(path)
    for ft in data.get("features") or []:
        props = ft.get("properties") or {}
        if pii_hits(props):
            raise SystemExit(f"PII keys in {path}: {pii_hits(props)}")
        # Listing names can contain street addresses. Publish the cadastral
        # parcel id, or the listing code when no parcel id is present.
        parcel = str(props.get("parcel") or "").strip()
        code = str(props.get("code") or "").strip()
        label = parcel or code or "parcel"
        add_parcel(parcels, ft.get("geometry"), {
            "id": code,
            "label": label,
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


def write_fc(path, features):
    fc = {"type": "FeatureCollection", "features": features}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"wrote {path}  features={len(features)}  bytes={os.path.getsize(path)}")


def listings():
    # Use the published snapshot, never a local mirror or orphaned shard.
    store = Store(DOCS)
    with store.locked():
        manifest = store.manifest()
        if not manifest or not {"Japan", "USA"} <= manifest["countries"].keys():
            raise ValueError("incomplete SnowRecon shard manifest")
        rows = store.read_parts(manifest)
    result = {r["snowrecon_id"]: r for r in rows
              if str(r.get("rb", "")).startswith("src:snowrecon") and r.get("snowrecon_id")}
    if not result:
        raise ValueError("no published SnowRecon listings")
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


def assemble_mt_u10(plots, parcels, row):
    # The source outline is only MT-O49, the western half of this unit.
    required = {"56395609101010000", "56395610101010000"}
    lots = {f["properties"]["parcel"]: shape(f["geometry"]) for f in parcels
            if f["properties"].get("parcel") in required}
    if lots.keys() != required:
        raise ValueError("missing MT-U10 lot")
    unit = unary_union(list(lots.values()))
    if not unit.is_valid or not unit.covers(Point(row["lon"], row["lat"])):
        raise ValueError("invalid MT-U10 assembly")
    plots["MT-U10"]["geometry"] = clean_geom(mapping(unit))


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
    scan_mt_parcels(os.path.join(DOCS, "mt_parcels.geojson"), parcels)

    plots = {pid: ft for pid, ft in plots.items() if pid in listed}
    missing_ids = sorted(listed.keys() - plots.keys())
    if missing_ids:
        print("missing polygons:", ", ".join(missing_ids[:40]), file=sys.stderr)
        return 1
    parcels = [ft for ft in parcels if public_parcel(ft, listed)]
    if "MT-U10" in plots:
        assemble_mt_u10(plots, parcels, listed["MT-U10"])

    write_fc(os.path.join(DOCS, "snowrecon_plots.geojson"), list(plots.values()))
    write_fc(os.path.join(DOCS, "snowrecon_parcels.geojson"), parcels)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
