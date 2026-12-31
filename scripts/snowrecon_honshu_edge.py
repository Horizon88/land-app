"""One boundary-review card. No change to ledger or normal terrain discretion."""

from collections import Counter
import hashlib
from pathlib import Path

import shapely as sh

import snowrecon_inputs as inputs
import snowrecon_honshu_gassan as g

OUT = "docs/snowrecon_honshu_edge.json"
SOURCE = Path("scripts/snowrecon_honshu_edge_sources.json")
SOURCE_HASH = "9706dfe512750266e82690b73467b1a4f4d11c9fb572d6d461119eb4d56daca5"
KEY = "11c8354c85af1725336a7ddad1a20db615fc668f15151bb2f24e04e56080f357"
EDGE_LIMIT_M = 5
GATES = tuple(f"G{i}" for i in range(9))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def edge_stop(row):
    """Only an edge-only row can advance to a new geometry measurement."""
    lots = list((row["kokuyu2025"] or {}).values())
    if not lots:
        return "no_forest_evidence"
    touched = [p for p in lots if p["overlap"]]
    if not touched:
        return "no_overlap"
    if any(not 0 < p["depth_upper_m"] <= EDGE_LIMIT_M for p in touched):
        return "depth"
    # A recorded independent failure cannot be cured by moving the lot boundary.
    if any(row["gates"].get(k) is not True for k in GATES if k != "G1"):
        return row["first_stop"]
    if row["gates"].get("G1") is not True:
        return "land"
    if row["dem"] != "DEM1A" or row["provisional"]:
        return "dem"
    if row["snow_g02_22_v2"] != "pass" or row["snow_v2"] != "pass":
        return "snow"
    if (
        row["public_or_contract_30m"]
        or row["p2"] == "block"
        or any(p["contract_code_10m"] or (not p["overlap"] and not p["clear10"]) for p in lots)
    ):
        return "other_forest_hold"
    if not (row["robustness"] or {}).get("passed"):
        return "robustness"
    return None


def audit(ledger):
    counts = {}
    stops = {}
    for group in ("rows", "alternatives"):
        counts[group] = len(ledger[group])
        for r in ledger[group]:
            stop = edge_stop(r)
            # No such rows in this snapshot. Never infer a post-cut result from whole-lot metrics.
            require(stop is not None, "new geometry subtraction required for " + r["key"])
            if stop not in ("no_forest_evidence", "no_overlap", "depth"):
                stops[r["key"]] = stop
            else:
                counts[stop] = counts.get(stop, 0) + 1
    require(
        sum(counts[k] for k in ("rows", "alternatives"))
        == len(stops) + sum(counts.get(k, 0) for k in ("no_forest_evidence", "no_overlap", "depth")),
        "duplicate ledger row",
    )
    return dict(
        counts=counts,
        edge_limit_m=EDGE_LIMIT_M,
        stops=stops,
        first_stops=dict(Counter(stops.values())),
        edge_only=0,
        subtracted=0,
    )


def terrain(t):
    stats = t["robustness"]
    return (
        t["dem"] == "DEM1A"
        and t["low_on_base"] is True
        and t["relief_m"] >= 150
        and t["return_m"] >= 150
        and stats["median_m"] >= 150
        and stats["p25_m"] >= 140
        and max(t["steep_m"], stats["max_steep_m"]) < 100
        and t["road_m"] <= 1000
    )


def build():
    require(hashlib.sha256(SOURCE.read_bytes()).hexdigest() == SOURCE_HASH, "unreviewed MOJ or aerial source")
    src = g.read(SOURCE)
    require(src["lots_sha256"] == g.read(g.PINS)["sha256"]["inputs/06322.lots"], "MOJ source")
    ledger = inputs.cached_payload(inputs.HONSHU_LEDGER)
    data = inputs.cached_payload(str(g.OUT))
    g.check(data)
    variants = sorted(data["replacements"], key=lambda r: (len(r["base"]), r["measurement"]["key"]))
    (lead,) = [r for r in variants if r["measurement"]["key"] == KEY]
    m = lead["measurement"]
    (cut,) = [r for r in data["subtract"]["tests"] if r["key"] == KEY]
    (setback,) = [r for r in data["setback"]["tests"] if r["key"] == KEY]
    (base,) = [r["lot"] for r in data["growth"] if g.identity(r["lot"]) == g.identity(lead["base"][0])]
    through = data["rescue"]["lots"][1]
    (original,) = [r for r in ledger["rows"] if r["key"] == g.KEY]
    (lot,) = [p for p in original["parcels"] if g.identity(p) == g.identity(through)]
    forest = through["forest"]
    require(
        g.b.fingerprint("06322", [base, through]) == KEY
        and len(lead["base"]) == 1
        and all(r["through"] == through["地番"] for r in variants),
        "identity",
    )
    require(
        lead["first_stop"] == "national_10m_through"
        and not base["protected"]
        and base["forest"]["clear10"]
        and through["protected"]
        and not forest["contract_10m"]
        and 0 < forest["depth_upper_m"] <= EDGE_LIMIT_M
        and forest["overlap_m2"] > 0
        and all(
            p["private_plan"] and not p["farm"] and not p["national"] and p["land"] == "none"
            for p in (base, through)
        ),
        "forest or land",
    )
    require(
        all(m["gates"].get(k) is True for k in GATES)
        and m["registry"] == {"status": "hold"}
        and m["snow_g02_22_v1"] == m["snow_g02_22_v2"] == m["snow_v2"] == m["snow_v1"] == "pass"
        and m["dem"] == "DEM1A"
        and cut["snow_g02_22_cm"] == m["snow_g02_22_cm"]
        and cut["low"] == m["low"]
        and terrain(cut)
        and data["subtract"]["remaining_m2"] == forest["remaining_m2"]
        and data["setback"]["distance_m"] >= 10
        and not terrain(setback),
        "edge replay",
    )
    shapes = [sh.geometry.shape(x) for x in (src["base"], lot["geometry"])]
    require(shapes[0].covers(sh.Point(cut["low"])) and shapes[0].touches(shapes[1]), "low or adjacency")
    card = dict(
        id="HON-EDGE-01",
        tier="boundary_review",
        first_stop=lead["first_stop"],
        registry="hold",
        key=KEY,
        code=m["code"],
        lots=[
            dict(所在=p["所在"], 地番=p["地番"], area_m2=p["area_m2"], geometry=geom)
            for p, geom in zip((base, through), (src["base"], lot["geometry"]))
        ],
        low_m=data["heights"][KEY],
        snow_v1=m["snow_g02_22_v1"],
        snow_v2=m["snow_g02_22_v2"],
        cut=cut,
        setback=setback,
        forest=forest,
        alternatives=[[p["地番"] for p in r["base"]] for r in variants if r is not lead],
        canopy="unconfirmed",
        source="GSI seamlessphoto",
    )
    import snowrecon_honshu_rules as rules
    review = rules.edge_result(card, g.read(rules.EVIDENCE)["edge"])
    review.update(snow_12_cm=m["snow_cm"], snow_status=m["snow_status"],
                  snow_12_v1=m["snow_g02_12_v1"], snow_12_v2=m["snow_g02_12_v2"])
    card.update(tier=review["tier"], first_stop="registry_hold", rule_refresh=review)
    card["site"] = g.read(Path("scripts/snowrecon_honshu_sweep_resume_sources.json"))["card"]
    return dict(card=card, ledger=audit(ledger), forest_credit=ledger["forest_credit"])


def check(data):
    require(g.c.encode(data) == g.c.encode(build()), "unreviewed Honshu edge card or ledger result")


if __name__ == "__main__":
    result = build()
    g.save(Path(OUT), inputs.stamped(OUT, result))
    print(result["ledger"]["counts"], result["ledger"]["first_stops"])
