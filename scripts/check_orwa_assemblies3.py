"""Replay the published station aggregates, extension geometry and R0 gates offline."""

import re
from datetime import date
from statistics import mean

import shapely as sh
import snowrecon_orwa_assemblies3 as scan
from check_pnw_sweep import check_geometry, numbers, require
from snowrecon_inputs import payload

# Freeze the reviewed source ledger, not the generated totals or card data.
PINS = {
    "plan": "5b824bf06289ee6f0c7f451e070e81fb2f126e7923fc24c3080e48ac30c197ff",
    "assemblies": "eebd3cc580ccc6dc1006c94266cfcbee977340ac03b6b78eb4aad756d4b26ef4",
    "sheet": "fc4be3805133840d55e3e3b5ea6b6fd56e657c5b75a0a1dad01557c3bcc00365",
    "seeds": "49892554aebaffb2eaf7feb2642dbcb7e177b87382c2a4ae742174fd91e7dfec",
}


def sheet(folder):
    doc = payload(
        str(scan.SHEET), scan.read(folder.parent / "east-or/evidence_sheet.json")
    )
    require(
        scan.digest(doc) == PINS["sheet"] and doc["diagnostic"] is True, "snow sheet"
    )
    fits = scan.read(scan.p.OUT / "fits.json")["rows"]
    for row in doc["areas"]:
        fit = fits[scan.AREAS[row["area"]]]
        require(
            row["diagnostic"] and all(row[k] == v for k, v in fit.items()), "R0 cell"
        )
        for site in row["stations"]:
            seasons = site["seasons"]
            for s in seasons:
                y = s["year"]
                days = (date(y, 7, 1) - date(y - 1, 7, 1)).days
                require(
                    s["expected"] == days
                    and 0 <= s["snow_days"] <= s["observed"] <= days,
                    "calendar",
                )
            years = [s["year"] for s in seasons if s["observed"] == s["expected"]][
                -scan.us.sl.SEASONS :
            ]
            require(
                years == site["years"] and len(years) == scan.us.sl.SEASONS,
                "complete seasons",
            )
            require(
                site["snow_days"]
                == mean(s["snow_days"] for s in seasons if s["year"] in years),
                "SNWD",
            )
        replay = scan.us.fitted(row["stations"])
        require(
            all(replay[k] == row[k] for k in ("n", "floor_m", "r2", "se_m"))
            and bool(row["failed"]) == (row["floor_m"] is None),
            "fit",
        )


def check(folder, metrics):
    require(
        {p.name for p in folder.iterdir()}
        == {
            "README.md",
            "plan.json",
            "assemblies.json",
            "report.json",
            "seeds.json",
            "index.json",
        },
        "packet",
    )
    for path in [*folder.iterdir(), folder.parent / "east-or/evidence_sheet.json"]:
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                path.read_text(),
            ),
            "field",
        )
    sheet(folder)
    seeds = scan.read(folder / "seeds.json")
    require(
        seeds == scan.seeds(seeds["contacts"], seeds["returns"])
        and seeds["regeneration_sha256"] == PINS["seeds"],
        "seed replay",
    )
    plan = scan.read(folder / "plan.json")
    require(scan.digest(plan) == PINS["plan"], "source pin")
    if scan.SECOND.exists():
        for name, checksum in plan["source_250"].items():
            require(
                scan.us.file_digest(scan.SECOND / name) == checksum, "wave two source"
            )
    data = scan.read(folder / "assemblies.json")
    require(scan.digest(data) == PINS["assemblies"], "route ledger")
    require(scan.report(data) == scan.read(folder / "report.json"), "report")
    selected = {r["id"]: r for r in seeds["returns"] if not r["excluded"]}
    selected.update({r["id"]: r for r in seeds["contacts"] if scan.eligible(r)})
    require(set(data["history"]) == set(selected), "seed coverage")
    deck = payload(scan.PRODUCT, scan.read(folder / "index.json"))
    require(
        set(deck) == {"rows", "rejected"}
        and all(r["tier"] == "fail" for r in deck["rejected"])
        and all(r["tier"] != "fail" for r in deck["rows"]),
        "tiers",
    )
    cards = deck["rows"] + deck["rejected"]
    by_id = {r["snowrecon_id"]: r for r in cards}
    require(len(cards) == len(by_id) == len(data["rows"]), "inventory")
    for v in data["rows"]:
        r = v["row"]
        seed = selected[v["seed"]]
        members = r["parcel"].split("+")
        crs = 32611 if r["lon"] >= -120 else 32610
        lots = {
            pid: scan.p.to_metres(sh.geometry.shape(g), crs)
            for pid, g in zip(members, v["parts"])
        }
        require(
            2 <= len(lots) == len(members) <= scan.CAP
            and not v["public_crossed"]
            and not v["tribal_crossed"],
            "members",
        )
        group = seed["parcel"].split("+")
        before = data["history"][v["seed"]]["base_return_m"]
        for step in v["steps"]:
            pid = step["added"]
            require(
                pid not in group
                and any(scan.asm.shared(lots[pid], lots[k]) >= 20 for k in group),
                "adjacency",
            )
            base = sh.union_all([lots[k] for k in group])
            line = scan.p.to_metres(sh.geometry.shape(step["trace"]), crs)
            endpoint = sh.Point(line.coords[-1 if step["direction"] == "down" else 0])
            require(
                line.intersection(base).length > 0
                and lots[pid].contains(endpoint)
                and base.union(lots[pid]).buffer(0.001).covers(line),
                "extension",
            )
            require(before == step["before_m"] < step["after_m"], "improvement")
            before = step["after_m"]
            group.append(pid)
        require(
            set(group) == set(lots) and abs(r["return_15_25_m"] - before) < 1e-6,
            "return",
        )
        require(
            v["public_shared_m"]
            == v["contact_m"]["public"][scan.DISTANCES.index(scan.TOLERANCE)]
            and v["inholding"] is (v["public_shared_m"] >= 0.75 * v["boundary_m"]),
            "frontage",
        )
        metrics(r)
        replay = dict(r, calibration=r["calibration"].copy())
        scan.us.apply(replay)
        require(replay == r and r["tier"] == r["calibration"]["tier"], "R0 gates")
        card = by_id.pop(r["snowrecon_id"])
        require(
            card
            == dict(
                r,
                parcels=v["parts"],
                geometry=card["geometry"],
                neighbors=card["neighbors"],
            ),
            "card",
        )
        for g in (card["geometry"], card["neighbors"]):
            require(
                set(g) == {"coordinates", "type"} and numbers(g["coordinates"]), "map"
            )
        require(
            scan.p.to_metres(sh.geometry.shape(card["geometry"]), crs)
            .symmetric_difference(sh.union_all(list(lots.values())))
            .area
            < 0.01,
            "outline",
        )
    check_geometry(cards)
    print("Checked OR/WA return extensions", len(cards))
