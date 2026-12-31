"""Offline Honshu evidence report. No search, tier changes or site allocation."""

import argparse
from collections import Counter, defaultdict
import json

import snowrecon_inputs as inputs
from snowrecon_honshu_ledger import encode, fingerprint

OUT = "docs/snowrecon_honshu_closeout.json"
THRESHOLDS = (150, 145, 140, 135, 130, 120)
BAND = "unresolved_near_miss"


def read(name):
    return json.loads((inputs.ROOT / f"docs/snowrecon_honshu_{name}.json").read_bytes())


def gap_classes(rows):
    counts = Counter()
    for r in rows:
        shares = r["share_pct"]
        kinds = [k for k in ("absent", "nodata_pixels", "fetch_error") if shares[k] > 0]
        counts["+".join(kinds) or "unclassified"] += 1
    return dict(counts)


def gap_summary(towns):
    totals = Counter()
    for t in towns.values():
        totals.update(t["gap_classes"])
    return dict(no_dem1a=sum(totals.values()), gap_classes=dict(totals), towns=towns)


def pools(amx, belt, triage):
    north = {}
    for code, t in amx.items():
        missing = {
            str(i) for i, (_, r) in enumerate(t.get("assemblies", [])) if r["first_stop"] == "no_dem"
        }
        gaps = triage["towns"].get(code, {})
        if missing != gaps.keys():
            raise ValueError(f"AMX / DEM5A index mismatch in {code}")
        if missing:
            north[code] = dict(
                name=t["name"], no_dem1a=len(gaps), gap_classes=gap_classes(gaps.values())
            )
    if north.keys() != triage["towns"].keys():
        raise ValueError("unmatched DEM5A town")
    south = {}
    deferred = {}
    for t in belt:
        rows = [r for _, _, r in t["assemblies"]]
        stops = Counter(r["first_stop"] for r in rows)
        south[t["code"]] = dict(
            name=t["name"],
            assemblies=len(rows),
            no_dem1a=stops["no_dem1a"],
            gap_classes=gap_classes(r["coverage"] for r in rows if r["first_stop"] == "no_dem1a"),
            unresolved_roots=sum(r[2] == BAND for r in t["roots"]),
            unresolved_assemblies=stops[BAND],
        )
        for stop in sorted(stops):
            if stop.startswith("deferred_"):
                deferred.setdefault(t["code"], {})[stop] = [
                    i for i, r in enumerate(rows) if r["first_stop"] == stop
                ]
    return dict(
        amx=dict(
            gap_summary(north),
            tile_counts=triage["tile_counts"],
            tile_share_pct={
                kind: 100 * count / sum(triage["tile_counts"].values())
                for kind, count in triage["tile_counts"].items()
            },
        ),
        belt_sweep=dict(
            gap_summary(south),
            unresolved_roots=sum(t["unresolved_roots"] for t in south.values()),
            unresolved_assemblies=sum(t["unresolved_assemblies"] for t in south.values()),
        ),
        deferred_indexes=deferred,
        deferred=sum(len(ids) for t in deferred.values() for ids in t.values()),
        trace="Zero-based town assembly indexes. AMX no_dem joins DEM5A towns by code/index. "
        "Tile shares use all audited z17 tiles. Belt first_stop no_dem1a uses coverage.share_pct. "
        "Classes count assemblies with positive gap shares. "
        "Unresolved near misses use root stop and assembly first_stop separately.",
    )


def windows(closed, requests, sweep):
    archives, arbitrary = [], []
    for r in closed["rows"]:
        d = r["diagnosis"]
        item = dict(site=r["site"], code=d["code"], town=d["town"])
        if d["reason"] == "archive_unavailable":
            archives.append(dict(item, missing=r["coverage"]["missing"], first_stop=r["first_stop"]))
        if d["category"] == "b":
            known = requests.get(d["code"], {})
            counts = {a: len(known[a]) if a in known else None for a in d["arbitrary"]}
            arbitrary.append(dict(item, district_counts=counts))
    probes = json.loads((inputs.ROOT / "scripts/snowrecon_honshu_amx_sources.json").read_bytes())["ckan"]
    return dict(
        sweep_cache_missing={
            c: "山形市"
            for c, t in sweep["towns"].items()
            if t["status"] == "pinned_cache_missing" and c == "06201"
        },
        ckan=[dict(utc=z, status=s) for z, s in probes["probes"]]
        + [{k: sweep["resume"]["ckan"][k] for k in ("utc", "status")}],
        unavailable_count=len(archives),
        unavailable=archives,
        arbitrary_count=len(arbitrary),
        arbitrary=arbitrary,
        basis="Closed resort windows. Missing archives refer to the pinned search. "
        "CKAN probes are catalogue observations, not per-window results. "
        "地番 counts use exact code and district matches in mojgaps.requests. "
        "Null means unpublished. Repeated districts are not additive or located parcels.",
    )


def eligible(v):
    return all(
        v.get(k) is not None and v[k] >= minimum
        for k, minimum in (("relief_m", 150), ("median_m", 120), ("p25_m", 110))
    )


def measured(source, code, town, columns, selected):
    """Decode published rows only. Lot indexes are local to one inventory."""
    amx = source == "amx"
    checks = (
        {int(i): r for i, r in town.get("lot_checks", {}).items()}
        if amx
        else {r[0]: dict(zip(columns["lots"], r)) for r in town["lots"]}
    )
    for i, row in enumerate(town.get("assemblies", [])):
        if amx:
            ids, v = row
            if not eligible(v):
                continue
            key = fingerprint(
                code, [{"所在": town["lot_table"][j][1], "地番": town["lot_table"][j][2]} for j in ids]
            )
        elif source == "sweep":
            key, ids, stop, values = row
            if stop not in ("return", "registry", "steep"):
                continue
            v = dict(zip(columns["evidence"], values))
            v.update(first_stop=stop, snow_g02_22_v2=town["cells"][v["cell"]]["snow_g02_22_v2"])
        else:
            key, ids, v = row
        if not eligible(v):
            continue
        lots = [checks[j] for j in ids]
        mapped = all(l.get("resort", l.get("resort_fraction")) <= 0.1 for l in lots)
        if amx:
            mapped &= all(town["lot_table"][j][-1]["subdivision"] == "unknown" for j in ids)
        if source == "belt_sweep":
            mapped &= not any(l["buildings"] and l["residential_m2"] for l in lots)
        boundary = all(
            max(l.get("a13_depth", l.get("a13_depth_m")), l.get("gis_depth", l.get("gis_depth_m"))) <= 5
            and not l.get("contract", l.get("contract_10m"))
            for l in lots
        )
        # These first stops follow the low-on-base check in the measurement pipeline.
        other = (
            v["first_stop"] in ("return", "registry", "steep", "needs_moj2026")
            and v["snow_g02_22_v2"] == "pass"
            and v["road_m"] <= 1000
            and boundary
        )
        yield dict(
            source=source,
            code=code,
            index=i,
            key=key,
            lots=ids,
            selected=selected.get(key),
            mapped_screen=other and mapped,
            rule10="unknown" if mapped else "mapped_stop",
            snow=v["snow_g02_22_v2"],
            relief_m=v["relief_m"],
            median_m=v["median_m"],
            p25_m=v["p25_m"],
        )


def components(rows, edges):
    """Join shared lots, published intersections and previously selected sites transitively."""
    groups = []
    for r in rows:
        scope = r["source"], r["code"]
        tags = {("key", r["key"])}
        if r["selected"]:
            tags.add(("key", r["selected"]))
        for j in r["lots"]:
            tags.add((scope, j))
            tags.update((scope, e) for e in edges[scope].get(j, ()))
        members = [r]
        for old, group in groups.copy():
            if tags & old:
                groups.remove((old, group))
                tags.update(old)
                members.extend(group)
        groups.append((tags, members))
    return [group for _, group in groups]


def sensitivity(rows, edges, paired):
    results = []
    for threshold in THRESHOLDS:
        floor = threshold - 10 if paired else 140
        passing = [r for r in rows if r["median_m"] >= threshold and r["p25_m"] >= floor]
        sites = components(passing, edges)
        unlocked = [
            g
            for g in sites
            if not any(r["selected"] or (r["median_m"] >= 150 and r["p25_m"] >= 140) for r in g)
        ]
        results.append(
            dict(
                median_m=threshold,
                p25_m=floor,
                vertical_sites=len(sites),
                return_only_sites=len(unlocked),
                mapped_screen_sites=sum(any(r["mapped_screen"] for r in g) for g in unlocked),
                # No published per-lot ownership clearance for these assemblies.
                verified_other_gates_sites=sum(
                    any(r["mapped_screen"] and r["rule10"] == "clear" for r in g) for g in unlocked
                ),
                unions=[sorted(r["key"] for r in group) for group in unlocked],
            )
        )
    return results


def readiness(belt):
    import snowrecon_sugawa as u
    import snowrecon_sugawa_resort_history as history
    from decimal import Decimal
    from snowrecon_access import distance

    follow = belt["sugawa"]
    u.check_actions(follow)
    row = next(r for r in belt["rows"] if r["site"] == u.CORE)
    canopy = inputs.cached_payload(u.CANOPY)
    former = inputs.cached_payload(u.HISTORY)
    access = inputs.cached_payload(u.ACCESS)
    rules = history.screen(former, row["lot_indices"])
    fit = u.s.FITS[0]
    floor = fit["mesh_cm_star"]
    observed = row["snow_g02_22_cm"]
    gap = Decimal(str(floor)) - Decimal(str(observed))
    policy = inputs.policy()
    active = policy.get("regions", {}).get("Tohoku", policy["SNOWRECON_FLOOR_POLICY"])
    u.b.require(
        active == "v1"
        and gap > 0
        and row["snow_g02_22_v2"] == "pass"
        and row["snow_g02_22_v1"] == "fail"
    )
    snow = dict(
        active=active,
        v1_cm=floor,
        v2_cm=fit["floor_v2"]["threshold"],
        shortfall_cm=str(gap),
        line=f"G02-22 {observed} cm: passes Tohoku v2 ({fit['floor_v2']['threshold']} cm), fails the active v1 floor ({floor} cm) by {gap} cm; G02-12 {row['snow_g02_12_cm']} cm.",
        regional_diagnostic=dict(
            region="Hokuriku-Shinetsu", floor_cm=158.5, se_cm=11.45, verdict=u.b.diagnostic(observed)
        ),
        editions={k: v for k, v in row.items() if k.startswith("snow_g02")},
    )
    combos = follow["combinations"]
    ring = []
    for i in follow["neighbours"]:
        lot = follow["lots"][str(i)]
        ids = set(follow["core"]) | {i}
        match = next((r for indices, r in combos if set(indices) == ids), None)
        if match is None:
            t = next(t for t in belt["towns"] if t["code"] == u.CODE)
            match = next(r for _, indices, r in t["assemblies"] if set(indices) == ids)
        ring.append(
            dict(
                index=i,
                rule10=history.screen(former, ids),
                area=lot["所在"],
                number=lot["地番"],
                role=lot["role"],
                shared_m=[length for _, j, length, *_ in row["neighbours"] if j == i],
                expansion={
                    k: v
                    for k, v in match.items()
                    if k
                    in (
                        "tier",
                        "first_stop",
                        "low_on_base",
                        "relief_m",
                        "return_m",
                        "median_m",
                        "p25_m",
                        "road_m",
                        "misses",
                    )
                },
            )
        )
    band = belt["band_140_145"]
    stops = Counter(r["first_stop"] for *_, r in band)
    requests = defaultdict(list)
    for code, n, key, r in band:
        if r["first_stop"] == "no_dem1a" or r["first_stop"].startswith("deferred_"):
            requests[code].append([n, key, r["first_stop"]])
    return dict(
        id=u.CORE,
        registry="hold",
        status="story_regen_pending",
        terrain_tier=row["tier"],
        verdict=(
            rules["verdict"]
            if rules["excluded"]
            else "Active snow floor failed · v2 planning discretion only"
        ),
        sort_last=rules["excluded"],
        snow=snow,
        rule10=rules,
        operating_m=min(x["operating_area_m"] for x in row["rule10"]),
        former_point_from_low_km=distance(row["low"], former["point"]["coordinates"][:2]),
        former_lots=former["lots"],
        assessed_value="unknown",
        ownership="unknown",
        lots=[follow["lots"][str(i)] for i in follow["core"]],
        neighbours=sorted(ring, key=lambda n: (n["rule10"]["excluded"], n["index"])),
        combination_stops=dict(Counter(r["first_stop"] for _, r in combos)),
        terrain=follow["control"],
        routes=row["routes"],
        warning="field avalanche review required",
        canopy=dict(
            classification=canopy["ski_through_canopy"],
            source=canopy["source"],
            lines=canopy["lines"],
            warning=(
                "Ski-through very likely needs clearing, which is not allowed. Site visit decides."
                if canopy["ski_through_canopy"] == "closed"
                else "Site visit decides."
            ),
        ),
        access=access,
        band=dict(
            roots=sum(r[2] == BAND for t in belt["towns"] for r in t["roots"]),
            assemblies=len(band),
            stops=dict(stops),
            requests=dict(requests),
            gap_classes=gap_classes(r["coverage"] for *_, r in band if r["first_stop"] == "no_dem1a"),
            basis="Follow-up to the original coarse screen. Counts below in first_stops and unmeasured preserve #504.",
        ),
    )


def build():
    sweep = read("sweep")
    belt = read("belt_sweep")
    amx = read("amx")
    moj = read("mojgaps")
    pools_by_source = pools(amx["towns"], belt["towns"], read("dem5a"))
    pools_by_source["windows"] = windows(read("closed"), moj["requests"], sweep)
    rows, edges, stops = [], defaultdict(lambda: defaultdict(set)), {}
    bounds = Counter()
    for source, data in (("sweep", sweep), ("amx", amx), ("belt_sweep", belt)):
        selected = {r["key"]: r["selected"] for r in data.get("rows", [])}
        towns = data["towns"]
        if isinstance(towns, list):
            towns = {t["code"]: t for t in towns}
        stops[source] = {}
        for code, town in towns.items():
            counts = Counter(
                a[2] if source == "sweep" else a[-1]["first_stop"] for a in town.get("assemblies", [])
            )
            for a in town.get("assemblies", []):
                if source == "sweep":
                    if a[2] != "return_bound":
                        continue
                    upper = a[3][data["columns"]["evidence"].index("p25_upper_m")]
                elif a[-1]["first_stop"] == "return_bound":
                    upper = a[-1]["p25_upper_m"]
                else:
                    continue
                for threshold in THRESHOLDS:
                    if upper >= threshold - 10:
                        bounds[threshold] += 1
            if counts:
                stops[source][code] = dict(counts)
            hits = list(measured(source, code, town, data.get("columns"), selected))
            if not hits:
                continue
            rows.extend(hits)
            used = {j for r in hits for j in r["lots"]}
            links = town["edges"]
            if source == "amx":
                links = ((int(i), int(j), x) for i, adj in links.items() for j, x in adj.items())
            for i, j, _ in links:
                if i in used and j in used:
                    pair = tuple(sorted((i, j)))
                    for k in pair:
                        edges[source, code][k].add(pair)

    ledger = read("ledger")
    for source, records in (
        ("ledger", ledger["rows"]),
        ("alternatives", ledger["alternatives"]),
        ("corridors_a", read("corridors_a")["rows"]),
        ("corridors_b", read("corridors_b")["rows"]),
        ("mojgaps", moj["rows"]),
    ):
        for i, r in enumerate(records):
            v = r.get("vertical") or {}
            if r.get("dem") == "DEM1A" and not r.get("provisional") and eligible(v):
                rows.append(
                    dict(
                        source=source,
                        code=r["code"],
                        index=i,
                        key=r["key"],
                        lots=[],
                        selected=r.get("site"),
                        mapped_screen=False,
                        rule10="unknown",
                        snow=r["snow_g02_22_v2"],
                        relief_m=v["relief_m"],
                        median_m=v["median_m"],
                        p25_m=v["p25_m"],
                    )
                )
    return dict(
        sugawa=readiness(belt),
        terrain_holds=[
            {
                k: r[k]
                for k in (
                    "site",
                    "key",
                    "tier",
                    "parcels",
                    "registry",
                    "card_pending",
                    "median_m",
                    "p25_m",
                    "misses",
                    "steep_review",
                    "getting_there",
                )
            }
            for r in belt["rows"]
            if r["site"]
        ],
        policy="Information only. No change to 150 m median, 140 m p25 or 5 m discretion. No new tiers.",
        sensitivity=dict(
            basis="Exact DEM1A relief >=150 m, then median and p25 on the same assembly. "
            "Only full published grid statistics, never rounded robustness, weak bounds or DEM5A. "
            "Vertical sites include the baseline. Return-only sites exclude unions already passing "
            "at 150/140 and sites already held under discretion. Fixed p25 varies only the median. Paired varies both with a 10 m offset. "
            "Incomplete grids remain unresolved where their bound permits the scenario.",
            connectivity="Shared fingerprints, selected site, shared lots or published intersections "
            "within each inventory. AMX keys use the ledger fingerprint on lot_table. "
            "Unpublished cross-inventory adjacency is unknown.",
            other_gates="Mapped screen requires snow, road, low on base, boundary and mapped resort "
            "checks on one assembly. It cannot verify resort ownership or exclude all "
            "subdivisions. Verified counts require affirmative Rule 10 evidence.",
            unresolved_bounds_by_paired_median_m={str(t): bounds[t] for t in THRESHOLDS},
            bounds_basis="Assembly counts where first_stop return_bound and p25_upper_m >= paired floor. "
            "These bounds cannot establish a qualifying site.",
            fixed_p25=sensitivity(rows, edges, False),
            paired=sensitivity(rows, edges, True),
            evidence=[r for r in rows if r["median_m"] < 150 or r["p25_m"] < 140],
            existing_sites=[r["site"] for d in (sweep, belt) for r in d["rows"] if r["site"]],
        ),
        first_stops=stops,
        unmeasured=pools_by_source,
        unlock=dict(
            reopening="snowrecon_honshu_reopen.json",
            elevation="1 m data or survey for unmeasured.amx and unmeasured.belt_sweep no_dem1a. "
            "Priority towns are 十日町市, 津南町, 白川村 and 飛騨市. AMX still requires MOJ 2026.",
            archives="MOJ 2026 when accessible for 山形市 and unmeasured.windows.unavailable.",
            survey="地積測量図 or survey for unmeasured.windows.arbitrary.",
            tsukioka=dict(
                site=sweep["site"]["id"], checks=["registry", "prefectural forest", "plowing", "visit"]
            ),
            pending=["Honshu snow floor", "return threshold", "partial-lot base"],
        ),
    )


def check(data):
    # Canonical equality enforces the full nested schema, types and exact source values.
    if encode(data) != encode(build()):
        raise ValueError("unexpected Honshu close-out evidence")


def public_check():
    check(inputs.cached_payload(OUT))


def publish():
    data = inputs.stamped(OUT, build())
    (inputs.ROOT / OUT).write_text(encode(data) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("publish", "check"))
    (publish if parser.parse_args().step == "publish" else public_check)()
