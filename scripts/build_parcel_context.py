"""Pack private geometry extracts into public whole-ring files. See parcel_context/README.md."""

import json, sys, gzip, collections, hashlib, math, shutil
from pathlib import Path
import shapely as s, numpy as np

D = Path(sys.argv[2])
region = sys.argv[1]
jp = region == "jp"
assert region in ("us", "jp")
out = Path(sys.argv[3]) / region
out.mkdir(exist_ok=False, parents=True)
A = {
    i: d
    for i, d in json.load(open(D / "plots")).items()
    if d["country"] == ("Japan" if jp else "USA")
}
ids = list(A)
boxes = [s.box(*d["box"]) for d in A.values()]
tree = s.STRtree(boxes)
tiles = collections.defaultdict(dict)
seen = set()
sources = collections.defaultdict(list)
errors = collections.defaultdict(set)
if jp:
    jobs = {}
    # Prefer whole MOJ XML polygons. A secondary AMX extract may cover a
    # municipality for which the XML archive was absent or unreadable.
    for code, affected in json.load(open(D / "jpjobs")).items():
        name = "jp" + code
        if not (D / (name + ".gz")).exists() and (D / ("am" + code + ".gz")).exists():
            name = "am" + code
            code = "AMX:" + code
        jobs[name] = (code, None, affected)
    for code, affected in json.load(open(D / "partial.json")).items():
        if "am" + code in jobs:
            for i in affected:
                errors[i].add("AMX:" + code)
else:
    jobs = {**json.load(open(D / "jobs")), **json.load(open(D / "extra"))}


def ingest(name):
    raw = gzip.decompress((D / (name + ".gz")).read_bytes())
    if len(raw) < 4:
        return
    geoms = s.from_geojson(b'{"type":"GeometryCollection","geometries":' + raw + b"}")
    polys = s.get_parts(s.get_parts(geoms))
    hit = np.unique(tree.query(polys, predicate="intersects")[0])
    rings = s.get_rings(polys[hit])
    for ring in rings:
        coords = np.rint(s.get_coordinates(ring) * 1e6).astype("<i4")
        if len(coords) < 4:
            continue
        key = hashlib.sha256(coords).digest()
        if key in seen:
            continue
        seen.add(key)
        x, y, X, Y = ring.bounds
        # Dense urban areas need smaller batches than western ranches.
        scale = 4 if jp else 1
        tile = (int((x + X) * 4 * scale), int((y + Y) * 5 * scale))
        tiles[tile][key] = coords


for name, (k, b, ii) in sorted(jobs.items()):
    if (D / (name + ".gz")).exists():
        ingest(name)
        for i in ii:
            sources[i].append(k)
    elif not k.startswith("ID:"):
        for i in ii:
            errors[i].add(k)
print(len(seen), len(tiles), flush=True)
index = []
allrings = []


def write(batch):
    if shutil.disk_usage(out).free < 6 * 2**30:
        raise SystemExit()
    a = np.concatenate(batch)
    start = np.cumsum([0] + list(map(len, batch[:-1])))
    delta = np.diff(a, axis=0, prepend=np.zeros((1, 2), dtype="<i4"))
    delta[start] = a[start]
    data = gzip.compress(
        np.array([len(batch)] + list(map(len, batch)), dtype="<i4").tobytes()
        + delta.tobytes(),
        6,
        mtime=0,
    )
    assert len(data) < 5000000
    key = hashlib.sha256(data).hexdigest()[:16]
    (out / (key + ".bin")).write_bytes(data)
    index.append([key, *map(int, a.min(axis=0)), *map(int, a.max(axis=0))])
    allrings.extend(batch)


for _, data in sorted(tiles.items()):
    batch = []
    n = 0
    for a in data.values():
        batch.append(a)
        n += len(a)
        if n >= 32000:
            write(batch)
            batch = []
            n = 0
    if n:
        write(batch)
print(len(index), sum(p.stat().st_size for p in out.glob("*.bin")), flush=True)
lines = s.linestrings(
    np.concatenate(allrings) / 1e6,
    indices=np.repeat(np.arange(len(allrings)), list(map(len, allrings))),
)
lt = s.STRtree(lines)
report = {}
notes = {}
for i, d in A.items():
    x, y, X, Y = d["plot"]
    b = s.box(*(round(t, 7) for t in d["box"]))
    old = d["old"]
    oldmargin = (
        round(
            min(
                (x - old[0]) * 111320 * math.cos(math.radians(y)),
                (old[2] - X) * 111320 * math.cos(math.radians(Y)),
                (y - old[1]) * 111000,
                (old[3] - Y) * 111000,
            )
        )
        if old and all(map(math.isfinite, old)) and not d["missing"]
        else None
    )
    count = len(lt.query(b, predicate="intersects"))
    reason = None
    if count < 2:
        reason = "No surrounding parcel data here."
    elif not sources[i] or errors[i]:
        reason = "Some nearby parcel data is unavailable."
    elif d["missing"]:
        reason = "Plot edge unavailable. Parcel distances are approximate."
    if reason:
        notes[i] = reason
    report[i] = dict(
        decks=d["tabs"],
        plot=None if d["missing"] else [round(t, 7) for t in d["plot"]],
        window=[round(t, 7) for t in d["box"]],
        rings=count,
        oldExtentM=oldmargin,
        sources=sorted(set(sources[i])),
        missing=sorted(errors[i]),
        note=reason,
    )
for f, v in [("index", dict(tiles=index, notes=notes)), ("coverage", report)]:
    (out / (f + ".json")).write_text(
        json.dumps(v, separators=(",", ":"), ensure_ascii=False) + "\n"
    )
print(collections.Counter(notes.values()))
