"""Retry the pinned USGS tiles, never substitute a different DEM."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import json
import sys
import time

import numpy as np
import requests
import shapely as sh

import snowrecon_evidence_gaps as gaps
from snowrecon_evidence_gaps import read, edge, prior

S3 = "https://prd-tnm.s3.amazonaws.com/StagedProducts/"
TNM = "https://rockyweb.usgs.gov/vdelivery/Datasets/Staged/"
LIMIT = 2**31
VARIANT = "R2-ID-RP57N03W011502A-RP57N03W020301A"


def mirror(url, host):
    if not url.startswith(S3 + "Elevation/1m/") or host not in (S3, TNM):
        raise ValueError("Unexpected 3DEP product")
    return host + url[len(S3) :]


def targets(report):
    for s in report["sites"]:
        for item in [s, *s.get("neighbors", {}).get("adjacent", [])]:
            l = item.get("lidar", {})
            if l.get("status") in ("pending_retry", "unreachable"):
                yield s["id"] + ("+" + item["lot"] if "lot" in item else ""), s, item


def layouts(work, report):
    rows = gaps.inputs()
    output = {}
    claims = read(gaps.CLAIMS)
    reserved = {v["id"] for v in claims.values() if v["lane"] == gaps.LANE}
    for key, s, item in targets(report):
        assert key in reserved
        r = rows[s["id"]]
        if "lot" in item:
            gaps.ring(work, s, r)
            ring = read(work / (s["id"] + ".ring"))
            added = next(a for a in ring["adjacent"] if a["lot"] == item["lot"])
            if item.get("overlap"):
                gaps.land(work)
                boundary = read(next(work.glob("boundary-" + s["id"] + "-*.land")))[item["lot"]]
                assert boundary["strip"] == item["overlap"]
                poly = boundary["usable"]
            else:
                poly = added["geometry"]
            union = sh.geometry.shape(r["geometry"]).union(sh.geometry.shape(poly))
            v = item["terrain_10m"]
            r = dict(
                r,
                snowrecon_id=key,
                geometry=sh.geometry.mapping(union),
                road_m=v["road_m"],
                vert_above_snowline_m=v["vertical_m"],
                return_15_25_m=v["return_m"],
                steep_max_run_m=v["steep_max_run_m"],
                active_capacity_days=v["days"],
            )
        output[key] = r
    return output


def retry(work):
    edge.guard()
    work.mkdir(exist_ok=True)
    report = read(gaps.OUT)
    tasks = list(targets(report))
    rows = layouts(work, report)
    meter = gaps.pending.Meter()
    log = work / "meter"
    if log.exists():
        vars(meter).update(read(log))

    def fetch(job):
        k, s, item = job
        dest = work / (k + ".attempts")
        if dest.exists():
            return
        src = item["lidar"]["source"]
        attempts = []
        for host in (S3, TNM):
            urls = [mirror(u, host) for u in src["urls"]]
            for n in range(3):
                if n:
                    time.sleep(2 ** (n - 1))
                info = dict(host=host, urls=urls, attempt=n + 1)
                try:
                    with prior.gateway(meter) as register:
                        result = prior.surface(
                            rows[k], urls, register, info, buffer_m=24, private_only=True
                        )
                    if info["bounds"] != src["bounds"] or info["epsg"] != src["epsg"]:
                        raise AssertionError("window drift")
                    if isinstance(result, str):
                        info["error"] = result
                    else:
                        z, t = result
                        np.savez(work / (k + ".npz"), z=z.astype("float32"), t=list(t)[:6])
                        info["status"] = "measured"
                except (OSError, ValueError, requests.RequestException) as exc:
                    info["error"] = type(exc).__name__
                finally:
                    with meter.lock:
                        edge.save(log, vars(meter))
                attempts.append(info)
                if "status" in info:
                    break
            if "status" in info:
                break
        edge.save(dest, attempts)
        print(k, len(attempts), info.get("error", "measured"), meter.used, flush=True)

    with patch.object(prior, "LIMIT", LIMIT), ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, tasks))
    gaps.measure(work, [dict(id=k, state=s["state"]) for k, s, _ in tasks], rows)
    confirmed = [
        (k, s, item)
        for k, s, item in tasks
        if (work / (k + ".metrics")).exists()
        and read(work / (k + ".metrics"))["check"]["status"].startswith("confirmed")
    ]
    if confirmed:
        edge.save(work / "inventory", [s for _, s, item in confirmed if item is s])
        edge.save(
            work / "extensions",
            [
                dict(id=k, seed=s["id"], state=s["state"], added=item["lot"])
                for k, s, item in confirmed
                if item is not s
            ],
        )
        gaps.diligence(work)


def travel(cards, cache):
    """Append one registered footprint using the original #322 source snapshots."""
    import snowrecon_access as access
    from snowrecon_inputs import stamped

    access.sources(cache)
    rows = [
        r
        for tab, entries in read(cards)
        if tab == "r2-shadow-evidence"
        for r in entries
        if r[0] == VARIANT
    ]
    if len(rows) != 1 or not rows[0][3]:
        raise ValueError("Missing or ambiguous shadow footprint")
    extra = access.build(cache, [("r2-shadow-evidence", rows)])
    name = "docs/snowrecon_access.json"
    path = gaps.ROOT / name
    table = read(path)
    v = extra["plots"][VARIANT]
    for i in range(0, len(v), 2):
        p = extra["points"][v[i]]
        if p not in table["points"]:
            table["points"].append(p)
        v[i] = table["points"].index(p)
    table["plots"][VARIANT] = v
    table.pop("_inputs")
    path.write_text(
        json.dumps(stamped(name, table), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
    return dict(id=VARIANT, shadow_only=True, source=name, km=[n / 10 for n in v[1::2]])


def publish(work, variant):
    report = read(gaps.OUT)
    claims = read(gaps.CLAIMS)
    plan = read(gaps.PLAN)
    by_id = {v["id"]: v for v in claims.values() if v["lane"] == gaps.LANE}
    unreachable = []
    for key, s, item in targets(report):
        attempts = read(work / (key + ".attempts"))
        l = item["lidar"]
        last = attempts[-1]
        before = l["status"]
        if last.get("status") == "measured":
            metrics = read(work / (key + ".metrics"))
            status = metrics["check"]["status"]
            if status.startswith("confirmed"):
                item["diligence"] = gaps.dossier(work, key)
            l.update(metrics, status=status, source=last)
        else:
            assert [(a["host"], a["attempt"]) for a in attempts if a.get("error")] == [
                (h, n) for h in (S3, TNM) for n in (1, 2, 3)
            ]
            status = "unreachable"
            unreachable.append(key)
            errors = ", ".join(sorted({a["error"] for a in attempts}))
            l["source"]["reason"] = "USGS S3 and RockyWeb, three attempts each: " + errors
            l.update(status=status, proposed_tier=gaps.proposed(status))
        l["attempts"] = attempts
        by_id[key]["status"] = status
        if item is s:
            s["final"]["L"] = status
            counts = report["states"][s["state"]]
            if before != status:
                counts[before] -= 1
                if not counts[before]:
                    del counts[before]
                counts[status] = counts.get(status, 0) + 1
        else:
            gaps.explain_discretion(item)
    site = next(s for s in report["sites"] if VARIANT in s["access"])
    site["access"][VARIANT] = variant["source"]
    site["shadow_travel"] = variant
    site["final"]["G"] = "sourced"
    report["retry_meter"] = dict(**read(work / "meter"), limit=LIMIT, after=edge.guard())
    plan.update(
        retry=[], unreachable=sorted(unreachable), discretion=gaps.discretion_plan(report["sites"])
    )
    edge.save(gaps.OUT, report)
    gaps.CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")
    edge.save(gaps.PLAN, plan)
    edge.save(
        gaps.US / "evidence-gaps.json", {s["id"]: gaps.card(s) for s in report["sites"] if gaps.card(s)}
    )


if __name__ == "__main__":
    import subprocess

    work, cache = map(Path, sys.argv[1:])
    if work.resolve().is_relative_to(gaps.ROOT):
        raise ValueError("External scratch required")
    retry(work)
    subprocess.run(
        ["node", "scripts/snowrecon_access_inventory.cjs", str(work.resolve() / "cards")],
        check=True,
        cwd=gaps.ROOT,
    )
    publish(work, travel(work / "cards", cache))
