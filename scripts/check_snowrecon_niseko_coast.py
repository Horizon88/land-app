"""Offline reconciliation of the coast census, parcel evidence and access table."""

from collections import Counter
import snowrecon_access as access
import snowrecon_niseko_coast as run
from snowrecon_niseko_coast import b, inputs, ROOT, require, sh


def validate(d):
    src = b.read(inputs.RING115)
    require(
        d["pins"] == run.PINS
        and all(run.view.digest(ROOT / k) == v for k, v in run.PINS.items()),
        "source drift",
    )
    require(
        len(d["controls"]) == 3
        and all(d["manifest"][k] == src["manifest"][k] for k in d["controls"]),
        "controls",
    )
    require(d["amx_bytes"] <= run.CAP and len(d["downloaded"]) <= 5000, "limits")
    require(all(src["amx"][k] == v for k, v in d["amx"].items()), "range pins")
    require(d["ranges"]["0:127"] == src["ranges"]["0:127"], "AMX header")
    require(
        not d["excluded"]
        and not any(
            x["town"] in run.COAST for x in b.read(inputs.SAPPORO_VERIFIED)["stops"]
        ),
        "Run 124 overlap",
    )
    for name, t in d["towns"].items():
        orig = [r for r in src["rows"] if r["town"] == name]
        require(len(t["rows"]) == len(orig) + t["growth"], "coast census")
        if not orig:
            rec = t["records"]
            screen = t["area_screen"]
            require(
                len(rec) == t["whole"]
                and sum(v["original_eligible"] for v in rec.values()) == t["eligible"],
                "whole lots",
            )
            require(
                Counter(
                    "+".join(sorted(r["reasons"]))
                    for r in rec.values()
                    if not r["original_eligible"]
                )
                == screen["reasons"],
                "reason census",
            )
            for mode in ("original", "with_reviews"):
                for n in range(1, 6):
                    m = screen[mode][str(n)]["maximum"]
                    require(
                        len(m["lots"]) == n
                        and set(m["lots"]) <= rec.keys()
                        and 30000 - m["area_m2"] == m["shortfall_m2"] > 0,
                        "area maximum",
                    )
        for old, r in zip(orig, t["rows"]):
            require(
                all(r.get(k) == v for k, v in old.items() if k != "gate"),
                "source values",
            )
            require(r.get("prior_gate", r["gate"]) == old["gate"], "gate history")
            if old["gate"] == "geometry":
                require(
                    0 < r["seam"][2] <= 5 and r["status"] == "sliver_review",
                    "seam review",
                )
            if "median" in r:
                require(r["terrain"] == run.assess(r), "vertical review")
            require(r["basis"] == "pending_moj" and "refs" not in r, "AMX identity")
    for name, t in run.groups(d):
        require(len(t["closest"]) == min(5, len(t["rows"])), "closest")
        for r in t["rows"]:
            require(1 <= len(set(r["lots"])) == len(r["lots"]) <= 5, "lot count")
            require(
                r["edge"] == [k for k in r["lots"] if t["records"][k]["edge"]], "edge"
            )
            for k in r.get("missing", []):
                require(d["manifest"].get(k) in (None, 404, "404"), "tile")
            if r.get("audit"):
                require(
                    d["archives"][run.TOWNS[name]]["match"]
                    and len(r["refs"]) == len(r["lots"]),
                    "audit",
                )
                if r["gate"] == "eligible":
                    require(
                        not any(
                            set(t["records"][k]["overlaps"]) & {"kokuyu", "hoan"}
                            for k in r["lots"]
                        ),
                        "forest",
                    )
    if d["phase_b"]:
        require(d["ckan"]["status"] == 200, "CKAN")
        for name in d["phase_b"]:
            p = d["archives"][run.COAST[name]]
            require(p["match"] and p["actual"] == p["sha256"], "archive pin")
    else:
        require(
            not (ROOT / "data/snowrecon_niseko_coast.csv").exists(), "premature packet"
        )
    for _, t, r in run.cards(d):
        geom = sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in r["lots"]])
        require(run.c.digest(geom)[:12] == r["id"], "geometry")
        check_access(d["access"], r["id"], geom, d["travel"][r["id"]])
    for suffix, txt in run.files(d):
        require(
            (ROOT / "data" / (run.PREFIX + suffix + ".csv")).read_text() == txt,
            "ledger drift",
        )
    print(
        "Run 127",
        d["phase"],
        len(d["sites"]),
        "finds",
        len(d["travel"]),
        "evidence cards",
    )
    for n, t in run.groups(d):
        print(n, len(t["rows"]), dict(Counter(r["gate"] for r in t["rows"])))


def check_access(table, key, geom, travel=None):
    origin = access.origin(sh.geometry.mapping(geom))
    row = table["plots"][key]
    for label, i in zip(
        ("strip", "public", "airline", "major", "centre", "50k", "100k"),
        (0, 1, 3, 5, 6, 9, 10),
    ):
        dest = table["points"][row[i * 2]]
        km = access.distance(origin, dest[-2:])
        require(abs(km - row[i * 2 + 1] / 10) < 0.051, "distance")
        if travel is not None:
            require(travel[label] == [dest[1 if i < 6 else 0], km], "card distance")


if __name__ == "__main__":
    validate(b.read(inputs.NISEKO_COAST))
