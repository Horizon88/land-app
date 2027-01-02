"""Grant County. Offline inventory first, then separately metered cache recovery."""

import json, itertools, shutil, subprocess, datetime, sys
from pathlib import Path
import shapely as sh
from shapely.ops import transform
from snowrecon_dossiers import US, ROOT

D = US / "grant118"
W = ROOT / ".west/grant118-scratch"
MARK = ".lane-grant118"
SHARED = [
    Path.home() / ".cache/snowrecon",
    Path("/tmp/sr74a"),
    Path("/tmp/sr71"),
    Path("/tmp/sr90a"),
]


def read(p):
    return json.loads(p.read_text())


def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, separators=(",", ":"), allow_nan=False) + "\n")


def df():
    return dict(
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        free=int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
        * 1024,
    )


def remove(path, shared=SHARED):
    root = path.resolve()
    if (
        path.is_symlink()
        or any(s.resolve() == root or s.resolve() in root.parents for s in shared)
        or not (root / MARK).is_file()
        or (root / MARK).is_symlink()
    ):
        raise ValueError("unsafe scratch")
    files = list(root.rglob("*"))
    if any(p.is_symlink() or root not in p.resolve().parents for p in files):
        raise ValueError("unsafe child")
    size = sum(p.stat().st_blocks * 512 for p in files if p.is_file())
    shutil.rmtree(root)
    return size


def close(stage):
    before = df()
    n = remove(W) if W.exists() else 0
    p = D / "disk.json"
    log = (
        read(p)
        if p.exists()
        else dict(
            shared=["~/.cache/snowrecon", "/tmp/sr74a", "/tmp/sr71", "/tmp/sr90a"],
            events=[],
            requests=[],
        )
    )
    log["events"].append(dict(stage=stage, before=before, removed_bytes=n, after=df()))
    save(p, log)


def start():
    W.mkdir()
    (W / MARK).touch()


def inventory():
    east = read(US / "front117/east.json")
    sources = {
        "eor100": read(US / "eor100/corners.json"),
        "king101": read(US / "king101/fill.json"),
    }
    roots = {
        x["key"]: sources[x["source"]][x["index"]]
        for x in east["rows"]
        if x["status"] == "matching edge"
    }
    groups = read(US / "front117/groups.json")
    assert len(groups) == 91 and len(roots) == 126
    return east, roots, groups


def desk():
    close("start")
    start()
    east, roots, groups = inventory()
    out = []
    for group in groups:
        seed = sorted(set(group) & roots.keys())
        edges = {
            tuple(sorted((a, e["lot"])))
            for a in seed
            for e in east["graph"][a]["links"]
            if e["same_record"] and e["shared_m"] > 0
        }
        assert set(itertools.chain(*edges)) == set(group)
        layouts = [
            list(keys)
            for n in (1, 2, 3)
            for keys in itertools.combinations(group, n)
            if set(keys) & roots.keys()
            and sum(pair in edges for pair in itertools.combinations(keys, 2)) >= n - 1
        ]
        out.append(
            dict(
                id=group[0],
                members=group,
                seeds=seed,
                layouts=layouts,
                outline=dict(
                    type="GeometryCollection",
                    geometries=[
                        dict(type="Point", coordinates=roots[k]["corner"]) for k in seed
                    ],
                ),
                flags={k: east["graph"][k]["flags"] for k in seed},
                corners={
                    k: dict(max_m=roots[k]["max_m"], forest_m=roots[k]["high_gap_m"])
                    for k in seed
                },
                footprints="missing_cache",
            )
        )
    save(D / "desk.json", out)
    save(
        D / "excluded.json", [x for x in east["rows"] if x["status"] != "matching edge"]
    )
    print(len(out), sum(len(x["layouts"]) for x in out))
    close("desk")


def query(url, params):
    import requests

    p = D / "disk.json"
    log = read(p)
    budget = int(0.3 * 2**30) - sum(x["bytes"] for x in log["requests"])
    guard = df()
    if guard["free"] < 7 * 2**30 or budget < 8 * 2**20:
        raise RuntimeError("queued_disk")
    row = dict(guard, kind="parcel geometry backup", bytes=0)
    log["requests"].append(row)
    try:
        with requests.post(
            url, data=params, allow_redirects=False, timeout=50, stream=True
        ) as r:
            row["status"] = r.status_code
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_content(65536):
                row["bytes"] += len(chunk)
                if row["bytes"] > budget:
                    raise RuntimeError("meter")
                buf.extend(chunk)
            return json.loads(buf)
    finally:
        save(p, log)


def recover():
    from snowrecon_east117 import origins

    start()
    url = read(US / "eor100/summary.json")["counties"]["41023"]["source"] + "/query"
    records = {}
    from collections import defaultdict

    ids = defaultdict(set)

    def fetch(**kw):
        d = query(
            url,
            dict(
                f="geojson",
                outFields="FID,MapTaxlot,AIMP,ALND",
                returnGeometry="true",
                outSR=5070,
                geometryPrecision=2,
                **kw,
            ),
        )
        assert "features" in d and not d.get("exceededTransferLimit")
        for f in d["features"]:
            v = f["properties"]
            k = v["FID"]
            ids[str(v["MapTaxlot"] or "").strip()].add(k)
            b, l = v["AIMP"], v["ALND"]
            records[k] = (
                (
                    sh.make_valid(sh.geometry.shape(f["geometry"]))
                    if f.get("geometry")
                    else None
                ),
                dict(
                    built=None if b is None else b > 0,
                    high_value=None if None in (b, l) else b + l >= 1000000,
                ),
            )

    keys = sorted({x["lot"] for x in origins() if x["county"] == "41023" and x["lot"]})
    for j in range(0, len(keys), 45):
        fetch(where="MapTaxlot IN ('" + "','".join(keys[j : j + 45]) + "')")
    keyed = [next(iter(ids[k])) for k in keys if len(ids[k]) == 1]
    for j in range(0, len(keyed), 30):
        boxes = [
            records[k][0].envelope.buffer(1, join_style=2)
            for k in keyed[j : j + 30]
            if records[k][0] is not None
        ]
        rings = [
            list(sh.geometry.polygon.orient(p, sign=-1).exterior.coords)
            for p in sh.get_parts(sh.union_all(boxes))
        ]
        if rings:
            fetch(
                geometryType="esriGeometryPolygon",
                geometry=json.dumps(dict(rings=rings)),
                inSR=5070,
                spatialRel="esriSpatialRelIntersects",
            )
    labels = {k: f"G{i:04}" for i, k in enumerate(sorted(records), 1)}
    east, roots, groups = inventory()
    data = {labels[k]: v for k, v in records.items()}
    for a, x in roots.items():
        assert ids[x["lot"]] == {k for k in keyed if labels[k] == a}
        for e in east["graph"][a]["links"]:
            assert (
                abs(
                    data[a][0].boundary.intersection(data[e["lot"]][0].boundary).length
                    - e["shared_m"]
                )
                < 1e-6
            )
    save(
        D / "recovered.json",
        {
            k: dict(shape=sh.to_wkb(data[k][0], hex=True), flags=data[k][1])
            for k in sorted(set(itertools.chain(*groups)))
        },
    )
    close("geometry backup")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
