"""Recompute the Run 94 terrain certificates from the pinned DEM tiles."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import re

import shapely as sh

import snowrecon_coverage_bounds as cb

b, inputs = cb.b, cb.inputs


def check_tiles(row):
    geom = sh.geometry.shape(row["base"])
    assert cb.c.digest(geom) == row["outline"]
    src = cb.surface(row, geom)
    if src[2] < cb.lidar.MIN_COVERAGE:
        assert row["verdict"] == "ineligible" and row["reason"] == "coverage"
        return
    ev = {}
    results = cb.bounded_msr(geom, src, ev)
    for k, v in results.items():
        assert row[k] == v, (row["id"], k)
    if src[2] == 1 and row["run"] == "r93":
        ref = cb.lidar.msr(geom, source=src[:5])
        assert row["verdict"] == "control" and row["run"] == "r93"
        assert results["return_lb"] == ref["return_msr"]
        assert results["steep_ub"] == results["steep_lb"] == ref["steep_msr"]
        return
    if src[2] == 1:
        assert cb.lidar.msr(geom, source=src[:5]) is None
    crs = b.core.local_crs(geom)
    lower = sh.geometry.shape(row["lower"]) if row["lower"] else geom
    low, top = cb.station(ev[3], crs, lower)
    assert low == row["low"] and top == row["top"]
    parts, outlines = cb.patches(src, crs)
    assert parts == [{k: p[k] for k in ("area_m2", "edge", "touches")} for p in row["patches"]]
    reason = cb.eligible(row["ratio"], parts, low)
    if reason:
        assert row["verdict"] == "ineligible" and row["reason"] == reason
        return
    assert (row["terrain"], row["mode"], row["miss"]) == cb.classify(row)
    # Null is absence of a witness, never evidence of failure. Replay every
    # claimed graded lower bound, including on indeterminate studies.
    if any(row[k] is not None for k in ("graded_3m", "graded_5m")):
        assert all(row[k] == v for k, v in cb.bounded_graded(geom, ev).items())
    if row["terrain"] == "indeterminate":
        assert cb.serialize(cb.bridge(ev[3], outlines)) == cb.serialize(row["bridge"])
        preview = row["preview130"]
        assert preview["dem1a_sha256"] == src[4] and preview["coverage_ratio"] == src[2]
        if preview["eligible"]:
            assert preview["verdict"] == cb.lidar.gap_verdict(
                *(preview[k]["failures"] for k in ("low", "high"))
            )
    if row.get("layers"):
        assert cb.serialize(row["layers"]) == cb.serialize(cb.overlay(row))


def check_sites(report, resume):
    sites = sorted(
        (r for r in report["rows"] if r["verdict"] in ("certified pass", "discretion")), key=cb.rank_key
    )
    assert report["sites"] == [s["id"] for s in sites]
    assert cb.PACKET.read_text() == cb.packet(sites)
    used = cb.exclusions(resume)
    for rank, r in enumerate(sites, 1):
        assert r["rank"] == rank and r["layers"]
        assert "coverage_certified" in r["needs"] and r["audit"] in inputs.PASSING
        assert r["tier"] == ("discretion" if r["miss"] else "conditional")
        assert all(r["gates"].values()) and r["gates"]["cat"] and r["gates"]["audit"]
        refs = r["map"]["parcels"]
        keys = cb.bst.parcel_keys(r["town"], refs)
        assert not used & keys
        used.update(keys)
        source = cb.preview.audit.archive(
            (r["archive"], [dict(parcels=refs, parcel_geometries=[p["geometry"] for p in refs])])
        )
        base = [(source[cb.preview.audit.key(p)], p, r["archive"]) for p in refs]
        g = sh.union_all([p[0] for p in base])
        assert cb.c.digest(g) == r["outline"]
        task = (
            {k: r[k] for k in ("run", "group", "town", "stage", "outline", "sha", "ratio")},
            g,
            base,
            [],
        )
        replay, ev = cb.measure(task)
        cb.screen(task, replay, ev, b.layers(g.envelope.buffer(0.05)), b.ski_index())
        for k in (
            "needs",
            "gates",
            "audit",
            "lane",
            "road_m",
            "snow",
            "terrain",
            "tbar",
            "cat_km_per_100m",
        ):
            assert replay[k] == r[k], k


def check_scope(report, resume, *, packet=None):
    assert report["_inputs"] == cb.stamp(packet=packet)
    assert report["preview_only"] == {"coverage_certified": False, "accept_bounded_voids": False}
    assert report["resume_commit"] == cb.RESUME and report["resume_sha256"] == cb.SHA
    assert report["discretion_sha256"] == resume["discretion_sha256"]
    controls, rows = report["controls"], report["rows"]
    assert len(controls) >= 20 and all(r["ratio"] == 1 for r in controls)
    assert all(r["ratio"] < 1 or r["run"] == "r90" for r in rows)
    assert len({r["id"] for r in controls + rows}) == len(controls) + len(rows)
    expected = Counter(
        (run, n, r["outline"], r["coverage_ratio"], r["dem1a_sha256"])
        for n, items in cb.selections(resume).items()
        for run, _, r in items
    )
    for town, data in inputs.cached_payload(inputs.COMPONENTS)["towns"].items():
        expected.update(
            ("r78", town, r["outline"], r["coverage"], r["dem1a"])
            for r in data["rows"]
            if r["gate"] == "coverage" and r["coverage"] >= cb.lidar.MIN_COVERAGE
        )
    assert expected == Counter(
        (r["run"], r["town"], r["outline"], r["ratio"], r["sha"])
        for r in controls + rows
        if r["run"] in ("r93", "r90", "r78")
    )
    for n, t in inputs.cached_payload(inputs.PIPELINE)["towns"].items():
        recorded = Counter(r["stage"] for r in rows if r["run"] == "r80" and r["town"] == n)
        assert recorded["study"] == t["components"]["stops"].get("coverage", 0)
        assert recorded["bst"] == t["bst"].get("partial_coverage", 0)
    assert Counter(r["run"] for r in rows) == {
        "r93": 67,
        "r90": 20,
        "r78": 17,
        "r80": 13,
        "r77": 5,
        "batch": 2,
    }
    for r in rows:
        if any(n == r["town"] for _, n in b.japan.LISTED) and r["verdict"] != "ineligible":
            assert r["lane"] == "verify-doyu"
        assert r["verdict"] in (
            "ineligible",
            "certified pass",
            "certified fail",
            "indeterminate",
            "rejected",
            "discretion",
            "unverified",
        )
        if r.get("miss"):
            assert r["terrain"] == "margin"
            assert r["gates"]["capacity"] is cb.capacity_gate(r["outline"])
            current = r["snow"][cb.old.SOURCE]
            assert r["floor"] == (
                current["v1"] if current["v1"] == "pass" else current.get("v2", current["v1"])
            )
            tier = cb.margin_review(r)
            if tier == "unverified":
                assert r["verdict"] == r["tier"] == tier and not r.get("needs")
            elif tier == "fail":
                assert r["verdict"] == "rejected" and not r.get("needs")
            else:
                assert r["verdict"] == "discretion" or r.get("reason") == "shared lot"
        elif r.get("terrain"):
            assert r["verdict"] == r["terrain"] or (
                r["verdict"] == "rejected" and r["reason"] in ("other gates", "shared lot")
            )
    print("Scope", Counter(r["run"] for r in rows), flush=True)


def main():
    text = cb.REPORT.read_text()
    assert not re.search("所有者|氏名|登記名義|住所|owner|proprietor", text + cb.PACKET.read_text(), re.I)
    report = json.loads(text)
    resume = cb.pinned(cb.RESUME, "docs/snowrecon_g02_22_resume.json", cb.SHA)
    check_scope(report, resume)
    check_sites(report, resume)
    with ProcessPoolExecutor(max_workers=2) as workers:
        for i, _ in enumerate(workers.map(check_tiles, report["controls"] + report["rows"]), 1):
            if i % 20 == 0:
                print("Checked", i, flush=True)
    print(
        "Coverage bounds OK",
        len(report["controls"]),
        "full MSR controls,",
        len(report["sites"]),
        "candidates",
    )


if __name__ == "__main__":
    main()
