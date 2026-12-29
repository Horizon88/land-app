"""Offline checks for wave two seed evidence, routing and public display."""

import re

import shapely as sh
import snowrecon_orwa_assemblies2 as scan
from check_pnw_sweep import COUNTIES, ROW, check_geometry, numbers, require
from snowrecon_inputs import payload


def check(folder, metrics):
    require(
        {f.name for f in folder.iterdir()}
        == {"README.md", "seeds.json", "report.json", "assemblies.json", "index.json"},
        "inventory",
    )
    for path in folder.iterdir():
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                path.read_text(),
            ),
            "unexpected field",
        )
    plan = scan.read(folder / "seeds.json")
    rows = plan["rows"]
    require(plan == scan.plan(rows), "seed counts")
    blocked = scan.blocked()
    seeds = {}
    for r in rows:
        keys = {
            "code",
            "cell",
            "component",
            "source",
            "id",
            "tier",
            "floor_m",
            "parcel",
            "pool",
            "binding_gate",
            "excluded",
            "forest_contact",
        }
        if r["pool"] == "a":
            keys.update({"floor_verdict", "road_m", "drop", "return_15_25_m"})
        require(
            set(r) == keys
            and r["cell"] in scan.CELLS
            and r["code"] in COUNTIES
            and r["source"] in ("pnw-sweep", "pnw-recovery"),
            "seed fields",
        )
        require(
            re.fullmatch(r"[A-Z0-9+ -]+", r["parcel"])
            and re.fullmatch(r"(PNW|REC)-[0-9A-Z-]+", r["id"]),
            "seed identity",
        )
        require(
            r["excluded"]
            in {
                None,
                "wave_one",
                "published",
                "floor",
                "steep",
                "invalid",
                "not_single",
                "no_forest_contact",
                "other",
            }
            and r["tier"] in {"screen", *scan.sweep.swan.TIERS}
            and r["binding_gate"]
            in {
                None,
                "steep",
                "floor",
                "capacity",
                "vertical",
                "intermediate",
                "invalid",
                "road_reject",
                "relief_reject",
            },
            "exclusion",
        )
        require(
            r.get("floor_verdict") in {None, "pass", "fail", "unverified"}
            and all(
                numbers(r.get(k))
                for k in (
                    "component",
                    "floor_m",
                    "drop",
                    "return_15_25_m",
                    "road_m",
                    "forest_contact",
                )
            ),
            "seed metrics",
        )
        if not r["excluded"]:
            require(
                r["floor_m"] is not None
                and r.get("floor_verdict", "pass") == "pass"
                and all(
                    (r["code"], pid) not in blocked for pid in r["parcel"].split("+")
                ),
                "seed overlap",
            )
            require(
                (
                    r["pool"] == "a"
                    and r["tier"] == "fail"
                    and r["binding_gate"] in ("intermediate", "capacity", "vertical")
                )
                or (r["pool"] == "b" and r["forest_contact"]),
                "seed filter",
            )
            seeds[r["id"]] = r
    data = scan.read(folder / "assemblies.json")
    require(
        set(data) == {"per_seed", "rows", "parts"}
        and set(data["per_seed"]) == set(seeds),
        "assembly inventory",
    )
    index = scan.prior()
    used = set()
    published = {}
    ids = set()
    for v in data["rows"]:
        require(
            set(v)
            == {
                "row",
                "links",
                "seeds",
                "public_crossed",
                "tribal_crossed",
                "public_shared_m",
                "boundary_m",
                "inholding",
            }
            and v["public_crossed"] is False
            and v["tribal_crossed"] is False,
            "land",
        )
        r = v["row"]
        code = seeds[v["seeds"][0]]["code"]
        county = COUNTIES[code]
        group = tuple(r["parcel"].split("+"))
        uid = "OW2-" + code + "-" + scan.digest(group)[:16].upper()
        require(
            2 <= len(set(group)) == len(group) <= 5
            and uid == r["snowrecon_id"]
            and uid not in ids
            and not scan.refs(index, county, group),
            "identity",
        )
        ids.add(uid)
        require(
            all(
                seeds[key]["code"] == code
                and set(seeds[key]["parcel"].split("+")) < set(group)
                and uid in data["per_seed"][key]["groups"]
                for key in v["seeds"]
            ),
            "origin",
        )
        lots = {}
        parts = []
        for pid in group:
            require(
                re.fullmatch(r"(?=.*[0-9]{3})[A-Z0-9 ._-]{3,45}", pid), "identifier"
            )
            key = code + ":" + pid
            used.add(key)
            g = data["parts"][key]
            require(
                set(g) == {"type", "coordinates"}
                and g["type"] == "Polygon"
                and numbers(g["coordinates"]),
                "boundary",
            )
            parts.append(g)
            lots[pid] = scan.p.to_metres(
                sh.geometry.shape(g), 32611 if code.startswith("41") else 32610
            )
        poly = sh.union_all(list(lots.values()))
        require(
            poly.is_valid
            and poly.geom_type == "Polygon"
            and abs(poly.area - r["m2"]) < 0.01
            and abs(poly.length - v["boundary_m"]) < 1e-5
            and 0 <= v["public_shared_m"] <= poly.length + 1e-5
            and v["inholding"] is (v["public_shared_m"] >= 0.75 * v["boundary_m"]),
            "geometry",
        )
        links = scan.growth.connections(group, lots)
        require(
            scan.growth.connected(group, links)
            and len(links) == len(v["links"])
            and all(
                set(y) == set(x)
                and x["left"] == y["left"]
                and x["right"] == y["right"]
                and y["m"] >= 20
                and abs(x["m"] - y["m"]) < 1e-5
                for x, y in zip(links, v["links"])
            ),
            "edges",
        )
        require(
            set(r) == ROW - {"geometry", "neighbors"}
            and r["county"] == county
            and r["area"] == county + ", " + scan.p.STATES[code[:2]]
            and r["zone"] == "cell-" + str(seeds[v["seeds"][0]]["cell"])
            and r["deck"] == "west-us"
            and r["winter_status"] == "unknown"
            and re.fullmatch("USS[0-9A-Z]{8}", r["station"]),
            "labels",
        )
        for k in ("tracked", "cat"):
            require(
                set(r[k]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(map(numbers, r[k].values())),
                k,
            )
        for k in set(r) - {
            "tracked",
            "cat",
            "deck",
            "area",
            "zone",
            "parcel",
            "snowrecon_id",
            "station",
            "calibration",
            "gates",
            "county",
            "tier",
            "binding_gate",
            "floor_verdict",
            "winter_status",
        }:
            require(numbers(r[k]), k)
        metrics(r)
        replay = dict(r, calibration=r["calibration"].copy())
        scan.us.apply(replay)
        require(
            replay == r
            and r["tier"] == r["calibration"]["tier"]
            and r["binding_gate"] == r["calibration"]["binding_gate"],
            "gate replay",
        )
        if r["tier"] != "fail":
            published[uid] = (r, parts)
    require(used == set(data["parts"]), "extra parts")
    for key, s in data["per_seed"].items():
        require(
            set(s) == {"land", "eligible", "groups", "also_in", "repeated", "invalid"}
            and set(s["land"])
            <= {"private", "outside", "public", "tribal", "ambiguous"}
            and all(
                numbers(n) for n in [*s["land"].values(), s["eligible"], s["invalid"]]
            )
            and set(s["groups"]) <= ids
            and set(s["repeated"]) <= set(s["groups"]),
            "seed audit",
        )
        for group, old in s["also_in"].items():
            require(
                old
                and old
                == scan.refs(index, COUNTIES[seeds[key]["code"]], group.split("+")),
                "prior references",
            )
    require(scan.report(rows, data) == scan.read(folder / "report.json"), "report")
    deck = payload(scan.PRODUCT, scan.read(folder / "index.json"))
    require(set(deck) == {"rows"} and len(deck["rows"]) == len(published), "card count")
    for r in deck["rows"]:
        base, parts = published.pop(r["snowrecon_id"])
        require(
            r
            == dict(
                base, parcels=parts, geometry=r["geometry"], neighbors=r["neighbors"]
            ),
            "card",
        )
        for g in (r["geometry"], r["neighbors"]):
            require(
                set(g) == {"coordinates", "type"} and numbers(g["coordinates"]), "map"
            )
        require(
            sh.geometry.shape(r["geometry"])
            .symmetric_difference(sh.union_all([sh.geometry.shape(g) for g in parts]))
            .area
            < 1e-12,
            "outline",
        )
    check_geometry(deck["rows"])
    print("Checked OR/WA assembly routes", len(ids))
