"""Publish the survey and retain exact evidence for each tested alternative."""

from snowrecon_b71_r8_native import *
import snowrecon_inputs as inp
from snowrecon_b71_r7_report import decide
from snowrecon_hok_b71_measure import label


def roads8():
    setup()
    rows = [read(T / k) for k in read(C8)["rows"]]
    road.roads([r for r in rows if "reference" in r])


def repeat():
    setup()
    census = read(C8)["rows"]
    xs = {x["id"]: x for x in points}
    rows = [read(T / k) for k in census]
    checks = {}
    for row in sorted([r for r in rows if r["verdict"] == "fail"], key=lambda t: t["relative"])[:10] + [
        r for r in rows if r["verdict"] == "road pending"
    ]:
        k = row["id"]
        p = census[k]
        fresh = run_one(dict(xs[k], window=p["window"]), p["land"])
        assert fingerprint(fresh) == fingerprint(row), k
        checks[k] = fingerprint(fresh)
    write(T / "replay", checks)


def publish8():
    setup()
    census = read(C8)["rows"]
    rows = []
    lots = read("docs/snowrecon_b71_r8_lots.json")
    alternatives = read(T / "sets8")
    prev = {d["id"]: d for d in read(R7)["rows"]}
    roads = read(T / "roads")
    trials = {}
    keys = set()
    for k, x in census.items():
        d = read(T / k)
        old = prev[k]
        d.update(archive=x["archive"], code=old["code"])
        keys.update(d.get("keys", []))
        if k in roads:
            for item in roads[k]:
                keys.update(item["tested"])
            q = decide(d, roads[k])
            d["road"] = q
        else:
            d.update(reference=old["reference"], road=old["road"], basis=old["basis"], historic=[])
        if "votes" in d:
            votes = d.pop("votes")
            lines = d.pop("lines")
            i = q["index"]
            d.update(lift=lines[i], vote=votes[i], basis="tested lift base")
            trials[k] = [
                dict(
                    lift=l,
                    metrics={a: b for a, b in t.items() if a != "reference"},
                    trackHash=fingerprint(t["reference"]),
                )
                for l, t in zip(lines, votes)
            ]
        if d.get("fit", {}).get("capped") and d["verdict"] == native.VOID:
            d.update(
                verdict="unresolved (search cap)",
                reason="Tested 1000 of " + str(d["fit"]["fit_count"]) + " fits",
            )
        if k in lots:
            a = lots[k]
            outcomes = alternatives[k]["audit"]
            assert all(row[1] in ("length", "relief") for row in outcomes)
            members = sum(t["member"] for t in a["lots"].values())
            d["parcel"] = dict(
                file=a["name"],
                count=a["count"],
                members=members,
                eligible=len(a["ids"]),
                neighbours=len(a["lots"]) - members,
                buildings=sum(t["layers"].get("building", {}).get("m2", 0) for t in a["lots"].values()),
                stops=Counter(row[1] for row in outcomes),
                best={
                    name: max(row[2] for row in outcomes if row[1] == name)
                    for name in sorted({r[1] for r in outcomes})
                },
                overlap=alternatives[k].get("overlapM2"),
            )
            d["terrain"] = d["verdict"]
            d["verdict"] = (
                "terrain-ready · no qualifying lot set"
                if outcomes
                else "terrain-ready · parcel coverage unknown"
            )
            d["reason"] = (
                "No connected set meets the lift and relief limits"
                if outcomes
                else "No georeferenced lot intersects this hill"
            )
            if d["vote"]["median"] < 150:
                d["discretion"] = 150 - d["vote"]["median"]
                d["verdict"] = "terrain-ready with discretion · no qualifying lot set"
        if x["pref"] == "01":
            d["reference"]["label"] = label(d["reference"])
        rows.append(d)
    y = read(T / "yuzawa")
    assert set(lots) == {d["id"] for d in rows if d["verdict"].startswith("terrain-ready")}
    for d in rows:
        if d.get("parcel"):
            assert d["road"]["exact"] and d["road"]["m"] <= 1000
    ids, g, a = yuzawa()
    keys.update(v.tilekeys(sh.union_all(g)))
    top = y["top"][0]
    r = prev[Y]
    rows.insert(
        0,
        dict(
            id=Y,
            archive=r["archive"],
            code=r["code"],
            basis="lane 7 reference base",
            reference=r["vote"]["base"],
            road=r["road"],
            historic=r["historic"],
            verdict="fail",
            reason="Best connected set · native relief ceiling",
            actual=top["relief"],
            limit=145,
            margin=top["gap"],
            relative=top["gap"] / 145,
            unit="m",
            subset=top,
        ),
    )
    pins = {k: hashfile(here(k)) for k in sorted(keys)}
    new = {p.name: hashfile(p) for p in sorted(ROOT.iterdir()) if p.name.startswith(("dem1a", "16-"))}
    rev = "54eb656fc58673ebca5a04e935a75b480ab49ee7"
    raw = subprocess.check_output(["git", "show", rev + ":docs/snowrecon_r155.json"])
    b72 = json.loads(raw)["lane8"]
    assert not set(b72["lotHashes"]) & set(read(L7)["cover"]["lots"])
    assert b72["catchmentDigest"] == hashfile(Path("docs/snowrecon_b71_r8_windows.json"))
    ledger = dict(
        prior=read(T / "prior"),
        alternatives=alternatives,
        run155=dict(
            head=rev, sha256=sha(raw), hashes=b72["lotHashes"], catchments=b72["catchmentDigest"]
        ),
        yuzawa=y,
        roads=roads,
        trials=trials,
        snow=read(T / "snow"),
        replay=read(T / "replay"),
        pins=pins,
        new=new,
    )
    write(inp.B71_R8_LEDGER, inp.stamped(inp.B71_R8_LEDGER, ledger))
    ranking = sorted(
        rows,
        key=lambda d: (not d["verdict"].startswith("terrain-ready"), d.get("relative", float("inf"))),
    )
    data = dict(
        rows=rows,
        counts=Counter(d["verdict"] for d in rows),
        ranking=[d["id"] for d in ranking],
        budget=dict(
            dem=sum(k.startswith("dem1a") for k in new), road=sum(k.startswith("16-") for k in new)
        ),
    )
    write(inp.B71_R8, inp.stamped(inp.B71_R8, data))
    print(data["counts"], data["budget"])


if __name__ == "__main__":
    publish8()
