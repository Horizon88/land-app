"""Combine frozen geometry, route trials and independent parcel verdicts offline."""

from snowrecon_b71_r7_tiles import *
import snowrecon_inputs as inp
from snowrecon_hok_b71_measure import label

READY = "terrain-ready: pass pending lot cover"
REVIEW = "terrain-ready: road review pending lot cover"


def decide(d, roads):
    if d["verdict"] != "road pending":
        return roads[0]
    assert all(q["exact"] for q in roads)

    def rank(q):
        t = d["votes"][q["index"]]
        return (q["m"] > 1000, -t["median"], -t["p25"], q["m"], q["index"])

    q = min(roads, key=rank)
    d.update(
        verdict=READY if q["m"] <= 1000 else REVIEW, reason="Terrain screen only", selected=q["index"]
    )
    return q


def classify_window(d):
    if d["basis"] == "mapped centre" and d["reason"] == "10 m inset length upper bound":
        d.update(verdict="unresolved (mapped footprint limit)",
                 reason="The mapped point buffer limits the inset length. Hill terrain remains untested")


def build():
    roads = read(T / "roads")
    replays = read(T / "replay")
    arch = read(OUT)
    layers = {}
    rows = []
    trials = {}
    keys = set()
    land = {f.name[-2:]: read(f) for f in sorted(T.glob("land??"))}
    for v0 in land.values():
        layers.update(v0["pins"])
    cover = read(T / "cover")
    for x in seeds():
        k = x["id"]
        d = read(T / k)
        if k in replays:
            assert replays[k] == fingerprint(d)
        q = decide(d, roads[k])
        keys.update(d["keys"])
        for r0 in roads[k]:
            keys.update(r0["tested"])
        (code,) = x["towns"]
        d.update(
            road=q, code=code, archive=arch["towns"][code]["status"], land=land[x["pref"]]["rows"][k]
        )
        site = d["land"]
        site["projectionResidualM2"] = (
            site["original"] - site["ha"] - sum(t["ha"] for t in site["layers"].values())
        ) * 10000
        if x["pref"] == "01":
            d["reference"]["label"] = label(d["reference"])
        if "votes" in d:
            lines = d.pop("lines")
            votes = d.pop("votes")
            idx = q["index"]
            t = votes[idx]
            assert t["index"] == idx and q["base"] == t["base"]["point"] == lines[idx]["line"][0]
            d.update(lift=lines[idx], vote=t, basis="tested lift base")
            trials[k] = [
                dict(
                    lift=l,
                    metrics={a: b for a, b in vote.items() if a != "reference"},
                    trackHash=fingerprint(vote["reference"]),
                )
                for l, vote in zip(lines, votes)
            ]
        if d["verdict"] in (READY, REVIEW):
            assert code == "15461" and d["archive"] == "now usable"
            d.update(
                cover=dict(
                    status="fail",
                    archiveLots=cover["count"],
                    alignments=len(cover["gaps"]),
                    reason=cover["reason"],
                    minimum=min(vv["outsideAllM"] for vv in cover["gaps"]),
                    selected=next(vv for vv in cover["gaps"] if vv["index"] == q["index"]),
                    members=sum(t["member"] for t in cover["lots"].values()),
                    eligible=cover["eligible"],
                    contacts=len(cover["lots"]),
                )
            )
        classify_window(d)
        rows.append(d)
    counts = Counter(d["verdict"] for d in rows)
    pins = {k: hashfile(locate(k)) for k in sorted(keys)}
    new = {f.name: hashfile(f) for f in sorted(D.iterdir()) if f.name.startswith(("dem1a", "16-"))}
    assert len(new) <= 3300 and set(new.values()) <= set(pins.values())

    def pinned(p):
        b = subprocess.check_output(["git", "show", OTHER + ":" + p])
        assert sha(b) == read(SCOPE)["remote"][p]
        return json.loads(b)

    reserved = sorted(
        set(pinned("docs/snowrecon_r153.json")["hokHashes"])
        | set(pinned("docs/snowrecon_r153_census.json")["ids"])
    )
    write(
        inp.B71_R7_LEDGER,
        inp.stamped(
            inp.B71_R7_LEDGER,
            dict(
                reserved=reserved,
                pins=pins,
                new=new,
                layers=layers,
                snow=read(T / "snow"),
                replay=replays,
                trials=trials,
                roads=roads,
                cover=cover,
            ),
        ),
    )
    ranking = sorted(
        rows, key=lambda t: (t["verdict"] not in (READY, REVIEW), t.get("relative", float("inf")))
    )
    write(
        inp.B71_R7,
        inp.stamped(inp.B71_R7, dict(rows=rows, counts=counts, ranking=[d["id"] for d in ranking])),
    )
    print(counts, len(new), len(keys))


if __name__ == "__main__":
    build()
