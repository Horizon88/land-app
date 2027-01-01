"""Apply #668 to the per-source measurements from #675. A historical trim stays survey only."""

import snowrecon_field102 as shared
from pathlib import Path
import json

D = Path("data/ut108")


def read(name):
    return json.loads((D.parent / "id105" / (name + ".json")).read_text())


def audit():
    old = read("diff")
    groups = read("blocks")
    table = old["lots"]
    rows = [(a["parts"], a["new"]) for a in old["layouts"]] + [
        (old["pair"]["parts"], "unchanged pair")
    ]
    for c, b in groups.items():

        def key(i):
            return "ID|" + c + "|" + str(i)

        table.update({key(i): r for i, r in b["lots"].items()})
        rows.extend(([key(i) for i in a["parts"]], a["status"]) for a in b["layouts"])
    sources = {}
    for k, lot in table.items():
        sources[k] = {}
        for name, s in lot["sources"].items():
            v = {f: s[f] for f in ("depth_m", "width_m")}
            allowed = shared.a.m.permitted({name: v})
            sources[k][name] = dict(**v, previous_trim=s["trim"], trim=not allowed)
    result = []
    for parts, reason in rows:
        cuts = [s for k in parts for s in sources[k].values()]
        earlier = any(s["previous_trim"] for s in cuts)
        now = any(s["trim"] for s in cuts)
        result.append(
            dict(
                parts=parts,
                old=reason,
                change=(
                    "now_trimmed (survey-only)" if now and not earlier else "retained"
                ),
                survey_only=now,
            )
        )
    assert all(r["change"] == "retained" for r in result)
    result.sort(
        key=lambda a: (
            a["old"].startswith("not a lead"),
            a["parts"][0].startswith("ID|Clearwater|"),
        )
    )
    return dict(pin="cba2544ee", sources=sources, layouts=result)


if __name__ == "__main__":
    (D / "width.json").write_text(json.dumps(audit(), separators=(",", ":")) + "\n")
