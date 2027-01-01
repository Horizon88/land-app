"""Index numeric gates and raw inputs in all tracked JSON-family records at the stack base."""

import hashlib, gzip, json, subprocess, re
from pathlib import Path
from collections import Counter

BASE = "72f2f92fa0fb55e1bcaea440bd59105a8b6751d3"
D = Path("data/ut109")
GATES = {"steep", "floor", "capacity", "transport", "road", "intermediate"}
INPUTS = {
    "steep_sustained",
    "road_m",
    "return_15_25_m",
    "transport",
    "models",
    "vert_above_floor_m",
    "ski_ac_above_floor",
}


def walk(v, path=(), parents=()):
    if isinstance(v, list):
        for i, x in enumerate(v):
            if isinstance(x, (dict, list)):
                yield from walk(x, path + (i,), parents)
    elif isinstance(v, dict):
        g = GATES <= v.keys() and all(
            isinstance(v[k], dict) and "pass" in v[k] for k in GATES
        )
        raw = INPUTS <= v.keys()
        if g or raw:
            yield path, v, parents, "gates" if g else "inputs"
        for k, x in v.items():
            if isinstance(x, (dict, list)):
                yield from walk(x, path + (k,), (v,) + parents)


def scan(visit):
    counts = Counter()
    files = subprocess.check_output(["git", "ls-tree", "-rlz", BASE]).split(b"\0")
    for line in files:
        if not line:
            continue
        meta, name = line.split(b"\t", 1)
        name = name.decode()
        if not re.search(r"\.(geojson|json|jsonl|ndjson)(\.gz)?$", name):
            continue
        counts["files"] += 1
        oid = meta.split()[2].decode()
        data = Path(name).read_bytes() if Path(name).exists() else b""
        if (
            hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            != oid
        ):
            data = subprocess.check_output(["git", "cat-file", "blob", oid])
        if name.endswith(".gz"):
            data = gzip.decompress(data)
        if not (b'"intermediate"' in data or b'"vert_above_floor_m"' in data):
            continue
        if b'"transport"' not in data:
            continue
        counts["parsed"] += 1
        lines = bool(re.search(r"\.(jsonl|ndjson)", name))
        for j, b in enumerate(data.splitlines() if lines else [data]):
            if not b.strip():
                continue
            for path, v, parents, kind in walk(json.loads(b), (j,) if lines else ()):
                counts[kind] += 1
                visit(name, path, v, parents, kind)
    return counts
