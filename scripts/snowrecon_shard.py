"""Publish display-only overlays, or migrate and verify a pre-sharding git revision."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import re
import subprocess

if __package__:
    from .snowrecon_inputs import payload, stamped
else:
    from snowrecon_inputs import payload, stamped

DOCS = Path(__file__).resolve().parents[1] / "docs"
LIMIT = 250_000
CAPS = {"terrain": 14_000_000, "routes": 3_500_000}


def encode(value):
    return (json.dumps(value, separators=(",", ":"), allow_nan=False) + "\n").encode()


def publish(docs, kind, records, summary):
    folder = docs / ("snowrecon_" + kind)
    folder.mkdir(exist_ok=True)
    ext = ".geojson" if kind == "terrain" else ".json"
    total = 0
    for pid, record in records.items():
        if not re.fullmatch(r"[A-Z0-9-]+v?", pid):
            raise ValueError("invalid plot ID")
        raw = encode(record)
        # Four full-precision polygons exceed the budget even as compact JSON.
        if kind == "terrain" and len(raw) > LIMIT:
            raw = gzip.compress(raw, mtime=0)
        total += len(raw)
        if len(raw) > LIMIT or total > CAPS[kind]:
            raise ValueError(f"{kind} budget exceeded at {pid}")
        (folder / (pid + ext)).write_bytes(raw)
    for file in folder.glob("*" + ext):
        if file.stem not in records:
            file.unlink()
    if docs == DOCS:
        summary = stamped(f"docs/snowrecon_{kind}.json", summary)
    folder.with_suffix(".json").write_bytes(encode(summary))


def terrain_summary(metrics, groups, tbar):
    return {pid: dict(row, has_lines=pid in groups, has_tbar=tbar.get(pid, {}).get("tbar_ok") is True)
            if row is not None else None for pid, row in metrics.items()}


def publish_tbar():
    source = DOCS.parent / "data/snowrecon_tbar.json"
    if not source.exists():
        return
    rows = payload("data/snowrecon_tbar.json", json.loads(source.read_bytes()))
    metrics = payload("data/snowrecon_terrain.json",
                      json.loads((DOCS.parent / "data/snowrecon_terrain.json").read_bytes()))
    groups = {f.stem for f in (DOCS/"snowrecon_terrain").glob("*.geojson")}
    for name, summary in [("tbar", rows), ("terrain", terrain_summary(metrics, groups, rows))]:
        path = f"docs/snowrecon_{name}.json"
        (DOCS.parent/path).write_bytes(encode(stamped(path, summary)))


def write_terrain(docs, metrics, features):
    groups = defaultdict(list)
    for ft in features:
        groups[ft["properties"]["id"]].append(ft)
    records = {pid: dict(type="FeatureCollection", features=fts) for pid, fts in groups.items()}
    summary = {pid: dict(row, has_lines=pid in groups) if row is not None else None
               for pid, row in metrics.items()}
    if docs == DOCS:
        rows = json.loads((DOCS.parent/"data/snowrecon_tbar.json").read_bytes())
        summary = terrain_summary(metrics, groups, rows)
    publish(docs, "terrain", records, summary)


def write_routes(docs, rows):
    paths, summary = {}, {}
    for pid, row in rows.items():
        summary[pid] = {} if row else None
        for vehicle, route in (row or {}).items():
            stats = dict(route) if route else None
            if stats and "path" in stats:
                paths.setdefault(pid, {})[vehicle] = stats.pop("path")
            summary[pid][vehicle] = stats
    publish(docs, "routes", paths, summary)


def read_terrain(file):
    raw = file.read_bytes()
    return json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)


def check_files(folder, expected):
    files = list(folder.iterdir())
    sizes = [f.stat().st_size for f in files]
    if ({f.name for f in files} != expected or any(not f.is_file() for f in files)
            or max(sizes, default=0) > LIMIT or sum(sizes) > CAPS[folder.name.removeprefix("snowrecon_")]):
        raise ValueError(f"unexpected files or size in {folder}")


def terrain_files(docs, ids):
    rows = payload("docs/snowrecon_terrain.json", json.loads((docs / "snowrecon_terrain.json").read_bytes()))
    if set(rows) != set(ids) or any(r is not None and type(r.get("has_lines")) is not bool
                                   for r in rows.values()):
        raise ValueError("terrain coverage or flags")
    folder = docs / "snowrecon_terrain"
    names = [pid + ".geojson" for pid, r in rows.items() if r and r["has_lines"]]
    check_files(folder, set(names))
    return [folder / name for name in names]


def read_routes(docs):
    folder = docs / "snowrecon_routes"
    rows = payload("docs/snowrecon_routes.json", json.loads(folder.with_suffix(".json").read_bytes()))
    expected = {}
    for pid, row in rows.items():
        for vehicle in ("cat", "tracked"):
            route = (row or {}).get(vehicle)
            if route and "path" in route:
                raise ValueError("path in route summary")
            if route and route["feasible"]:
                expected.setdefault(pid, set()).add(vehicle)
    check_files(folder, {pid + ".json" for pid in expected})
    for pid, vehicles in expected.items():
        paths = json.loads((folder / (pid + ".json")).read_bytes())
        if set(paths) != vehicles:
            raise ValueError(f"route path mismatch for {pid}")
        for vehicle, path in paths.items():
            rows[pid][vehicle]["path"] = path
    return rows


def migrate(ref):
    def original(name):
        return subprocess.check_output(["git", "show", f"{ref}:docs/snowrecon_{name}"], cwd=DOCS)

    terrain, routes, metrics = map(original, ("terrain.geojson", "routes.json", "terrain.json"))
    write_terrain(DOCS, json.loads(metrics), json.loads(terrain)["features"])
    write_routes(DOCS, json.loads(routes))
    features = [ft for file in terrain_files(DOCS, json.loads(metrics))
                for ft in read_terrain(file)["features"]]
    rows = payload("docs/snowrecon_terrain.json", json.loads((DOCS / "snowrecon_terrain.json").read_bytes()))
    for row in rows.values():
        if row is not None:
            del row["has_lines"]
            row.pop("has_tbar", None)
    if (encode(dict(type="FeatureCollection", features=features)) != terrain
            or encode(read_routes(DOCS)) != routes or encode(rows) != metrics):
        raise ValueError("overlay migration changed source bytes")
    print("Byte-identical terrain, routes and original metrics", len(features), "features")


if __name__ == "__main__":
    import sys
    migrate(sys.argv[1] if len(sys.argv) > 1 else "295551f0")
