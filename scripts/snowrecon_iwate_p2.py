"""Iwate polygon evidence. No register text or party details leave the reader."""

from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
import pyogrio.raw
import shapely as sh

import snowrecon_iwate_shinrinbo as old
import snowrecon_inputs as inputs
import snowrecon_honshu_swarm_b as b
from snowrecon_batch import core, read

TOWNS = {
    "03366": "西和賀町",
    "03303": "岩手町",
    "03213": "二戸市",
    **{k: v for k, v in b.TOWNS.items() if k.startswith("03")},
}
SOURCE = "scripts/snowrecon_iwate_p2_sources.json"
PUBLIC = {"04", "05", "06", "13", "14", "15"}


def checked(name, pins):
    path = b.CACHE / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != pins[name]["sha256"]:
        raise ValueError("source mismatch " + name)
    return path


def flags(row):
    codes = tuple(
        row[k].strip() for k in ("森林所有形態", "土地所有形態", "分収林", "保安林＿１", "保安林＿２")
    )
    _, protected = old.flags([codes])
    return (
        bool(PUBLIC.intersection(codes[:2]) or codes[2]),
        protected,
        not all(codes[:2]) or "09" in codes[:2],
    )


def joined(stem, pins):
    path = checked(stem + ".csv", pins)
    index = defaultdict(set)
    with path.open("rb") as raw:
        encoding = "utf-8-sig" if raw.peek(3).startswith(b"\xef\xbb\xbf") else "cp932"
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding=encoding)):
            index[int(row["林班"]), int(row["小班"])].add(flags(row))
    path = checked(stem + ".zip", pins)
    enc = "utf8" if stem in ("八幡平市", "葛巻町", "二戸市", "西和賀町") else "cp932"
    meta, _, raw, cols = pyogrio.raw.read(
        "/vsizip/" + str(path.resolve()), encoding=enc, columns=["林班", "小班"]
    )
    if meta["crs"] != "EPSG:6678":
        raise ValueError("unexpected Iwate CRS")
    fields = dict(zip(meta["fields"], cols))
    codes = [index.get((int(x), int(y)), set()) for x, y in zip(fields["林班"], fields["小班"])]
    g = sh.from_wkb(raw)
    if len(g) != len(codes) or sh.is_missing(g).any():
        raise ValueError("polygon loss")
    bad = ~sh.is_valid(g)
    g[bad] = sh.buffer(g[bad], 0)
    public, hoan, unknown = np.array(
        [(any(f[0] for f in s), any(f[1] for f in s), len(s) != 1 or any(f[2] for f in s)) for s in codes]
    ).T
    return g, public, hoan, unknown, sum(map(bool, codes))


def boundary(code):
    with zipfile.ZipFile(old.t.checked("N03_03.zip")) as z:
        units = json.loads(z.read("N03-20260101_03.geojson"))["features"]
    return sh.union_all(
        [sh.make_valid(sh.geometry.shape(f["geometry"])) for f in units if f["properties"]["N03_007"] == code]
    )


def clip(g, bounds):
    h = sh.clip_by_rect(g, *bounds)
    return h if h.is_valid else h.buffer(0)


def coverage(town, polygons, public):
    """Exact area ratios via disjoint projected tiles. Dissolve overlaps before counting."""
    cover = b.load_kind(
        old.t.checked("A13-15_03_GML.zip"),
        "private_plan",
        town.envelope.buffer(0.001),
        simplify=False,
        windowed=True,
    )
    plan = core.to_metres(sh.union_all(cover).intersection(town), 6678)
    tree = sh.STRtree(polygons)
    x, y, X, Y = map(int, sh.total_bounds([plan, *polygons]))
    covered = blocked = 0.0
    step = 2000
    for i in range(x - 1, X + 1, step):
        for j in range(y - 1, Y + 1, step):
            box = sh.box(i, j, i + step, j + step)
            ids = tree.query(box)
            if not len(ids):
                continue
            pieces = sh.clip_by_rect(polygons[ids], *box.bounds)
            bad = ~sh.is_valid(pieces)
            pieces[bad] = sh.buffer(pieces[bad], 0)
            blocked += sh.union_all(pieces[public[ids]]).area
            part = clip(plan, box.bounds)
            if not part.is_empty:
                covered += part.intersection(sh.union_all(pieces)).area
    return covered / plan.area, blocked, plan.area


def sample(code, hoan):
    import heapq

    def lots():
        with (b.CACHE / (code + ".jsonl")).open() as f:
            for line in f:
                _, raw = json.loads(line)
                g = sh.from_wkb(raw)
                yield hashlib.sha256(sh.to_wkb(sh.normalize(g), byte_order=1)).hexdigest(), g

    chosen = heapq.nsmallest(20, lots(), key=lambda item: item[0])
    if not chosen:
        return 0, 0
    gs = [g for _, g in chosen]
    mask = sh.union_all([g.envelope.buffer(0.001) for g in gs])
    protected = sh.STRtree(
        b.load_kind(old.t.checked("A13-15_03_GML.zip"), "hoan", mask, simplify=False, windowed=True)
    )

    def hit(tree, g):
        return any(g.intersection(tree.geometries[i]).area > 0 for i in tree.query(g))

    return len(gs), sum(hit(hoan, core.to_metres(g, 6678)) == hit(protected, g) for g in gs)


def eligible(joined, total, ratio, n, agree):
    return total > 0 and joined * 100 >= 99 * total and ratio >= 0.98 and n == 20 and agree >= 19


def assess(g, tree, public, unknown, complete, outside):
    ids = tree.query(g, predicate="dwithin", distance=30)
    cover = sh.union_all(tree.geometries[ids]).intersection(g).area / g.area
    if public[ids].any():
        status = "block"
    elif not complete or not outside or unknown[ids].any() or cover < 0.95:
        status = "hold"
    else:
        status = "clear"
    return status, round(min(cover, 1), 6)


def build(code, cache):
    pins = {**read(inputs.IWATE_SOURCES), **read(SOURCE)}
    (stem,) = [Path(k).stem for k in pins if k.startswith(TOWNS[code]) and k.endswith(".csv")]
    gs, public, hoan, unknown, matched = joined(stem, pins)
    print(code, len(gs), matched, flush=True)
    ratio, area, plan = coverage(boundary(code), gs, public)
    print(code, ratio, area, flush=True)
    (cache / (code + ".wkb")).write_text("\n".join(sh.to_wkb(gs, hex=True)))
    np.savez(cache / (code + ".npz"), public=public, unknown=unknown, hoan=hoan)
    stats = dict(
        polygons=len(gs),
        joined=matched,
        join_rate=round(matched / len(gs), 7),
        plan_m2=round(plan, 1),
        coverage=round(ratio, 7),
        public_or_contract_m2=round(area, 1),
    )
    (cache / (code + ".areas")).write_text(json.dumps(stats))


def finish(code, cache):
    stats = json.loads((cache / (code + ".areas")).read_text())
    gs, _, _, hoan = load_polygons(code, cache)
    n, agree = sample(code, sh.STRtree(gs[hoan]))
    ok = eligible(stats["joined"], stats["polygons"], stats["coverage"], n, agree)
    stats.update(sample=n, agree=agree, status="pending acceptance" if ok else "hold")
    print(code, stats, flush=True)
    (cache / (code + ".town")).write_text(json.dumps(stats))


def load_polygons(code, cache):
    with np.load(cache / (code + ".npz")) as data:
        gs = sh.from_wkb((cache / (code + ".wkb")).read_text().splitlines())
        return gs, data["public"], data["unknown"], data["hoan"]


def prepare(cache):
    for code in TOWNS:
        if not (cache / (code + ".areas")).exists():
            build(code, cache)
        if not (cache / (code + ".town")).exists():
            finish(code, cache)
    return {code: json.loads((cache / (code + ".town")).read_text()) for code in TOWNS}


def lot_evidence(code, lots, cache, stats):
    gs, public, unknown, _ = load_polygons(code, cache)
    tree = sh.STRtree(gs)
    mask = sh.union_all([g.envelope.buffer(0.001) for g in lots.values()])
    layers = [
        sh.STRtree(
            core.to_metres(
                np.array(
                    b.load_kind(
                        old.t.checked("A13-15_03_GML.zip"), kind, mask, simplify=False, windowed=True
                    ),
                    dtype=object,
                ),
                6678,
            )
        )
        for kind in ("kokuyu", "hoan", "private_plan")
    ]
    result = {}
    for key, g in lots.items():
        lot = core.to_metres(g, 6678)
        outside = [not len(t.query(lot, predicate="dwithin", distance=30)) for t in layers]
        status, share = assess(
            lot, tree, public, unknown, stats["status"] == "pending acceptance", all(outside[:2])
        )
        result[key] = (status, share, all(outside))
    return result
