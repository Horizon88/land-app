#!/usr/bin/env python3
"""Offline checks for SnowRecon polygon generation."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "snowrecon_polygons.py")
PLOTS = os.path.join(ROOT, "docs", "snowrecon_plots.geojson")
PARCELS = os.path.join(ROOT, "docs", "snowrecon_parcels.geojson")


def fail(msg):
    print("FAIL", msg)
    return 1


def main():
    plots = json.load(open(PLOTS, encoding="utf-8"))
    parcels = json.load(open(PARCELS, encoding="utf-8"))
    ids = {ft["properties"]["id"] for ft in plots["features"]}
    for needed in ("RN-17", "FN-02", "MT-O08", "E01-04", "MP-01", "N44-02"):
        if needed not in ids:
            return fail(f"missing plot {needed}")

    for ft in parcels["features"]:
        label = str((ft.get("properties") or {}).get("label") or "")
        if any(s in label for s in ("Eagles Roost", "Bourne Ridge", " Rd,", " Ln,")):
            return fail(f"address-like parcel label: {label}")

    before_plots = open(PLOTS, "rb").read()
    before_parcels = open(PARCELS, "rb").read()
    proc = subprocess.run([sys.executable, SCRIPT], cwd=ROOT, capture_output=True, text=True)
    if proc.returncode == 0 or "candidate scans not provided" not in proc.stderr:
        return fail("generator succeeded without candidate scans")
    if open(PLOTS, "rb").read() != before_plots or open(PARCELS, "rb").read() != before_parcels:
        return fail("failed generation overwrote working geojson")

    # Disposable copy: missing scans must not rewrite that copy either.
    with tempfile.TemporaryDirectory() as tmp:
        docs = os.path.join(tmp, "docs")
        os.makedirs(os.path.join(tmp, "scripts"))
        os.makedirs(os.path.join(tmp, "data"))
        shutil.copytree(os.path.join(ROOT, "docs"), docs)
        shutil.copy(os.path.join(ROOT, "scripts", "shards.py"), os.path.join(tmp, "scripts"))
        shutil.copy(SCRIPT, os.path.join(tmp, "scripts", "snowrecon_polygons.py"))
        shutil.copy(os.path.join(ROOT, "data", "snowrecon_outlines.geojson"), os.path.join(tmp, "data", "snowrecon_outlines.geojson"))
        copy_plots = os.path.join(docs, "snowrecon_plots.geojson")
        before = open(copy_plots, "rb").read()
        proc = subprocess.run(
            [sys.executable, os.path.join(tmp, "scripts", "snowrecon_polygons.py")],
            cwd=tmp, capture_output=True, text=True,
        )
        if proc.returncode == 0 or "candidate scans not provided" not in proc.stderr:
            return fail("copied generator succeeded without scans")
        if open(copy_plots, "rb").read() != before:
            return fail("copied generator overwrote plots")

    print("ok", len(ids), "plots", len(parcels["features"]), "parcels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
