"""Geometry and non-identifying attributes only. Ownership stays with #481."""

from collect import Q, WORK, flags, t, top, sh, d, patch, requests, guarded, read
from diligence import n
from pathlib import Path
import subprocess, json
from functools import lru_cache

D = Path(__file__).parent
WA = "ab86cda5937f055cd44e7bf9c4d59bcc2362697a"
UT = "30a6e13abec18d181f073304287514fe5bd263bc"
BASE = "6cb0c7f1ed1fbca538c3c084640e6fecd313a1e0"


def pinned(pin, file):
    return json.loads(subprocess.check_output(["git", "show", pin + ":" + file]))


hand = pinned(UT, "docs/snowrecon_us/ut-verify/handoff.json")
iron = "UT-IRON-D-0316-0319-0000"
weber = "UT-WEBER-230440009--230440010"
source = pinned(UT, "docs/snowrecon_us/ut-verify/" + iron + ".json")
UDOT = "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/sn_gdb/FeatureServer/0"
cohort = lru_cache(None)(flags.cohort)


def main():
    Q.mkdir(exist_ok=True)
    if not (WORK / "UT.zip").exists():
        r = guarded(top.dw.PAD_URLS["UT"], timeout=100)
        r.raise_for_status()
        (WORK / "UT.zip").write_bytes(r.content)
    ids = hand[iron]["terrain_only"].split("+")
    where = "PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")"
    raw = flags.query(source["source"], ["PARCEL_ID"], where, True)["features"]
    g = {
        i: sh.union_all(
            [
                sh.make_valid(sh.geometry.shape(f["geometry"]))
                for f in raw
                if f["properties"]["PARCEL_ID"] == i
            ]
        )
        for i in ids
    }
    url = flags.sources("UT", "Iron")[0]
    attrs = flags.query(
        url,
        "PARCEL_ID PROP_CLASS TOTAL_MKT_VALUE LAND_MKT_VALUE PARCEL_ACRES BLDG_SQFT".split(),
        where,
    )["features"]
    checks = {}
    for i, p in g.items():
        a = [f["attributes"] for f in attrs if f["attributes"]["PARCEL_ID"] == i]
        valuations = []
        for v in a:
            try:
                bench = cohort("UT", "Iron", v["PROP_CLASS"], None)["median_per_ha"]
            except (ValueError, KeyError, requests.RequestException):
                bench = None
            total, land = v["TOTAL_MKT_VALUE"], v["LAND_MKT_VALUE"]
            valuations.append(
                flags.valuation(
                    total,
                    v["PARCEL_ACRES"],
                    bench,
                    total - land if None not in (total, land) else None,
                )
            )
        footprint = flags.footprints(sh.geometry.mapping(p))
        built = footprint > 0 or any(v["BLDG_SQFT"] for v in a)
        checks[i] = dict(
            assessment_rows=valuations,
            footprint_m2=footprint,
            built_on="present" if built else "none mapped",
            high_assessed_value=(
                any(v["high_assessed_value"] is True for v in valuations)
                if valuations
                else "unknown"
            ),
        )
    print(
        "flags", [(i, len(v["assessment_rows"])) for i, v in checks.items()], flush=True
    )
    rows = []
    layouts = {}
    for k, union in source["unions"].items():
        parts = k.split("+")
        p = sh.union_all([g[i] for i in parts])
        assert len(union["records"]) == sum(
            f["properties"]["PARCEL_ID"] in parts for f in raw
        )
        rows.append([k, None, None, sh.geometry.mapping(p)])
        row = dict(id=k, lots=parts, state="UT")
        results = {
            (i, m): t.query(Q, *args)
            for i, m, args in top.jobs(row, {("UT", i): g[i] for i in parts})
        }
        layers = top.easements(Q, row, p, results)
        title = {}
        for i in parts:
            for label, suffix, fields in [
                ("Dingell", "FeatureServer", "status,parcel_no_id"),
                ("Recreation", "MapServer", "status,parcelnoid"),
            ]:
                results[i, label] = t.query(
                    Q, t.SITLA + label + "/" + suffix + "/0", fields, g[i].bounds
                )
            title[i] = {
                m: r.get("error")
                or sum(q.intersection(g[i]).area > 0 for q, _ in t.features(r))
                for (j, m), r in results.items()
                if j == i
            }
        crossing = read(D / "crossings.json")[k]
        winter = t.query(
            Q, UDOT, "roadname,routepriority,servicestatus", p.buffer(0.02).bounds
        )
        layouts[k] = dict(
            rule7="checked",
            owner_class="unverified",
            owner_count=None,
            deeds="not_available_public",
            recorder="https://www.ironcountyut.gov/department/recorder",
            county="HTTP 403 per #481, no retry",
            GLO="HTTP 401 per #475, patent unknown",
            exchanges=title,
            easements={j: r["pct"] for j, r in layers.items()},
            coverage=d.coverage(layers),
            crossing=crossing,
            winter="unknown",
            UDOT_box_hits=None if winter.get("error") else len(winter["features"]),
            sale="unknown",
            rule10="owner not checked",
        )
        print(k, crossing, flush=True)
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", rows)]
    )
    for k in layouts:
        layouts[k]["travel"] = n.travel(data, k)
    with patch.object(t, "BASE", BASE):
        sources, matches = t.sales(
            [
                dict(id=i, state="UT", geometry=sh.geometry.mapping(p), lots=[i])
                for i, p in g.items()
            ]
        )
    t.save(
        D / "iron.json",
        dict(
            pin=UT,
            date=t.DAY,
            source=source["source"],
            assessment=url,
            UDOT=UDOT,
            flags=checks,
            layouts=layouts,
            sources=[
                {k: r[k] for k in ["file", "sha256", "refreshed"]} for r in sources
            ],
            sales={
                i: {
                    k: x[k]
                    for k in ["listed_count", "checked_on", "radius_m", "result"]
                }
                for i, x in matches.items()
            },
        ),
    )


if __name__ == "__main__":
    with patch.object(requests, "get", guarded):
        main()
