"""Terrain-only ledger. Preserve every occurrence, including repeated evidence."""

from inventory109 import D, BASE, scan, GATES, Counter, json
import snowrecon_search_gate2_m1b as m
from check_snowrecon_story import safe
from census import screened_lots


def clear(v, k):
    for item in (
        v.get(k + "_clear"),
        (v.get("safe") or {}).get(k) if isinstance(v.get("safe"), dict) else None,
    ):
        if isinstance(item, bool):
            return item
    route = (
        (v.get("routes") or {}).get(k) if isinstance(v.get("routes"), dict) else None
    )
    return (
        route.get("clear") is True
        if isinstance(route, dict)
        else v.get(k + "_hits") == 0
    )


def run():
    evidence = []
    excluded = screened_lots()

    def visit(name, path, v, parents, kind):
        parent = parents[0] if parents else {}
        if kind == "inputs":
            if not any(
                isinstance(v.get(k), (float, int)) and 145 <= v[k] < 150
                for k in ("drop", "vert_above_floor_m")
            ):
                return
            gates = m.s2.us.evaluate(v)["gates"]
            drop = v.get("drop")
        else:
            gates = {
                k: v[k]
                for k in GATES | {"vertical"}
                if k in v and isinstance(v[k], dict)
            }
            drop = parent.get("relief_m", parent.get("drop"))
            if not isinstance(drop, (int, float)) and isinstance(
                parent.get("inputs"), dict
            ):
                drop = parent["inputs"].get("drop")
        values = {k: g.get("value") for k, g in gates.items()}
        if "vertical" not in values and isinstance(drop, (float, int)):
            values["vertical"] = drop
        misses = {
            k: -m.s2.us.gate(values[k], 150)["margin"]
            for k in ("vertical", "floor")
            if isinstance(values.get(k), (float, int)) and 145 <= values[k] < 150
        }
        if not misses:
            return
        if (
            isinstance(values["intermediate"], (float, int))
            and values["intermediate"] < 150
        ):
            misses["intermediate"] = -m.s2.us.gate(values["intermediate"], 150)[
                "margin"
            ]
        row = dict(
            steep_sustained=values["steep"],
            transport=values["transport"],
            return_15_25_m=values["intermediate"],
            road_m=values["road"],
            vert_above_floor_m=values["floor"],
            ski_ac_above_floor=gates["floor"].get("ski_ac"),
            models={
                m.s2.us.CFG["active"]: dict(days_without_refill=values["capacity"])
            },
        )
        if "vertical" in values:
            row["drop"] = values["vertical"]
        result = m.s2.us.evaluate(row)
        cat, descent = clear(parent, "cat"), clear(parent, "return")
        old = result["tier"]
        if m.s2.steep_discretion(row, cat, descent):
            old = m.STEEP
        screened = any(
            r.get("land") == m.s2.EXCLUDED
            or r.get("rule10") == m.s2.EXCLUDED
            or any(
                str(lot).split(":")[-1] in excluded
                for lot in (r.get("lots") if isinstance(r.get("lots"), list) else [])
                if isinstance(lot, str)
            )
            for r in parents
        )
        if screened:
            old = m.s2.EXCLUDED
        full = result["gates"].copy()
        if "drop" in row and "vertical" not in full:
            full["vertical"] = m.s2.us.gate(row["drop"], 150)
        new = m.compare_vertical(
            full, old, m1b=True, cat_clear=cat, descent_clear=descent
        )
        evidence.append(
            dict(
                source=name,
                path=path,
                kind=kind,
                old=old,
                new=new,
                shortfall_m=misses,
                failed=[k for k, g in full.items() if g["pass"] is False],
                unknown=[k for k, g in full.items() if g["pass"] is None],
            )
        )

    count = scan(visit)
    evidence.sort(key=lambda r: r["old"] == m.s2.EXCLUDED)
    out = dict(
        base=BASE,
        counts=count,
        records=evidence,
        changes=[i for i, r in enumerate(evidence) if r["old"] != r["new"]],
        claims=[],
    )
    print(count, len(evidence), Counter((r["old"], r["new"]) for r in evidence))
    safe(out)
    (D / "comparison.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    run()
