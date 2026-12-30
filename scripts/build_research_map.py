"""Build the viewport index from the offline Swipe registry and TIGER 2025 counties."""
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import fiona
import shapely as sh
from snowrecon_access import DOC, ROOT, origin, GEOD

STATES = dict(zip("02 06 08 16 30 32 41 49 53 56".split(),
                  "Alaska California Colorado Idaho Montana Nevada Oregon Utah Washington Wyoming".split()))


def regions(archive):
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == "9c6e9d9076abce2670d1de255de3710c35ecca00a7005d88e012dec52d95f763"
    polygons, names = [], []
    with fiona.open("zip://" + str(archive.resolve())) as counties:
        for f in counties:
            code = f.properties["STATEFP"]
            if code in STATES:
                polygons.append(sh.geometry.shape(f.geometry))
                names.append(STATES[code])
    tree = sh.STRtree(polygons)

    def locate(tab, x, y):
        if x > 0:
            return "Honshu" if tab == "honshu" else "Hokkaido"
        hit = tree.query(sh.Point(x, y), predicate="intersects")
        assert len(hit), (tab, x, y)
        return names[hit[0]]
    return locate


def packed(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).encode()


def build(rows, locate):
    base = {}
    for path in (ROOT / "data/snowrecon_outlines.geojson", DOC / "snowrecon_plots.geojson"):
        for f in json.loads(path.read_bytes())["features"]:
            base[f["properties"]["id"]] = f["geometry"]
    survey = json.loads((DOC / "snowrecon_verified_fringe.json").read_bytes())
    audited = {r["id"]: r for source in [survey["sapporo"], *(t.get("rows") or [] for t in survey["towns"].values())]
               for r in source if r["gate"] == "eligible"}
    out = DOC / "research"
    out.mkdir(exist_ok=True)
    shards, seen, plots = defaultdict(dict), set(), []
    for tab, deck in rows:
        for pid, lat, lon, shape, facts in deck:
            assert re.fullmatch(r"[A-Za-z0-9_.-]+", pid)
            if tab == "verified-fringe":
                facts.update(vertical=audited[pid]["relief_1a"], back=audited[pid]["median"])
            if tab == "bitterroot":
                shape = json.loads((DOC / "bitterroot" / (pid + ".json")).read_bytes())["plot"]
            shape = shape or base.get(pid)
            assert shape or pid == "RB-001"
            x, y = origin(shape) if shape else (lon, lat)
            identity = (pid, round(x, 7), round(y, 7))
            if identity in seen:
                continue
            seen.add(identity)
            key = tab + ":" + pid
            bounds, tile = None, None
            if shape:
                geom = sh.geometry.shape(shape)
                bounds = [round(t, 7) for t in geom.bounds]
                tile = f"{math.floor(x * 2)}_{math.floor(y * 2)}"
                # The map only needs coordinates. Strip every source property.
                shards[tile][key] = json.loads(sh.to_geojson(geom))
                if not facts["area"]:
                    facts["area"] = abs(GEOD.geometry_area_perimeter(geom)[0])
            assert re.fullmatch(r"https://www.google.com/maps[?]q=[0-9.,-]+(#[A-Za-z0-9_.-]+)?", facts["vote"])
            vote = facts["vote"].split("?q=")[1]
            if vote.endswith("#" + pid):
                vote = vote.split("#")[0]
            else:
                vote = "!" + vote
            def measured(field):
                v = facts[field]
                return round(v, 2) if v is not None else None
            plots.append([pid, tab, locate(tab, x, y), round(y, 7), round(x, 7),
                          facts["lots"], measured("area"), measured("vertical"), measured("back"),
                          facts["tier"], vote, tile, bounds, facts.get("land_status")])
    files = {}
    for tile, data in shards.items():
        raw = packed(data)
        name = hashlib.sha256(raw).hexdigest()[:16] + ".json"
        files[tile] = name
        (out / name).write_bytes(raw)
    (out / "index.json").write_bytes(packed(dict(plots=plots, files=files)))
    for path in out.glob("*.json"):
        if re.fullmatch("[a-f0-9]{16}", path.stem) and path.name not in files.values():
            path.unlink()
    print(len(plots), "footprints,", len({p[0] for p in plots}), "IDs,", len(files), "shards")


if __name__ == "__main__":
    inventory = subprocess.check_output(["node", "scripts/research_inventory.cjs"], cwd=ROOT)
    build(json.loads(inventory), regions(Path(sys.argv[1])))
