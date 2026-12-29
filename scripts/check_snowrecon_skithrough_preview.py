"""Offline reconciliation of the Run 111 protected-lot survey."""

import re
from collections import Counter
import snowrecon_skithrough_preview as run
from snowrecon_skithrough_preview import inputs, require, prev, c, sh
from check_snowrecon_cache_complete import view_check


def check_site(site, source, town, targets, used):
    parcels = site["map"]["parcels"]
    require(
        site["audit"]["status"] in inputs.PASSING
        and not site["audit"]["errors"]
        and not site["audit"]["fixes"]
        and site["audit"]["sha256"] == town["sha256"],
        "archive",
    )
    require(
        all(p["地番"] and p["所在"] and p["role"] in ("base", "skithrough") for p in parcels), "role"
    )
    shapes = [sh.geometry.shape(p["geometry"]) for p in parcels]
    keys = {c.digest(g) for g in shapes}
    require(
        len(keys) == len(parcels) == site["audit"]["parcels"] and not keys.intersection(used),
        "duplicate",
    )
    used.update(keys)
    require(
        [run.fringe.resume.preview.audit.digest(g) for g in shapes] == site["audit"]["hashes"],
        "lot digest",
    )
    require(c.digest(sh.union_all(shapes)) == site["fingerprint"], "assembly")
    base = [g for p, g in zip(parcels, shapes) if p["role"] == "base"]
    upper = [g for p, g in zip(parcels, shapes) if p["role"] == "skithrough"]
    require(
        {c.digest(g) for g in base} <= set(source["lots"])
        and sh.union_all(base).equals(sh.geometry.shape(site["map"]["base"])),
        "clear base",
    )
    require(("allow_skithrough" in site["needs"]) == bool(upper), "decision")
    require(
        site["snow"]["G02-22"]["verdict"] == "pass"
        and site["road_m"] <= 1000
        and site["cat_max_deg"] <= 25
        and site["steep"] < 100,
        "gates",
    )
    require(town["registry"] == (site["lane"] == "verify-doyu"), "lane")
    view_check(site["base_view"], targets)
    if upper:
        view_check(site["ski_view"], targets)
        require(
            len(upper) <= 10
            and 0 < site["ski_ha"] <= source["ha"] * 3
            and sh.union_all(upper).equals(sh.geometry.shape(site["map"]["ski"])),
            "ski area",
        )


def validate(data):
    report, rows, held = run.scope()
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    require(data["exclusions"] == run.EXCLUSIONS, "exclusion sources")
    cap = data["cap"]
    pins = data["manifest"]
    require(
        cap in (1500, 4000)
        and 3 <= len(pins) <= cap
        and 0 <= data["slots"] <= run.SLOTS
        and 0 < data["peak_bytes"] <= prev.LIMIT,
        "budget",
    )
    require(
        data["held"] == held
        and len(data["rows"]) == 54
        and {r["fingerprint"] for r in data["rows"]} == rows.keys(),
        "scope",
    )
    controls = prev.controls(run.queue(rows, cap), rows)
    require(
        data["preflight"] == controls and all(pins[k]["status"] == 200 for k in controls), "preflight"
    )
    charged = set(controls)
    if cap == 4000:
        for item in run.queue(rows, cap):
            charged.update(rows[item["code"]]["missing"])
    for extra in data["requests"]:
        require(extra == sorted(set(extra)), "request order")
        if len(charged.union(extra)) <= cap:
            charged.update(extra)
    require(
        charged == pins.keys() and not charged.intersection(run.known_tiles(prior, report)),
        "tile charges",
    )
    require(data["cache_bytes"] == sum(v["bytes"] for v in pins.values()), "cache bytes")
    for k, h in data["coarse"].items():
        require(
            re.fullmatch(r"1[45]-\d+-\d+\.png", k)
            and (h == "missing" or re.fullmatch("[a-f0-9]{64}", h)),
            "terrain pin",
        )
    for k, v in pins.items():
        require(
            re.fullmatch(r"17/\d+/\d+", k)
            and (
                v == dict(status=404, sha256=None, bytes=0)
                or (v["status"] == 200 and re.fullmatch("[a-f0-9]{64}", v["sha256"]) and v["bytes"] > 0)
            ),
            "tile pin",
        )
    truth = run.known_tiles(prior, report).keys() | {k for k, t in pins.items() if t["status"] == 200}
    targets = set(prior["targets"])
    priorities = []
    booked = set()
    for i, r in enumerate(data["rows"], 1):
        parent = rows[r["fingerprint"]]
        require(
            r["priority"] == i
            and r["town"] == parent["town"]
            and r["order"] == parent["order"]
            and len(r["trials"]) <= 20,
            "identity",
        )
        priorities.append(run.priority(dict(parent, view=r.get("base_view"))))
        if parent["missing"]:
            require(
                r["group"] == "B" and r["missing"] == [k for k in parent["keys"] if k not in truth],
                "B coverage",
            )
            if r["gate"] != "dem1a_pending":
                require(r.get("outside_study", []) == r["missing"], "unresolved study keys")
        else:
            require(
                r["group"] == "A"
                and r["measurement"] == parent["measurement"]
                and r["base_view"] == parent["view"],
                "A replay",
            )
        if "base_view" in r:
            view_check(r["base_view"], targets)
        trials = r["trials"]
        if not trials:
            if r["gate"] == "no_eligible_skithrough":
                require(not r["eligible"] and r["measurement"]["gate"] == "return", "empty")
            elif r["gate"] == "dem1a_pending":
                require(r.get("missing") or r.get("extra_missing"), "missing footprint")
            else:
                m = r["measurement"]
                require(
                    r["group"] == "B" and r["gate"] == (m["trims"][-1] if m["trims"] else m)["gate"],
                    "window gate",
                )
            continue
        require(r["eligible"] and len({t["fingerprint"] for t in trials}) == len(trials), "trials")
        for t in trials:
            if "ski_view" in t:
                view_check(t["ski_view"], targets)
            require(bool(t.get("diagnostic")) == (t["gate"] == "geometry"), "geometry veto")
            if "median" in t:
                require(
                    t["coverage_ratio"] == 1
                    and 0 <= t["p25"] <= t["median"]
                    and re.fullmatch("[a-f0-9]{64}", t["dem1a_sha256"]),
                    "MSR evidence",
                )
            require(
                1 <= len(t["ski_lots"]) <= 10
                and not set(t["ski_lots"]).intersection(parent["lots"])
                and 0 < t["ski_ha"] <= 3 * r["base_ha"] + 1e-6,
                "roles",
            )
            if t["gate"] == "dem1a_pending":
                require(t["missing"] or t["reason"] == "slots", "pending")
            else:
                require(1 <= t["slot"] <= data["slots"] and t["slot"] not in booked, "slot")
                booked.add(t["slot"])
        best = next(t for t in trials if t["fingerprint"] == r["best"])
        require(best["gate"] == r["gate"], "stop")
        if best.get("median") is not None:
            require("ski_view" in best and best.get("return_patch"), "comparison evidence")
        if r["gate"] != "find":
            require(
                best
                == (run.best_trial([t for t in trials if t["gate"] != "dem1a_pending"]) or trials[0]),
                "best return",
            )
    require(priorities == sorted(priorities), "order")
    require(data["sites"] == sorted(data["sites"], key=run.rank), "rank")
    winners = [r["fingerprint"] for r in data["rows"] if r["gate"] in ("find", "discretion")]
    require(sorted(winners) == sorted(s["parent"] for s in data["sites"]), "finds")
    used = set()
    for s in data["sites"]:
        check_site(s, rows[s["parent"]], prior["towns"][s["town"]], targets, used)


def main():
    data = inputs.cached_payload(inputs.SKITHROUGH_PREVIEW)
    validate(data)
    require(
        (inputs.ROOT / inputs.SKITHROUGH_PREVIEW_PACKET).read_text() == run.packet(data["sites"]),
        "packet",
    )
    print(
        "Run 111",
        len(data["sites"]),
        "sites",
        len(data["manifest"]),
        "native keys",
        data["slots"],
        "MSR slots",
        Counter(r["gate"] for r in data["rows"]),
    )


if __name__ == "__main__":
    main()
