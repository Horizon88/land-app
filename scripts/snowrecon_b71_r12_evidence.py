"""Replay reference votes and link free evidence to the measured footprint."""

from snowrecon_b71_r12_native import *
from snowrecon_b71_r12_zone import zones
from snowrecon_r153_report import control

P = "docs/snowrecon_b71_r12"


def controls():
    configure()
    base = read(inp.B71_R10)["rows"][0]
    values = {}
    for row in read("docs/snowrecon_b71_r9.json")["rows"] + [base]:
        key = row["id"]
        if row is base:
            g = shape(row["geometry"])
        elif key.endswith(("3c8ed6f366d6", "571aa8673811")):
            g = shape(read(C9)["rows"].get(key, prior[key])["land"]["geometry"])
        else:
            continue
        t = n.native.trial(g, v.source(g, v.tilekeys(g)), [row["lift"]], False, core.local_crs(g))[0]
        assert t["drops"] == row["vote"]["drops"]
        values[key] = t["median"]
    values["tsukioka"] = control()
    assert values["tsukioka"] == read("docs/snowrecon_r153.json")["tsukioka"]
    d = read(T / ("trial" + base["shape"]))
    assert d["lines"][0] == base["lift"] and d["votes"][0]["drops"] == base["vote"]["drops"]
    assert n.road.nearest(d["votes"][0]["base"]["point"])["m"] == base["road"]["m"]
    write(T / "controls12", values)


def evidence():
    parent = read(inp.B71_R10)["rows"][0]
    old = read("docs/snowrecon_b71_r10_free.json")
    log = read(T / "public/log.json")
    for t in log:
        if t.get("status") == 200:
            assert hashfile(T / "public" / t["name"]) == t["sha256"]
    records = []

    def hold(topic, reason, refs):
        records.append(dict(topic=topic, status="unresolved", reason=reason, sources=refs.split()))

    hold(
        "Winter closures",
        "The prefecture describes 1,100 m from 須川 to 向松川 and 900 m within 細野. The second notice gives no endpoints and the first lacks exact limits. Neither description locates the GSI point or the approach inside or outside the closed sections. The detour is Route 252. Marker locations were not used.",
        "restrictions snowoffice ledger region.pdf",
    )
    hold(
        "Plowing",
        "The regional road atlas identifies road classes but does not designate cleared segments. The prefecture’s plan gives dispatch criteria. No plow route map covering this approach was found in the city construction or plan indexes. City dispatch rules do not establish service on a prefectural road.",
        "region.pdf prefecture winterPlan cityplan uonuma citySnow",
    )
    hold(
        "Access classification",
        "The road ordinances and archived municipal notice did not identify either gap. Both current and archived GIS entry pages require accepting terms. Neither was used beyond that screen. No evidence establishes a public, forestry, agricultural or private link.",
        "roads rules ordinanceIndex gis archivedGIS archive archivedRoad archivedLedger",
    )
    hold(
        "Former resort ground",
        "The 1974–78 photos show hillside clearings and tracks. No lift, lodge or identifiable ski run can be attributed to the resort from these views. The undated mosaic shows woodland. Missing historical series and no dated operating-period match leave the former footprint unclear.",
        "tiles former",
    )
    hold(
        "Closure",
        "The municipal council, historic minutes index and tourism ordinances did not verify a closure date or permanent cessation. The minutes search returned 503 twice. The abandoned map point is not a boundary. No verified operator URL was found for an archive lookup.",
        "council minutes oldCouncil councilArchive councilOld tourism former",
    )
    hold(
        "Title and club interests",
        "Registry check pending. Recorded title type, club ties, transfers, deed restrictions and assessed value cannot be established from these public maps. No title request or grouping.",
        "former map",
    )
    hold(
        "Sale status",
        "No sale evidence in the municipal planning material. No outreach or restricted listing search.",
        "history cityplan",
    )
    labels = {
        "gazo1": "1974–1978",
        "gazo2": "1979–1983",
        "gazo3": "1984–1986",
        "gazo4": "1987–1990",
        "ort_old10": "1961–1969",
        "seamlessphoto": "mixed dates",
    }
    imagery = []
    for t in log:
        if not t["name"].endswith(".jpg"):
            continue
        layer = t["name"].split("-")[0]
        imagery.append(
            dict(
                key=t["url"].split("/xyz/")[1],
                years=labels[layer],
                visible="unclear" if t["status"] == 200 else "unavailable",
                status=t["status"],
            )
        )
    # Only public feature classes and public notices. Keep the historical footprint unknown.
    urls = {
        k: dict(url=url, sha256=h, status=200)
        for k, (_, url, h) in zip(
            ["opening", "map", "restrictions", "regional", "citySnow", "winterPlan"], old["sources"]
        )
    }
    urls["former"] = dict(
        url="snowrecon_b71_r6.json", sha256=hashfile(Path("docs/snowrecon_b71_r6.json")), status=200
    )
    pins = [{k: v for k, v in t.items() if k != "free"} for t in log]
    segments = [
        dict(
            way=s["way"],
            kind=s["highway"],
            start=s["start"],
            end=s["end"],
            winter="unresolved",
            closure="unresolved",
        )
        for s in parent["gate"]["segments"]
    ]
    return dict(
        checks=records,
        segments=segments,
        imagery=imagery,
        log=pins,
        prior=urls,
        zones=read(T / "zones"),
        controls=read(T / "controls12"),
        gaps=[dict(m=x, status="unresolved", winter="unresolved") for x in parent["gate"]["connectors"]],
    )


if __name__ == "__main__":
    controls()
    write(T / "free12", evidence())
