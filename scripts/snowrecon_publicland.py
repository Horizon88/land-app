"""Offline PAD-US 4.0 screen for the published western SnowRecon outlines."""
import argparse
import hashlib
import json
from pathlib import Path

import pyogrio
import shapely as sh
from pyproj import Transformer
from shapely.geometry import shape

if __package__:
    from .snowrecon_inputs import stamped
    from .check_snowrecon_privacy import check_public
else:
    from snowrecon_inputs import stamped
    from check_snowrecon_privacy import check_public

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/snowrecon_publicland.json"
STATES = {"McCall": "ID", "Ruby Mountains": "NV", "Wallowas": "OR", "Baker / Elkhorns": "OR"}
LAYERS = {"Fee": ("Own_Name", ("USFS", "BLM")), "Designation": ("Des_Tp", ("WA", "IRA"))}
VERSION = "4.0"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def convert(folder, state):
    source = folder / f"PADUS4_0_State{state}.gdb"
    target = folder / f"PADUS4_0_{state}.gpkg"
    for layer, (field, codes) in LAYERS.items():
        meta, _, geom, fields = pyogrio.raw.read(
            source, layer=f"PADUS4_0{layer}_State_{state}",
            columns=[field, "Unit_Nm"] if layer == "Fee" else [field],
            where=f"{field} IN {codes}")
        pyogrio.raw.write(target, geom, fields, meta["fields"], layer=layer,
                          geometry_type="MultiPolygon", crs=meta["crs"], driver="GPKG")


def project(geom, crs):
    transform = Transformer.from_crs(crs, 32611, always_xy=True).transform
    return sh.transform(geom, transform, interleaved=False)


def load(path):
    parts, attrs = [], []
    for layer, (field, codes) in LAYERS.items():
        meta, _, raw, columns = pyogrio.raw.read(
            path, layer=layer, columns=[field, "Unit_Nm"] if layer == "Fee" else [field])
        values = dict(zip(meta["fields"], columns))
        if set(values[field]) != set(codes):
            raise ValueError(f"incomplete {layer}")
        polygons, indices = sh.get_parts(project(sh.from_wkb(raw), meta["crs"]), return_index=True)
        parts.extend(polygons)
        for i in indices:
            attrs.append((values[field][i], values["Unit_Nm"][i] if layer == "Fee" else None))
    return sh.STRtree(parts), attrs


def measure(plot, features):
    zones = {"WA": [], "IRA": []}
    fees = []
    for code, unit, geom in features:
        if geom.is_empty or geom.distance(plot) > 1300:
            continue
        if code in zones:
            zones[code].append(geom)
        else:
            fees.append((geom.distance(plot), code, unit, geom))
    limits = sh.union_all(zones["WA"] + zones["IRA"])
    fee = sh.union_all([f[3] for f in fees]) if fees else sh.Polygon()
    # Cut restrictions out of the existing outer edge, never count a cut as a new edge.
    shared = plot.boundary.intersection(fee.boundary)
    edge = shared.length if limits.is_empty else shared.difference(limits).length
    label = "private-only"
    if edge >= 200:
        label = "private-base+usfs-sup"
    elif limits.distance(plot) <= 50 and not sh.dwithin(fee.difference(limits), plot, 50):
        label = "private-base+blocked"
    nearest = min(fees, key=lambda f: f[:2], default=(None, None, None))

    def distance(group):
        return round(min(g.distance(plot) for g in group), 1) if group else None

    return dict(track=label, agency=nearest[1], unit=nearest[2],
                fee_m=distance([fee] if fees else []), edge_m=round(edge, 1),
                shared_m=round(shared.length, 1), wilderness_m=distance(zones["WA"]),
                roadless_m=distance(zones["IRA"]))


def screen(folder, rows, plots, *, convert_gdb=False):
    hashes, records = {}, {}
    for state in sorted(set(STATES.values())):
        path = folder / f"PADUS4_0_{state}.gpkg"
        try:
            if convert_gdb:
                convert(folder, state)
            hashes[state] = digest(path)
            tree, attrs = load(path)
        except Exception as exc:
            print(state, exc)
            tree = None
        for row in rows:
            if STATES[row["area"]] != state:
                continue
            pid = row["snowrecon_id"]
            records[pid] = None
            if tree is None:
                continue
            try:
                plot = project(plots[pid], 4326)
                if plot.is_empty or not plot.is_valid:
                    raise ValueError("invalid outline")
                window = plot.envelope.buffer(1400).envelope
                features = []
                for i in sorted(tree.query(window)):
                    geom = tree.geometries[i]
                    if not geom.is_valid:
                        geom = sh.make_valid(geom)
                    for part in sh.get_parts(geom.intersection(window)):
                        if part.geom_type == "Polygon":
                            features.append((*attrs[i], part))
                records[pid] = measure(plot, features)
            except Exception as exc:
                print(pid, exc)
    return dict(version=VERSION, sha256=hashes, plots=records)


def build(folder, convert_gdb=False):
    docs = ROOT / "docs"
    rows = json.loads((docs / "snowrecon_v2.json").read_bytes())["rows"]
    plots = {f["properties"]["id"]: shape(f["geometry"]) for f in
             json.loads((docs / "snowrecon_plots.geojson").read_bytes())["features"]
             if f["properties"]["deck"] in ("orid", "ruby")}
    result = screen(folder, rows, plots, convert_gdb=convert_gdb)
    check_public(result)
    OUTPUT.write_text(json.dumps(stamped("data/snowrecon_publicland.json", result), indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--padus", type=Path, required=True)
    parser.add_argument("--convert", action="store_true", help="convert extracted ScienceBase state GDBs first")
    args = parser.parse_args()
    build(args.padus, args.convert)
