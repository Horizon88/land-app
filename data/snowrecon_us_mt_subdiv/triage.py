"""Pinned Washington deferrals. No service calls."""

from iron import WA, UT, pinned, hand, weber, D, t, read, iron
from pathlib import Path


def triage():
    base = "data/snowrecon_us_wa_ranks/"
    sites = pinned(WA, base + "sites.json")
    out = {}
    for k, v in pinned(WA, base + "handoff.json").items():
        site = sites[v["parent"]]
        row = site["layouts"][k]
        if row["missing"]:
            assert row["status"] == "pending_lidar"
            reason = (
                f"pending_lidar {row['missing']} of {row['required']} cells missing"
            )
        else:
            reason = f"return {row['return_m']} m, {150-row['return_m']} m short"
            for i in k.split("+"):
                depth = site["details"][i]["depth_m"]
                if depth > 0:
                    reason += f", {i} public overlap {depth} m " + (
                        "boundary review" if depth > 5 else "clipped"
                    )
        out[k] = dict(
            parent=v["parent"],
            status="rule7_deferred (not a lead: " + reason + ")",
            travel=v["getting_there_km"],
            ownership=v["ownership"],
        )
    return out


if __name__ == "__main__":
    wa = triage()
    t.save(D / "wa.json", dict(pin=WA, rows=wa))
    assert hand[weber]["same_owner"] is False
    t.save(
        D / "weber.json",
        dict(
            pin=UT,
            route=hand[weber]["terrain_only"],
            blocks=len({v["block"] for v in hand[weber]["records"].values()}),
            status="multi_owner_assemblage, not a lead as a single site",
            per_block="deferred pending UsaC v20.55 at main 6cb0c7f1",
        ),
    )
