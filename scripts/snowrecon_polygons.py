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
import sys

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
    if isinstance(obj, list):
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


def listing_ids():
    ids = set()
    shards = os.path.join(DOCS, "shards")
    if not os.path.isdir(shards):
        return ids
    for name in os.listdir(shards):
        if not name.endswith(".json") or name == "manifest.json":
            continue
        try:
            rows = load(os.path.join(shards, name))
        except Exception:
            continue
        if not isinstance(rows, list):
            continue
        for r in rows:
            if str(r.get("rb", "")).startswith("src:snowrecon") and r.get("snowrecon_id"):
                ids.add(r["snowrecon_id"])
    return ids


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

    scan_rankoshi(scans["rankoshi"], plots, parcels)
    scan_furano(scans["furano"], plots, parcels)
    scan_multiparcel(scans["multiparcel"], plots, parcels)
    scan_north44(scans["north44"], plots, parcels)

    scan_jp_parcels(os.path.join(DOCS, "jp_parcels.geojson"), parcels)
    scan_mt_parcels(os.path.join(DOCS, "mt_parcels.geojson"), parcels)

    ids = listing_ids()
    if ids:
        plots = {pid: ft for pid, ft in plots.items() if pid in ids}
        missing_ids = sorted(ids - set(plots))
        print(f"listing ids {len(ids)}  with polygon {len(ids) - len(missing_ids)}")
        if missing_ids:
            print("missing polygons:", ", ".join(missing_ids[:40]), ("…" if len(missing_ids) > 40 else ""))
            print("existing docs/snowrecon_*.geojson left unchanged", file=sys.stderr)
            return 1

    write_fc(os.path.join(DOCS, "snowrecon_plots.geojson"), list(plots.values()))
    write_fc(os.path.join(DOCS, "snowrecon_parcels.geojson"), parcels)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
