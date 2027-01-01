"""Opt-in comparison against pinned S2. Never imported by production scoring."""

import snowrecon_search_gate2 as s2

DISCRETION = "discretion"
STEEP = "discretion_with_steep_review"


def compare_vertical(
    gates,
    old,
    *,
    m1b=False,
    cat_clear=False,
    descent_clear=False,
    discretion_with_steep_review=True
):
    """Classify one exact vertical miss. Eligibility holds have precedence."""
    if not m1b or old not in ("fail", DISCRETION, STEEP):
        return old
    misses = {k for k, v in gates.items() if v["pass"] is False}
    if not misses.intersection({"floor", "vertical"}):
        return old
    steep = "steep" in misses
    if steep:
        if not (discretion_with_steep_review and cat_clear and descent_clear):
            return "fail"
        misses.remove("steep")
    if len(misses) != 1:
        return "fail"
    key = misses.pop()
    if any(v["pass"] is not True for k, v in gates.items() if k not in (key, "steep")):
        return old
    if not (gates["floor"].get("ski_ac") or 0) > 0:
        return "fail"
    margin = gates[key]["margin"]
    if margin is None or not -s2.us.CFG["discretion_margin_m"] <= margin < 0:
        return "fail"
    return STEEP if steep else DISCRETION


def decision(row, fit, *, m1b=False, **evidence):
    """Run the unmodified S2 guards first, including floor, lidar, land and boundaries."""
    old = s2.decision(row, fit, **evidence)
    if not m1b or old not in ("fail", DISCRETION, STEEP):
        return old
    gates = s2.us.evaluate(row)["gates"]
    # The legacy evaluator can fold a second, short relief into the floor.
    # For this comparison count each independently measured miss once.
    if "drop" in row and "vertical" not in gates:
        gates["vertical"] = s2.us.gate(row["drop"], s2.us.CFG["minimum_vertical_m"])
    return compare_vertical(
        gates,
        old,
        m1b=True,
        cat_clear=evidence["cat_clear"],
        descent_clear=evidence["descent_clear"],
        discretion_with_steep_review=evidence.get("discretion_with_steep_review", True),
    )
