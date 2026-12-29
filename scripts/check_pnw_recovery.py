"""Offline checks for the PNW recovery audit and Eastern Oregon close-out."""

import re
from collections import Counter

import snowrecon_pnw_recovery as rec
from check_pnw_sweep import COUNTIES, ROW, numbers, require
from snowrecon_inputs import payload


def numeric(v, fields):
    require(
        set(v) == set(fields.split()) and all(numbers(x) for x in v.values()), fields
    )


def check_source(a):
    require(
        set(a)
        == {
            "ambiguous",
            "resolved",
            "unresolved",
            "duplicates",
            "statuses",
            "ids",
            "cells",
            "void_cells",
            "rerun",
            "short_batches",
            "requeried",
            "parity",
        },
        "audit",
    )
    ids = a["ids"]
    counts = Counter()
    for v in ids:
        fields = {"code", "parcel", "status"}
        require(
            v["code"] in COUNTIES
            and re.fullmatch(r"[0-9A-Z -]*[0-9][0-9A-Z -]*", v["parcel"]),
            "parcel key",
        )
        require(
            v["status"]
            in {"public", "tribal", "private", "prior", "outside", "unresolved"},
            "land status",
        )
        counts[v["status"]] += 1
        numeric(
            {k: x for k, x in v.items() if k not in fields},
            "cell source_rows original_shapes"
            + ("" if v["status"] == "unresolved" else " duplicates components"),
        )
    require(
        len(ids)
        == len({(v["code"], v["parcel"]) for v in ids})
        == a["ambiguous"]
        == a["resolved"] + a["unresolved"]
        and counts == a["statuses"]
        and counts["unresolved"] == a["unresolved"]
        and a["duplicates"] == sum(v.get("duplicates", 0) for v in ids),
        "reconciliation",
    )
    for cell in a["cells"]:
        numeric(cell, "cell pixels covered high void_pixels border seam")
        require(
            cell["pixels"] == cell["covered"] >= cell["high"]
            and cell["void_pixels"] == 0,
            "coverage",
        )
    require(len(a["cells"]) == a["rerun"] and a["void_cells"] == 0, "reruns")
    retries = 0
    for v in a["parity"]:
        require(
            v["source"] in rec.SOURCES
            and v["received"] == v["distinct"] == v["original"],
            "source",
        )
        numeric(
            {k: x for k, x in v.items() if k not in {"source", "batches"}},
            "cell distinct received original requeried",
        )
        retries += v["requeried"]
        for b in v["batches"]:
            numeric(b, "expected received requeries")
            require(b["expected"] == b["received"], "short")
            retries += b["requeries"]
    require(retries == a["requeried"] == a["short_batches"], "retries")


def check(folder, metrics):
    close = folder.parent / "east-or/closeout.json"
    require(
        {x.name for x in folder.iterdir()}
        == {"index.json", "report.json", "audit.json", "README.md", "index.html"},
        "files",
    )
    for path in [*folder.iterdir(), close]:
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                path.read_text(),
            ),
            path,
        )
    audit = rec.read(folder / "audit.json")
    require(
        set(audit) == {"snapshot", "sources", "preflight_bytes", "scratch_bytes"}
        and audit["snapshot"] == rec.PIN
        and audit["preflight_bytes"] >= 5 * rec.GIB
        and 0 < audit["scratch_bytes"] < 2 * rec.GIB
        and set(audit["sources"]) == {"219", "225"},
        "audit inputs",
    )
    ledger = []
    for source in audit["sources"].values():
        check_source(source)
        ledger.extend(source["ids"])
    check_closeout(rec.read(close))
    data = payload(rec.PRODUCT, rec.read(folder / "index.json"))
    rows = data["rows"]
    report = rec.read(folder / "report.json")
    require(
        set(data) == {"screened", "passes", "distinct_pass_sites", "rows"}
        and all(data[k] == report[k] for k in data if k != "rows"),
        "index",
    )
    stats = {}
    for key, w in report["windows"].items():
        require(re.fullmatch("cell-[0-9]+", key), "window")
        stats[int(key[5:])] = Counter(
            {
                k: n
                for k, n in w.items()
                if k
                not in {
                    "passes",
                    "distinct_pass_sites",
                    "private",
                    "screened",
                    "records",
                }
            }
        )
        require(
            set(stats[int(key[5:])])
            <= set(rec.sweep.c.counts())
            | {
                "binding_" + g
                for g in (
                    "vertical",
                    "floor",
                    "intermediate",
                    "capacity",
                    "steep",
                    "transport",
                    "road",
                )
            }
            and all(type(n) == int and n >= 0 for n in w.values()),
            "stats",
        )
    require(report == rec.report(rows, stats, ledger), "report")
    require(Counter(r["tier"] for r in rows) == +Counter(report["tiers"]), "tiers")
    eligible = {(v["code"], v["parcel"]): v for v in ledger if v["status"] == "private"}
    published = {
        (r["county"], rec.p.canonical(pid))
        for r in rec.read(rec.p.OUT / "index.json")["rows"]
        for pid in r["parcel"].split("+")
    }
    seen = set()
    for row in rows:
        require(set(row) == ROW | {"component", "components"}, "row")
        metrics(row)
        code = row["snowrecon_id"][4:9]
        pid = row["parcel"]
        item = eligible[code, pid]
        part = row["component"]
        require(
            type(part) == int
            and 1 <= part <= row["components"] == item["components"]
            and row["snowrecon_id"] == f"REC-{code}-{pid}-{part}"
            and row["snowrecon_id"] not in seen
            and (row["county"], rec.p.canonical(pid)) not in published,
            "unique component",
        )
        seen.add(row["snowrecon_id"])
        require(
            row["county"] == COUNTIES[code]
            and row["area"] == row["county"] + ", " + rec.p.STATES[code[:2]]
            and row["zone"] == "cell-" + str(item["cell"])
            and row["winter_status"] == "unknown"
            and row["deck"] == "west-us"
            and row["floor_verdict"] in {"pass", "fail", "unverified"}
            and re.fullmatch("USS[0-9A-Z]{8}", row["station"]),
            "labels",
        )
        for k, t in [("geometry", "Polygon"), ("neighbors", "MultiLineString")]:
            require(
                set(row[k]) == {"type", "coordinates"}
                and row[k]["type"] == t
                and numbers(row[k]["coordinates"]),
                k,
            )
        for k in ("cat", "tracked", "gates"):
            allowed = (
                {
                    "floor",
                    "road",
                    "steep",
                    "intermediate",
                    "capacity",
                    "cat",
                    "vertical",
                }
                if k == "gates"
                else {"feasible", "km", "round_trip_m_per_km"}
            )
            require(set(row[k]) <= allowed and all(map(numbers, row[k].values())), k)
        require(
            all(
                numbers(row[k])
                for k in ROW
                - {
                    "deck",
                    "zone",
                    "area",
                    "parcel",
                    "snowrecon_id",
                    "station",
                    "calibration",
                    "cat",
                    "tracked",
                    "gates",
                    "floor_verdict",
                    "tier",
                    "binding_gate",
                    "winter_status",
                    "geometry",
                    "neighbors",
                    "county",
                }
            ),
            "measurements",
        )
        c = row["calibration"]
        inputs = dict(
            c,
            road_m=row["road_m"],
            steep_sustained=row["steep_sustained"],
            return_15_25_m=row["return_15_25_m"],
            transport=row["cat"]["feasible"],
        )
        if row["drop"] < rec.us.CFG["minimum_vertical_m"]:
            inputs["drop"] = row["drop"]
        decision = rec.us.evaluate(inputs)
        require(
            decision["tier"] == row["tier"] == c["tier"]
            and decision["binding_gate"] == c["binding_gate"] == row["binding_gate"]
            and decision["gates"] == c["gates"]
            and decision.get("shortfall") == c.get("shortfall")
            and c["vert_above_floor_m"] == row["vert_above_snowline_m"],
            "gate replay",
        )
    print("Checked PNW recovery", len(ledger), len(rows))


def check_closeout(data):
    require(
        set(data)
        == {
            "diagnostic",
            "shadow_commit",
            "areas",
            "cells",
            "crest_cells",
            "crest_r0",
            "r2_additions",
            "conclusion",
        }
        and data["diagnostic"] is True
        and data["shadow_commit"] == rec.PIN
        and data["conclusion"] == rec.CONCLUSION
        and data["crest_r0"] == 0
        and numbers(data["crest_cells"]),
        "diagnostic close-out",
    )
    require(
        set(data["areas"])
        == {
            "Wallowas",
            "Steens",
            "Warners",
            "Grant and Baker foothills",
            "North Blues",
            "Elkhorn crest",
        },
        "areas",
    )
    for v in data["areas"].values():
        numeric(v, "cells r0_fits r0_touch")
    fits = rec.read(rec.p.OUT / "fits.json")["rows"]
    for v in data["cells"]:
        require(
            set(v)
            == {
                "diagnostic",
                "cell",
                "lat",
                "lon",
                "county",
                "fits",
                "private_above",
                "crest_r0",
                "shadow_tiers",
            }
            and v["county"] in rec.AREAS
            and v["diagnostic"] is True
            and v["crest_r0"] == 0,
            "diagnostic cell",
        )
        original = fits[v["cell"]]
        require(
            original["cell"] == v["cell"]
            and original["lat"] == v["lat"]
            and original["lon"] == v["lon"]
            and set(v["fits"]) == set(v["private_above"]) == set(rec.RUNGS)
            and set(v["shadow_tiers"]) == {"R1", "R2"},
            "grid",
        )
        for rung, fit in v["fits"].items():
            numeric(fit, "n r2 floor_m se_m")
            count = v["private_above"][rung]
            require(
                count is None
                if fit["floor_m"] is None
                else type(count) == int and count >= 0,
                "private count",
            )
            if rung == "R0":
                require(all(original[k] == n for k, n in fit.items()), "R0 fit")
            else:
                tiers = v["shadow_tiers"][rung]
                require(
                    set(tiers) <= set(rec.sweep.swan.TIERS)
                    and all(type(n) == int and n > 0 for n in tiers.values()),
                    "shadow tiers",
                )
    (site,) = data["r2_additions"]
    require(
        site["diagnostic"] is True
        and site["rung"] == "R2"
        and site["parcel"] == "10S43E02300"
        and site["county"] == "Baker",
        "shadow site",
    )
    numeric(site["centroid_fit"], "n r2 floor_m se_m")
    numeric(
        {
            k: v
            for k, v in site.items()
            if k not in {"diagnostic", "rung", "parcel", "county", "centroid_fit"}
        },
        "lat lon m2 return_15_25_m vert_above_floor_m capacity_days",
    )
