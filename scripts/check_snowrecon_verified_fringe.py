"""Offline reconciliation of the Run 122 ledger, audit and lookup packet."""

from collections import Counter
from pathlib import Path
import json
import re
import snowrecon_verified_fringe as run
from snowrecon_verified_fringe import b, inputs, ROOT, require, sh


def validate(d):
    require(d["rules"] == run.RULES, "rules")
    pins = {
        Path(p["url"]).name: p["sha256"]
        for p in b.read("scripts/snowrecon_moj2026.json")
    }
    for code, p in d["archives"].items():
        require(
            p["filename"].startswith(code)
            and p["sha256"] == pins[p["filename"]]
            and p["match"] == (p["actual"] == p["sha256"]),
            "archive",
        )
    require(
        len(d["downloaded"]) <= 6000
        and all(
            v == "404" or re.fullmatch("[0-9a-f]{64}", v)
            for v in d["manifest"].values()
        ),
        "tiles",
    )
    if d["preflight"]:
        require(set(d["towns"]) == set(run.TOWNS), "towns")
        require(
            {k: d["manifest"][k] for k in d["controls"]}
            == b.read(inputs.FEWLOT_FURANO)["controls"],
            "controls",
        )
    records = dict(d["adjacent"])
    for name, t in d["towns"].items():
        if t["status"] == "archive_unavailable":
            require(not d["archives"][run.TOWNS[name]]["match"], "archive skipped")
            continue
        require(t["cells"] == run.cells(name), "currency")
        records.update(t["records"])
        require(
            t["census"]
            == {
                str(n): dict(
                    Counter(r["gate"] for r in t["rows"] if len(r["lots"]) == n)
                )
                for n in range(1, 6)
            },
            "census",
        )
        seen = set()
        for r in t["rows"]:
            keys = tuple(r["lots"])
            require(
                1 <= len(set(keys)) == len(keys) <= 5
                and keys not in seen
                and all(not t["records"][k]["blocks"] for k in keys),
                "assembly",
            )
            seen.add(keys)
            require(
                r["review"] == [k for k in keys if t["records"][k]["review"]],
                "review trace",
            )
            require(r["status"] == run.status(r) and r["gate"] != "native", "ledger")
            if r.get("seed") or (r.get("relief") or 0) >= 140:
                require(
                    "adjacent" in r and set(r["adjacent"]) <= d["adjacent"].keys(),
                    "neighbours",
                )
        require(
            {k for k, v in t["records"].items() if not v["blocks"]}
            == {s[0] for s in seen if len(s) == 1},
            "entire eligible and review universe",
        )
    require(len({k[:16] for k in records}) == len(records), "ledger alias")
    for v in records.values():
        for kind, (a, p, width) in v["overlaps"].items():
            require(
                width >= 0
                and (kind not in v["blocks"] or width > 5)
                and (kind not in v["review"] or width <= 5),
                "width",
            )
            if kind in ("hoan", "kokuyu", "farm"):
                require(
                    kind in (v["review"] if width <= 5 else v["blocks"]),
                    "forest/farm decision",
                )
            require(a > 0 and p == 100 * a / v["area"], "sliver")
    sources, amx = run.sapporo_sources()
    require(
        [r["id"] for r in d["sapporo"]] == [r["id"] for r in sources],
        "Sapporo coverage",
    )
    for r, source in zip(d["sapporo"], sources):
        require(
            r["amx"] == source["lots"]
            and all(
                r[k] == source[k]
                for k in (
                    "point",
                    "median",
                    "p25",
                    "graded_3m",
                    "graded_5m",
                    "cat",
                    "road_m",
                    "tbar",
                    "steep",
                    "relief_1a",
                )
            ),
            "source",
        )
        if r["audit"]:
            require(
                len(r["lots"]) == len(r["amx"]) and min(r["agreement"]) >= 0.95, "match"
            )
            for k, a, v in zip(r["lots"], r["amx"], r["agreement"]):
                require(
                    run.agreement(
                        sh.geometry.shape(amx[a]), sh.geometry.shape(d["shapes"][k])
                    )
                    == v,
                    "IoU",
                )
    rows = run.eligible(d)
    require(
        [r["id"] for r in rows] == d["sites"] and len(rows) == len(set(d["sites"])),
        "sites",
    )
    for r in rows:
        n = len(r["lots"])
        require(
            1 <= n <= 5
            and n == len(r["details"]) == len(r["archives"]) == len(r["refs"])
            and r["audit"],
            "audit",
        )
        require(r["cat"] and r["road_m"] <= 1000 and r["floor"] == "pass", "access")
        mode, miss = run.vertical(r)
        require(
            mode
            and miss
            == (
                {k: v for k, v in r["miss"].items() if k != "mode"}
                if r.get("miss")
                else None
            )
            and (not miss or float(miss["shortfall_m"]) <= run.hb.MARGIN),
            "vertical",
        )
        require(
            ("discretion" in r["needs"]) == bool(miss)
            and ("return_graded" in r["needs"]) == (mode == "graded")
            and ("tbar_flag" in r["needs"]) != r["tbar"]
            and "moj2026_audit" not in r["needs"],
            "switches",
        )
        if r["steep"] >= inputs.STEEP_LIMIT:
            require(r["avoidance"]["verdict"] == "steep_warning", "steep")
        require(
            set(r["adjacent"]) <= d["adjacent"].keys()
            and not set(r["lots"]).intersection(r["adjacent"]),
            "neighbours",
        )
        for k, p, h, v in zip(r["lots"], r["refs"], r["archives"], r["details"]):
            require(
                set(p) == {"所在", "地番"}
                and all(p.values())
                and not v["review"]
                and not v["blocks"]
                and not {"hoan", "kokuyu"}.intersection(v["overlaps"]),
                "lookup",
            )
            require(
                any(a["match"] and a["sha256"] == h for a in d["archives"].values())
                and run.c.digest(sh.geometry.shape(d["shapes"][k])) == k,
                "lot",
            )
    require(
        run.packet(d) == (ROOT / inputs.VERIFIED_FRINGE_PACKET).read_text(), "packet"
    )
    require(
        run.ledger(d) == (ROOT / inputs.VERIFIED_FRINGE_LEDGER).read_text(),
        "ledger CSV",
    )
    print(
        sum(len(t.get("rows", [])) for t in d["towns"].values()),
        "sets,",
        len(rows),
        "audited configurations,",
        sum(len(r["lots"]) for r in rows),
        "lookup rows",
    )


if __name__ == "__main__":
    validate(json.loads((ROOT / inputs.VERIFIED_FRINGE).read_bytes()))
