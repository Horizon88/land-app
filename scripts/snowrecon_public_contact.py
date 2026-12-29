"""Metric PAD-US proximity diagnostics. No eligibility decisions."""

import json
from pathlib import Path

import shapely as sh

CONFIG = json.loads(Path(__file__).with_suffix(".json").read_text())
TOLERANCE = CONFIG["tol_m"]
DISTANCES = CONFIG["sensitivity_m"]


def public_contact(parcel, fee, tol_m=TOLERANCE):
    """Length in metres of the parcel perimeter inside the buffered fee union.

    Inputs share a projected metre CRS. Accept a single polygon or an STRtree.
    Zero means exact contact. Count overlapping estimates only once.
    """
    if tol_m < 0:
        raise ValueError("Negative contact distance")
    boundary = parcel.boundary
    if isinstance(fee, sh.STRtree):
        hits = fee.query(boundary, predicate="dwithin", distance=tol_m)
        parts = fee.geometries.take(hits)
    else:
        parts = [fee]
    lines = []
    for polygon in parts:
        if tol_m:
            # Buffer only the nearby portion of large fee polygons.
            polygon = polygon.intersection(sh.box(*sh.bounds(boundary.envelope.buffer(2 * tol_m))))
            polygon = polygon.buffer(tol_m)
        lines.append(boundary.intersection(polygon))
    return float(sh.union_all(lines).length)
