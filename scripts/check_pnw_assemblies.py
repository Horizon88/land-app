"""Validate the diagnostic packet offline against the published source decisions."""

import re

import snowrecon_pnw_assemblies as a
from snowrecon_inputs import payload


def require(ok, label):
    if not ok:
        raise ValueError("PNW assemblies: " + label)


def check(folder):
    require(
        {p.name for p in folder.iterdir()} - {"winter_access.json"}
        == {
            "README.md",
            "index.json",
            "report.json",
            "assemblies.json",
            "shadow_dossier.json",
            "index.html",
            "plan.json",
            "seeds.json",
        },
        "files",
    )
    for p in folder.iterdir():
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                p.read_text(),
            ),
            p.name,
        )
    seeds = a.seeds()
    require(
        a.read(folder / "seeds.json") == seeds
        and a.read(folder / "plan.json") == a.plan(seeds),
        "seed plan",
    )
    data = payload(a.PRODUCT, a.read(folder / "shadow_dossier.json"))
    rows = data["rows"]
    originals = list(a.targets())
    require(
        len(rows) == len(originals)
        and data == {"diagnostic": True, "rows": rows, "sites": a.groups(rows)},
        "site groups",
    )
    for r, source in zip(rows, originals):
        require(
            r
            == dict(
                diagnostic=True,
                rungs=r["rungs"],
                **{
                    k: source[k]
                    for k in ("county", "state", "parcel", "lat", "lon", "m2")
                },
            )
            and len(r["rungs"]) == 3,
            "parcel",
        )
        for key, t, prior in zip(
            ("R0", "R1", "R2"), r["rungs"], [source["R0"], *source["rungs"]]
        ):
            stations = t["stations"]
            require(
                t
                == dict(
                    diagnostic=True,
                    rung=key,
                    stations=stations,
                    **prior["fit"],
                    **{
                        k: prior[k]
                        for k in ("shadow_tier", "binding_gate", "vert_above_floor_m")
                    },
                ),
                "decision",
            )
            require(
                len(stations) == len({s["id"] for s in stations}) == t["n"],
                "station count",
            )
            for s in stations:
                sid = s["id"]
                require(
                    re.fullmatch(r"(?:[0-9]{3,4}:[A-Z]{2}:SNTL|USC[0-9]{8})", sid)
                    and s == {"id": sid, "coop": sid.startswith("USC")}
                    and (not s["coop"] or key == "R2"),
                    "station",
                )
    check_routes(folder)
    print(
        "Checked PNW diagnostic evidence",
        len(rows),
        "and routed seeds",
        len(seeds["rows"]),
    )


def check_routes(folder):
    import hashlib
    import itertools

    import shapely as sh
    import snowrecon_pnw_expand as run
    from check_pnw_sweep import COUNTIES, ROW, numbers
    from check_snowrecon_privacy import check_us_metrics

    def geometry(g, kind):
        require(
            set(g) == {"coordinates", "type"}
            and g["type"] == kind
            and numbers(g["coordinates"]),
            "geometry",
        )
        shape = sh.geometry.shape(g)
        require(shape.is_valid and not shape.is_empty, "invalid geometry")
        return shape

    audit = a.read(folder / "assemblies.json")
    require(set(audit) == {"parts", "rows"}, "inventory")
    prior = run.prior_ids()
    cells = dict(run.jobs())
    seeds = {s["snowrecon_id"]: s for s in a.seeds()["rows"]}
    projected = {}
    for ref, g in audit["parts"].items():
        code, pid, part = ref.split(":")
        require(
            code in COUNTIES
            and re.fullmatch(r"[A-Z0-9 -]{3,45}", pid)
            and part.isdigit(),
            "taxlot",
        )
        projected[ref] = a.pnw.to_metres(
            geometry(g, "Polygon"), 32610 if code.startswith("53") else 32611
        )
    used = set()
    seen = set()
    unions = {}
    for v in audit["rows"]:
        r, info = v["row"], v["audit"]
        require(
            set(v) == {"row", "audit"}
            and set(info)
            == {
                "id",
                "cell",
                "source",
                "members",
                "chains",
                "edges",
                "m2",
                "public_overlap",
                "tribal_overlap",
                "also_in",
            },
            "assembly fields",
        )
        require(
            info["source"] == cells[info["cell"]]
            and info["public_overlap"] is False
            and info["tribal_overlap"] is False,
            "land",
        )
        rows = info["members"]
        require(
            2 <= len(rows) <= 5
            and all(
                set(m) == {"code", "parcel", "component", "high_m"}
                and type(m["component"]) == int
                and m["component"] > 0
                and numbers(m["high_m"])
                for m in rows
            ),
            "members",
        )
        keys = tuple((m["code"], m["parcel"], m["component"]) for m in rows)
        ident = "PNA-" + hashlib.sha256(repr(keys).encode()).hexdigest()[:16].upper()
        require(
            ident == r["snowrecon_id"] == info["id"] and ident not in seen,
            "assembly ID",
        )
        seen.add(ident)
        lots = {}
        refs = []
        previous = set()
        for code, pid, i in keys:
            ref = f"{code}:{pid}:{i}"
            used.add(ref)
            refs.append(ref)
            lots[pid] = projected[ref]
            previous.update(prior[COUNTIES[code], a.pnw.canonical(pid)])
            require(
                ("WA" if code.startswith("53") else COUNTIES[code]) == info["source"],
                "source",
            )
        require(sorted(previous) == info["also_in"] and len(lots) == len(keys), "prior")
        edges = [
            [u, w, run.edge(lots[u], lots[w])]
            for u, w in itertools.combinations(lots, 2)
        ]
        edges = [e for e in edges if e[2] >= 20]
        require(
            len(edges) == len(info["edges"])
            and all(
                x[:2] == y[:2] and y[2] >= 20 and abs(x[2] - y[2]) < 1e-5
                for x, y in zip(edges, info["edges"])
            ),
            "boundary",
        )
        require(info["chains"], "missing seed")
        for uid, chain in info["chains"].items():
            seed = seeds[uid]
            require(
                seed["cell"] == info["cell"]
                and seed["parcel"] == chain[0]
                and len(chain) == len(lots)
                and set(chain) == set(lots),
                "seed",
            )
            for n, pid in enumerate(chain[1:], 1):
                require(
                    any(
                        pid in (u, w) and (u in chain[:n] or w in chain[:n])
                        for u, w, _ in edges
                    ),
                    "disconnected",
                )
        poly = sh.union_all(list(lots.values()))
        require(
            poly.geom_type == "Polygon"
            and poly.is_valid
            and abs(poly.area - info["m2"]) < 0.01
            and info["m2"] == r["m2"],
            "area",
        )
        unions[ident] = (poly, refs)
        state = a.pnw.STATES[keys[0][0][:2]]
        names = ", ".join(sorted({COUNTIES[k[0]] for k in keys}))
        require(
            set(r) == ROW - {"geometry", "neighbors"}
            and r["county"] == names
            and r["area"] == names + ", " + state
            and r["parcel"] == "+".join(lots)
            and r["zone"] == "cell-" + str(info["cell"])
            and r["deck"] == "west-us"
            and r["winter_status"] == "unknown"
            and re.fullmatch("USS[0-9A-Z]{8}", r["station"]),
            "routing labels",
        )
        for k in ("cat", "tracked"):
            require(
                set(r[k]) <= {"feasible", "km", "round_trip_m_per_km"}
                and all(map(numbers, r[k].values())),
                k,
            )
        for k in ROW - {
            "geometry",
            "neighbors",
            "cat",
            "tracked",
            "gates",
            "calibration",
            "deck",
            "area",
            "county",
            "zone",
            "snowrecon_id",
            "parcel",
            "station",
            "winter_status",
            "tier",
            "binding_gate",
            "floor_verdict",
        }:
            require(numbers(r[k]), k)
        check_us_metrics(r)
        replay = dict(r, calibration=r["calibration"].copy())
        a.us.apply(replay)
        require(
            replay == r
            and r["tier"] == r["calibration"]["tier"]
            and r["binding_gate"] == r["calibration"]["binding_gate"],
            "gate replay",
        )
    require(used == set(projected), "extra geometry")
    report = a.read(folder / "report.json")
    require(report == run.report(audit["rows"]), "report")
    deck = payload(run.PRODUCT, a.read(folder / "index.json"))
    require(
        deck
        == dict(
            rows=deck["rows"],
            **{k: report[k] for k in ("screened", "passes", "distinct_pass_sites")},
        ),
        "totals",
    )
    require(len(deck["rows"]) == report["new_ids"], "new cards")
    for card, v in zip(deck["rows"], run.select(audit["rows"])):
        poly, refs = unions[card["snowrecon_id"]]
        require(
            card
            == dict(
                v["row"],
                geometry=card["geometry"],
                neighbors=card["neighbors"],
                parcels=[audit["parts"][k] for k in refs],
            ),
            "card",
        )
        g = geometry(card["geometry"], "Polygon")
        geometry(card["neighbors"], "MultiLineString")
        require(
            a.pnw.to_metres(g, 32610 if card["lon"] < -120 else 32611)
            .symmetric_difference(poly)
            .area
            < 0.01,
            "footprint",
        )
    print("Checked PNW assemblies", len(seen), "and published cards", len(deck["rows"]))
