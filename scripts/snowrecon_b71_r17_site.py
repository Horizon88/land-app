"""Select a qualifying base per permitted component and group by shared core."""

from snowrecon_b71_r17_roads import *


def choice(h, x):
    d = read(R / ("test" + h))
    q = read(R / "jobs")[h]
    assert d["verdict"] == "road pending"
    choices = []
    for t in x["roads"]:
        if not t["exact"]:
            continue
        i = t["index"]
        vote = d["votes"][i]
        assert (
            vote["base"]["live"] == "pass"
            and vote["status"] == "road pending"
            and vote["base"]["point"] == t["base"]
        )
        gap = max(0, 150 - vote["median"], 135 - vote["p25"])
        assert gap <= 5 and vote["votes"] >= 12
        verdict = "survey pass" if t["m"] <= 1000 else "fail" if gap else "road review"
        choices.append(
            dict(
                best=i,
                distance=t["m"],
                median=vote["median"],
                p25=vote["p25"],
                votes=vote["votes"],
                snow=vote["base"],
                discretion=gap if verdict == "survey pass" else 0,
                verticalGap=gap,
                excess=max(t["m"] - 1000, 0),
                verdict=verdict,
            )
        )
    best = min(choices, key=lambda t: (t["verdict"] == "fail", t["distance"], -t["median"], t["best"]))
    return dict(
        best,
        k=q["k"],
        group=eligible15(q["k"], q),
        lift=d["lines"][best["best"]],
        replay=fingerprint(d),
        view=None,
    )


def order():
    rows = {h: choice(h, x) for h, x in read(R / "ao")["rows"].items()}
    ranked = sorted(
        rows,
        key=lambda h: (
            not (len(rows[h]["group"]) == 1 and rows[h]["verdict"] == "survey pass"),
            rows[h]["verdict"] == "fail",
            rows[h]["distance"],
            -rows[h]["median"],
            len(rows[h]["group"]),
            h,
        ),
    )
    lead = rows[ranked[0]]
    pools = facilities()
    for h, x in rows.items():
        x.update(
            delta=[
                x["distance"] - lead["distance"],
                x["median"] - lead["median"],
                len(x["group"]) - len(lead["group"]),
            ],
            travel=travel(x["snow"]["point"], pools),
        )
    extra = {h: choice(h, x) for h, x in read(R / "finalOther")["rows"].items()}
    for h, x in extra.items():
        x["travel"] = travel(x["snow"]["point"], pools)
        proof = read(R / "finalOther")["rows"][h]
        x["lower"] = proof["lower"]
        if proof["distance"] is None:
            x.update(upper=x["distance"], distance=None, excess=None, verdict="unresolved (road)")
    write(R / "order", dict(rows=rows, ranked=ranked, extra=extra))
    print(Counter(x["verdict"] for x in rows.values()), ranked[:3])


def dossier(h):
    setup17()
    x = read(R / "ao")["rows"][h]
    r = choice(h, x)
    q = read(R / "jobs")[h]
    q["retained"] = r["group"]
    print(r, flush=True)
    d = read(R / ("test" + h))
    rd = dict(x, best=r["best"])
    out = details15(q, d, rd)
    write(R / "dossier", out)


if __name__ == "__main__":
    if "select" in sys.argv:
        order()
    else:
        rows = read(R / "ao")["rows"]
        dossier(min(rows, key=lambda h: rows[h]["distance"]))
