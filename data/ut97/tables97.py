"""Reconstruct window and scope tables from the public ledger."""

import json
from pathlib import Path
from itertools import combinations

D = Path(__file__).parent


def tables(d):
    lines = [
        "# Nevada · missing geometry in m²",
        "",
        "Window indices follow #627. Windows overlap. Do not sum areas. S2 is the preliminary path count requiring new geometry, split by parcel evidence. All S3 counts are zero. Residual areas have no verified parcel identity.",
        "",
        "Window | Range | County and original gap | Added | Remaining | S2 identified | S2 exclusion only",
        "---|---|---|---:|---:|---:|---:",
    ]
    for q in d["nv"]["windows"]:
        gaps = ", ".join(f"{c} {a}" for c, a in q["missing_by_county_m2"].items() if a)
        lines.append(
            f"{q['index']} | {q['range']} | {gaps} | {q['added_m2']} | {q['remaining_m2']} | {q['identified']['s2']} | {q['private_by_exclusion']['s2']}"
        )
    yield "windows.md", "\n".join(lines) + "\n"
    lots = {
        k.split("|")[-1]: {v["parcel"] for v in a["neighbours"] if v["connected"]}
        for k, a in d["lots"].items()
    }
    lines = [
        "# Other connected combinations",
        "",
        "These omit CD-729, so they cannot extend that layout. All nine singles have separate measurements. No verdict on these combinations.",
        "",
    ]
    for n in (2, 3):
        for group in combinations(sorted(lots), n):
            if "CD-729" not in group and all(
                lots[k].intersection(group) for k in group
            ):
                lines.append("- " + " + ".join(group))
    yield "scope.md", "\n".join(lines) + "\n"


if __name__ == "__main__":
    for name, body in tables(json.loads((D / "review.json").read_text())):
        (D / name).write_text(body)
