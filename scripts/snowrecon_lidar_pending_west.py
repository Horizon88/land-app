"""#316 pending western sites. One result per connected group of pending layouts."""

import json
import shutil
import sys
from pathlib import Path
from functools import lru_cache
from collections import Counter
from unittest.mock import patch
import numpy as np
import requests
import snowrecon_lidar_west as west
from snowrecon_us_rules import apply_lidar
from snowrecon_lidar_west import ROOT, read, prior

DATA = ROOT / "data"
DIFF = DATA / "snowrecon_us_standing_rules_diff.json"
OUT = DATA / "snowrecon_us_lidar_pending_west.json"
DIR = OUT.with_suffix("")
CARDS = ROOT / "docs/snowrecon_us/lidar-pending-west.json"
CLAIMS = DATA / "snowrecon_us_lidar_claims.json"
LANE = "LIDAR-PENDING-WEST"
STATES = ("ID", "WA", "OR", "NV", "UT")
BASE = "da8b92baeecb86ed18048d7e486e42fe531350aa"
PAST = [
    (prior.PLAN, "92128c990c046baec3c6d1cf4b654475bd6f468b"),
    (west.PLAN, "90c0d7ae4f82a617ffe3ad0224b650bba3aa60c8"),
]


@lru_cache(None)
def deck(path):
    return {x["snowrecon_id"]: x for x in read(ROOT / path)["rows"]}


@lru_cache(None)
def pending():
    return {
        key: dict(deck(r["source"])[key], state=r["state"], source=r["source"])
        for key, r in read(DIFF)["rows"].items()
        if r["state"] in STATES and r["before"] == "pass" and r["after"] == "pending_lidar"
    }


def priority(key):
    r = pending()[key]
    return STATES.index(r["state"]), len(prior.lots(r)), -r["return_15_25_m"], key


def groups():
    sites = []
    for k in sorted(pending(), key=priority):
        r = pending()[k]
        lots = set(prior.lots(r))
        ids = [k]
        for s in sites.copy():
            if r["state"] == s[0] and lots.intersection(s[1]):
                lots.update(s[1])
                ids.extend(s[2])
                sites.remove(s)
        sites.append((r["state"], lots, ids))
    return sorted(
        [
            dict(
                state=st,
                lots=sorted(lots),
                members=sorted(ids, key=priority),
                key="+".join(sorted(lots)),
            )
            for st, lots, ids in sites
        ],
        key=lambda g: priority(g["members"][0]),
    )


@lru_cache(None)
def previous():
    out = []
    for path, commit in PAST:
        report = Path(str(path).replace(".plan.json", ".json"))
        audit = {x["id"]: x for x in read(report)["rows"]}
        for r in read(path)["sites"]:
            if r["id"] in audit:
                out.append(
                    (r, audit[r["id"]], dict(commit=commit, path=str(report.relative_to(ROOT)), id=r["id"]))
                )
    return out


def reuse(g):
    matches = []
    for s, a, c in previous():
        common = set(g["lots"]).intersection(s["parcels"])
        if s["state"] != g["state"] or not common or not set(s["parcels"]).issubset(g["lots"]):
            continue
        if a["lidar_check"]["status"] == "no_lidar":
            # #304 stopped at the first non-COG. Check other products before declaring missing coverage.
            if not a["dem"].get("reviewed_all_products") or s["id"] not in g["members"]:
                continue
        matches.append((s, a, c))
    return sorted(
        matches,
        key=lambda m: (
            m[0]["id"] not in g["members"],
            -len(set(m[0]["parcels"]).intersection(g["lots"])),
            len(m[0]["parcels"]),
            m[0]["id"],
        ),
    )


def selection():
    return [pending()[g["members"][0]] for g in groups() if not reuse(g)]


class Meter(west.Meter):
    def charge(self, n):
        if shutil.disk_usage(ROOT).free <= 5 * 2**30:
            raise RuntimeError("5 GiB guard")
        super().charge(n)


def gather(work):
    work.mkdir(exist_ok=True)
    log = work / "meter.json"
    meter = Meter()
    if log.exists():
        vars(meter).update(read(log))
    meter.charge(0)
    for r in selection():
        k = r["snowrecon_id"]
        path = work / (k + ".json")
        if path.exists():
            continue
        print("attempt", k, flush=True)
        info = dict(buffer_m=24)
        try:
            urls = prior.catalog(r, meter)
            with prior.gateway(meter) as register:
                grid = prior.surface(r, urls, register, info, buffer_m=24, private_only=True)
            if isinstance(grid, str):
                info.update(reason=grid, reviewed_all_products=True)
            else:
                z, t = grid
                np.savez(work / (k + ".npz"), z=z.astype("float32"), t=list(t)[:6])
        except prior.Budget:
            info["reason"] = "meter cap"
        except (OSError, requests.RequestException, ValueError) as exc:
            print(type(exc).__name__, str(exc)[:180], flush=True)
            info.update(
                reason="read failed",
                error=type(exc).__name__,
                host="prd-tnm.s3.amazonaws.com" if info.get("tiles") else west.rt.TNM,
            )
        finally:
            log.write_text(json.dumps(vars(meter)))
        print(k, info.get("reason", "ok"), meter.used, flush=True)
        path.write_text(json.dumps(info))
        if info.get("reason") == "meter cap":
            for deferred in selection():
                remaining = work / (deferred["snowrecon_id"] + ".json")
                if not remaining.exists():
                    remaining.write_text(json.dumps(dict(reason="meter cap")))
            break


def result(group, work):
    existing = reuse(group)
    if existing:
        s, a, c = existing[0]
        if len({x["lidar_check"]["status"] for _, x, _ in existing}) != 1:
            raise ValueError("Conflicting site classes require review")
        source = dict(**c, lots=s["parcels"], other_records=[item[2] for item in existing[1:]])
    else:
        k = group["members"][0]
        r = pending()[k]
        source = dict(id=k, lots=prior.lots(r), commit=BASE, path=r["source"], catalog=west.rt.TNM)
        if not (work / (k + ".json")).exists():
            raise ValueError("Missing coverage record for " + k)
        dem = read(work / (k + ".json"))
        a = dict(dem=dem, floor_m=r["floor_m"])
        if "reason" in dem:
            a.update(lidar_check=dict(status="no_lidar", reason=dem["reason"]), lidar_pass="pending")
        else:
            metrics = read(work / (k + ".measured"))["metrics"]
            check = west.evaluate_site(r, metrics)
            a.update(metrics=metrics, lidar_check=check, lidar_pass=check["status"] in west.CLASSES[:2])
        if a["dem"].get("reason") in ("read failed", "meter cap"):
            a["lidar_check"]["status"] = "pending_retry"
    check = a["lidar_check"]
    # A catalog footprint without a usable 1 m surface is not proof of absent 1 m coverage.
    proposal = apply_lidar({"tier": "pass"}, True, check)["tier"]
    return dict(
        replay=(
            read(work / (source["id"] + ".measured"))["replay"]
            if not existing and a.get("metrics")
            else None
        ),
        **group,
        source=source,
        dem=a["dem"],
        floor_m=a["floor_m"],
        metrics=a.get("metrics"),
        lidar_check=check,
        lidar_pass=a["lidar_pass"],
        proposed_tier_under_standing_rules=proposal
    )


def card(site, k):
    ref = site["source"]["id"]
    prefix = "" if k == ref else "Shared-lot site · evidence for " + ref + " only · "
    if site["lidar_check"]["status"] == "pending_retry":
        return prefix + "Lidar pending retry · " + site["lidar_check"]["reason"] + " · R0 unchanged"
    if site["lidar_check"]["status"] == "no_lidar":
        return prefix + "No complete 1 m COG · " + site["lidar_check"]["reason"] + " · 10 m R0 unchanged"
    return prefix + west.card(site)


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def publish(work):
    sites = [result(g, work) for g in groups()]
    rows = []
    cards = {}
    claims = read(CLAIMS) if CLAIMS.exists() else {}
    claims = {k: v for k, v in claims.items() if v.get("lane") != LANE}
    for s in sites:
        key = s["key"]
        if any(set(s["lots"]).intersection(other.split("+")) for other in claims):
            raise ValueError("site already claimed")
        claims[key] = dict(
            lane=LANE,
            source=str(OUT.relative_to(ROOT)),
            id=s["source"]["id"],
            status=s["lidar_check"]["status"],
        )
        for k in s["members"]:
            r = pending()[k]
            cards[k] = card(s, k)
            rows.append(
                dict(
                    id=k,
                    site=key,
                    state=s["state"],
                    source=r["source"],
                    lots=prior.lots(r),
                    published=r["tier"],
                    passed_at_source=r["passed"],
                    baseline=dict(
                        floor_m=r["floor_m"],
                        return_m=r["return_15_25_m"],
                        above_floor_m=r["vert_above_snowline_m"],
                        relief_m=r["drop"],
                    ),
                    evidence_id=s["source"]["id"],
                    lidar_check=s["lidar_check"],
                    lidar_pass=s["lidar_pass"],
                    proposed_tier_under_standing_rules=s["proposed_tier_under_standing_rules"],
                )
            )
    counts = {}
    for state in STATES:
        selected = [s for s in sites if s["state"] == state]
        counts[state] = dict(
            layouts=sum(len(s["members"]) for s in selected),
            sites=len(selected),
            classes=Counter(s["lidar_check"]["status"] for s in selected),
        )
    retry = [s["source"]["id"] for s in sites if s["lidar_check"]["status"] == "pending_retry"]
    handoff = [s["source"] for s in sites if s["lidar_pass"] is True and "catalog" in s["source"]]
    DIR.mkdir(exist_ok=True)
    write(DIR / "plan.json", dict(sites=groups(), retry=retry))
    write(DIR / "handoff_dd.json", dict(lane=LANE, sites=handoff))
    write(CLAIMS, claims)
    write(CARDS, cards)
    meter = dict(read(work / "meter.json"), limit=2**31)
    write(
        OUT,
        dict(
            diagnostic=True,
            base=BASE,
            counts=counts,
            meter=meter,
            sierra_replay=prior.sierra(pending().values()),
            sites=sites,
            rows=rows,
        ),
    )
    print(counts, meter)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    with patch.object(prior, "LIMIT", 2**31):
        gather(work)
    with patch.object(west, "selection", selection):
        west.process(work)
    publish(work)
