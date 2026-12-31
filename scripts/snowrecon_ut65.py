"""Display-only Utah house evidence and floor checks."""

import time
from datetime import date
from unittest.mock import patch

import requests
import snowrecon_ut63 as a
from snowrecon_ut63 import (
    ID,
    LOTS,
    OLD,
    W,
    f,
    lf,
    n,
    prev,
    read,
    save,
    sh,
    transform,
    u,
)

OUT = a.OUT.parent / "ut65"
BASE = read(a.OUT / (ID + ".json"))


def retry(name, call):
    target = W / name
    with target.open("x") as marker:
        marker.write("attempted")
    time.sleep(2)
    try:
        v = call()
    except requests.RequestException as e:
        v = {
            "status": "rule10_unresolved",
            "error": type(e).__name__,
            "http": getattr(e.response, "status_code", None),
        }
    save(target, v)


def zoning():
    for county, url in a.ZONES.items():

        def lookup(county=county, url=url):
            if county == "Weber":
                shapes = {
                    i: sh.geometry.shape(x["geometry"]) for i, x in read(W / ID).items()
                }
            else:
                trim = read(f.OUT / (f.RICH["id"] + ".json"))["trimmed"]
                shapes = {
                    f.RICH["lots"][0]: transform(
                        a.mt.edge.ll, sh.geometry.shape(trim["geometry_5070"])
                    )
                }
            code = "ZONE_CODE" if county == "Weber" else "Class"
            rows = f.raw(url, [code], sh.union_all(list(shapes.values())).bounds)
            return {
                "zones": {
                    i: [r[code] for r, q in rows if p.intersection(q).area > 0]
                    for i, p in shapes.items()
                }
            }

        retry(county, lookup)

        def subdivision(county=county):
            ids = LOTS if county == "Weber" else a.rich_ids()
            fields = a.attrs(
                lf.sources("UT", county)[0], ["PARCEL_ID", "SUBDIV_NAME"], a.clause(ids)
            )
            return {
                r["PARCEL_ID"]: bool((r["SUBDIV_NAME"] or "").strip()) for r in fields
            }

        retry(county + "-sub", subdivision)


R = read(OUT / "rank.json")["sites"]


def county(r):
    return {"SANJUAN": "SanJuan"}.get(
        r["id"].split("-")[1], r["id"].split("-")[1].title()
    )


def house():
    url = lf.sources("UT", "Weber")[0]
    fields = [
        "PARCEL_ID",
        "CURRENT_ASOF",
        "PRIMARY_RES",
        "HOUSE_CNT",
        "BLDG_SQFT",
        "BLDG_SQFT_INFO",
        "FLOORS_CNT",
        "FLOORS_INFO",
        "BUILT_YR",
        "EFFBUILT_YR",
        "CONST_MATERIAL",
    ]
    data = {v["PARCEL_ID"]: v for v in a.attrs(url, fields, a.clause(LOTS))}
    county = {
        v["PARCEL_ID"]: v
        for v in a.attrs(
            f.ASSESSOR,
            [
                "PARCEL_ID",
                "ASSESSED_YR",
                "NUM_RES_IMPS",
                "NUM_COM_IMPS",
                "TTL_RI_SQFT",
                "TTL_CI_SQFT",
                "TOT_MARKET",
            ],
            a.clause(LOTS),
        )
    }
    with patch.object(lf, "get", a.fetch):
        for i, p in read(W / ID).items():
            save(
                W / (i + ".house"),
                {
                    "state": data[i],
                    "county": county[i],
                    "ms_m2": lf.footprints(p["geometry"]),
                },
            )


def floors():
    for r in R:
        k = r["id"]
        d = a.geom(county(r), r["lots"])
        save(W / k, {i: {"geometry": sh.geometry.mapping(p)} for i, p in d.items()})
        fit = u.fit(r)
        save(W / (k + ".fit"), fit)
        print(k, fit["n"], fit["r2"], fit["floor_m"], flush=True)


def operating():
    d = {i: v for r in R[1:3] for i, v in read(W / r["id"]).items()}
    save(W / "expanded", d)
    save(W / "rule", list(d))
    f.footprints()


MS = (
    "https://www.arcgis.com/sharing/rest/content/items/bb69f10baf334d4c935a0fb23d758f38"
)
NAIP = "https://planetarycomputer.microsoft.com/api/stac/v1/search"


def dates():
    def iso(ms):
        return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))

    d = a.fetch(MS, f="json")
    save(
        W / "ms",
        {
            "source": lf.MS,
            "metadata": MS,
            "layer_release": iso(d["created"]),
            "metadata_modified": iso(d["modified"]),
            "upstream_vintage": "unknown",
        },
    )
    for i, p in read(W / ID).items():
        poly = sh.geometry.shape(p["geometry"])
        d = a.fetch(
            NAIP, collections="naip", bbox=",".join(map(str, poly.bounds)), limit=100
        )
        assert not any(x["rel"] == "next" for x in d["links"])
        items = [
            x
            for x in d["features"]
            if poly.intersection(sh.geometry.shape(x["geometry"])).area > 0
        ]
        latest = max(x["properties"]["datetime"][:10] for x in items)
        save(
            W / (i + ".naip"),
            {
                "source": NAIP,
                "date": latest,
                "tiles": [
                    x["id"]
                    for x in items
                    if x["properties"]["datetime"].startswith(latest)
                ],
            },
        )


def subdivision(r):
    url = lf.sources("UT", county(r))[0]
    fields = ["PARCEL_ID", "SUBDIV_NAME", "HOUSE_CNT", "BLDG_SQFT", "TOTAL_MKT_VALUE"]
    rows = a.attrs(url, fields, a.clause(r["lots"]))
    assert len(rows) == 1
    v = rows[0]
    sub = (v.pop("SUBDIV_NAME") or "").strip()
    v.update(
        source=url,
        named=bool(sub),
        resort_term=any(
            t in sub.upper()
            for t in [
                "SKI",
                "RESORT",
                "CLUB",
                "DEER VALLEY",
                "MAYFLOWER",
                "WASATCH PEAKS",
                "PARK CITY",
                "CANYONS",
                "SUNDANCE",
            ]
        ),
    )
    if sub:
        members = a.attrs(
            url,
            ["HOUSE_CNT", "BLDG_SQFT"],
            "SUBDIV_NAME='" + sub.replace("'", "''") + "'",
        )
        v.update(
            records=len(members),
            building_indicators=sum(
                bool(int(x["HOUSE_CNT"] or 0) or x["BLDG_SQFT"]) for x in members
            ),
        )
    save(W / (r["id"] + ".sub"), v)


HOSTS = {
    "Wasatch": a.SERVICES[0],
    "Summit": "https://maps.summitcounty.org/arcgis/rest/services",
}


def host(c):
    try:
        a.fetch(HOSTS[c], f="json")
    except requests.RequestException as e:
        return {
            "source": HOSTS[c],
            "status": "rule10_unresolved",
            "error": type(e).__name__,
        }
    raise RuntimeError("County service online, recheck full tuple and zoning")


def built(row):
    county = row["county"]
    indicators = [
        int(row["state"]["HOUSE_CNT"] or 0) > 0,
        row["ms_m2"] > 0,
        any(
            county[k]
            for k in ["NUM_RES_IMPS", "NUM_COM_IMPS", "TTL_RI_SQFT", "TTL_CI_SQFT"]
        ),
    ]
    return (
        "conflicting"
        if len(set(indicators)) > 1
        else "present"
        if any(indicators)
        else "none"
    )


def layouts():
    results = {}
    single = OLD["layouts"][LOTS[0]]
    grid = OLD["dem"][single["windows"][0]]
    for key, v in OLD["layouts"].items():
        frame = OLD["dem"][v["windows"][0]]
        assert frame["epsg"] == grid["epsg"] == 32612
        assert (
            frame["bounds"][:2] == grid["bounds"][:2]
            and frame["bounds"][3] == grid["bounds"][3]
        )
        assert len(frame["windows"]) == len(grid["windows"])
        for x, y in zip(frame["windows"], grid["windows"]):
            assert "/Elevation/1m/" in x["url"] and x["url"] == y["url"]
            assert (
                x["window"][:2] == y["window"][:2]
                and x["window"][3] == y["window"][3]
                and x["window"][2] >= y["window"][2]
            )
        assert not v["missing_cells"] and v["exposure"]["source_cell_m"] == 1
        results[key] = dict(
            BASE["layouts"][key],
            grid=v["windows"][0],
            capacity_gain_days=v["days"] - single["days"],
            link_m=v["road_link"]["distance_m"],
            link_shorter_m=single["road_link"]["distance_m"]
            - v["road_link"]["distance_m"],
            connected=v["road_link"]["connected"],
        )
    return results


def weber():
    options = layouts()
    best = a.choose(options)
    assert best == LOTS[0]
    lots = {}
    ms = read(W / "ms")
    lines = [
        f"Weber · fewest lots clearing terrain · {best}",
        "Resort affiliation, legal access and winter service remain unresolved.",
    ]
    for i in LOTS:
        x = read(W / (i + ".house"))
        value = BASE["flags"][i]
        assert x["county"]["TOT_MARKET"] == value["value"]
        lots[i] = dict(
            x,
            improvement_value="not itemized",
            built_on=built(x),
            naip=read(W / (i + ".naip")),
            occupancy="unknown",
            ratio=value["ratio"],
            high_value=value["high_assessed_value"],
        )
        lines.append(
            f"{i} · built_on {built(x)} · {value['ratio']}× same-class median per hectare"
            + (" · high total value" if value["high_assessed_value"] else "")
        )
    assert all(
        x["built_on"] == "conflicting"
        and x["ms_m2"] == 0
        and int(x["state"]["HOUSE_CNT"]) == 1
        and x["county"]["NUM_COM_IMPS"] == x["county"]["NUM_RES_IMPS"] == 0
        for x in lots.values()
    )
    dates = {x["naip"]["date"] for x in lots.values()}
    assert len(dates) == 1
    lines.extend(
        [
            f"Each lot · state house count 1, county improvements 0, value not itemized. Microsoft 0 m² (layer published {ms['layer_release']}).",
            f"Latest NAIP {dates.pop()} · occupancy unknown.",
        ]
    )
    for key, v in options.items():
        lines.append(
            f"{key} · {v['days']} days · {v['return_m']} m return · road link {v['link_m']} m"
        )
    lines.append(
        "All touch a mapped road. The pair adds the most capacity. The third lot shortens the link slightly."
    )
    zoning = {
        c: {
            "source": a.ZONES[c],
            "result": read(W / c),
            "subdivision_source": lf.sources("UT", c)[0],
            "named": read(W / (c + "-sub")),
            "attempts": 1,
            "backoff_s": 2,
            "status": "rule10_unresolved",
        }
        for c in a.ZONES
    }
    return {
        "best": best,
        "houses": lots,
        "footprints": ms,
        "assessor": f.ASSESSOR,
        "lir": lf.sources("UT", "Weber")[0],
        "layouts": options,
        "dem": OLD["dem"],
        "floor_m": BASE["floor_m"],
        "zoning": zoning,
        "lead": False,
        "rule7_source": f"../ut63/{ID}.json#/rule7",
    }, lines


def screen(r):
    op = read(W / "operating")
    i = r["lots"][0]
    check = read(W / "ski")[i]
    layer = read(W / county(r))
    sub = read(W / (r["id"] + ".sub"))
    return {
        "all_uses": op["lots"][i],
        "intersections": read(W / "hits") if r["rank"] == 278 else [],
        "operating": dict(op, lots={i: check}),
        "subdivision": sub,
        "county": layer,
        "verdict": a.verdict(check),
        "irs": a.IRS,
        "irs_records": read(W / "irs"),
        "county_reference": a.screen.BASE,
        "reference_count": BASE["block"]["reference_records"],
        "comparison": "unresolved — no name or full mailing unit on state parcel or LIR layers. Obtain county record, compare to IRS and Weber references in memory, and confirm zoning and official resort boundary.",
    }


def outcome(r, fit, review):
    if r["rank"] in (278, 279):
        assert review
        if review["verdict"].startswith("not a lead"):
            return review["verdict"]
    if u.qualified(fit):
        raise ValueError(
            "New floor requires neighbour ledger and native 1 m measurements"
        )
    return "no_r0_floor"


def publish():
    travel = read(n.ROOT / "docs/snowrecon_access.json")
    cards = {}

    def put(r, data, lines):
        k = r["id"]
        save(
            OUT / (k + ".json"),
            dict(
                r,
                **data,
                travel_km=n.travel(travel, k),
                checked_on=date.today().isoformat(),
            ),
        )
        cards[k] = {"tab": r["tab"], "lines": lines}

    put(a.SITE, *weber())
    for r in R:
        k = r["id"]
        fit = read(W / (k + ".fit"))
        review = screen(r) if r["rank"] in (278, 279) else None
        status = outcome(r, fit, review)
        lines = []
        if review:
            op = review["operating"]["lots"][r["lots"][0]]
            lines.append(
                f"{county(r)} · {review['verdict']} · mapped ski footprint {op['nearest_m']} m away."
            )
            if review["intersections"]:
                assert all(
                    set(v["uses"]) == {"hike", "fatbike"} and not v["linked_areas"]
                    for v in review["intersections"]
                )
                lines.append(
                    "Nearest ski footprint is a 25 m Nordic trail buffer. Two other trail buffers intersect. Both list hiking and fat biking only, with no linked ski area."
                )
            lines.append(
                "County map timed out. Verify the official boundary, zoning and full record before any decision."
            )
            market = review["subdivision"]["TOTAL_MKT_VALUE"]
            if market and market >= lf.ABSOLUTE["total"]:
                lines.append(f"High market value · ${market:,}")
        assert fit["floor_m"] is None
        lines.append(
            f"Rank {r['rank']} · no R0 floor · {fit['n']} stations (minimum 6) · R² {fit['r2']} (minimum 0.4). Terrain unmeasured."
        )
        put(r, {"fit": fit, "rule10": review, "outcome": status, "lead": False}, lines)
    save(OUT / "cards.json", cards)
    u.disk_sample()
    samples = [
        int(line.split()[3]) * 1024
        for line in ((W / "start").read_text() + (W / "disk").read_text()).splitlines()
        if line.startswith("/dev/")
    ]
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "minimum_sample": min(samples),
            "end_free": samples[-1],
            "reserved_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
        },
    )


def overlaps():
    """Separate physical intersections from the 25 m fallback."""
    import json

    from pyproj import Transformer

    project = Transformer.from_crs(4326, 32612, always_xy=True).transform
    parcel = sh.geometry.shape(read(W / R[1]["id"])[R[1]["lots"][0]]["geometry"])
    p = transform(project, parcel)
    targets = {
        r["lots"][0]: transform(
            project, sh.geometry.shape(read(W / r["id"])[r["lots"][0]]["geometry"])
        )
        for r in R[1:3]
    }
    extent = (
        sh.union_all(
            [sh.geometry.shape(x["geometry"]) for x in read(W / "expanded").values()]
        )
        .buffer(4)
        .envelope
    )
    ski = {i: {"nearest_m": float("inf"), "inside": False} for i in targets}
    hits = []
    areas = {}
    for key in ("ski_areas", "lifts", "runs"):
        path = W / key
        if not path.exists():
            path = n.ROOT.home() / ".cache/snowrecon/honshu-retry" / (key + ".geojson")
        with path.open("rb") as stream:
            for line in stream:
                if not line.startswith(b'{"geometry"'):
                    continue
                v = json.loads(line.rstrip(b",\r\n"))
                props = v["properties"]
                if props["status"] != "operating":
                    continue
                if key == "ski_areas":
                    areas[props["id"]] = v["geometry"]["type"] in (
                        "Polygon",
                        "MultiPolygon",
                    )
                    if not areas[props["id"]]:
                        continue
                else:
                    links = [x["properties"]["id"] for x in props["skiAreas"]]
                    if links and not any(areas.get(i) is False for i in links):
                        continue
                g = sh.geometry.shape(v["geometry"])
                if not extent.intersects(g):
                    continue
                q = transform(project, sh.make_valid(sh.force_2d(g)))
                fp = q if key == "ski_areas" else q.buffer(25)
                if key != "runs" or any(
                    "ski" in use or use in ("downhill", "nordic", "skitour")
                    for use in props["uses"]
                ):
                    for i, lot in targets.items():
                        check = ski[i]
                        gap = lot.distance(fp)
                        if gap < check["nearest_m"]:
                            check.update(
                                nearest_m=gap,
                                within_5m=gap <= 5,
                                layer=key,
                                uses=props.get("uses"),
                            )
                        if gap == 0 and lot.intersection(fp).area > 0:
                            check["inside"] = True
                if p.intersects(fp):
                    hits.append(
                        {
                            "uses": props.get("uses"),
                            "linked_areas": len(props.get("skiAreas", [])),
                            "layer": key,
                            "kind": g.geom_type,
                            "gap_m": p.distance(q),
                            "inside_m": p.intersection(q).length,
                            "inside_m2": p.intersection(q).area,
                            "footprint_m2": p.intersection(fp).area,
                        }
                    )
    save(W / "hits", hits)
    save(W / "ski", ski)


def main():
    import subprocess
    import sys

    if sys.argv[1:] == ["publish"]:
        publish()
        return
    if sys.argv[1:] != ["collect"]:
        raise ValueError("collect or publish")
    prev.configure()
    n.guard()
    W.mkdir(exist_ok=True)
    with (W / "bytes").open("x") as stream:
        stream.write("0")
    (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
    save(
        W / ID,
        {
            i: {"geometry": sh.geometry.mapping(p)}
            for i, p in a.geom("Weber", LOTS).items()
        },
    )
    house()
    dates()
    zoning()
    floors()
    for r in R[1:3]:
        subdivision(r)
        save(W / county(r), host(county(r)))
    save(W / "irs", len(a.entities()))
    operating()
    overlaps()
    publish()


if __name__ == "__main__":
    main()
