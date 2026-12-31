"""Freeze exclusions before constructing the terrain survey."""

import hashlib
import json
from pathlib import Path
import re
import snowrecon_inputs as inp

PATH = Path("scripts/snowrecon_hok_b71_exclusions.json")
HEAD = "7c7168375036c8775a3f028f8ac711ac896d8a0c"


def read(p):
    return json.loads(Path(p).read_bytes())


def exclusions():
    d = read(inp.R145_CENSUS)
    reasons = {}

    def add(label, values):
        for key in values:
            assert re.fullmatch("[0-9a-f]{64}", key)
            reasons.setdefault(key, set()).add(label)

    for key, row in d["lots"].items():
        if row["stop"] is None:
            add("145 strict/wide graph", [key])
        elif row["stop"] in ("claimed", "道有林 unresolved (municipal hold)"):
            add(row["stop"], [key])
    towns = {"小樽市", "伊達市", "壮瞥町", "仁木町", "赤井川村", "美瑛町", "共和町"}
    rows = read(inp.CRB_STATION)["rows"]
    for row in rows:
        if row["town"] in towns:
            add("station family " + row["town"], row["lots"])
    for row in read(inp.TBAR_ROAD)["variants"]:
        if rows[int(row["seed"])]["town"] in towns:
            add("lift variant", row["added"])
    for row in read(inp.SNOW_R141)["neighbours"]["trials"]:
        add("141 neighbour", row["lots"])
    add("142 swaps", read(inp.OTARU_R142)["parcels"])
    add("143 backup", read(inp.OTARU_R143)["backup"]["lots"])
    for code, region in read(inp.R144)["regions"].items():
        add("144 " + code, region["parcels"])
    return {key: sorted(v) for key, v in sorted(reasons.items())}


def verify146(path):
    src = read(path)
    d = read(inp.R145_CENSUS)
    ids = sorted(k for k, v in d["lots"].items() if v["stop"] is None)
    assert len(ids) == len(src["nativeBounds"]) == 7118
    assert all(0 <= i < len(ids) for row in src["ledger"] for i in row[0])
    return dict(
        head=HEAD,
        sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        ledger=len(src["ledger"]),
        graph_sha256=hashlib.sha256("".join(ids).encode()).hexdigest(),
    )


if __name__ == "__main__":
    import sys

    data = dict(run146=verify146(sys.argv[1]), lots=exclusions())
    PATH.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    print(len(data["lots"]), data["run146"])
