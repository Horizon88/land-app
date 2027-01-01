"""Rank only the eleven minimal survey footprints. Keep discretion separate."""

from snowrecon_b71_r13_native import *


def dossier13(q):
    h = q["shape"]
    r = ledger()["results"][h]
    x = read(T / ("route" + h))
    hazard = read(T / ("flow" + h))
    land = read(T / ("land13" + h))
    gate = x["route"]["gate"]
    for t in gate["segments"]:
        t.update(status="unresolved", winter="unresolved")
    mapped = x["rule10"]
    mapped.pop("nearestGeometry")
    assert not mapped["inside"] and not mapped["buildings"][0]
    issues = {
        "Parcel inventory": (
            True,
            "Whole lots, shared edges and all parcels within 5 m.",
            "06322 archive",
        ),
        "Elevation bands": (
            all(b["bounds"].get("missing") == 0 for b in land["lots"].values()),
            "Ranges cover observed native cells only. A missing cell can change the extremes.",
            "GSI DEM1A",
        ),
        "Approach parcels": (
            land["gap"] == 0,
            "Parcel numbers are shown for mapped crossings. Any uncovered length has unknown tenure.",
            "06322 archive and Tohoku OSM",
        ),
        "Operating terrain": (
            True,
            "Seasonal areas including Mount Gassan are included. No mapped operating footprint, piste, lift or subdivision intersects the site.",
            "OpenSkiMap and Tohoku OSM",
        ),
        "Built land": (
            True,
            "No building mapped on the selected lots. See the 500 m ring counts.",
            "Tohoku OSM",
        ),
        "Club ties and value": (
            False,
            "Club interests, development control and high assessed value cannot be excluded by map evidence.",
            "Tohoku OSM and OpenSkiMap",
        ),
        "Former ski use": (
            False,
            "Wooded slopes, clearings and tracks are visible across the 1974–78 frames. No lift, lodge or cleared ski run could be confidently identified on the lots or within 100 m. The later frames were unavailable. No verified closure or operator record linked these footprints to an earlier area.",
            "GSI gazo1 and gazo2, village, tourism, mountain, archive, historic, operator",
        ),
        "Road gate": (
            True,
            "Straight distance to a confirmed public road. The approach includes separate gaps.",
            "GSI public_rdcl",
        ),
        "Access rights": (
            False,
            "The certified route map does not establish a segment match or whether the gaps are public, forest, farm or private links. No permit verified.",
            "ledger and 3056.pdf",
        ),
        "Winter service": (
            False,
            "The prefecture lists 志津 to the district boundary (6,500 m) and 姥沢 to 志津 (5,400 m). Neither description establishes an exact match to this approach. Town winter districts and spring clearing are distinct. No continuous plowed route verified.",
            "closures, winter, snow, 3326.pdf, 3331.pdf, 3332.pdf",
        ),
        "Runout coverage": (
            not hazard["missingKeys"]
            and all(
                not any(t[z] for z in ["void", "edge", "missing"]) and t["open"] != None
                for t in hazard["segments"].values()
            ),
            "D8 release exposure with and without the tree discount. Missing tiles or void contact leave the catchment unresolved.",
            "GSI DEM1A and ESA WorldCover 2021",
        ),
        "Land designations": (
            True,
            "Whole-site layer areas below. Planning overlays do not establish clearing permission.",
            "MLIT A09 A10 A12 A13 A29 A45",
        ),
        "Title and deed": (
            False,
            "Recorded title type, shared control, swap limits and deed restrictions require records outside this free review. No grouping inferred.",
            "Public cadastral geometry and MLIT overlays",
        ),
        "Sale": (False, "No sale verified and no outreach.", "village and tourism"),
        "Travel": (
            all("metres" in t for t in x["route"].values()),
            "Straight distances from the base. Mapped distances exclude gaps. Missing paths remain unresolved.",
            "Pinned access inventory and Tohoku OSM",
        ),
    }
    checks = [
        dict(topic=k, status="resolved" if ok else "unresolved", reason=s, sources=refs)
        for k, (ok, s, refs) in issues.items()
    ]
    routes = {
        k: dict(
            km=t["metres"] / 1000 if "metres" in t else None,
            gaps=t.get("connectors"),
            reason=t.get("reason"),
        )
        for k, t in x["route"].items()
        if k != "gate"
    }
    assert (
        all(x["trial"][k] == r[k] for k in ["median", "p25", "votes"])
        and x["trial"]["base"]["cm"] == r["snow"]
    )
    return dict(
        id=h,
        group=q["group"],
        checks=checks,
        unresolved=sum(not t[0] for t in issues.values()),
        road={k: v for k, v in x["road"].items() if k != "geometry"},
        gate=gate,
        travel=x["travel"],
        mapped=mapped,
        routes=routes,
        images=read(T / "imagekeys")[h],
        hazard=hazard,
        land=land,
        lift=x["lift"],
        vote=x["trial"],
        boundary=r["boundary"],
        discretion=r.get("discretion"),
        verdict="survey pass, rule-10 registry check pending",
    )


def sites():
    cards = sorted(
        map(dossier13, select()),
        key=lambda x: (
            bool(x["discretion"]),
            x["unresolved"],
            -x["vote"]["median"],
            x["road"]["m"],
            len(x["group"]),
            x["id"],
        ),
    )
    for i, c in enumerate(cards):
        c["rank"] = None if c["discretion"] else i + 1
    return cards


if __name__ == "__main__":
    write(T / "sites13", sites())
