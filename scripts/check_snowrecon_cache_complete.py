"""Run 105. Check committed evidence also on shallow offline checkouts."""

from collections import Counter
import hashlib
import re

import snowrecon_cache_complete as run
import snowrecon_coverage_bounds as bounds
from snowrecon_cache_complete import GROUPS, b, fringe, inputs, require


def digest(value):
    return hashlib.sha256(fringe.encode(value).encode()).hexdigest()


# Independent projections of the exact Run 104 JSON at run.PIN. The blocked
# rows carried bounds rather than z17 lists, so expand their buffered bounds.
def projection(data, original=False):
    values = []
    for r in data["rows"]:
        excluded = bool(r["clear"]) if original else r["group"] != GROUPS[0]
        if excluded:
            continue
        rect = b.lidar.tile_bounds(run.sh.box(*r["bounds"]), 17) if original else rectangle(r["keys"])
        values.append(
            (
                r["town"],
                r["fingerprint"],
                sorted(r["lots"]),
                r["relief"],
                r["ha"],
                r["margin_cm"],
                r["snow_cell"],
                sorted(r["codes"]),
                sorted((k, round(v, 8)) for k, v in r["km"].items()),
                rect,
            )
        )
    return digest(sorted(values))


def rectangle(keys):
    points = [tuple(map(int, key.split("/")[1:])) for key in keys]
    xs, ys = zip(*points)
    left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
    require(
        keys == [f"17/{x}/{y}" for y in range(top, bottom + 1) for x in range(left, right + 1)],
        "tile rectangle",
    )
    return left, top, right, bottom


def view_check(view, targets):
    n = view["samples"]
    require(
        view["lattice"] == n + view["void"]
        and 0 <= view["visible"] <= n
        and 0 <= view["unknown"] <= n - view["visible"],
        "view counts",
    )
    require(view["share"] == (view["visible"] / n if n else None), "visible fraction")
    require(
        set(view["counts"]) <= targets
        and all(0 < v <= view["visible"] for v in view["counts"].values()),
        "ray counts",
    )
    if n:
        require(set(view["margins"]) == targets, "targets")
        clear = sorted(
            k for k, m in view["margins"].items() if m is not None and m >= inputs.MIN_VIEW_CLEARANCE_M
        )
        require(clear == view["clear"] and bool(clear) == bool(view["visible"]), "best ray")
        require(set(clear) <= view["counts"].keys(), "best target count")


def validate(d):
    require(d["source"] == dict(commit=run.COMMIT, path=run.REPORT, sha256=run.PIN), "inventory pin")
    require(
        digest(d["native"]) == "8d5271f96960fe76df0d6fdf3733f6c476c9a14ca4bfd402add1855d25df0974",
        "native keys",
    )
    require(
        digest(d["inventory"]) == "e58abd94b3e48606d66cbf99ac5fee40a3531e6076f844d7aaedf90f6cacf2a1",
        "inventory counts",
    )
    require(
        digest(d["targets"]) == "c72d9f76d77e7a963b462bbb1cdb30af01fabd0d94a1aa9fd6792917b1f8e265",
        "targets",
    )
    require(
        projection(d) == "4652a45cc8fe050d576e966e27734664646671acb3612f59349bbb04adb65e3b",
        "blocked inventory",
    )
    towns = sorted(
        (k, t["sha256"], t["registry"], t["screened"], t["clear"]) for k, t in d["towns"].items()
    )
    require(
        digest(towns) == "2c12b20abacdf82a0777a01272618187106cd995e8a977e087d6c80a725ddfff",
        "municipalities",
    )
    require(0 < d["peak_bytes"] <= run.LIMIT and 0 <= d["slots"] <= run.SLOTS, "budget")
    known = set(d["native"])
    rows = d["rows"]
    require(sorted(rows, key=run.priority) == rows, "priority")
    require(len({r["fingerprint"] for r in rows}) == len(rows), "duplicate")
    currency = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    lots = set()
    for i, r in enumerate(rows, 1):
        require(r["order"] == i and r["town"] in d["towns"], "order")
        require(r["ha"] >= 3 and r["margin_cm"] >= 0 and r["snow_cell"] in r["codes"], "screen")
        margins = {}
        for code in r["codes"]:
            town, region, _, cm, _, status = currency["cells"][code][:6]
            require(town == r["town"] and status == "pass", "cell scope")
            fit = currency["regions"][region]["G02-22"]
            margins[code] = cm - (fit["mesh_cm_star"] + fit["mesh_se_cm"])
        cell = max(margins, key=lambda k: (margins[k], k))
        require(r["snow_cell"] == cell and r["margin_cm"] == margins[cell], "snow priority")
        a = r["relief"] >= 150
        require(r["relief"] >= 130 and r["group"] == GROUPS[0 if a else 1], "band")
        require(
            r["lots"]
            and not lots.intersection(r["lots"])
            and all(re.fullmatch("[0-9a-f]{64}", k) for k in r["lots"]),
            "lot reuse",
        )
        lots.update(r["lots"])
        require(
            rectangle(r["keys"]) == b.lidar.tile_bounds(run.sh.box(*r["bounds_xy"]), 17), "footprint"
        )
        if "lot_delta" in r:
            delta = r["lot_delta"]
            require(
                r["missing"]
                and "bounds" not in r
                and r["rebuilt_ha"] == r["ha"]
                and len(delta["original"]) == len(delta["rebuilt"])
                and set(delta["original"]) <= set(r["lots"])
                and not set(delta["rebuilt"]).intersection(r["lots"]),
                "unresolved fingerprint",
            )
        require(r["missing"] == [k for k in r["keys"] if k not in known], "missing keys")
        if r["missing"]:
            require(r["gate"] == "dem1a_pending" and "measurement" not in r, "no waiver")
            coverage = r["coverage"]
            require(0 <= coverage["ratio"] == coverage["known"] / coverage["total"] <= 1, "pixel census")
            require(("bounds" in r) == (coverage["ratio"] >= b.lidar.MIN_COVERAGE), "bounds scope")
            if "bounds" in r:
                res = r["bounds"]
                if "terrain" in res:
                    require(bounds.classify(res) == (res["terrain"], res["mode"], res["miss"]), "bounds verdict")
                else:
                    require(res["verdict"] in ("ineligible", "limit"), "bounds hold")
        else:
            m = r["measurement"]
            gate = m["trims"][-1]["gate"] if m["trims"] else m["gate"]
            if gate == "limit" and r.get("extra_missing"):
                gate = "dem1a_pending"
            require(r["gate"] == gate and "view" in r, "measurement")
        if "view" in r:
            view_check(r["view"], set(d["targets"]))
    require(sum("measurement" in r or "bounds" in r for r in rows) <= d["slots"], "slot count")
    for name, t in d["towns"].items():
        for key in GROUPS:
            require(
                t[key] == run.summary([r for r in rows if r["town"] == name and r["group"] == key]),
                "town totals",
            )
        require(t[GROUPS[0]]["total"] == t["screened"] - t["clear"], "complement")
    require(
        not d["sites"] and not any(r["gate"] in ("find", "discretion") for r in rows), "unreviewed find"
    )


def main():
    data = inputs.cached_payload(inputs.CACHE_COMPLETE)
    validate(data)
    require(
        run.packet(data["sites"]) == (inputs.ROOT / inputs.CACHE_COMPLETE_PACKET).read_text(), "packet"
    )
    for key in GROUPS:
        print(key, run.summary([r for r in data["rows"] if r["group"] == key]))
    print(
        "Bounds",
        Counter(
            r["bounds"].get("terrain", r["bounds"].get("verdict")) for r in data["rows"] if "bounds" in r
        ),
    )


if __name__ == "__main__":
    main()
