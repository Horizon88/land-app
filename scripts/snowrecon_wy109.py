"""Offline radius sensitivity and documented search extent through PR 684."""

from collections import Counter
from pathlib import Path
import gzip, json, subprocess
from snowrecon_wy107 import D as PREV, DOC as NEAR, read, save, us, u

D = Path("data/snowrecon_us_wy109")
ROOT = NEAR.parent
DOC = ROOT / "wy109"
LABEL = "R0-radius-diagnostic (62 km) — not R0 — not a pass"
SIXTH = "506:WY:SNTL"


def diagnostic():
    data = read(PREV / "register.json")
    (group,) = data["groups"].values()
    stations = {k: data["stations"][k] for k in group["ids"] + [SIXTH]}
    assert stations[SIXTH]["ghcn"] == "USS0010F19S"
    assert all(x["ghcn"].startswith("USS") and len(x["seasons"]) == 10 for x in stations.values())
    fit = us.fitted(list(stations.values()))
    assert fit["n"] == 6 and fit["floor_m"] < group["diagnostic_crossing_m"]
    cards = {x["id"]: x for x in read(NEAR / "summary.json")["cards"]}

    def compare(x):
        km = x["sixth"]["km"]
        assert x["sixth"]["id"] == SIXTH and x["group"] == next(iter(data["groups"]))
        assert 60 < km <= 62.03 and x["audit"][6]["km"] > 62.03
        assert x["status"] == "floor_near_miss" and x["floor_m"] is None and not x["candidate"]
        result = dict(
            key=x["key"],
            status=x["status"],
            candidate=False,
            r0_n=x["n"],
            r0_r2=x["r2"],
            r0_floor_m=None,
            sixth_km=km,
            strict62_n=6 if km <= 62 else 5,
            strict62_floor_m=fit["floor_m"] if km <= 62 else None,
            radius_km=max(62, km),
            n=fit["n"],
            r2=fit["r2"],
            floor_m=fit["floor_m"],
            vertical_m=None,
        )
        if x["native"]:
            c = cards[x["key"]]
            # us.above_floor uses max(low, floor). Lowering a crossing can
            # increase a positive vertical only up to the whole footprint relief.
            v = c["diagnostic"]["vertical_m"]
            assert 0 < v <= c["relief_m"] and c["crossing_m"] == group["diagnostic_crossing_m"]
            result["vertical_m"] = min(c["relief_m"], v + (c["crossing_m"] - fit["floor_m"]))
            c["comparison"] = result
        return result

    result = dict(
        label=LABEL,
        stations=stations,
        rows=[compare(x) for x in data["rows"]],
        prior=compare(data["prior_near_miss"]),
    )
    return result, list(cards.values())


def coverage():
    rows = []

    def add(state, region, s2, private, edge, rank, dossier, refs):
        if rank:
            refs += " 611"
            if state in ("ID", "WA", "OR", "WY"):
                refs += " 613"

        def status(note):
            if not note:
                return "not run"
            if note.startswith(("closed by data", "complete")):
                return note
            return "partial (" + note + ")"

        rows.append(
            dict(
                state=state,
                region=region,
                S2=status(s2),
                private=status(private),
                corners=status(edge),
                rank=status(rank),
                dossiers=status(dossier),
                prs=" ".join(sorted(set(refs.split()))),
            )
        )

    # Retain frozen source state tags. These are rank observations, not a spatial join.
    ranks = read(ROOT / "audit82/audit.json")
    tagged = Counter(v["state"] for v in ranks.values() if v["ranks"])
    assert sum(tagged.values()) == 560

    def ranked(state):
        return f"{tagged[state]} frozen state-tagged ranks across the state, county attribution incomplete"

    for region, r in read(ROOT / "site91/regional.json")["groups"].items():
        n = r["traversed"]
        status = f"{n} traversed, {r.get('upper-terrain exclusion',0)} upper exclusions, {r.get('pending',0)} pending"
        notes = {
            "SW": "Gallatin rank 96, endpoint and access unresolved",
            "Crazies": "Sweet Grass and Park follow-ups only",
            "Ravalli": "Bitterroot blocks only",
        }
        add(
            "MT",
            region,
            status,
            f"{status}, {r.get('selected',0)} selected from {r['s2p']} ends",
            "statewide ranks 1–520, 5456 blocks left",
            ranked("MT"),
            notes.get(region),
            "567 575 611 632 639 668 676 683",
        )
    inventory = read(Path("data/snowrecon_us_coverage88/inventory.json"))
    assert Counter(v["status"] for v in inventory["WY"].values()) == {
        "full scan": 1546,
        "upper-terrain exclusion": 313,
    }
    ranges = read(ROOT / "private90/summary.json")["ranges"]
    windows = Counter(
        x["region"] for x in read(Path("data/snowrecon_us_private90/WY-windows.json")).values()
    )
    nw = read(Path("data/snowrecon_us_windows76/results.json"))["regions"]
    for region, r in ranges.items():
        wy = region in windows
        terrain = f"complete for scheduled terrain ({'1859 WY windows, 313 upper exclusions' if wy else '542 eastern Oregon windows'}), {r['previous']} prior returns"
        area = (
            f"{windows[region]} private windows"
            if wy
            else "331 eastern Oregon windows shared by three ranges"
        )
        corners = (
            "23 county unions, 42 forest contacts, ranking stop after two batches"
            if wy
            else "Baker, Grant, Umatilla, Union and Wallowa, 558 missing windows replayed, grouping incomplete"
        )
        notes = {
            "Absaroka": "Park County adjoining identities unresolved",
            "Medicine Bow": "Carbon easement terms unresolved",
            "Tetons and Gros Ventre": "Teton four near misses only",
            "Elkhorns": "Baker native follow-up only",
        }
        state = "WY" if wy else "OR"
        add(
            state,
            "Blue Mountains" if region == "Blue" else region,
            terrain,
            f"{area}, {r['selected']} of {r['private']} ends checked on covered geometry",
            corners,
            ranked(state),
            notes.get(region),
            (
                "549 554 568 595 603 615 623 625 638 647 661 667 671 674 681"
                if wy
                else "550 560 572 578 587 623 625 638 662 666 674"
            ),
        )
    add(
        "OR",
        "Steens / Harney",
        "closed by data (154 windows, only two stations)",
        "closed by data (two stations)",
        None,
        None,
        None,
        "578 587",
    )
    for name, r in read(Path("data/snowrecon_us_absaroka93/ranges.json")).items():
        add(
            "OR",
            name + " Cascades",
            "161/161 earlier scheduled cores, outer nodata retained",
            f"{r['checked']}/{r['count']} endpoints in {', '.join(r['counties'])}, 22 lidar holds across 11 counties",
            "14 of 16 county sources, Coos and Curry unresolved",
            ranked("OR"),
            {
                "North": "Clackamas 1 and Hood River 16 lidar holds",
                "Central": "Lane 3 and Linn 2 lidar holds",
            }.get(name),
            "556 572 578 604 647 654 676",
        )
    for name, total, missing in [("North", 225, 191), ("Central", 279, 57), ("South", 316, 48)]:
        add(
            "WA",
            name + " Cascades",
            f"{nw['WA-Cascades']['cores']} scheduled cores with data across range, border nodata",
            f"{missing}/{total} windows without cached elevation at #636, later targeted retries",
            "17 counties in strip inventory, King contact only",
            ranked("WA"),
            "King 293 record checks, Pierce lidar unresolved" if name == "Central" else None,
            "556 572 578 613 622 630 636 644 655 666 676",
        )
    add(
        "WA",
        "Colville / Asotin",
        "closed by data (within 158 of 171 NE windows below five)",
        None,
        "closed by data (station triage)",
        None,
        None,
        "679",
    )
    add(
        "WA",
        "Blue Mountains",
        None,
        None,
        "13/171 NE windows retained, Garfield 4 and Columbia 9 windows, 30 five-station corners, 24 identities unverified",
        None,
        "Garfield 14 connected choices, UsaC owns follow-up",
        "679",
    )
    for name, reason in [
        ("Panhandle", "0/135 missing DEM, 40 traces, Kootenai retry"),
        ("Clearwater", "122/219 missing DEM at #636, later targeted native review"),
        ("Sawtooth / Boise / Payette", "241/326 missing DEM at #636, Valley follow-up"),
        (
            "Salmon / Challis",
            "26 Custer traces, 14 Lemhi traces including four without open geometry",
        ),
        ("Big Hole", "191 windows, 52 revisited, 48 below five"),
        ("Caribou / Bear Lake", "149 windows, 40 selected of 1372 bottoms"),
        (
            "Owyhee / Boise front",
            "268 Owyhee, 48 Ada, 79 Boise and 43 Valley south windows, incomplete private input",
        ),
    ]:
        edge = (
            "15 usable northern county services, 20 ranked blocks"
            if name in ("Panhandle", "Clearwater", "Sawtooth / Boise / Payette", "Salmon / Challis")
            else (
                "11 complete southeast counties, 16 blocks"
                if name != "Owyhee / Boise front"
                else "Boise and West Mountains two measured blocks, 805 pending"
            )
        )
        add(
            "ID",
            name,
            "1356/1368 complete statewide, 12 border cores partial",
            reason,
            edge,
            ranked("ID"),
            {
                "Panhandle": "Benewah and Shoshone M1 checks",
                "Clearwater": "Idaho County indirect control unresolved",
                "Caribou / Bear Lake": "eight Bear Lake reviews",
            }.get(name),
            "555 563 573 582 590 592 594 604 636 644 651 655 666 669 672 675 679",
        )
    add(
        "ID",
        "Butte / Bingham",
        None,
        None,
        "Butte zero statewide parcel features, Bingham 18 null geometries",
        None,
        None,
        "669 672 675",
    )
    add(
        "ID",
        "Gem",
        "9/29 station eligible, geometry unavailable",
        None,
        "closed by data (zero open polygons, secured alternative)",
        None,
        None,
        "666 672",
    )
    add("ID", "Cassia", "closed by data (97 windows below five)", None, None, None, None, "655 672")
    for name, n, empty in [
        ("Wasatch / Bear River", 263, 28),
        ("Uintas", 385, 99),
        ("Wasatch Plateau / Tushars / Markagunt-Aquarius", 625, 160),
        ("La Sal / Abajo", 466, 238),
    ]:
        add(
            "UT",
            name,
            "234/3536 statewide at #571, selected corridors revisited",
            f"{n} accounted for, {empty} empty private inputs after 777 retries",
            None,
            ranked("UT"),
            (
                "Cache, Morgan and Summit only, Summit triple fails endpoint access"
                if n == 263
                else None
            ),
            "551 557 562 571 584 606 612 619 627 641 649 657 659 664 675 684",
        )
    for name, n, filled in [
        ("Ruby", 24, 24),
        ("East Humboldt", 20, 20),
        ("Jarbidge", 22, 20),
        ("Independence", 24, 24),
        ("Toiyabe", 48, 38),
        ("Santa Rosa", 28, 27),
    ]:
        add(
            "NV",
            name,
            f"complete for {n} scheduled cores",
            f"{filled}/{n} nonempty inputs, 114 gap windows across ranges at #657",
            (
                "nine envelopes, 58 qualifying Elko corners lack ownership verification"
                if name in ("Ruby", "East Humboldt", "Independence")
                else "nine envelopes, no retained five-station corners here"
            ),
            ranked("NV"),
            "Ruby 6510019 unresolved" if name == "Ruby" else None,
            "571 584 607 627 634 657 671 674 675 684",
        )
    for name in ["Toquima", "Monitor"]:
        add(
            "NV",
            name,
            None,
            None,
            "nine-envelope inventory, all 58 retained corners in other ranges",
            None,
            None,
            "671 674 684",
        )
    add(
        "CA",
        "Warners / Modoc and Lassen",
        "closed by data (0/202 windows at five stations)",
        "closed by data (station count)",
        None,
        None,
        None,
        "654",
    )
    add(
        "AK",
        "Southcentral / Kenai",
        "43/103 at #571, 1281 Kenai fits later",
        "closed by data (no validated 1 m, AWDB blocked)",
        None,
        ranked("AK"),
        "closed by data (no 1 m)",
        "571 576 584 594",
    )
    return rows


def inspect_margins():
    # Reconcile open strips with their corner ledgers, keeping missing geometry
    # separate from a measured zero. Never infer a new region from a queue.
    checks = []

    def record(area, n, geometry, methods, ref, reason, lane=None):
        checks.append(
            dict(
                area=area,
                five_or_more=n,
                open_geometry=geometry,
                methods=methods,
                evidence=ref,
                reason=reason,
                lane=lane,
            )
        )

    for state in ["OR", "WA"]:
        strips = read(ROOT / f"corners104/{state}-strips.json")["counties"]
        corners = read(ROOT / f"corners104/{state}-corners.json")
        counts = Counter(
            k.split("-")[0]
            for k, v in corners.items()
            if (v.get("floor_triage") or {}).get("n", 0) >= 5
        )
        assert set(counts) <= strips.keys()
        for code, s in strips.items():
            unavailable = code in ("41011", "41015")
            record(
                state + " " + s["county"],
                None if unavailable else counts[code],
                not unavailable,
                [] if unavailable else ["NF"],
                "676",
                (
                    "County service unresolved"
                    if unavailable
                    else "Already in the strip search, including unresolved cell and identity holds"
                ),
            )
    for s in read(ROOT / "eor100/summary.json")["counties"].values():
        record(
            "OR " + s["county"],
            s["counts"].get("station screen retained", 0),
            True,
            ["NF", "S2-P"],
            "662 666",
            "Original inventory, followed by the 558-window retry",
        )
    nv = read(Path("data/snowrecon_us_wy103/corners.json"))
    counts = Counter(k.split("|")[0] for k, v in nv.items() if v["floor_triage"]["n"] >= 5)
    for name in read(Path("data/snowrecon_us_wy103/coverage.json"))["regions"]:
        record(
            "NV " + name,
            counts[name],
            True,
            ["NF"],
            "671 674 684",
            "Existing envelope review, incomplete identity and survey-only conflicts",
        )
    wy = read(Path("data/snowrecon_us_wy99/corners.json"))
    record(
        "WY forest contacts",
        sum(v.get("fit", {}).get("n", 0) >= 5 for v in wy.values() if v.get("fit")),
        True,
        ["NF", "S2-P"],
        "661 667 671 674",
        "23 county inputs, later batches are ranking remainders",
    )
    with gzip.open("data/id102/inventory.json.gz") as stream:
        north = json.load(stream)["tables"]
    for county, features in north.items():
        record(
            "ID " + county,
            sum(v.get("fit", {}).get("n", 0) >= 5 for v in features.values()),
            True,
            ["NF"],
            "669 675",
            "Northern forest inventory, not a complete terrain verdict",
        )
    south = json.loads(
        subprocess.check_output(["git", "show", "9c33bd77f:docs/snowrecon_us/se103/peaks.json"])
    )
    for county in sorted({v["county"] for v in south.values()}):
        record(
            "ID " + county,
            sum(
                v["county"] == county and v.get("fit", {}).get("n", 0) >= 5 for v in south.values()
            ),
            True,
            ["NF"],
            "672 679",
            "Southeast edge ledger before the boundary replay",
        )
    record(
        "ID Butte", None, False, [], "675", "Zero statewide parcels, alternate survey points only"
    )
    record(
        "ID Bingham",
        None,
        False,
        [],
        "672",
        "18 null geometries in inventory, no measured five-station corner established",
    )
    record("CA Modoc and Lassen", 0, True, ["station triage"], "654", "202 windows below five")
    record(
        "UT scheduled groups",
        None,
        True,
        ["S2-P"],
        "641 649",
        "All 1739 group windows accounted for, 525 empty private inputs",
    )
    record(
        "MT forest strips",
        None,
        True,
        ["NF", "S2-P"],
        "668 676",
        "5456 unevaluated follow-ups already inventoried",
    )
    record("MT Gallatin 96", None, True, ["NF", "dossier"], "683", "Access follow-up", "UsaB")
    record(
        "ID Valley and Idaho County",
        None,
        True,
        ["S2-P"],
        "679",
        "68 pending native checks from previously covered returns",
        "UsaC",
    )
    record("WA Garfield and Columbia", 30, True, ["NF"], "679", "Station near misses", "UsaC")
    record(
        "ID Gem",
        None,
        False,
        [],
        "666 672",
        "9 eligible window centers do not establish corners, geometry unavailable",
    )
    record(
        "ID Lemhi",
        None,
        False,
        ["S2-P"],
        "651 655",
        "Four traces lack parcel geometry, ten unverified",
    )
    record(
        "UT Summit and Cache",
        None,
        True,
        ["S2-P", "dossier"],
        "641 649 684",
        "Endpoint and operating status follow-up",
        "UsaD",
    )
    record(
        "NV Ruby review",
        None,
        True,
        ["S2-P", "dossier"],
        "634 649",
        "Manual operating review",
        "UsaD",
    )
    for state, count in Counter(
        v["state"] for v in read(ROOT / "floor86/gaps.json").values()
    ).items():
        record(
            state + " previously reported footprints",
            None,
            None,
            ["rank audit"],
            "611 613",
            f"{count} earlier evidence gaps on reported sites, not new regions",
        )
    return checks


def eligible(item):
    return (
        (item["five_or_more"] or 0) > 0
        and item["open_geometry"]
        and not item["methods"]
        and not item["lane"]
    )


def publish():
    result, cards = diagnostic()
    rows = coverage()
    checks = inspect_margins()
    gaps = [item for item in checks if eligible(item)]
    assert not gaps, "Review newly uncovered range before publication"
    save(D / "radius.json", result)
    save(D / "margins.json", dict(checked=checks, gaps=gaps))
    save(DOC / "summary.json", dict(label=LABEL, cards=cards, coverage=rows))
    lines = [
        "# Coverage by method through #684",
        "",
        "Complete refers only to the stated schedule. Partial includes bounds, missing inputs and limited shortlists. Not run means no documented run for that cell. State totals recur for context and must not be added. The 560 frozen rankings use #611 source tags, including missing county fields and a WA-tagged Sweet Grass record. The benchmark remains in Montana. No rank counts are inferred from operating or owner data.",
        "",
        "State | Region | S2 | S2-P | Forest corners | Rank lanes | Dossiers | PR evidence",
        "---|---|---|---|---|---|---|---",
    ]
    for r in rows:
        links = " ".join(
            f"[#{i}](https://github.com/Horizon88/land-app/pull/{i})" for i in r["prs"].split()
        )
        lines.append(" | ".join([*list(r.values())[:-1], links]))
    (D / "coverage.md").write_text("\n".join(lines) + "\n")
    print(len(rows), len(checks), sum(x["strict62_n"] == 6 for x in result["rows"]), u.guard())


if __name__ == "__main__":
    publish()
