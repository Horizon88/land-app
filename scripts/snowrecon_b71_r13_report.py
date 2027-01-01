"""Join every frozen case once. Give each unmeasured case a specific reason."""

from snowrecon_b71_r13_cases import *
from snowrecon_b71_r13_sites import sites
import re


def hashes(p):
    return set(re.findall(r"[0-9a-f]{64}", p.read_text()))


def assemble():
    init()
    c = read(CENSUS)
    cards = sites()
    attempted = {z: read(T / ("keys" + z)) if (T / ("keys" + z)).exists() else [] for z in ("16", "17")}
    pins = set(attempted["17"])
    member = set()
    rows = []
    ranked = []
    counts = {}
    gs = pickle.loads((T / "wholeN").read_bytes())
    index = dict(zip(ids(gs), gs))
    for x in cards:
        for h, lot in x["land"]["lots"].items():
            if "missing" in lot["bounds"]:
                used = [u for u in v.tilekeys(index[h]) if path(u).exists() and path(u).stat().st_size]
                lot["bounds"]["tiles"] = used
                pins.update(used)
        pins.update(x["road"]["tested"])
        pins.update(x["hazard"]["pins"])
        pins.update(x["hazard"]["missingKeys"])
        member.update(x["land"]["lots"])
    for k in towns():
        refs = members(k)
        member.update(refs.values())
        stats = collections.Counter()
        counts[k] = dict(name=c["towns"][k]["name"], outcomes=stats)
        spans = read(T / ("span" + k))
        for q in read(T / ("queue" + k)):
            h = q["shape"]
            a = {key: q[key] for key in ["k", "shape", "group", "source", "bound"]}
            a.update(verdict="unresolved")
            if h in spans:
                a["chord"] = spans[h]
            rows.append(a)
            f = T / ("trial" + h)
            if q["source"] == "unresolved (void)":
                a.update(reason="prior void, no replacement terrain")
            elif not f.exists():
                missing = [u for u in q["keys"] if not path(u).exists()]
                assert missing
                a.update(reason="native budget", missing=len(missing))
                if h in spans and spans[h][0] < 300:
                    a.update(
                        verdict="fail",
                        reason="inset upper bound",
                        actual=spans[h][0],
                        limit=300,
                        margin=300 - spans[h][0],
                        unit="m",
                    )
            else:
                d = read(f)
                pins.update(q["keys"])
                a["tiles"] = q["keys"]
                a.update(
                    {
                        i: d[i]
                        for i in [
                            "reason",
                            "margin",
                            "actual",
                            "unit",
                            "limit",
                            "relative",
                            "maxLengthBound",
                            "valid",
                            "pixels",
                        ]
                        if i in d
                    },
                    native=True,
                )
                assert d["verdict"] != "road pending", h
                if d["verdict"] == "fail":
                    a["verdict"] = "fail"
                    if d["reason"] == "gain" and d["margin"] <= 5:
                        b = read(T / ("gain" + h))
                        if b.get("pending") and b.get("otherMisses"):
                            assert set(b["otherMisses"]) & {
                                "pitch",
                                "cross",
                                "average",
                                "clearance",
                                "snow",
                            }
                            b["coverageNote"] = b.pop("pending")
                        a["gainReview"] = b
                        if not b.get("otherMisses"):
                            a.update(verdict="unresolved", reason="gain discretion pending")
                    if q["source"] == "gain":
                        assert q["shortfall"] == d["margin"]
                    ranked.append((d["relative"], h, q, a))
                elif d["verdict"] == n.native.VOID:
                    a["reason"] = "no DEM1A · " + d["reason"]
            stats[a["verdict"] + " · " + a["reason"]] += 1
    assert len(rows) == len({r["shape"] for r in rows}) == 30547
    top = sorted(ranked, key=lambda x: x[:2])[:20]
    pools = facilities()
    for i, (_, h, q, a) in enumerate(top):
        d = result(q)
        if i < 10:
            actual = measure(q)
            assert fingerprint(d) == fingerprint(actual)
            a["replay"] = fingerprint(d)
        points(d)
        b = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        if a.get("gainReview", {}).get("snow"):
            b = a["gainReview"]["snow"]
        while True:
            road = n.road.nearest(b["point"])
            if not road.get("needed"):
                break
            acquire13([road["needed"]])
            if not path(road["needed"]).exists():
                break
        pins.update(road["tested"])
        a.update(
            snow=b,
            basis=(
                "measured base" if "selected" in d or a.get("gainReview", {}).get("snow") else d["basis"]
            ),
            road={k: v for k, v in road.items() if k != "geometry"},
            travel=travel(b["point"], pools),
            view=None,
        )
    if (T / "keys16").exists():
        attempted["16"] = read(T / "keys16")
    pins.update(attempted["16"])
    assert hashfile(T / "run161") == "58921c6f0cc59c012b7b99bf1461b256d25f43d354f5dbeef85d39275c18e46b"
    assert hashfile(T / "scope161") == "85b18faabc12ebe4fac84c928e032aed978403c3ae60f466948aad5ccca3b0fe"
    reserved = hashes(T / "run161") | hashes(T / "scope161")
    assert not member & reserved
    src = read(OLD + ".json")["sources"]
    for p in [OLD + suffix + ".json" for suffix in ("", "_ledger", "_forest", "_growth")] + [
        "scripts/snowrecon_access_sources.json",
        "scripts/snowrecon_honshu_snowbelt_sources.json",
    ]:
        src[p] = hashfile(Path(p))
    log = read(T / "public/log.json")
    for t in log:
        if t.get("status") == 200:
            assert hashfile(T / "public" / t["name"]) == t["sha256"]
    data = dict(
        minimumFreeBytes=min(map(int, (T / "disk").read_text().split())),
        sites=cards,
        controls=read(T / "controls13"),
        sources=src,
        public=log,
        osm=c["osm"]["tohoku"]["sha256"],
        ski=hashfile(Path(previous.SKI)),
        archives=ledger()["archives"],
        snow=c["snow"],
        rows=rows,
        frontier=[h for _, h, _, _ in top],
        towns=counts,
        attempted=attempted,
        pins={u: hashfile(path(u)) if path(u).exists() else None for u in sorted(pins)},
        scope=dict(
            commit="a5a0238a344ae6f75b4225ba922424049d42b5bc",
            pins=[hashfile(T / p) for p in ("run161", "scope161")],
            members=len(member),
            intersection=len(member & reserved),
        ),
    )
    print(collections.Counter(a["verdict"] for a in rows), len(pins), flush=True)
    write(Path(P + ".json"), data)


if __name__ == "__main__":
    assemble()
