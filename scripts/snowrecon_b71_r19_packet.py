"""One town judgement with source-specific alternatives. Never join distinct hills."""

from pathlib import Path
import json, os
from collections import defaultdict
from hashlib import sha256


def read(p):
    return json.loads(Path(p).read_bytes())


def prior(i):
    return read(f"docs/snowrecon_b71_r{i}.json")


def trim(flow):
    return dict(
        cat=flow["cat"],
        stats=flow["stats"],
        missingKeys=flow["missingKeys"],
        segments={
            k: dict(
                raw=t["raw"]["releaseM2"],
                adjusted=t["open"]["releaseM2"] if t.get("open") else None,
                **{i: t[i] for i in ["edge", "void", "missing", "sustained"]},
            )
            for k, t in flow["segments"].items()
        },
    )


def rules(d):
    f = d["risk"]
    m = d["mapped"]
    safe = not f["missingKeys"] and all(
        r["adjusted"] is not None and not any(r[i] for i in ("edge", "void", "missing"))
        for r in f["segments"].values()
    )
    travel = all(t["mapped"] is not None for t in d["travel"].values())
    checks = [
        (
            True,
            f"{len(d['neighbours'])} neighbouring lots within 5 m. See overlap areas, depth and width below.",
            "MOJ and MLIT · #668",
        ),
        (
            False,
            f"Grouping unknown. {len(d['lots'])} lots. Off-repo lookup and cost not requested.",
            "Public boundaries only",
        ),
        (
            True,
            "Lift, return, base, cat route and approach shown together. Dashed gaps are unverified.",
            "DEM1A, OSM and GSI rdcl",
        ),
        (
            safe,
            "Steep ground is a penalty. Check the approach separately from the descent. "
            + (
                "Model coverage complete."
                if safe
                else "Missing terrain or forest data leaves exposure unresolved."
            ),
            "Run 143 A4 and WorldCover",
        ),
        (
            True,
            f"Return shortfall {d['gap']} m. Base snow {d['base']['cm']} cm against {d['base']['required']} cm.",
            "Native CR-B and Honshu snow mesh",
        ),
        (True, "US lidar rule only. Native DEM1A used here.", "GSI"),
        (
            False,
            "US rule. Title type, deed restrictions, sale, winter clearing, permits and crossing rights unknown. See conservation areas below.",
            "MLIT and town evidence",
        ),
        (
            True,
            "Standing gates retained. No change to ranking policy.",
            "Sweet Grass, Rule 10 and #668 controls",
        ),
        (
            travel,
            "Seven destinations. Unavailable paths stay unknown.",
            "Pinned access inventory and directed OSM network",
        ),
        (
            False,
            f"No site hit. Buildings on site / in 500 m ring {m['buildings']}. Club ties, leases, former extent and assessed value unknown. Imagery presence only.",
            "OpenSkiMap and OSM",
        ),
    ]
    return [
        dict(rule=i, status="resolved" if ok else "unknown", finding=text, source=src)
        for i, (ok, text, src) in enumerate(checks, 1)
    ]


def key(d):
    return (
        d["unknown"],
        round(d["distance"], 2),  # Rank at centimetre precision only.
        -d["median"],
        len(d["lots"]),
        d["view"] is None,
        d["view"],
        d["id"],
    )


def build(C):
    z = read(C / "checked")
    old = prior(18)
    n = prior(13)
    new = read(C / "newSite")
    z["bounds"] = read(C / "bounds")
    z["approach"] = read(C / "lines")
    z["accessScreen"] = new["accessScreen"]
    z["pins"] = dict(osm=new["osm"], layers=new["pins"], ski=old["site"]["skiPin"])
    oldLots = read("docs/snowrecon_r167_census.json")["ids"]
    assert not set(new["lots"]).intersection(oldLots)
    z["scope"]["additional"] = sorted(new["lots"])
    towns = defaultdict(list)

    def add(k, h, source, a, lots, near, mapped, route, descent, flow, travel, land):
        assert not mapped["inside"] and not mapped["buildings"][0]
        d = dict(
            id=h,
            source=source,
            lots=lots,
            neighbours=near,
            land=land,
            mapped=mapped,
            travel=travel,
            risk=trim(flow),
            route=route,
            descent=descent,
            view=a.get("view"),
            **{i: a[i] for i in ("lift", "median", "p25", "votes", "distance")},
        )
        d["base"] = a.get("base", a.get("snow"))
        d["gap"] = a.get("discretion", 0)
        d["rules"] = rules(d)
        d["unknown"] = sum(t["status"] == "unknown" for t in d["rules"])
        d["verdict"] = "survey pass, rule-10 registry check pending"
        towns[k].append(d)

    s = old["site"]
    l = s["land"]
    add(
        "02321",
        prior(17)["ranked"][0],
        18,
        s["primary"],
        s["hashes"],
        {i: t for i, t in l["lots"].items() if t["state"] not in ["selected", "access only"]},
        s["mapped"],
        l["route"],
        s["descent"],
        s["flow"],
        l["travel"],
        s["parcels"],
    )
    for t in n["sites"]:
        lots = {i: x for i, x in t["land"]["lots"].items() if x["member"]}
        near = {
            i: dict(gap=x["gap"], clips=x["cuts"])
            for i, x in t["land"]["lots"].items()
            if not x["member"] and x["gap"] is not None and x["gap"] <= 5
        }
        a = dict(t["vote"], distance=t["road"]["m"], lift=t["lift"], discretion=t["discretion"])
        travel = {
            i: dict(
                place=name,
                km=m,
                mapped=None if t["routes"][i]["km"] is None else t["routes"][i]["km"] * 1000,
                reason=t["routes"][i]["reason"],
            )
            for i, (name, m) in t["travel"].items()
        }
        add(
            "06322",
            t["id"],
            13,
            a,
            list(lots),
            near,
            t["mapped"],
            t["gate"],
            t["vote"]["reference"],
            t["hazard"],
            travel,
            dict(
                zones=t["land"]["zones"],
                members={i: dict(lot=x["number"], clips=x["cuts"]) for i, x in lots.items()},
            ),
        )
    # The earlier trio has a full drawing. Its four- and five-lot extensions are controls only.
    h, a = next((h, t) for h, t in old["inherited"].items() if "hazard" in t)
    x = read(C.parent / "lane15" / ("risk" + h) / "routed")[0]
    assert (
        x["road"]["m"] == a["distance"]
        and x["trial"]["median"] == a["median"]
        and x["lift"] == a["lift"]
    )
    travel = {
        i: dict(place=name, km=m, mapped=x["route"][i].get("metres"), reason=x["route"][i].get("reason"))
        for i, (name, m) in x["travel"].items()
    }
    add(
        "15225",
        h,
        15,
        a,
        a["hashes"],
        a["perimeter"],
        a["mapped"],
        a["route"],
        x["trial"]["reference"],
        a["hazard"],
        travel,
        prior(15)["trio"]["overlaps"],
    )
    for k, site, rows, source in [
        ("06322", old["surveys"]["06322"], old["groups"]["original"]["results"], 18),
        ("15225", old["surveys"]["15225"], old["groups"]["more"]["results"], 18),
        ("15225", new, z["proofs"]["results"], 19),
    ]:
        for h in site["picks"]:
            t = site["variants"][h]
            near = {i: dict(gap=m, clips=site["lots"][i]["clips"]) for i, m in t["neighbours"].items()}
            add(
                k,
                h,
                source,
                rows[h],
                t["lots"],
                near,
                t["mapped"],
                t["route"],
                t["descent"],
                t["flow"],
                t["travel"],
                {i: site["lots"][i] for i in t["lots"]},
            )
    z["packet"] = {}
    for k, items in towns.items():
        items.sort(key=key)
        z["packet"][k] = dict(selected=[d["id"] for d in items[:3]], drawings=items)
        print(
            k, [(d["source"], d["id"][:6], d["unknown"], d["distance"], d["median"]) for d in items[:3]]
        )
    z["controls"] = dict(
        old["controls"],
        five=old["five"],
        north=n["sites"][0]["vote"]["median"],
        northRoad=n["sites"][0]["road"]["m"],
        older=[old["groups"]["original"]["results"][h]["distance"] for h in old["older"]],
        strict=next(
            t
            for a in old["groups"]["more"]["results"].values()
            for t in a.get("starts", [])
            if t["median"] == 150.65099130508008
        ),
    )
    z["accessNotes"] = {
        "02321": "Route 30 closes over 6.9 km from 鰺ヶ沢町芦萢町 to 鰺ヶ沢町長平町. The junction is unlocated in that description. October minutes (ref1 p. 7) record a bus diversion after the 中村長平線 closure. The forest road rules (ref3) do not identify the connector. No segment clearing confirmed.",
        "06322": "The earlier closure list covers 志津 to the district boundary and 姥沢 to 志津. June minutes (ref6 p. 27) describe the forest road ledger and widening conditions. Neither establishes a right of passage or winter clearing here.",
        "15225": "City guidance (ref8) describes dispatch at 10 cm. The council bulletins (ref12 and ref13) do not establish track access. The new mapped approach crosses three downhill pistes and two chairlift lines on the map. Six crossed parcels intersect ski infrastructure. Crossing rights, grade separation and winter use are unknown.",
    }
    Path("docs/snowrecon_b71_r19.json").write_text(
        json.dumps(z, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    build(Path(os.environ["SNOWRECON_SCRATCH"]) / "lane19")
