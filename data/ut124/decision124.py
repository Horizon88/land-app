"""Reporting guard. This audit cannot award a pass or introduce a new terrain gate."""

from lane124 import *

EXCLUDED = "not a lead: resort or club land"


def hold(block, control, fit, start):
    if control == "match":
        return EXCLUDED
    if block != "same_block_verified":
        return "ownership_unverified"
    if fit["n"] < 6 or fit["floor_m"] is None or start < fit["floor_m"]:
        return "no qualifying start"
    if control != "clear":
        return "resort control unresolved"
    return "requires common evaluator"


def run():
    owner = m.load("ownership")
    mail = m.load("mail-check")
    assert (
        sum(
            x["mail"] and x["full_zip"] and x["inside_m2"] > 0
            for x in mail["comparisons"]
        )
        == 11
    )
    rule = {}
    for k, row in m.load("floors").items():
        control = "match" if mail["lot"] in k.split("+") else "unresolved"
        rule[k] = dict(
            control=control,
            label=hold(owner["layouts"][k], control, row["fit"], iron["heights"][0]),
            reason=(
                "full mailing match to 11 county records intersecting the state ski boundary, entities differ"
                if control == "match"
                else "different entity and mailing blocks, parent control unknown"
            ),
        )
    m.save(
        "originals",
        dict(sorted(rule.items(), key=lambda a: a[1]["control"] == "match")),
    )
    rows = {}
    results = m.load("results")
    for v in m.load("layouts"):
        k = v["key"]
        if not v["shortlist"]:
            rows[k] = dict(
                measured=False,
                reason="Outside the eight-layout native limit. No return measurement.",
            )
            continue
        rec = results[k]
        if rec["grid"]["missing"]:
            rows[k] = dict(
                measured=False,
                reason=str(rec["grid"]["missing"]) + " required cells missing.",
            )
            continue
        stop = rec["endpoints"]["longest"]
        guard = m.load("roles")[k]
        before = results["IR01"]["endpoints"]["longest"]["return_m"]
        assert all(
            owner["lots"][i]["block"] == owner["lots"][ids[0]]["block"]
            for i in v["lots"]
        )
        label = hold("same_block_verified", "unresolved", guard["guarded"], stop["start_m"])
        gap = 150 - stop["return_m"]
        if (
            label == "resort control unresolved"
            and 0 < gap <= 5
            and stop["road_m"] <= 1000
            and rec["days"] >= 3
            and rec["vertical_m"] >= 150
            and rec["clear"]["cat"] and rec["clear"]["return"]
        ):
            label = f"discretion · {gap:.3f} m short · Rule 10 unresolved"
        rows[k] = dict(
            measured=True,
            before_m=before,
            return_m=stop["return_m"],
            change_m=stop["return_m"] - before,
            short_m=150 - stop["return_m"],
            road_m=stop["road_m"],
            margin_m=guard["margin_m"],
            label=label,
            lead=False,
        )
    m.save("blocks", rows)


if __name__ == "__main__":
    run()
