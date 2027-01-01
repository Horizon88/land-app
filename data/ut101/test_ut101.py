import json, sys, math, re
from pathlib import Path
from collections import Counter

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
from gate101 import outcome
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate


def get(k):
    return json.loads((D / (k + ".json")).read_text())


d = get("review")


def test_exclusion():
    for a, b in [(False, False), (True, False), (False, True), (True, True)]:
        assert (outcome([], plat=a, linked=b) == gate.EXCLUDED) == (a and b)
    assert outcome([], agent=True) == "unresolved"
    assert outcome([dict(entity=True, mail=True)]) == gate.EXCLUDED
    old = get("../ut100/review")
    assert d["excluded"] == old["excluded"] and list(d)[-1] in ("flags", "excluded")
    assert d["pair"] == old["options"]["UT|Summit|CD-728+CD-729"]
    assert (
        d["pair"]["terrain"] == "steep terrain review" and len(d["pair"]["travel"]) == 7
    )
    assert d["status"] == "unresolved" and not d["candidate"] and not d["claims"]


def test_sources():
    rows = get("comparisons")
    assert Counter(r["area"] for r in rows) == {
        "Deer Valley Resort": 5,
        "Park City Mountain Resort": 19,
    }
    assert all(
        r["status"] == "not_checked"
        and r["date"] == d["checked"]
        and len(r["hosts"]) == 2
        for r in rows
    )
    assert sum(r["available"] for r in rows) == 20
    assert outcome(rows + get("supplement")) == "unresolved"
    assert sum(r["complete"] for r in get("supplement")) == 301
    assert {r["county"] for r in get("regional")} == {"Summit", "Wasatch", "Morgan"}
    assert (D / "comparisons.md").read_text().count("not_checked") == 24
    ctrl = get("control")
    assert ctrl["edgar"]["status"] == "HTTP 403" and not ctrl["irs_hits"]
    assert ctrl["lots"]["CD-729"]["built_on"] == "conflicting"
    assert ctrl["lots"]["CD-728"]["built_on"] == "none"
    for v in ctrl["lots"].values():
        assert not v["plat"] and not v["link"] and not v["built_out"]
        assert v["naip"] == "2024-07-10"
        assert outcome(rows, v["plat"], v["link"]) == "unresolved"


def test_access():
    w = get("winter")
    assert len(w["crossings"]) == 9 and w["destination"] == "disconnected"
    assert math.isclose(
        w["segments"][0]["length_m"],
        d["pair"]["lidar"]["inputs"]["road_m"],
        abs_tol=1e-6,
    )
    assert all(r["winter"] == "unknown" for r in w["crossings"])
    assert (
        math.isclose(sum(v["length_m"] for v in w["crossings"]), w["total_m"])
        and w["unknown_m"] == w["total_m"]
    )
    for j, s in enumerate(w["segments"]):
        assert math.isclose(
            sum(v["length_m"] for v in w["crossings"] if v["segment"] == j),
            s["length_m"],
        )
    assert all(
        v["pct"] == 0 and v["status"] == "checked" for v in get("title")["ce"].values()
    )


def test_disk_privacy():
    a = get("disk")
    assert len(a["before"]) == len(a["root"]) == len(a["df"]) == a["checks"]
    assert min(map(int, a["before"])) >= 6 * 2**20 and a["acquired_bytes"] < 2**30
    for f in D.glob("*.json"):
        safe(json.loads(f.read_text()))
        assert not re.search(
            r'"(?:owner|address|serial|postal|full_name|agent|email|registry|zip)"\s*:|[\w.-]+@[\w.-]+\.',
            f.read_text(),
            re.I,
        )
