"""Closed-set accounting, road receipts and a single survey record per shared core."""

from snowrecon_b71_r18_context import *


def outcome(rows, labels):
    order = [
        "survey pass",
        "road review",
        "unresolved (road)",
        "pending keys",
        "coarse gap",
        "unresolved (void)",
        "unresolved (search cap)",
        "unresolved (gain profile)",
        "relief",
        "span",
        "fail",
    ]
    out = {}
    for i in rows:
        k, num = i.split("/")
        a = prior15()["towns"][k]
        parts = {}
        for _, j in a["pieces"][num]:
            h = a["pool"][j][0]
            s = prior()["towns"][k]["pool"][str(j)][1]
            if s == "pending keys" and h in before()["measured"]:
                s = before()["measured"][h]["verdict"]
            if h in labels:
                s = labels[h]["verdict"]
            parts[h] = s
        out[i] = dict(parts=parts, verdict=next(t for t in order if t in parts.values()))
    return out


def publish():
    setup18()
    z = read(B / "baseline")
    z["queue"] = read(B / "progress")
    z["nativeLog"] = used("17")
    z["roadLog"] = used("16")
    z["receipts"] = {u: info(locate18(u)) for u in used("17")}
    pins = set(used("16"))
    z["proofOrder"] = {k: read(B / k)["log"] for k in ["north", "older"]}
    z["groups"] = {}
    z["surveys"] = {}
    for stage in ["original", "more"]:
        batch = read(B / ("results" + stage))
        z["groups"][stage] = batch
        for h, a in batch["results"].items():
            for t in a["roads"]:
                pins.update(t["tested"])
            if h not in batch["roots"]:
                batch["subsets"]["subs"][h]["verdict"] = a["verdict"]
            if a["gap"]:
                d = read(B / (("new" if h in batch["roots"] else "sub") + h))
                a["starts"] = [
                    dict(
                        base=t["base"],
                        median=t["median"],
                        p25=t["p25"],
                        votes=t["votes"],
                        distance=r["m"] if r["exact"] else None,
                        shortfall=max(0, 150 - t["median"], 135 - t["p25"]),
                    )
                    for r in a["roads"]
                    for t in [d["votes"][r["index"]]]
                ]
        for k, picks, variants in select(stage):
            root = B / (stage + k)
            site = read(root / "land")
            assert set(site["variants"]) == set(variants) and site["picks"] == picks
            assert all(not a["mapped"]["inside"] for a in site["variants"].values())
            site["verdict"] = "survey pass, rule-10 registry check pending"
            site["accessScreen"] = crossings(k, site, root)
            print(
                k,
                [
                    (site["lots"][i]["lot"], a["inside"], a["buildings"])
                    for i, a in site["accessScreen"].items()
                ],
                flush=True,
            )
            site["osm"] = census()["osm"]["tohoku" if k == "06322" else "chubu"]["sha256"]
            for h in picks:
                t = site["variants"][h]
                if "line" in t["route"]:
                    t["flow"] = read(root / ("flow" + h))
            z["surveys"][k] = site
    scope = z["scope"]
    b72 = subprocess.check_output(["git", "show", scope["commit"] + ":docs/snowrecon_r167_census.json"])
    assert sha(b72) == scope["sha256"]
    extra = set().union(*(site["lots"] for site in z["surveys"].values()))
    assert not extra.intersection(json.loads(b72)["ids"])
    scope["additionalChecks"] = len(extra)
    z["roadPins"] = {u: hashfile(locate18(u)) for u in sorted(pins)}
    z["northRows"] = outcome(
        before()["outcomes"]["pending keys"]["unresolved (road)"], z["groups"]["original"]["results"]
    )
    z["older"] = list(read(B / "older")["rows"])
    front = []
    data = {}
    pools = facilities()
    for q in read(B / "jobs"):
        h = q["shape"]
        d = read(B / ("new" + h))
        s = d["verdict"]
        if s == "road pending":
            s = z["groups"]["more"]["results"][h]["verdict"]
        if s == "fail":
            front.append((d["relative"], h, q))
        data[h] = dict(compact(d), verdict=s)
    z["measured"] = data
    z["outcomes"] = outcome(before()["outcomes"]["pending keys"]["pending keys"], data)
    z["frontier"] = []
    for i, (_, h, q) in enumerate(sorted(front)[:20]):
        d = read(B / ("new" + h))
        item = dict(q, **data[h])
        if i < 10:
            item["replay"] = replay15(q, d)
        points(d)
        base = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or base
        item.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        z["frontier"].append(item)
    z["inheritedVoidHolds"] = prior()["counts"]["unresolved (void)"]
    z["priorEvidence"] = {i: read(f"docs/snowrecon_b71_r{i}.json")["public"] for i in [13, 14, 15, 16]}
    z["schema"] = dict(
        rows="Municipality/row from lane 15. One outcome per set, parts by permitted hash. Coarse, span and relief screens only defer. No native fill.",
        roads="Each trial links to a base and source tiles. Penalty in metres above 1000, null when unresolved. Travel in km as the crow flies. Mapped and connector lengths in metres.",
        subsets="Each smaller shape links to its root. Some already appear in prior surveys. Do not add to root totals.",
        queue="Original ranked prefix and any incidental completions. Remainder ranked by complete sets, then demand and key. An empty tile answers a request but cannot pass terrain.",
        risk="Run 143 catchment per segment. Open is a forest sensitivity only. Missing or truncated evidence remains unresolved.",
    )
    for k in ["northRows", "outcomes"]:
        print(k, Counter(t["verdict"] for t in z[k].values()))
    print(z["frontier"][0]["reason"], z["frontier"][0]["margin"])
    write(P18 + ".json", z)


if __name__ == "__main__":
    publish()
