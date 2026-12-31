"""Build the two dated evidence packets without changing the live decks."""
from pathlib import Path

from collect import (
    OUT,
    WORK,
    CLOSE,
    RANK,
    TRIO,
    EAST,
    BW,
    PIN,
    HAND,
    ROWS,
    flags,
    top,
    sg,
    sh,
    read,
    t,
)
from screen import BLOCK
from shapely.ops import nearest_points, substring

BASE = "b9b95575b187de49da99604a61e1e814f9c156b5"
DATE = "2026-12-31"


def exact(ids, lookup):
    if set(ids) != set(lookup) or len(ids) != len(lookup):
        raise ValueError("layout mismatch")
    return lookup


def winter():
    data = read(WORK / "roads.json")
    assert not data["plow"] and not data["row"]
    roads = sg.lines()
    gap = sh.LineString(nearest_points(sg.FOOT, sh.Point(roads[0].coords[0])))
    rows = []
    for s in CLOSE["route"]["segments"]:
        i = s["path_index"]
        line = gap if i == -1 else roads[i]
        scale = line.length / (
            sg.PATH["boundary_gap_m"] if i == -1 else sg.PATH["segments"][i]["length_m"]
        )
        piece = substring(line, s["start_m"] * scale, s["end_m"] * scale)
        mid = piece.interpolate(0.5, normalized=True)
        hits = {
            k: r["values"]
            for k in ("county", "on", "off", "MDT")
            for r in data[k]
            if sh.geometry.shape(r["geometry"]).buffer(12).distance(mid) < 1e-6
        }
        designated = i == len(roads) - 1 and "on" in hits and "MDT" in hits
        rows.append(
            dict(
                path_index=i,
                length_m=s["length_m"],
                start_m=s["start_m"],
                end_m=s["end_m"],
                inventory=hits,
                prior_match=hits == s["inventory"],
                winter="MDT designated" if designated else "unknown",
                legal=s["legal"],
            )
        )
    assert len(rows) == 18 and [r["winter"] for r in rows].count("MDT designated") == 1
    return dict(
        segments=rows,
        total_m=CLOSE["route"]["total_m"],
        method="12 m centerline match at each interval midpoint. Only the last highway interval has verified service.",
        mvum="pending_retry (data.fs.usda.gov)",
        sources={k: sg.maps()[k][0] for k in data},
    )


def packets():
    for county, keys in [("sweet_grass", [RANK, TRIO]), ("broadwater", [BW])]:
        file = county + ".md"
        prior = (OUT.parent / "top5-pair" / file).read_text()
        assert "unsent" in prior
        questions = {}
        for line in prior.splitlines():
            if line.startswith("| ") and not line.startswith("| Office"):
                office, _, item, question, origin = [
                    v.strip() for v in line.strip("|").split("|")
                ]
                assert item not in questions
                questions[item] = (office, question, origin)
        assert len(questions) == 7
        sweet = county == "sweet_grass"
        if sweet:
            detail = "For the South Crazy exchange, locate SER-25-2022-0004 and distinguish the reported one-cabin exception, commercial restriction and 1.03-acre no-disturbance reservation from the mapped cultural easement. Reference dispatch feature 388, C049011A and C000045A. Retain the prior recorder search in sections 5, 7, 8, 9 and 17."
            additions = {
                "winter road": "Include the 18 benchmark intervals and the east lot approach separately.",
                "owner type": "Please verify any recorded plat and refer resort or club zoning and current ski permits to the appropriate offices.",
                "subsurface": "Reconcile the federal reservation flag with current recorded interests.",
            }
        else:
            detail = "Include the original parent on its own and with the western lot. Verify the mapped grant on the approach to MDT C000014E, including any right over federal land."
            additions = {
                "winter road": "Distinguish the parent approach from the pair's 33 crossing intervals.",
                "legal access": "Please confirm whether the grant covers the added western parcel.",
            }
        body = [
            prior.splitlines()[0],
            "",
            f"Consolidated replacement for the [earlier packet](../top5-pair/{file}). Do not send both. Route each row only to the indicated office. Omit personal details and quote fees in advance. No broker contact verified.",
            "",
            detail,
            "",
        ]
        if not sweet:
            body += [
                "- Existing parent · "
                + HAND["site"]
                + " · "
                + HAND["layout"].split("+")[1]
            ]
        for k in keys:
            body.append("- " + k + " · " + " + ".join(ROWS[k]["lots"]))
        body += [
            "",
            "[Interval evidence](review.json) · each question applies to the above parcel sets.",
            "",
            "| Office | Open item | Request | Earlier source |",
            "|---|---|---|---|",
        ]
        for item, (office, q, origin) in questions.items():
            body.append(
                f"| {office} | {item} | {(q+' '+additions.get(item,'')).strip()} | #461, {origin} |"
            )
        (OUT / file).write_text("\n".join(body) + "\n")


def verdict(checks):
    if any(c["outcome"] == BLOCK for c in checks):
        return BLOCK
    return (
        "clear"
        if checks and all(c["outcome"] == "clear" for c in checks)
        else "unresolved"
    )


def publish():
    assert HAND == top.pinned(PIN, "data/snowrecon_us_broadwater5/handoff.json")
    current = read(WORK / "travel")
    broad = top.pinned(PIN, "data/snowrecon_us_broadwater5/comparison.json")
    assert broad["best"] == HAND["layout"] and broad["existing_screen"]["layout"] == BW
    assert current[BW]["km"] == HAND["getting_there_km"]
    assert (
        CLOSE["same_owner"]
        and len({broad["ledger"][l]["block"] for l in ROWS[BW]["lots"]}) == 1
    )
    screen = read(WORK / "screen")
    approach = read(WORK / "chain")
    road = read(top.DD / (BW + ".access.json"))["winter_road_evidence"]
    approach["terminal"] = road["segments"][-1]["route"]
    approach["unknown_m"] = sum(
        v["length_m"] for v in approach["crossings"] if v["winter"] == "unknown"
    )
    approach["MDT"] = road["sources"]["MDT"]["url"]
    approach["parent_unknown_m"] = broad["approach_unverified_m"]
    approach["winter"] = "unknown"
    references = {
        p.stem: read(p) for p in sorted(WORK.glob("*.status")) if p.stem != "cadastral"
    }
    results = {}
    for k, r in ROWS.items():
        raw = read(WORK / k)
        lots = exact(r["lots"], raw["lots"])
        assert current[k]["km"] == top.travel(
            read(Path("docs/snowrecon_access.json")), k
        )
        for l, rec in lots.items():
            rec["flags"] = read(WORK / r["county"])[l]
            if k != BW:
                rec["recorder"] = sg.CLERK
                rec["rule10"] = screen["lots"][l]
                if not screen["complete_postal_refs"]:
                    rec["rule10"]["map_postal_match"] = None
            rec["glo_query"] = references["glo-" + l]["url"]
            rec["scope"] = "section evidence only"
        if k == BW:
            m = broad["layouts"][HAND["layout"]]
            status = broad["existing_screen"]["result"]
            exposure = m["exposure"]
            legal = approach["legal"]
            source = PIN
        else:
            m = CLOSE["layouts"]["base-east" if k == RANK else "base-north-west"]
            assert sorted(m["lots"]) == sorted(lots)
            status = verdict([v["rule10"] for v in lots.values()])
            exposure = read(Path("data/snowrecon_us_exposure/measurements.json"))[
                "sites"
            ][k]
            legal = "unknown"
            source = BASE
        assert raw["sale"]["radius_m"] == 250 and raw["sale"]["listed_count"] == 0
        checks = {
            name: dict(checked=True, value=value)
            for name, value in {
                "owner type": dict(
                    category=CLOSE["owner_type"] if k != BW else HAND["owner_class"],
                    count=1,
                ),
                "deed and exchange limits": "not_available_public",
                "conservation easements": raw["coverage"],
                "legal access": legal,
                "winter road": "unknown",
                "sale status": "unknown",
                "subsurface": "title unknown, see per-lot mineral_pct",
            }.items()
        }
        terrain = {
            key: m[key]
            for key in ("vertical_m", "return_m", "days", "road_m", "steep_max_run_m")
        }
        terrain.update(
            over35_pct=m.get("pct_35p", m.get("steep_pct")), exposure=exposure
        )
        results[k] = dict(
            **raw,
            checks=checks,
            rule10=status,
            travel=current[k],
            terrain=terrain,
            revision=source,
        )
    patent = CLOSE["title"]["glo"][EAST[0]]["rows"][0]
    assert patent["accession"] == "SER-25-2022-0004" and patent["us"] == "Yes"
    screen.pop("lots")
    assert all(v["prior_match"] for v in winter()["segments"])
    t.save(
        OUT / "review.json",
        dict(
            date=DATE,
            roles={
                "ranked": RANK,
                "benchmark": TRIO,
                "base_east": RANK,
                "broadwater": BW,
            },
            layouts=results,
            approaches=dict(
                benchmark=winter(),
                broadwater=approach,
                ranked="../top5-dd/" + RANK + ".json",
            ),
            historical_patent=patent,
            benchmark_cultural_pct=CLOSE["easements"]["easement_pct"],
            osm=screen,
            sources=references,
            cadastral=t.DNRC,
            footprints=flags.MS,
        ),
    )
    packets()


if __name__ == "__main__":
    publish()
