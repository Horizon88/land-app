"""Offline replay from lane 15/16 receipts and the registered lane 17 deltas."""

from snowrecon_b71_r17_roads import *
from snowrecon_b71_r14_queue import info
from snowrecon_b71_r10_land import SKI
import re

P17 = "docs/snowrecon_b71_r17"


def scope17(land):
    ref = "e9de514d4f6879f2e77e2ca3452a8cffcb55c089"
    method = subprocess.check_output(["git", "show", ref + ":scripts/snowrecon_r166_method.md"])
    reserved = set(prior15()["scope"]["hashes"]) | set(prior()["scope"]["lots165"])
    files = {}
    for name in ["r158", "r160_census"]:
        p = Path("docs/snowrecon_" + name + ".json")
        files[name] = hashfile(p)
        reserved.update(re.findall("[0-9a-f]{64}", p.read_text()))
    run = "d2b87b7d4f429be84087e3a7ab78a7ad66945384"
    raw = subprocess.check_output(["git", "show", run + ":docs/snowrecon_r166.json"])
    data = json.loads(raw)
    actual = set(data["shapes"]) | {
        h for k in ("holds", "frontier") for t in data[k].values() for h in t["members"]
    }
    assert len(actual) == 104
    reserved.update(actual)
    local = set(land["lots"])
    for k in prior15()["towns"]:
        assert not k.startswith("01")
        local.update(ledger15(k)["members"].values())
    assert not local & reserved
    return dict(
        run166=run,
        digest166=sha(raw),
        lots166=sorted(actual),
        registration=ref,
        method=sha(method),
        pins=files,
        excludedDigests=len(reserved),
        honshu=len(local),
        intersection=0,
    )


def baseline():
    setup17()
    z = read(R / "order")
    pools = facilities()
    pins = set(read(R / "used16"))
    proofs = {}
    logs = {}
    for f in ["ao", "other", "six", "extended", "finalOther"]:
        data = read(R / f)
        logs[f] = data["log"]
        if f in ("six", "other"):
            continue
        for h, r in data["rows"].items():
            links = []
            for t in r["roads"]:
                pins.update(t["tested"])
                ix = t.pop("index")
                digest = sha(json.dumps(t, sort_keys=True).encode())
                proofs[digest] = t
                links.append([ix, digest])
            if f == "extended":
                old = prior()["rings"]["rows"][h]
                assert prior15()["roads"][h]["shortfall"] == 0
                m = r["distance"]
                base = next((t["base"] for t in r["roads"] if t["exact"] and t["m"] == m), None)
                row = dict(
                    distance=m,
                    verdict="road review" if m else "unresolved (road)",
                    excess=m - 1000 if m else None,
                    lower=r["lower"],
                    before=old["lower"],
                    group=old["group"],
                    k=old["k"],
                    travel=travel(base, pools) if base else old["travel"],
                )
                z.setdefault("six", {})[h] = row
            else:
                row = z["rows" if f == "ao" else "extra"][h]
                assert row["distance"] == r["distance"]
            row["proof"] = links
    z.update(
        proofs=proofs,
        roadPins={u: hashfile(locate17(u)) for u in sorted(pins)},
        roadLog=read(R / "used16"),
        logs=logs,
    )
    h = z["ranked"][0]
    d = read(R / "dossier")
    del d["hazard"], d["route"]
    land = read(R / "land")
    routed = read(W / ("risk" + h) / "routed")[0]
    assert routed["lift"] == z["rows"][h]["lift"] and routed["trial"]["median"] == z["rows"][h]["median"]
    g = sh.union_all([sh.geometry.shape(p) for p in land["raw"]])
    former = []
    assert hashfile(SKI) == SKI.stem
    for a in read(SKI)["features"]:
        if not a.get("geometry") or a["properties"]["status"] == "operating":
            continue
        geo = sh.geometry.shape(a["geometry"])
        if geo.distance(g) > 0.3:
            continue
        dist = v.local(g).distance(v.local(geo))
        if dist <= 15000:
            former.append([a["properties"].get("name"), a["properties"]["status"], dist])
    d.update(
        former=former,
        skiPin=SKI.stem,
        land=land,
        descent=routed["trial"]["reference"],
        flow=read(R / ("flow" + h)),
        ways=read(R / "ways"),
    )
    single = next(t for t in z["ranked"] if len(z["rows"][t]["group"]) == 1)
    vote = read(R / ("test" + single))["votes"][prior()["pending"][single]["roads"][0]["index"]]
    z.update(
        single=single,
        baseline=[vote[k] for k in ("median", "p25", "votes")],
        site=d,
        scope=scope17(land),
        public=read(R / "public/log.json"),
        parent=hashfile(Path(P16 + ".json")),
    )
    for x in z["public"]:
        if x.get("status") == 200:
            assert hashfile(R / "public" / x["name"]) == x["sha256"]
    print(former, z["scope"], z["baseline"], flush=True)
    write(R / "baseline", z)


if __name__ == "__main__" and "baseline" in sys.argv:
    baseline()


def continuation():
    setup17()
    z = read(R / "baseline")
    p = prior()
    assert p["controls"] == read(T / "checks14") and p["zone"]["controls"] == read(L / "controls")
    z.update(
        controls=p["controls"],
        five=p["five"],
        priorDocuments=p["public"],
        north=p["zone"]["controls"],
        pitch=[p["zone"]["examples"]["pitch"]["fit"]["margin"], p["frontier"][0]["margin"]],
        queue=read(R / "progress"),
        nativeLog=read(R / "used17"),
    )
    z["receipts"] = {u: info(locate17(u)) for u in z["nativeLog"]}
    z["caps"] = {f.name[3:]: read(f) for f in sorted(R.glob("cap" + "?" * 64))}
    z["voids"] = {f.name[4:]: read(f) for f in sorted(R.glob("void" + "?" * 64))}
    assert len(z["caps"]) == 34 and len(z["voids"]) == 30
    assert not any(b["candidates"] for x in z["caps"].values() for b in x["batches"])
    assert not any(t.get("trials") for x in z["voids"].values() for t in x)
    jobs = {q["shape"]: q for q in read(R / "allJobs")}
    measured = {}
    front = []
    pools = facilities()
    for h, q in jobs.items():
        d = read(R / ("new" + h))
        label = d["verdict"]
        a = compact(d)
        if label == "road pending":
            rr = [dict(n.road.nearest(pt), index=i) for i, pt in points(d)]
            t = min(rr, key=lambda t: (t["lower"], not t["exact"]))
            vote = d["votes"][t["index"]]
            b = vote["base"]
            assert b["live"] == "pass" and vote["votes"] >= 12
            gap = max(0, 150 - vote["median"], 135 - vote["p25"])
            assert gap <= 5
            label = "unresolved (road)"
            if t["exact"]:
                assert t["m"] < 2000
                label = "survey pass" if t["m"] <= 1000 else "fail" if gap else "road review"
            a.update(
                roads=rr,
                lower=t["lower"],
                distance=t.get("m") if t["exact"] else None,
                penalty=max(t["m"] - 1000, 0) if t["exact"] else None,
                lift=d["lines"][t["index"]],
                snow=b,
                median=vote["median"],
                p25=vote["p25"],
                votes=vote["votes"],
                gap=gap,
                travel=travel(b["point"], pools),
                replay=replay15(q, d) if t["exact"] else None,
                group=eligible15(q["k"], q),
                k=q["k"],
            )
            for proof in rr:
                for u in proof["tested"]:
                    if u not in z["roadPins"]:
                        z["roadPins"][u] = hashfile(locate17(u))
        elif label == "fail":
            front.append((d["relative"], h))
        measured[h] = dict(a, verdict=label)
    z["schema"] = dict(
        outcomes="Original lane 16 category to final status to municipality/row. Join lane 15 pieces via pool SHA-256. Multiple rows may share one component. Span, coarse and coverage stops remain unresolved.",
        measured="Native results by permitted component hash. A native relief ceiling below 145 m already misses the strict 150 m by over 5 m.",
        proofs="Links pair trial index with proof digest. Only exact distances are scored. Excess over 1000 m is the road penalty. An unproven distance has no penalty.",
        queue="Published prefix and completed row keys. Remainder ranked by marginal completions, total demand then key.",
        caps="Pair offsets start at 1000. Live G02-22 floor 182.7093405229941 cm. Continued fits only. No earlier unresolved evidence treated as a rejection.",
        voids="Native parts after removing holes. Area or span only means below the minimum geometric bound.",
        scope="Run 166 identities include all published shapes plus hold and frontier members. Excluded digests also include historical pins.",
        frontier="Nearest measured misses by shortfall relative to limit. Pitch scaled to 30 degrees.",
    )
    z["measured"] = measured
    z["frontier"] = []
    for i, (_, h) in enumerate(sorted(front)[:20]):
        d = read(R / ("new" + h))
        q = jobs[h]
        a = dict(q, **measured[h])
        if i < 10:
            a["replay"] = replay15(q, d)
        points(d)
        b = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or b
        a.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        z["frontier"].append(a)
    z["outcomes"] = {}
    for k, town in p["towns"].items():
        g = prior15()["towns"][k]
        for old in ["pending keys", "unresolved (search cap)", "unresolved (void)"]:
            for i in town["outcomes"].get(old, []):
                parts = {}
                for _, j in g["pieces"][str(i)]:
                    h = g["pool"][j][0]
                    s = town["pool"][str(j)][1]
                    if s == "pending keys" and h in measured:
                        s = measured[h]["verdict"]
                    if s == "unresolved (search cap)" and h in z["caps"] and not z["caps"][h]["capped"]:
                        s = (
                            "unresolved (prior capped block)"
                            if any(b["tested"] for b in z["caps"][h]["batches"])
                            else "unresolved (prior block or snow)"
                        )
                    parts[h] = s
                verdict = next(
                    label
                    for label in (
                        "survey pass",
                        "road review",
                        "unresolved (road)",
                        "pending keys",
                        "coarse gap",
                        "unresolved (void)",
                        "unresolved (search cap)",
                        "unresolved (prior capped block)",
                        "unresolved (prior block or snow)",
                        "unresolved (gain profile)",
                        "relief",
                        "span",
                        "fail",
                    )
                    if label in parts.values()
                )
                z["outcomes"].setdefault(old, {}).setdefault(verdict, []).append(f"{k}/{i}")
    print({k: {s: len(ids) for s, ids in v.items()} for k, v in z["outcomes"].items()}, flush=True)
    write(Path(P17 + ".json"), z)


if __name__ == "__main__" and "baseline" not in sys.argv:
    continuation()
