"""Audit one concession per footprint. The strict return still binds a relief waiver."""

from snowrecon_b71_r14_queue import *
import snowrecon_b71_r13_gain as gain


def inputs():
    sources = {q["shape"]: q for q in census()["order"] + ten()["growth"]}
    for h, d in ten()["results"].items():
        q = sources[h]
        if not q["k"].startswith("01"):
            yield 10, h, q, d
    for h, q in ledger()["results"].items():
        yield 12, h, q, q
    for k, t in growth()["towns"].items():
        for q in t["cases"]:
            yield "12 growth", q["shape"], dict(q, k=k), q
    for q in growth()["swaps"]:
        yield "12 swaps", q["shape"], dict(q, k="15225"), q
    for q in prev()["rows"]:
        yield 13, q["shape"], q, q


def profile(q):
    h = q["shape"]
    g = geometry(q)
    q = dict(q, keys=v.tilekeys(g), source="offline")
    with patch.object(parent, "site", geometry), patch.object(gain, "geom", geometry):
        d = measure(q)
        assert d["reason"] == "gain" and d["margin"] == q["margin"]
        write(T / ("trial" + h), d)
        examine(q)
        return read(T / ("gain" + h))


def audit():
    init()
    rows = {}
    for lane, h, q, d in inputs():
        if d.get("discretion"):
            assert d["discretion"] == 0.4635334423620634
            rows[h] = dict(
                lanes=[lane],
                k=q["k"],
                group=q["group"],
                gate="median",
                actual=d["median"],
                margin=d["discretion"],
                status="already applied",
                road=d["road"],
            )
            continue
        gate = d.get("reason")
        if gate not in ("gain", "native relief ceiling", "median", "p25") or d.get("margin", 999) > 5:
            continue
        if h in rows:
            assert rows[h]["margin"] == d["margin"]
            rows[h]["lanes"].append(lane)
        else:
            rows[h] = dict(
                lanes=[lane],
                k=q["k"],
                group=q["group"],
                gate=gate,
                actual=d["actual"],
                margin=d["margin"],
                status="not eligible",
            )
        a = rows[h]
        if gate == "native relief ceiling":
            a.update(
                reason="Even if the 145 m relief screen is waived, the native upper bound misses the strict 150 m return.",
                returnShortfallAtLeast=150 - d["actual"],
            )
        elif gate == "gain" and "gainReview" in d:
            a["checks"] = d["gainReview"]
    for h, a in rows.items():
        if a["gate"] != "gain":
            continue
        if "checks" not in a:
            assert a["lanes"] == [10]
            a["checks"] = profile(dict(a, shape=h, lane=10))
        assert a["checks"]["otherMisses"], h
        a["reason"] = "Other gates missed"
    print(len(rows), Counter(x["gate"] for x in rows.values()), flush=True)
    write(T / "vertical", rows)


if __name__ == "__main__":
    audit()
