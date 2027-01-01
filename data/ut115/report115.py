"""Publish stop diagnostics without awarding any new terrain decisions."""

from check115 import *
from report114 import eligibility, connected
import report114


def control():
    refs = get("control")
    if "match" in refs["excluded"] or any(
        r["outcomes"].get("match") for r in get("runs").values()
    ):
        return "not a lead: resort or club land"
    return "rule10_unresolved"


def publish():
    rows = get("layouts")
    cards = []
    lines = [
        "# Weber · native stop searches",
        "",
        "[Method and checks](README.md) · [Full stop evidence](layouts.json) · [Native hashes](native.json) · [Edges](edges.json) · [Elevation ranges](heights.json)",
        "",
        "|Additions to 230070012 + 230070013|Floor m|n|r²|Start m|Return m|Road m|Reason|",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    classes = get("classes")
    for row in rows:
        group = row["lots"]
        label = " + ".join(group[2:]) or "Original pair"
        if "reason" in row:
            lines.append(f"|{label}|—|—|—|—|—|—|{row['reason']}|")
            continue
        fit = row["fit"]
        stop = row["stops"]["supported"] or row["stops"]["inside"]
        margin = stop["start_m"] - fit["floor_m"]
        assert fit["n"] >= 6 and fit["r2"] >= 0.4 and connected(group, get("edges"))
        if margin < 0:
            reason = f"start {-margin} m below floor · inadmissible"
        elif row["stops"]["supported"]:
            reason = "return and road thresholds met · terrain only"
        else:
            reason = "no improvement on original pair"
        delta = stop["short_m"]
        difference = f"{abs(delta)} m " + ("short" if delta > 0 else "above target")
        if group == pair:
            old = next(iter(read("data/ut114/230070012-stops.json").values()))
            assert (
                old["prior_days"] >= 3
                and min(old["prior"]["vertical_m"], old["prior"]["relief_m"]) >= 150
                and old["prior_cat"]
                and old["prior_return"]
            )
            assert (
                eligibility(margin, {"return": stop["short_m"]}, "unresolved", True)
                == "M1 review only"
            )
            reason = f"discretion review · {stop['short_m']:.2f} m short"
        flags = {
            i: dict(
                built=any(r["built"] for r in classes[i]),
                high=any(r["high"] is True for r in classes[i]),
            )
            for i in group
        }
        state = control()
        if state.startswith("not a lead"):
            reason = state + " · confirmed operating parcel tuple"
        cards.append(
            dict(
                lots=group,
                fit=fit,
                stop=stop,
                margin_m=margin,
                reason=reason,
                rule10=state,
                difference=difference,
                travel=get("travel")["+".join(group)],
                chosen=group == get("gates")["lots"],
                flags=flags,
                endpoints=row["stops"]["endpoints"],
            )
        )
        lines.append(
            f"|{label}|{fit['floor_m']}|{fit['n']}|{fit['r2']}|{stop['start_m']}|{stop['return_m']}|{stop['road_m']}|{reason} · {difference}|"
        )
    cards.sort(
        key=lambda row: (row["rule10"].startswith("not a lead"), not row["chosen"])
    )
    return cards, "\n".join(lines) + "\n"


if __name__ == "__main__":
    cards, table = publish()
    save("cards", cards)
    (D / "ledger.md").write_text(table)
    if "finish" in sys.argv:
        from summary76 import meter

        assert meter(W)["acquired_bytes"] <= 2**29
        assert (W / "ut115-scratch").is_file()
        (W / "ut115-scratch").rename(W / "ut114-scratch")
        with patch.object(report114, "D", D):
            report114.finish()
