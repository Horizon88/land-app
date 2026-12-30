"""Offline Run 124 whole-lot, gate and census checks. No archive or tile downloads."""

import csv, math, re
from collections import Counter, defaultdict
from pathlib import Path
import shapely as sh
import snowrecon_sapporo_verified as run
from snowrecon_sapporo_verified import b, c, inputs, ROOT, require


def ledger(d):
    fields = {k: sorted(v["records"]) for k, v in d["wards"].items() if "records" in v}
    counts = Counter()
    by_key = {
        code: {tuple(x["lots"]): x for x in d["wards"][code]["sets"]} for code in fields
    }
    edges = {code: defaultdict(set) for code in fields}
    singles = defaultdict(set)
    last = None
    seen = set()
    with (ROOT / inputs.SAPPORO_VERIFIED_LEDGER).open() as f:
        rows = csv.reader(f)
        require(
            next(rows)
            == ["N03", "lot_indices_zero_based", "gate", "area_m2", "review"],
            "ledger header",
        )
        for code, text, gate, area, review in rows:
            if last != code:
                seen.clear()
                last = code
            require(text not in seen, "duplicate ledger entry")
            seen.add(text)
            ids = list(map(int, text.split("+")))
            require(
                1 <= len(ids) <= 5 and sorted(set(ids)) == ids and min(ids) >= 0,
                "lot indices",
            )
            lots = tuple(fields[code][i] for i in ids)
            if len(lots) == 1:
                singles[code].add(lots[0])
            elif len(lots) == 2:
                a, z = lots
                edges[code][a].add(z)
                edges[code][z].add(a)
            else:
                reached = {lots[0]}
                for _ in lots:
                    reached |= set(lots) & set().union(
                        *(edges[code][k] for k in reached)
                    )
                require(reached == set(lots), "disconnected group")
            records = d["wards"][code]["records"]
            require(all(not records[k]["blocks"] for k in lots), "restricted lot")
            require(
                review == str(int(any(records[k]["review"] for k in lots))), "review"
            )
            x = by_key[code].get(lots)
            if x:
                require(x["gate"] == gate and float(area) == x["area"], "set result")
            else:
                require(
                    gate == "area"
                    and float(area) < 30000
                    and float(area) == sum(records[k]["area"] for k in lots),
                    "area failure",
                )
            counts[code, str(len(ids)), gate] += 1
    require(
        counts
        == Counter(
            {
                (code, n, g): m
                for code in fields
                for n, row in d["wards"][code]["census"].items()
                for g, m in row.items()
            }
        ),
        "ledger census",
    )
    for code, graph in edges.items():
        require(
            singles[code]
            == {k for k, r in d["wards"][code]["records"].items() if not r["blocks"]},
            "single census",
        )
        # Each path contributes one wedge and each triangle contributes three.
        wedges = sum(len(ns) * (len(ns) - 1) // 2 for ns in graph.values())
        triangles = sum(len(ns & graph[k]) for ns in graph.values() for k in ns) // 6
        require(
            wedges - 2 * triangles
            == sum(m for (c, n, g), m in counts.items() if c == code and n == "3"),
            "triple census",
        )
    return sum(counts.values())


def validate(d):
    features = d["bankei"]
    require(features["sha256"] == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"], "ski source")
    access = b.read("docs/snowrecon_access.json")["plots"]
    require(all(len(access.get(k, [])) == 22 for k in d["sites"]), "Getting there")
    require(d["source"] == run.REV and d["pins"] == run.PINS, "Run 122 revision")
    require(
        len(d["downloaded"]) <= 6000
        and all(
            v == "404" or re.fullmatch("[a-f0-9]{64}", v)
            for v in d["manifest"].values()
        ),
        "DEM pins",
    )
    if d["preflight"]:
        require(
            {k: d["manifest"][k] for k in d["controls"]}
            == b.read(inputs.FEWLOT_FURANO)["controls"],
            "controls",
        )
    pins = {
        Path(p["url"]).name: p["sha256"]
        for p in b.read("scripts/snowrecon_moj2026.json")
    }
    require(
        set(d["archives"]) == {k for k, v in d["wards"].items() if v["cells"]},
        "archive scope",
    )
    for code, pin in d["archives"].items():
        require(
            pin["filename"].startswith(code)
            and pin["sha256"] == pins[pin["filename"]]
            and pin["match"] == (pin["actual"] == pin["sha256"]),
            "MOJ",
        )
    old = [r for r in b.read(inputs.RING115)["rows"] if r["gate"] == "steep"]
    require(
        [(r["town"], r["lots"], r["steep"]) for r in old]
        == [(r["town"], r["lots"], r["steep_m"]) for r in d["stops"]],
        "historical steep stops",
    )
    require(
        all(
            r["town"] == "古平町" and r["gate"] == "outside_scope_run122"
            for r in d["stops"]
        ),
        "scope changed",
    )
    require(d["targets"] == run.targets(), "summits")
    for v in d["lifts"].values():
        a = next(
            a
            for z in b.read(inputs.AUDIT)["regions"].values()
            for a in z["areas"]
            if a["base_lift"] == v["way"]
        )
        require(b.climate.mesh_code(*v["point"][::-1]) == a["base_cell"], "base lift")
    sites = []
    for code, ward in d["wards"].items():
        for v in ward.get("records", {}).values():
            for kind, (a, p, w) in v["overlaps"].items():
                require(
                    a > 0
                    and p == 100 * a / v["area"]
                    and w >= 0
                    and not (w <= 5 and kind in v["blocks"]),
                    "sliver",
                )
        eligible = {
            tuple(x["lots"]): x
            for x in ward.get("sets", [])
            if x["gate"] in {"existing", "eligible"}
        }
        rows = ward.get("sets", [])
        for x in rows:
            if x["gate"] in ("eligible", "smaller_option"):
                parent = run.smaller(x["lots"], x, eligible)
                require(
                    (parent["id"] if parent else None) == x.get("smaller"),
                    "minimal configuration",
                )
            if x["gate"] == "dem1a_pending":
                require(
                    x["missing"]
                    and all(d["manifest"].get(k, "404") == "404" for k in x["missing"]),
                    "missing tile evidence",
                )
            require(x["gate"] != "native", "unfinished")
            if x.get("seed") or x.get("mode") or (x.get("relief") or 0) >= 140:
                require(
                    set(run.adjoining(d, x)) <= d["adjacent"].keys(),
                    "adjoining",
                )
            if x["gate"] != "eligible":
                continue
            require(x["adjacent"] == run.adjoining(d, x), "map edges")
            sites.append(x)
            require(set(x["view"]["margins"]) == set(d["targets"]), "view targets")
            require(
                set(x["view"]["clear"])
                == {
                    k
                    for k, margin in x["view"]["margins"].items()
                    if margin is not None and margin >= inputs.MIN_VIEW_CLEARANCE_M
                },
                "view verdict",
            )
            require(
                x["shares"]
                == [
                    k
                    for k in d["sites"]
                    if k != x["id"]
                    and any(
                        y.get("id") == k and set(y["lots"]) & set(x["lots"])
                        for y in rows
                    )
                ],
                "alternative lots",
            )
            require(
                x["audit"]
                and d["archives"][code]["match"]
                and 1 <= len(x["lots"]) == len(x["refs"]) <= 5,
                "audit",
            )
            for k, p in zip(x["lots"], x["refs"]):
                v = ward["records"][k]
                require(
                    not v["blocks"]
                    and not v["review"]
                    and not {"kokuyu", "hoan"}.intersection(v["overlaps"]),
                    "restriction",
                )
                require(
                    set(p) == {"所在", "地番"}
                    and all(p.values())
                    and c.digest(sh.geometry.shape(d["shapes"][k])) == k,
                    "lot",
                )
            require(
                sh.geometry.shape(x["geometry"]).equals(
                    sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in x["lots"]])
                ),
                "assembly",
            )
            require(
                x["cat"]
                and x["cat_grade"] <= 25
                and x["road_m"] <= 1000
                and x["coverage_ratio"] == 1
                and x["floor"] == "pass",
                "gates",
            )
            gaps = run.bankei_distances(x["geometry"], features)
            require(gaps["line_way"] == x["bankei"]["line_way"] and all(
                math.isclose(gaps[k], x["bankei"][k], abs_tol=1e-6)
                for k in ("area_m", "line_m")
            ), "Bankei edge distances")
            review = run.mid.hb.review(
                run.mid.hb.terrain(dict(x, return_mode=x["mode"])),
                floor=x["floor"],
                other_gates=True,
            )
            require(
                not review
                or review["tier"] == "discretion"
                and review["misses"] == [x["miss"]],
                "vertical",
            )
            require(
                bool(review) == ("discretion" in x["needs"])
                and ("tbar_flag" in x["needs"]) != x["tbar"]
                and ("return_graded" in x["needs"]) == (x["mode"] == "graded"),
                "needs",
            )
            if x["steep"] >= 100:
                paths = x["avoidance"]["paths"]
                require(
                    not paths["cat"]["touches"]
                    and any(not v["touches"] for k, v in paths.items() if k != "cat"),
                    "steep",
                )
            require(
                all(
                    math.isclose(x["km"][k], v, abs_tol=1e-9)
                    for k, v in run.distances(x["point"], d["lifts"]).items()
                ),
                "distance",
            )
    require(
        d["sites"] == [x["id"] for x in sorted(sites, key=run.order)]
        and len(set(d["sites"])) == len(sites),
        "order",
    )
    require(
        run.packet(d) == (ROOT / inputs.SAPPORO_VERIFIED_PACKET).read_text(), "packet"
    )
    print(
        ledger(d),
        "sets,",
        len(sites),
        "audited configurations,",
        sum(len(x["lots"]) for x in sites),
        "lookup rows",
    )


if __name__ == "__main__":
    validate(b.read(inputs.SAPPORO_VERIFIED))
