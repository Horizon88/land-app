"""Publish only exact-layout CR-B evidence. Run with the pinned Hokkaido OSM extract."""

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import shapely as sh
from snowrecon_score_roads import access, regional

DOCS = Path("docs")


def near(a, b):
    return math.dist(a[:2], b[:2]) * 111320 <= 10


def alternative(t):
    s = t.get("best") or {}
    legs = t.get("cat") or []
    if not (
        t.get("binding") == "conditional • station recovery"
        and t["audit"] == "ok"
        and t["lot_count"] <= 5
        and s["gate"] == "eligible"
        and len(s["estimates"]) >= 8
        and s["votes"] >= 0.75 * len(s["estimates"])
        and s["base_ha"] >= 3
        and s["road_m"] <= 1000
        and s["median"] >= 150
        and s["p25"] >= 135
        and len(legs) == 2
        and all(
            l["feasible"] and l["max_grade"] <= 25 and len(l["path"]) > 1 for l in legs
        )
    ):
        return None
    approach, climb = [l["path"] for l in legs]
    summit = t["view"]["point"]
    end = s["reference"]["runout"][-1]
    if not (
        near(approach[0], s["road"])
        and near(approach[-1], s["point"])
        and near(climb[0], s["point"])
        and near(climb[-1], summit)
        and near(end, s["point"])
    ):
        return None
    snow = t["snow"]["G02-22"]
    return {
        "base": s["point"],
        "road": s["road_m"],
        "back": s["median"],
        "q": s["p25"],
        "vertical": summit[2] - end[2] if snow["v1"]["verdict"] == "pass" else None,
        "depth": snow["cm"],
        "cat": legs[1]["round_trip_m_per_km"],
        "lift": s["tbar"],
        "view": bool(t["view"]["clear"]),
        "steep": t["exposure"]["steep_pct"],
        "run": t["exposure"]["longest_m"],
        "needs": t["needs"],
    }


def build(path):
    c, belt, roads = [
        json.loads((DOCS / f"snowrecon_{k}.json").read_bytes())
        for k in ("crb", "crb_belt", "score_roads")
    ]
    result = {}
    points = {}
    for r in c["entries"]:
        i = r["id"]
        if r["retained"] or r["list"] in {"Run133", "Run134", "P1"}:
            continue
        m = c["measurements"].get(i, {})
        row = {"hold": r["rule10"] == "True"}
        if r["tier"] == "lidar_route_lower_bound":
            row.update(bound=True, back=r["median_m"])
        elif r["tier"] == "lidar_search":
            row.update(base=m["base"], back=m["median"], q=m["p25"])
        gap = belt["gaps"]["results"].get(i, {})
        if gap.get("status") == "measured":
            row.update(
                base=gap["base"], back=gap["result"]["median"], q=gap["result"]["p25"]
            )
        if i in ("MP-08", "MP-14", "RN-01"):
            row = {"hold": row["hold"], "control": True}
        if not row["hold"] and (alt := alternative(belt["table"].get(i, {}))):
            row.update(alt=alt, road=c["cards"][i]["road"]["m"])
        elif row.get("base") and i in roads["roads"]:
            points[i] = sh.Point(*row["base"])
        key = r["country"] + ":" + i
        assert result.setdefault(key, row) == row, i
    assert hashlib.sha256(path.read_bytes()).hexdigest() == roads["inputs"][path.name]
    ctx = json.loads(
        subprocess.check_output(["git", "show", "HEAD:data/snowrecon_context.json"])
    )
    for i, network in regional(points, path).items():
        hit = access(points[i], ctx.get(i, {}), {}, network)
        row = result["Japan:" + i]
        row["road"] = hit["m"] if hit and hit["basis"] == "osm_line" else None
        row["kind"] = hit.get("kind") if hit else None
    return {k: v for k, v in result.items() if v != {"hold": False}}


if __name__ == "__main__":
    data = build(Path(sys.argv[1]))
    (DOCS / "snowrecon_live_crb.json").write_text(
        json.dumps(data, sort_keys=True, indent=1) + "\n"
    )
