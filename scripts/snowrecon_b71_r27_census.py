"""Verify frozen cell polygons and look for additional cached public corridor witnesses."""

from snowrecon_b71_r27_run import *
from snowrecon_b71_r26_scope import cache
from snowrecon_b71_r25_roads import road25
from snowrecon_snowline import verdict

OUTPUT = Path("docs/snowrecon_b71_r27_census.json.gz")


def census():
    setup24()
    c = json.load(gzip.open(META))
    rows = {}
    scope = read(P)
    required = {
        a["name"][:5]: a["sha256"] for a in scope["tohoku"] if a["status"] == "present (verified)"
    }
    missing = {u.replace("/", "-") for k in required for u in c["towns"][k]["missing"]}
    for root, dirs, files in os.walk(cache):
        assert not missing.intersection(files), "new corridor keys require graph rebuild"
    for k, h in required.items():
        t = c["towns"][k]
        assert t["archive"]["pin"] == h
        assert hashfile(cache / "closed" / f"N03-20260101_{k[:2]}_GML.zip") == t["n03"]
        ha = Counter()
        for u, (cm, area, status) in t["cells"].items():
            assert (verdict(cm, 172, 10.709340522994108) or "unknown") == status
            ha[status] += area
        assert abs(ha["pass"] - t["hectares"]) < 1e-6
        assert all(hashfile(road25(u)) == pin for u, pin in t["road"].items())
        assert not any(n.road.features(u, 32654) for u in t["road"])
        assert not list(connected(t)) and sum(t["flags"].values()) == t["whole"]
        rows[k] = dict(
            name=t["name"],
            archive=h,
            n03=t["n03"],
            cells=t["cells"],
            ha=ha,
            passing=t["passing"],
            road=t["road"],
            missing=t["missing"],
            whole=t["whole"],
            flags=t["flags"],
            sets=[],
            status="unresolved · no confirmed cached public corridor",
        )
    north = lane(26)["atlas"]
    restore = sorted(
        [
            dict(**x, passingHa=north[x["name"][:5]]["ha"].get("pass", 0))
            for x in scope["north"]
            if not x["name"].startswith("03201")
        ],
        key=lambda x: -x["passingHa"],
    )
    assert len(restore) == 22 and not north["03201"]["passing"]
    result = dict(
        towns=rows,
        restoreOrder=restore,
        skip="03201 · zero passing cells",
        restore="not run: gate closed",
        conditions=[
            "2027-01-04 00:00 JST or later",
            "72 hours since last #754 retry",
            "confirmed AIGID reopening notice",
        ],
        snow=c["snow"],
        source=hashfile(META),
    )
    OUTPUT.write_bytes(gzip.compress(json.dumps(result, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    census()
