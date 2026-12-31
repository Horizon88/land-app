"""Replay #453 on grouped footprints. Each mosaic is an independent metered run."""

import os, sys, hashlib, subprocess
from pathlib import Path
from unittest.mock import patch
import snowrecon_exposure as e
from snowrecon_exposure import read, save, n, a, sh, guard

BASE = e.ROOT / ".west/flow45"
CONTROLS = [e.BENCH, "CW-MT-06090614101010000", "NW-ID-RP57N03W030001A"]
POW = "FSE-32-MT-4143A39BE946148E"
BEN = "FSE-291-ID-49468D04D3066FF9"
if "FLOW_RUN" in os.environ:
    e.WORK = BASE / os.environ["FLOW_RUN"]
    e.setup()


def cached(url, folder):
    path = folder / url.split("/")[-1]
    digest = path.with_suffix(".tif.sha256")
    if path.exists() and digest.exists():
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(2**20), b""):
                h.update(chunk)
        if digest.read_text().split()[:1] == [h.hexdigest()]:
            return path


def acquire(uid):
    """Resolve verified tiles before GDAL can issue a range request."""
    original = a.rio.open
    hits = []

    def source(path, *args, **kw):
        if str(path).startswith("/vsicurl/http://127.0.0.1:"):
            local = cached(
                path,
                Path(os.getenv("USGS_CACHE", Path.home() / ".t3/snowrecon-data/tiles")),
            )
            if local:
                hits.append(local.name)
                path = local
        return original(path, *args, **kw)

    with patch.object(a.rio, "open", source):
        e.acquire(uid)
    return hits


def run(uid):
    folder = e.WORK
    if uid == "finish-" + POW:
        return  # #436 native quadrangle only
    import fcntl

    lock = (folder / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    if (folder / "done").exists():
        return
    start = guard()
    jobs = read(folder / "jobs")
    hits = acquire(uid)
    for k, job in jobs.items():
        if k == uid:
            continue
        out = e.measure(uid, job, folder)
        save(folder / (k + ".result"), dict(out, grid=uid))
        print(k, out.get("reason", "ok"), flush=True)
    (folder / (uid + ".npy")).unlink()
    save(
        folder / "done",
        dict(
            start_free=start,
            end_free=guard(),
            bytes_reserved=int((folder / "bytes").read_text()),
            limit=n.LIMIT,
            cache_hits=hits,
        ),
    )


def plan(jobs, groups):
    queue = []
    for group in groups:
        uid = "finish-" + group[0]
        p = sh.union_all(
            [sh.make_valid(sh.geometry.shape(jobs[i]["geometry"])) for i in group]
        )
        job = n.row(uid, p)
        job["preferred"] = list(
            dict.fromkeys(u for i in group for u in jobs[i].get("preferred", []))
        )
        folder = BASE / uid
        folder.mkdir(exist_ok=True)
        if not (folder / "bytes").exists():
            (folder / "bytes").write_text("0")
        save(folder / "jobs", {uid: job, **{i: jobs[i] for i in group}})
        queue.append(uid)
    return queue


def launch(uid):
    guard()
    subprocess.run(
        [sys.executable, __file__, "run", uid],
        env=dict(os.environ, FLOW_RUN=uid),
        check=True,
    )


def parents():
    jobs = read(BASE / "jobs")
    jobs[POW]["line"] = read(e.NV / "results.json")["top"][POW]["descent"]["polyline"]
    rows, _ = e.sites()
    groups = []
    for k, r in baseline(e.OUT / "measurements.json")["sites"].items():
        if r["status"] != "pending":
            continue
        g = [k]
        for prev in groups:
            if any(set(rows[k]["lots"]) & set(rows[i]["lots"]) for i in prev):
                g += prev
                prev.clear()
        groups.append(g)
    groups = [g for g in groups if g]
    for k in CONTROLS:
        jobs[k]["preferred"] = [
            w["url"] for w in read(e.OUT / "sources.json")["grids"][k]["windows"]
        ]
        groups.append([k])
    return plan(jobs, sorted(groups, key=len, reverse=True))


def supplements():
    e.WORK = BASE
    e.setup()
    data = baseline(e.OUT / "measurements.json")
    jobs = {}
    comps = e.comparators()
    for pid, alts in data["alternatives"].items():
        for k, v in alts.items():
            if v["status"] != "pending":
                continue
            field, url = (
                ("PARCELID", n.ob.co.DNRC)
                if "-MT-" in pid
                else (
                    "PARCEL_ID",
                    read(e.BLOCK / "adjacency.json")["lots"]["230070023"]["url"],
                )
            )
            lots = k.split("+")
            features = e.query(
                url,
                dict(outFields=field, where=field + " IN ('" + "','".join(lots) + "')"),
            )
            assert sorted(f["properties"][field] for f in features) == lots
            uid = "alt-" + k
            jobs[uid] = dict(
                n.row(
                    uid,
                    sh.union_all(
                        [
                            sh.make_valid(sh.geometry.shape(f["geometry"]))
                            for f in features
                        ]
                    ),
                ),
                **comps[pid, k]
            )
    for file in ["lidar-blocks-wywaut", "owner-blocks/west/id/lidar-north"]:
        for r in read(e.DOC / (file + ".json"))["rows"]:
            k = r["snowrecon_id"]
            if k in ["OBW-ID-F31914889A127C51", "OBW-UT-F49704DC1803D56B"]:
                assert r["rule"] == "R0" and r["descent"]
                jobs[k] = dict(
                    n.row(k, sh.geometry.shape(r["geometry"])), line=r["descent"]
                )
    return plan(jobs, [[k] for k in jobs])


def shadow_inputs():
    table = read(e.D / "snowrecon_us_neighbour_evidence/layouts.json")
    out = {}
    for k, r in e.sites()[0].items():
        if not k.startswith("R2-MT"):
            continue
        floor = r["snow"]["floor_m"]
        hit = table[n.key(r["lots"])]["fits"][str(floor)]
        assert hit["status"] == "measured"
        out[k] = dict(floor_m=floor, run=hit["steep_max_run_m"], ret=hit["return_m"])
    return out


def shadow():
    jobs = read(BASE / "jobs")
    for k, v in shadow_inputs().items():
        jobs[k].update(v, line=None)
    return plan(
        jobs,
        [
            [k for k in shadow_inputs() if k.startswith("R2-MT-" + prefix)]
            for prefix in ("43", "47")
        ],
    )


def baseline(path):
    import json

    return json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                "9892355616306a5320acb74e573286002989a58d:"
                + str(path.relative_to(e.ROOT)),
            ],
            cwd=e.ROOT,
        )
    )


def publish():
    import snowrecon_exposure_blocks as blocks
    from collections import Counter

    report = baseline(e.OUT / "measurements.json")
    grids = baseline(e.OUT / "sources.json")
    cards = baseline(e.CARDS)
    runs = {}
    checks = {}
    shadows = shadow_inputs()
    comparators = e.comparators()
    pending = {k for k, v in report["sites"].items() if v["status"] == "pending"}
    pending.update(
        "alt-" + i
        for group in report["alternatives"].values()
        for i, v in group.items()
        if v["status"] == "pending"
    )
    assert len(pending) == 67
    for file in sorted(BASE.glob("finish-*/done")):
        folder = file.parent
        runs[folder.name] = read(file)
        grids["grids"][folder.name] = read(folder / (folder.name + ".info"))
        for f in sorted(folder.glob("*.result")):
            k = f.stem
            row = read(f)
            if k in CONTROLS:
                assert all(
                    report["sites"][k][field] == v
                    for field, v in row.items()
                    if field != "grid"
                )
                checks[k] = row
                continue
            if k.startswith("alt-"):
                key = k[4:]
                (pid,) = [p for p, i in comparators if i == key]
                dest = report["alternatives"][pid]
                fit = comparators[pid, key]
            else:
                key = k
                dest = report["sites"]
                fit = shadows.get(k, dict(run=dest[k]["longest_sustained_steep_m"]))
            assert "avalanche_exposure" in row, (k, row)
            dest[key] = e.result(k, fit["run"], fit.get("ret"), stored=row)
            if k in shadows:
                dest[key]["r0_floor_m"] = fit["floor_m"]
            pending.discard(k)
    assert set(checks) == set(CONTROLS) and pending == {POW}, pending
    sites = report["sites"]
    sites[POW] = e.result(
        POW,
        sites[POW]["longest_sustained_steep_m"],
        stored=read(blocks.W / "parent.result"),
    )
    for grid in ["powell", "benewah"]:
        grids["grids"][grid] = read(blocks.W / (grid + ".info"))
    for pid, rec in sites.items():
        if pid.startswith(("FSE-289-WA", "FSE-309-WA")):
            rec["reason"] = (
                "No complete 1 m coverage. " + read(e.DOC / "lidar-ept.json")[pid][0]
            )
        if pid == "R2-NV-8090013":
            assert e.sites()[0][pid]["snow"]["floor_m"] is None
            rec["reason"] = "No R0 floor for the exact Nevada layout"
            for k, x in report["alternatives"][pid].items():
                assert read(e.NV / "results.json")["layouts"][k]["status"] != "measured"
                x["reason"] = "No R0 floor for the exact Nevada layout"
        cards[pid]["summary"] = e.display(rec)
    for pid, alts in report["alternatives"].items():
        cards[pid]["alternatives"] = [
            k
            + " · "
            + ("Disconnected · " if x.get("disconnected") else "")
            + e.display(x)
            for k, x in alts.items()
        ]
    summary = {}
    for name, seq, old in [
        ("parents", sites.values(), 57),
        (
            "alternatives",
            [x for g in report["alternatives"].values() for x in g.values()],
            342,
        ),
    ]:
        summary[name] = dict(
            before_computed=old,
            total=len(seq),
            after=dict(Counter(v["status"] for v in seq)),
        )
    print(summary)
    results = {}
    for pid in (BEN, POW):
        results[pid], cards[pid]["block"] = blocks.describe(pid, sites[pid])
    runs["blocks"] = dict(
        start_free=read(blocks.W / "start"),
        end_free=guard(),
        bytes_reserved=int((blocks.W / "bytes").read_text()),
        limit=n.LIMIT,
    )
    runs["parcel_geometry"] = dict(
        start_free=read(BASE / "start"),
        end_free=guard(),
        bytes_reserved=int((BASE / "bytes").read_text()),
        limit=n.LIMIT,
    )
    assert all(r["bytes_reserved"] <= n.LIMIT for r in runs.values())
    save(
        e.OUT / "finish.json",
        dict(
            base="98923556", summary=summary, runs=runs, controls=checks, blocks=results
        ),
    )
    save(e.OUT / "measurements.json", report)
    save(e.OUT / "sources.json", grids)
    save(e.CARDS, cards)


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    if sys.argv[1] == "run":
        run(sys.argv[2])
    elif sys.argv[1] == "publish":
        publish()
    elif sys.argv[1] == "prepare":
        e.WORK = BASE
        BASE.mkdir(parents=True, exist_ok=True)
        e.prepare()
    else:
        with ThreadPoolExecutor(2) as pool:
            list(
                pool.map(
                    launch,
                    {"parents": parents, "supplements": supplements, "shadow": shadow}[
                        sys.argv[1]
                    ](),
                )
            )
