"""Offline replay of the pinned Furano sweep and operating checks."""

import numpy as np
import snowrecon_furano_followup as f
from snowrecon_furano_followup import inputs, require


def check(d):
    require(
        d["source"] == f.COMMIT and d["pins"] == f.PINS and d["tbar"] == f.limits(), "source or limits"
    )
    require(d["lane"] == "pending_moj" and d["clearance_m"] == inputs.MIN_VIEW_CLEARANCE_M, "status")
    require((d["exclusion"], d["exclusion_sha256"]) == (f.EXCLUSION, f.EXCLUSION_HASH), "Run 117")
    survey = d["sweep"]
    require(
        survey == f.sweep(survey) and survey["counts"] == {"美瑛町": 759, "上富良野町": 466}, "sweep"
    )
    rows = {r["fingerprint"]: r for r in survey["rows"]}
    require(
        len(rows) == 1225
        and all(r["lane"] == "pending_moj" and r["lot_count"] == len(r["lots"]) for r in rows.values()),
        "measurements",
    )
    require(
        len(d["controls"]) == 3 and len(d["native"]) <= 797 and len(d["reused"]) == 1155, "native cap"
    )
    require(
        d["amx_bytes"] <= 80_000_000 and d["peak_bytes"] <= f.LIMIT and not d["persistent_bytes"], "disk"
    )
    require(0 < len(d["dsm"]) <= 4 and all(f.book.PIN[k] == v for k, v in d["dsm"].items()), "DSM")
    cards = d["cards"]
    require([r["lot_count"] for r in cards] == sorted(r["lot_count"] for r in cards), "lot order")
    seeds = {r["hash"]: r for r in cards if "parent" not in r}
    require(len(seeds) == 5 and len({r["hash"] for r in cards}) == len(cards), "identity")
    # The pinned exploration keeps one best improvement per parent.
    for parent in seeds.values():
        wins = [
            t
            for t in parent["trials"]
            if t.get("gate") == "pending_moj" and f.prior.improves(parent, t["needs"])
        ]
        kept = [r for r in cards if r.get("parent") == parent["hash"]]
        require(len(kept) == int(bool(wins)), "missing or duplicate expansion")
        if wins:
            require(
                (kept[0]["lot_count"] - parent["lot_count"], len(kept[0]["needs"]), kept[0]["ha"])
                == min((len(t["added"]), len(t["needs"]), t["ha"]) for t in wins),
                "growth order",
            )
    for r in cards:
        require(
            r["hash"] == r["fingerprint"][:16]
            and r["lane"] == "pending_moj"
            and "moj2026_audit" in r["needs"],
            "identity",
        )
        require(len(r["lots"]) == len(r["base"]) == r["lot_count"] <= 5, "growth cap")
        members = [f.sh.geometry.shape(g) for g in r["base"]]
        require(
            f.c.digest(f.geometry(members)) == r["fingerprint"]
            and [f.c.digest(g) for g in members] == r["lots"],
            "outline",
        )
        require(
            all(r[k] for k in ("land_clear", "forest_clear", "ski_clear"))
            and r["floor"] == "pass"
            and "mesh_src=G02-22" in r["needs"],
            "screen",
        )
        require(r["town"] == f.TOWN and r["road_m"] <= 1000 and r["steep"] < inputs.STEEP_LIMIT, "gate")
        require(
            bool(r["lift"]["reason"]) != r["tbar"] and r["tbar"] == ("tbar_flag" not in r["needs"]),
            "lift",
        )
        require(
            f.classify(r, "graded" if "return_graded" in r["needs"] else "natural")["status"]
            == "terrain_met",
            "return",
        )
        if "parent" in r:
            parent = seeds[r["parent"]]
            require(
                f.prior.improves(parent, r["needs"])
                and r["tbar"]
                and any(
                    set(parent["lots"] + t["added"]) == set(r["lots"]) and t.get("needs") == r["needs"]
                    for t in parent["trials"]
                ),
                "variant",
            )
        else:
            seed = rows[r["fingerprint"]]
            require(
                all(seed[k] == r[k] for k in ("median", "p25", "relief_1a", "lots", "tbar", "road_m")),
                "seed",
            )
            require(
                len(r["trials"]) <= 20
                and all(
                    1 <= len(t["added"]) <= 2
                    and r["lot_count"] + len(t["added"]) <= 5
                    and t["ha"] <= 1.5 * r["ha"]
                    for t in r["trials"]
                ),
                "trial",
            )
        p = r["pitch"]
        require(
            abs(p["replayed_single_3m"] - p["m0_m"]) <= 0.5
            and p["natural"]
            and ("return_graded" not in r["needs"] or p["graded"]),
            "patch",
        )
        for name in ("natural", "graded"):
            if p[name]:
                strips = [v["properties"] for v in r["features"] if v["properties"].get("route") == name]
                require(
                    abs(sum(s["length"] for s in strips) - p[name]["length"]) < 0.02
                    and abs(sum(p[name]["percent"]) - 100) < 0.05,
                    "strip",
                )
        cat = r["cat"]
        trace = [
            v["properties"]["degrees"] for v in r["features"] if v["properties"].get("kind") == "trace"
        ]
        require(trace == cat["grades"] and cat["basis"] == "DEM1A", "cat trace")
        require(r["rays"]["furano"]["bare_m"] is not None, "Furano ground")
        require(
            all(
                v["dsm"]["clear"] == (v["dsm"]["margin"] >= d["clearance_m"]) for v in r["rays"].values()
            ),
            "DSM clearance",
        )
        table = f.ops.grade_table(np.cumsum([0] + cat["steps"]), cat["heights"])
        for k in ("km", "grades", "max_deg", "share_le25"):
            require(np.allclose(table[k], cat[k]), "cat " + k)
        require(
            np.isclose(table["steepest_30"]["degrees"], cat["steepest_30"]["degrees"])
            and table["review"] == (cat["verdict"] == "route review needed"),
            "route review",
        )
        require(
            r["access"]["winter"] == f.book.winter(r["access"]["osm"])
            and {"T0", "T1"} <= r["capacity"].keys(),
            "operations",
        )
        require(
            set(r["rays"])
            == set(d["targets"])
            == {"asahidake", "tokachidake", "niseko", "rusutsu", "furano"}
            and all(ray["dsm"]["clear"] == ("block" not in ray["dsm"]) for ray in r["rays"].values()),
            "view",
        )
    require((inputs.ROOT / inputs.FURANO_FOLLOWUP_PACKET).read_text() == f.packet(d), "packet")
    print(
        "Furano",
        survey["counts"],
        "frontier",
        len(survey["frontier"]),
        "pending",
        len(cards),
        "trials",
        sum(len(r["trials"]) for r in cards),
    )


if __name__ == "__main__":
    check(inputs.cached_payload(inputs.FURANO_FOLLOWUP))
