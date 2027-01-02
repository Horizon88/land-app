"""Keep M1 terrain review separate from eligibility for publication."""

from lane125 import *
import snowrecon_search_gate2 as gate
from fit124 import fit


def assess(inputs, own, checks, start, verified, land, native_ok, clear):
    tier = gate.decision(
        inputs,
        own,
        native_verified=native_ok,
        lots=checks,
        cat_clear=clear["cat"],
        descent_clear=clear["return"],
        land=land,
        discretion_with_steep_review=True,
    )
    gates = gate.us.evaluate(inputs)["gates"]
    reason = None
    if land == gate.EXCLUDED:
        reason = "rule10_match"
    elif not verified:
        reason = "ownership_unverified"
    elif not native_ok:
        reason = "missing native coverage"
    elif gate.floor_status(own) != "qualified":
        reason = gate.floor_status(own)
    elif start < own["floor_m"]:
        reason = f"start {start} below floor {own['floor_m']}"
    elif tier not in ("discretion", "discretion_with_steep_review"):
        reason = {i: r for i, r in gates.items() if not r["pass"]} or tier
    return dict(
        evaluator=tier,
        gates=gates,
        label=None if reason else tier,
        reason=reason,
        land=land,
        lead=False,
    )


def run_all():
    results = {**prior("results"), **load("results")}
    checks = prior("cuts")
    records = load("comparison")
    evaluated = {}
    for v in prior("layouts"):
        k = v["key"]
        rec = results[k]
        if rec["grid"]["missing"]:
            evaluated[k] = dict(
                label=None,
                reason="missing_cells",
                count=rec["grid"]["missing"],
                lead=False,
            )
            continue
        a = load("inputs")[k]
        stop = rec["endpoints"]["longest"]
        assert (
            a["days"] == rec["days"]
            and a["inputs"]["return_15_25_m"] == stop["return_m"]
        )
        assert a["inputs"]["road_m"] == stop["road_m"]
        roledata = load("roles")[k]
        cat = f.transform(f.grid.xy, f.sh.LineString(a["cat"]))
        members = v["lots"]
        lengths = {
            i: cat.intersection(f.sh.geometry.shape(checks[i]["geometry"])).length
            for i in members
        }
        keep = [
            i
            for i in members
            if lengths[i] > 0 or roledata["roles"].get(i) != "centroid_only"
        ]
        own = fit(
            f.sh.union_all([f.sh.geometry.shape(checks[i]["geometry"]) for i in keep])
        )
        assert own["floor_m"] == v["fit"]["floor_m"]
        verified = records["same_full_tuple"] and all(
            prior("postal")[i] for i in members
        )
        match = (
            records["entity_match"]
            or records["mail_match"]
            or any(records["lots"][i]["overlap_m2"] > 0 for i in members)
        )
        land = gate.EXCLUDED if match else "unresolved"
        row = assess(
            a["inputs"],
            own,
            [checks[i]["checks"] for i in members],
            stop["start_m"],
            verified,
            land,
            not rec["grid"]["missing"],
            rec["clear"],
        )
        row.update(
            lots=members,
            fit=own,
            credited=keep,
            cat_m=lengths,
            verified=verified,
            days=rec["days"],
            steep_pct=rec["steep_pct"],
            longest_m=rec["longest_m"],
            exposure=rec["exposure"]["avalanche_exposure"],
            clear=rec["clear"],
            start_m=stop["start_m"],
            margin_m=stop["start_m"] - own["floor_m"],
            road_m=stop["road_m"],
            outside_m=stop["outside_m"],
            return_m=stop["return_m"],
            short_m=stop["short_m"],
            travel=load("travel")[k],
        )
        evaluated[k] = row
        print(k, row["label"], keep, flush=True)
    m.save(
        "evaluation",
        dict(
            sorted(
                evaluated.items(), key=lambda item: item[1].get("land") == gate.EXCLUDED
            )
        ),
    )


if __name__ == "__main__":
    with live():
        run_all()
