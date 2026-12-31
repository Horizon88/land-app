"""Consolidate by physical core. A successful retry replaces the prior error only."""

from baseline import *
from collections import Counter
import shutil

W = Path(".west/d76")


def meter(w):
    v = dict(
        acquired_bytes=int((w / "bytes").read_text()), checks=0, minimum_free_bytes=None
    )
    sample = [int(i) * 1024 for i in (w / "df").read_text().split()]
    v.update(checks=len(sample), minimum_free_bytes=min(sample))
    assert v["acquired_bytes"] <= 2**31 and v["minimum_free_bytes"] >= 5 * 2**30
    return v


def publish():
    regions = {}
    all_windows = {}
    for s in ["UT", "NV", "AK"]:
        all_windows.update(read(OLD / (s + "-windows.json.gz")))
    meters = {"follow": meter(W)}
    lots = {}
    queries = errors = 0
    for i in sorted(int(p.name.split("-")[0]) for p in D.glob("*-windows.json.gz")):
        path = D / f"{i}-windows.json.gz"
        assert path.exists()
        meters[i] = meter(W / str(i))
        for key, v in read(path).items():
            assert all_windows[key]["status"] != "screened"
            all_windows[key] = v
            if "-AK-" not in key:
                for a in v.get("probes", []):
                    if a["upper"]["keep"]:
                        queries += 1
                        errors += sum("error" in hit for hit in a["parcels"])
        path = D / f"{i}-lots.json.gz"
        if path.exists():
            lots.update(read(path))
    for s in ["UT", "NV", "AK"]:
        rows = [v for k, v in all_windows.items() if k.startswith("locked-" + s + "-")]
        regions[s] = dict(
            scheduled=len(rows),
            screened=sum(v["status"] == "screened" for v in rows),
            kept=sum(v.get("kept", 0) for v in rows),
            terminals=sum(v.get("terminals", 0) for v in rows),
        )
    assert len(all_windows) == 3805
    missed = {k: v for k, v in all_windows.items() if v["status"] != "screened"}
    changes = read(D / "comparison.json")["records"]
    kenai = read(D / "kenai.json.gz")
    result = dict(
        regions=regions,
        screened=3805 - len(missed),
        remaining=len(missed),
        previous=355,
        meters=meters,
        free_after=shutil.disk_usage(W).free,
        queries=queries,
        query_errors=errors,
        parcels=Counter(v["result"] for v in lots.values()),
        changes=sum(not v["hold"] for v in changes),
        kenai=Counter(v["fit"]["n"] for v in kenai.values()),
        claims=[],
        promotions=[],
    )
    save(D / "summary.json", result)
    save(D / "remaining.json", missed)
    print(result["regions"], result["parcels"], queries, errors)


if __name__ == "__main__":
    publish()
