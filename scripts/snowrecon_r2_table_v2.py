"""Reconcile pinned R2 dossiers and lidar observations. No live data requests."""

from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "data/snowrecon_us_r2_decision_table_v2.json"
SHADOW = ROOT / "docs/snowrecon_us/r2-shadow"
STATES = ("MT", "ID", "WA", "OR", "NV", "WY")
PINS = {
    235: "80d962174f2a630e3a17be3e50572ea878acf461",
    278: "cfd0ee453390278a5ef958d6839b2661ab844f3d",
    285: "ca08b76c57770f9500ec768bb9ecf0fc228469f7",
    286: "80840de1cc6432cba4508c06561bee9035c0f9c6",
    287: "58ce6a2d1dd50faaf5cf7107cd6fe62a21aab48f",
    288: "0a0922c1882ecad8e980a247619240c4ed8157da",
    291: "3f091e036a664dd703254a5fce763f4e3b57ab56",
    296: "20847b39b8308a8350a675efdb46fcc575637f59",
    297: "8f51e52e90ad51ed897b50cc33d83e21af64bfdc",
    302: "8e9c31abb7714b788d8370c1e7b583be67d9806b",
    304: "92128c990c046baec3c6d1cf4b654475bd6f468b",
}
DATA = "data/snowrecon_us_"
DOCS = "docs/snowrecon_us/"
DOSSIERS = {"MT": 285, "ID": 287, "WA": 286, "OR": 286, "NV": 286}


@lru_cache(None)
def pinned(pr, path):
    if (
        pr in (302, 304)
        and subprocess.run(
            ["git", "cat-file", "-e", PINS[pr] + "^{commit}"], cwd=ROOT, stderr=subprocess.DEVNULL
        ).returncode
    ):
        return None
    raw = subprocess.check_output(["git", "show", PINS[pr] + ":" + path], cwd=ROOT)
    return json.loads(raw)


def ref(pr, path):
    return {"commit": PINS[pr], "file": path}


def check(ok):
    if not ok:
        raise ValueError("Inconsistent pinned study inputs")


def observed(site, route):
    baseline = site["would_pass_if_R2"]
    if route is None:
        return dict(would_pass_if_R2=baseline, would_pass_if_R2_lidar="not_checked", lidar="not_checked")
    check(route["shadow_only"] and route["dem"] == "1m" and site["snowrecon_id"] == route["id"])
    check(sorted(site["parcels"]) == sorted(route["parcels"]) and site["state"] == route["state"])
    verdict = route["shadow_verdict"]
    check(verdict in ("pass", "discretion", "fail") and route["lidar_flip"] == (verdict == "fail"))
    return dict(
        would_pass_if_R2=baseline,
        would_pass_if_R2_lidar={"pass": "yes", "discretion": "discretion", "fail": "no"}[verdict],
        lidar="fails" if route["lidar_flip"] else "holds",
        failed=route["failed"],
        return_delta_m=route["return_delta_m"],
        steep_delta_m=route["steep_delta_m"],
    )


def r0_checks(state, audit, inventory):
    if audit is None:
        return "pending"
    results = []
    for r in audit["rows"]:
        if "rule" in r:
            if r["rule"] != "R0" or not r["area"].endswith(", " + state):
                continue
            source = inventory[r["id"]]
            if source["tier"] != "pass" or not source["passed"]:
                continue
        else:
            source = inventory[r["id"]]
            if source["state"] != state or source["published"] != "pass" or not source["passed_at_source"]:
                continue
        results.append(r["lidar_check"]["status"])
    if not results:
        return "pending"
    counts = Counter(results)
    check(set(counts) <= {"confirmed", "fails_on_lidar", "weakened", "no_lidar"})
    usable = len(results) - counts["no_lidar"]
    return dict(
        confirmed=counts["confirmed"] if usable else "pending",
        measured=usable,
        weakened=counts["weakened"],
        fails=counts["fails_on_lidar"],
        no_lidar=counts["no_lidar"],
    )


def tally(rows):
    counts = Counter(v["would_pass_if_R2_lidar"] for v in rows)
    n = len(rows) - counts["not_checked"]
    return dict(
        sites_10m=len(rows),
        checked=n,
        holds=(counts["yes"] + counts["discretion"]) if n else "pending",
        fails=counts["no"],
        not_checked=counts["not_checked"],
    )


def build(read=pinned):
    sources = {}

    def get(key, pr, file):
        sources[key] = ref(pr, file)
        return read(pr, file)

    base = get("base", 278, DATA + "r2_decision_table.json")
    routes = get("routes", 291, DATA + "r2_route_detail.json")
    controls = get("controls", 235, DATA + "ladder_validation.json")["summary"]
    manual = get("manual", 288, DATA + "awdb_manual.json")
    impact = get("impact", 288, DATA + "awdb_impact.json")
    raised = get("raised", 296, DOCS + "wy-ranch/impact_audit.json")
    ranch = get("ranch", 296, DOCS + "wy-ranch/rescreen/report.json")
    sweep = get("sweep", 297, DOCS + "wy-sweep/rescreen/report.json")
    check(manual["accepted"] and manual["manifest_sha256"] == impact["manifest_sha256"])
    check(controls == base["controls"] and routes["shadow_only"] and routes["diagnostic"])
    check(not sweep["reevaluated_rows"] and not any(r["fit_changed"] for r in impact["dossiers"]))
    checks = {r["id"]: r for r in routes["rows"]}
    check(len(checks) == len(routes["rows"]))
    mt = get("mtwy", 302, DATA + "lidar_audit_mtwy.json")
    west = get("idwanv", 304, DATA + "lidar_audit_idwanv.json")
    plan = get("plan", 304, DATA + "lidar_audit_idwanv.plan.json")
    inventory = {r["id"]: r for r in plan["sites"]} if plan else {}
    if not plan:
        west = None
    mtfiles = []
    mt_inventory = {}
    if mt is not None:
        check(mt["diagnostic"] and not mt["pending"] and not mt["interrupted"])
    if west is not None:
        check(west["diagnostic"])
    if mt is not None:
        for f in sorted({r["file"] for r in mt["rows"] if r["rule"] == "R0"}):
            key = "mtwy/" + f
            mtfiles.append(key)
            for v in get(key, 302, f)["rows"]:
                mt_inventory[v["snowrecon_id"]] = v
    cards = {}
    rows = {}
    for state in STATES:
        old = base["rows"][state]
        used = set()
        refs = ["base", "routes"]
        for file in sorted(old["r0_sources"]):
            key = "published/" + file
            refs.append(key)
            published = get(key, 278, file)["rows"]
            hits = [
                v
                for v in published
                if v["area"].endswith(", " + state) and v.get("tier") == "pass" and v.get("passed")
            ]
            check(len(hits) == old["r0_sources"][file])
            used.update(k.strip() for v in hits for k in v["parcel"].split("+"))
        yes, distinct, discretion = [], [], []
        if state in DOSSIERS:
            pr = DOSSIERS[state]
            shard = get(state, pr, DOCS + "r2-shadow/" + state.lower() + ".json")
            refs.append(state)
            check(shard["shadow_only"])
            for site in shard["rows"]:
                key = site["snowrecon_id"]
                dossier = get(key, pr, site["dossier"])
                refs.append(key)
                check(key not in cards and site["shadow_only"] and site["state"] == state)
                check(sorted(p["id"] for p in dossier["parcels"]) == sorted(site["parcels"]))
                check(dossier["would_pass_if_R2"] == site["would_pass_if_R2"])
                v = observed(site, checks.get(key))
                cards[key] = v
                if v["would_pass_if_R2"] == "yes":
                    yes.append(v)
                    if used.isdisjoint(site["parcels"]):
                        distinct.append(v)
                else:
                    check(v["would_pass_if_R2"] == "discretion")
                    discretion.append(v)
        if old["r2_sites"] is not None:
            check(
                len(yes) == old["r2_sites"]
                and len(distinct) == old["r2_sites_without_published_parcel_overlap"]
            )
        changes = [
            v
            for c in raised["cells"]
            if {"wy-sweep": "WY", "id-sweep": "ID", "truckee": "NV"}[c["deck"]] == state
            for v in c["rows"]
        ]
        if state == "WY":
            changes.extend(v for w in ranch["windows"] for v in w["re_evaluated"])
        mtwy = state in ("MT", "WY")
        result = r0_checks(state, mt if mtwy else west, mt_inventory if mtwy else inventory)
        rows[state] = dict(
            r0_sites_10m=old["r0_sites"],
            r0_lidar=result,
            r2_shadow=tally(yes),
            r2_without_r0_parcel_overlap=tally(distinct),
            r2_discretion=tally(discretion),
            floor_shift=dict(replayed=len(changes), would_change=sum(v["would_change"] for v in changes)),
            controls=controls,
            citations=dict(
                r0_sites_10m=["base"],
                r0_lidar=["mtwy", *mtfiles] if mtwy else ["idwanv", "plan"],
                r2_shadow=refs,
                r2_discretion=refs,
                r2_without_r0_parcel_overlap=refs,
                floor_shift=["manual", "impact", "raised", "ranch", "sweep"],
                controls=["controls"],
            ),
        )
    check(checks.keys() <= cards.keys())
    values = list(rows.values())

    def total(key, metric):
        nums = [r[key][metric] for r in values if r[key] != "pending" and r[key][metric] != "pending"]
        return sum(nums) if nums else "pending"

    headline = dict(
        r0_sites_10m=sum(r["r0_sites_10m"] for r in values),
        r0_confirmed=total("r0_lidar", "confirmed"),
        r0_measured=total("r0_lidar", "measured"),
        r2_sites_10m=total("r2_shadow", "sites_10m"),
        r2_holds=total("r2_shadow", "holds"),
        r2_checked=total("r2_shadow", "checked"),
        additional_10m=total("r2_without_r0_parcel_overlap", "sites_10m"),
        additional_held=total("r2_without_r0_parcel_overlap", "holds"),
        additional_checked=total("r2_without_r0_parcel_overlap", "checked"),
    )
    return (
        dict(diagnostic=True, shadow_only=True, headline=headline, rows=rows, sources=sources),
        dict(diagnostic=True, shadow_only=True, sites=cards),
    )


def guard():
    free = shutil.disk_usage(ROOT).free
    if free <= 4 * 2**30 + 50 * 2**20:
        raise RuntimeError("Disk guard")
    return free


def refresh(state, shard, sites):
    # Strip only our display fields before comparing to the committed dossier shard.
    for card in shard["rows"]:
        card.pop("would_pass_if_R2_lidar", None)
        card.pop("lidar_v2", None)
    check(shard == pinned(DOSSIERS[state], DOCS + "r2-shadow/" + state.lower() + ".json"))
    for card in shard["rows"]:
        info = sites[card["snowrecon_id"]].copy()
        check(info.pop("would_pass_if_R2") == card["would_pass_if_R2"])
        card["would_pass_if_R2_lidar"] = info.pop("would_pass_if_R2_lidar")
        card["lidar_v2"] = info
    return shard


def main():
    initial = guard()
    table, overlay = build()
    encoded = [(TABLE, json.dumps(table, indent=2, ensure_ascii=False, allow_nan=False) + "\n")]
    for state in DOSSIERS:
        path = SHADOW / (state.lower() + ".json")
        shard = refresh(state, json.loads(path.read_bytes()), overlay["sites"])
        encoded.append(
            (path, json.dumps(shard, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n")
        )
    size = sum(len(text.encode()) for _, text in encoded)
    if size >= 50 * 2**20:
        raise RuntimeError("Output size cap")
    for path, text in encoded:
        guard()
        path.write_text(text)
    print(dict(free_before=initial, free_after=guard(), output_bytes=size, scratch_bytes=0))


if __name__ == "__main__":
    main()
