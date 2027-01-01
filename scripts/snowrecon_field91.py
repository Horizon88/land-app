"""Group the private endpoints before checking the strongest unmeasured blocks."""

import sys
from unittest.mock import patch
from snowrecon_mt_private91 import (
    setup,
    BASE,
    OUT,
    read,
    save,
    sh,
    a,
    l,
    gate,
    edge,
    transform,
)
from snowrecon_live89 import b, v, n, US, ROOT


def roots(early=False):
    import shutil

    w = setup("field" if early else "final")

    def reuse(folder, pattern):
        if not early:
            for f in (BASE / "field" / folder).glob(pattern):
                target = w / folder / f.name
                if not target.exists():
                    shutil.copyfile(f, target)

    reuse("checks", "*")
    reuse("MT.work", "*.ring")
    v.r.W = w
    pool = read(OUT / "queue.geojson")["features"]
    save(w / "pool", pool)
    if not early:
        b.query()
    selected = {}
    checks = {}
    for f in sorted(pool, key=lambda x: -x["properties"]["rank_m"]):
        key = f["properties"]["id"]
        if not (w / "checks" / key).exists():
            checks[key] = dict(reason="pending DNRC query")
            continue
        row = checks[key] = read(w / "checks" / key)
        for item in row["parcels"].values():
            if item.pop("geometry", None):
                item["anchor"] = selected.setdefault(item["pid"], key)
    save(w / "selected", selected)
    save(w / "intersections", checks)
    if not early:
        save(OUT / "intersections.json", checks)
    print(len(selected), "anchors", flush=True)
    with patch.object(
        b.prev, "scope", lambda: {"MT-" + i: [i] for i in selected}
    ), patch.object(b.prev, "ladder", lambda f: {}):
        b.prev.roots()
    b.extend()
    reuse("MT.work", "*.land")
    reuse(".", "sma*.json")
    reuse(".", "state*.json")
    b.layer()


def early():
    roots(True)


def layouts():
    w = setup("final")
    ids = {x["pid"] for x in read(w / "MT.geo").values()}
    if not (w / "check10").exists():
        b.resort(ids, "check10")
    b.layouts()
    v.affiliate()
    retry_operating()
    b.travel()


def retry_operating():
    """Retry only missed operating footprints, retaining the original attempt."""
    w = setup("final")
    refs = read(w / "operating")
    missing = {x["area"] for x in refs if x["status"] != "checked"}
    if not missing:
        return
    areas = [
        (label, p, "MT")
        for label, p in v.idaho.maps()
        if label in missing and p.area and p.intersects(a.state("MT"))
    ]
    pairs = set()
    for job in areas:
        stats, group = v.idaho.reference(job)
        pairs.update(pair for pair in group if all(pair))
        for x in refs:
            if x["area"] == stats["area"]:
                x["first_status"] = x["status"]
                x.update(stats)
    checks = read(w / "check10")
    if pairs:
        for group in a.chunks(sorted(checks), 60):
            for f in b.fetchlots(group):
                z = f["properties"]
                if v.idaho.identity("MT", z) in pairs:
                    checks[z["PARCELID"]].update(
                        full_tuple_match=True, land=gate.EXCLUDED
                    )
    save(w / "check10", checks)
    save(w / "operating", refs)


def previous():
    refs = {}

    def add(lots, path):
        key = b.key(lots)
        if key:
            refs.setdefault(key, []).append(path)

    for key, x in read(US / "audit82/audit.json").items():
        if x.get("return_m") is not None or x.get("prior_lidar") == "confirmed":
            add(x["lots"], "audit82/audit.json")
    for key, x in read(US / "review84/review.json")["comparison"].items():
        add(key.split("+"), x["source"])
    for path in [
        "review84/field.json",
        "review84/grass.json",
        "gate74/results.json",
        "pending89/regional.json",
        "audit82/blocks.json",
    ]:
        for x in read(US / path).get("layouts", {}).values():
            if x.get("lots") and ("measurement" in x or "lidar" in x):
                add(x["lots"], path)
    for key, x in read(ROOT / "data/snowrecon_us_lidar_claims.json").items():
        if x.get("source"):
            add(key.split("+"), x["source"])
    add(
        read(US / "sweetgrass/sweetgrass.json")["card"]["parcel"].split("+"),
        "sweetgrass/sweetgrass.json",
    )
    return refs


def jobs():
    w = setup("final")
    rows = read(w / "layouts")
    # The preflight can be repeated after a new boundary source is cached.
    for x in rows.values():
        if x.pop("grid", None) or x["reason"] in (
            "alternate in ranked block",
            "outside 15-block limit",
        ):
            x["reason"] = "queued"
    refs = previous()
    singles = {}
    for key, paths in refs.items():
        for i in key.split("+"):
            singles.setdefault(i, set()).update(paths)
    checks = read(w / "check10")
    controls = read(US / "review84/review.json")["controls"]
    excluded = {i for x in controls for i in x["lots"]}
    for i, x in checks.items():
        if i in excluded:
            x.update(land=gate.EXCLUDED, control_source="review84/review.json")
        if i in singles:
            x["citations"] = sorted(singles[i])
    save(w / "check10", checks)
    led = read(w / "ledger")
    tree = b.public_edges()
    for i, x in led.items():
        if "sources" not in x:
            continue
        p = sh.from_wkb(a.land("MT", i)["private"])
        x["nf_m"] = p.distance(tree.geometries[tree.nearest(p)])
    save(w / "ledger", led)
    shapes = read(w / "shapes")
    lines = {}
    ranks = {}
    for f in read(w / "pool"):
        v0 = f["properties"]
        ranks[v0["id"]] = v0["rank_m"]
        lines[v0["id"]] = transform(edge.xy, sh.geometry.shape(f["geometry"]))
    roots = read(w / "selected")
    for k, x in rows.items():
        key = b.key(x["lots"])
        path = max((roots[i] for i in x["lots"] if i in roots), key=ranks.get)
        line = lines[path]
        shape = transform(edge.xy, sh.geometry.shape(shapes[k]))
        x.update(
            rank_m=ranks[path],
            corridor=path,
            inside_m=line.intersection(shape).length,
            corridor_m=line.length,
        )
        x["covered_fraction"] = min(1.0, x["inside_m"] / line.length)
        if any(checks[i]["land"] == gate.EXCLUDED for i in x["lots"]):
            x["reason"] = gate.EXCLUDED
        elif key in refs:
            x["reason"] = "cited " + ", ".join(refs[key])
        elif not x["boundary_ok"]:
            x["reason"] = "boundary review"
        elif x["fit"]["status"] != "qualified":
            x["reason"] = x["fit"]["status"]
    queue = {}
    for k, x in sorted(
        rows.items(),
        key=lambda kv: (
            -kv[1]["rank_m"],
            -round(kv[1]["covered_fraction"], 6),
            min(led[i]["nf_m"] for i in kv[1]["objects"]) > 5,
            len(kv[1]["lots"]),
            kv[0],
        ),
    ):
        if x["reason"] != "queued":
            continue
        c = "grid-" + str(x["block"])
        if c in queue:
            x["reason"] = "alternate in ranked block"
            continue
        if len(queue) >= 15:
            x["reason"] = "outside 15-block limit"
            continue
        queue[c] = n.row(c, sh.geometry.shape(shapes[k]))
        x["grid"] = c
    print("jobs", len(queue), flush=True)
    save(w / "layouts", rows)
    save(w / "jobs", queue)


def measure():
    import shutil, re

    w = setup("final")
    a.e.guard = l.guard
    a.e.setup()
    n.audit.guard = l.guard
    rows = read(w / "layouts")
    for c, job in read(w / "jobs").items():
        x = next(
            x
            for x in rows.values()
            if x.get("grid", x.get("attempted_grid")) == c
            or (
                x["reason"].startswith("pending_lidar")
                and "grid-" + str(x["block"]) == c
            )
        )
        if x["reason"].startswith("pending_lidar"):
            x.update(grid=c, reason="queued")
        try:
            try:
                n.audit.metadata(job)
            except (KeyError, OSError) as exc:
                x["metadata_retry"] = type(exc).__name__
                n.audit.metadata(job)
            urls = read(w / (c + ".json"))
            x["products"] = urls
            if not urls:
                x["reason"] = "pending_lidar · no indexed native product"
            elif any(re.search(r"Phase[_ ]?6|QL2", url, re.I) for url in urls):
                x["reason"] = "pending_lidar · two controls unavailable"
            else:
                if not (w / (c + ".identity")).exists():
                    b.window(c)
                if read(w / (c + ".info"))["missing"]:
                    x["reason"] = "pending_lidar · native holes"
        except Exception as exc:
            x["reason"] = "pending_lidar · " + type(exc).__name__
            print(c, x["reason"], flush=True)
            if l.free() < 6 * 2**30:
                raise
        finally:
            shutil.rmtree(w / ("tiles-" + c), ignore_errors=True)
        if x["reason"] != "queued":
            x["attempted_grid"] = x.pop("grid")
    save(w / "layouts", rows)
    b.replay()
    b.corners()
    b.exposure()


def report():
    w = setup("final")
    # Some indexed products cover only nodata within the requested window.
    # Preserve the complete per-window checks alongside the contributor tests.
    native = {}

    def contributors(path):
        data = read(path)
        if path.suffix == ".identity":
            windows = [
                x for x in read(path.with_suffix(".info"))["windows"] if "missing" in x
            ]
            assert len(windows) == len(data)
            native[path.stem] = [
                dict(test, url=window["url"]) for test, window in zip(data, windows)
            ]
            assert all(t["different"] == 0 and t["resolution_m"] == 1 for t in data)
            return [test for test in data if test["valid"]]
        return data

    with patch.object(v, "OUT", OUT), patch.object(b, "read", contributors):
        v.report_blocks()
    (OUT / "final.json").replace(OUT / "field.json")
    d = read(OUT / "field.json")
    for k, grid in d["grids"].items():
        grid["all_windows"] = native[k]
    shapes = read(w / "shapes")
    # The original closure also tested alternatives outside the claims index.
    prior = {
        b.key(x["lots"]): k
        for k, x in read(US / "sweetgrass/close.json")["layouts"].items()
    }
    for key, row in d["layouts"].items():
        reference = prior.get(b.key(row["lots"]))
        if reference:
            row["prior_layout"] = "sweetgrass/close.json#" + reference
            if "measurement" in row:
                row["comparison_only"] = True
            elif row["land"] != gate.EXCLUDED and not row["decision"].startswith(
                "cited"
            ):
                row["decision"] = "cited " + row["prior_layout"]
        row["disconnected_after_clipping"] = shapes[key]["type"] == "MultiPolygon"
        if row["disconnected_after_clipping"]:
            assert "measurement" not in row
    d["controls"] = read(US / "review84/review.json")["controls"]
    count = sum("measurement" in x for x in d["layouts"].values())
    d["summary"] = (
        f"{len(d['roots'])} private anchors · {len(d['ledger'])} lots · {len(d['layouts'])} layouts · {count} native measurements. No promotions. Open the block ledger for individual reasons, flags and distances."
    )
    save(OUT / "field.json", d)


def stats():
    logs = {}
    for p in sorted(BASE.iterdir()):
        if not (p / "samples").exists():
            continue
        samples = list(map(int, (p / "samples").read_text().split()))
        allowed = [s for s in samples if s >= 6 * 2**30]
        stopped = [s for s in samples if s < 6 * 2**30]
        size = int((p / "bytes").read_text())
        assert size <= 2**31
        logs[p.name] = dict(
            samples=len(samples),
            meter_bytes=size,
            minimum_allowed_sample=min(allowed),
            blocked_samples=stopped,
        )
    save(
        OUT / "disk.json",
        dict(
            limit=2**31,
            guard=6 * 2**30,
            runs=logs,
            incident="Eastern acquisition paused below 6 GiB. Shared volume reached 3.7 GiB during swap pressure. Removed own partial tile and completed scratch. No shared tiles removed.",
        ),
    )


if __name__ == "__main__":
    for cmd in sys.argv[1:]:
        globals()[cmd]()
