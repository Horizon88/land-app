"""Publish Utah follow-ups and the Nevada pre-traversal inventory only."""

from union90 import *
from publish88 import decision


def publish():
    windows = [read(W / f"union-{i}") for i in range(len(queue))]
    ranges = {}
    for name in sorted({v["range"] for v in windows}):
        batch = [a for a in windows if a["range"] == name]
        ranges[name] = dict(
            windows=len(batch),
            nonempty=sum(a.get("area_m2", 0) > 0 for a in batch),
            status="pending S2-P merge",
            counties=sorted(
                {c for a in batch for c in a.get("missing_by_county_m2", {})}
            ),
        )
    ids = [read(W / f"index-{i}") for i in range(len(queue))]
    coverage = {k: len({i for a in ids for i in a[k]}) for k in ["parcels", "sma"]}
    gaps = {
        c: max(a["missing_by_county_m2"].get(c, 0) for a in windows)
        for c in sorted({c for b in ranges.values() for c in b["counties"]})
    }
    checks = read(W / "cache")
    fresh = read(W / "chosen")
    keys = [
        k for k, v in prior["options"].items() if v["status"] == "steep terrain review"
    ] + fresh
    lots = {
        i: prior["lots"][i]
        for i in sorted({i for k in keys for i in prior["options"][k]["parts"]})
    }
    options = {}
    for k in keys:
        a = prior["options"][k].copy()
        if k in fresh:
            l = read(stem(k).with_suffix(".lidar"))
            a.update(lidar=l, status=l["status"], travel=read(W / "travel")[k])
        assert a["status"] == decision(a["lidar"], a, lots)
        ids = k.split("|")[-1].split("+")
        for i in a["parts"]:
            c = checks["checks"][i]
            assert c["checked"] and set(ids) <= set(c["same"]) and not c["run_match"]
            assert not any(c["areas"].values()) and not c["terms"] and not c["irs"]
        a.update(
            recorded_control="same recorded entity",
            parent_control="unknown",
            candidate=False,
        )
        options[k] = a
    log = {k: (W / k).read_text().split() for k in ["before", "df", "root"]}
    assert len({len(v) for v in log.values()}) == 1
    stats = meter(W)
    stats.update(
        minimum_free_bytes=min(
            stats["minimum_free_bytes"], 1024 * min(map(int, log["before"]))
        )
    )
    result = dict(
        pin="0105f9648868dce15ed3caf315d675a05dd22e5d",
        meter=stats,
        windows=windows,
        ranges=ranges,
        coverage=coverage,
        max_gap_m2=gaps,
        manual={
            "Morgan": "ownership_unverified · www.morgancountyutah.gov HTTP 403 · manual only"
        },
        lots=lots,
        options=options,
        control=checks,
        indicators=read(W / "indicators"),
        flags={k: prior["flags"]["checks"][k] for k in lots},
        claims=[],
        candidates=[],
        excluded=prior["excluded"],
    )
    safe(result)
    write(D / "disk.json", log)
    write(D / "review.json", result)
    print(stats, ranges)


if __name__ == "__main__":
    publish()
