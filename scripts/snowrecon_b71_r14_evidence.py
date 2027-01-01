"""Separate winter service, title and historical use from the straight road gate."""

from snowrecon_b71_r14_sources import *
from snowrecon_b71_r14_greedy import info, current


def sites14():
    rows = []
    for x in prev()["sites"][:3]:
        rows.append((K, x["id"], x, x["gate"], x["vote"]["median"], x["road"]["m"], x["mapped"]))
    a = read(inp.B71_R10)["rows"][0]
    b = read(OLD + ".json")["forest"]["expansions"][0]
    five = read(T / "five")
    rows.extend(
        [
            ("15225", a["shape"], a, a["gate"], a["vote"]["median"], a["road"]["m"], a["rule10"]),
            ("15225", b["shape"], b, five["route"]["gate"], b["median"], b["road"], b["mapped"]),
        ]
    )
    results = []
    for k, h, x, gate, median, road, m in rows:
        north = k == K
        checks = []

        def note(topic, status, reason, refs):
            checks.append(dict(topic=topic, status=status, reason=reason, sources=refs.split()))

        if north:
            note(
                "Winter service",
                "unresolved",
                "The December town bulletin (p. 3) identifies 91.1 km of plowed municipal roads out of 193.9 km. The Route 112 chain rule and priority notices do not identify continuous clearing from these lots. No new closure endpoint pair matches the connectors. The priority page timed out and the prefectural office returned 403.",
                "yDecember.pdf chain roadworks roadY mlitY priority yRoutes.pdf yRoadOffice",
            )
            note(
                "Access rights",
                "unresolved",
                "The assembly record index and town notices give no certified parcel-to-road match. The ordinance page was unavailable.",
                "minutesY yCouncil yPress yOrdinances",
            )
            note(
                "Seasonal operation",
                "resolved",
                "The town announced the December 24 safety ceremony at Nishikawa Chomin (Mazawa). Opening depended on snow. Keep the hill in the operating screen.",
                "yLaunch.pdf yOpen",
            )
            note(
                "Former use",
                "unresolved",
                "The ski notice does not establish a former footprint here. No identifiable historic imagery was returned for the additional samples.",
                "yTour yLaunch.pdf",
            )
        else:
            note(
                "Winter service",
                "unresolved",
                "Niigata lists Route 252 from 末沢 to the Fukushima boundary at 六十里越, Route 352 from 駒ノ湯入口 to 銀山平 (石抱橋), and the Silver Line from 下折立 to 八崎. None identifies these approach endpoints. The December 10 bulletin does not verify plowing along this route.",
                "route252 route352 silver nBulletin.pdf roadN mlitN",
            )
            note(
                "Access rights",
                "unresolved",
                "No matching municipal designation, forest or farm road permit or private access grant was found in the assembly questions or bulletin.",
                "nAssembly nCouncil nPress nBulletin.pdf",
            )
            note(
                "Seasonal operation",
                "resolved",
                "The local 2026–27 four-area guide includes Suhara. Its listing alone cannot establish the extent of resort land.",
                "nGuide niigataTour",
            )
            note(
                "Former use",
                "unresolved",
                "The current area guide does not document closure or boundaries for 越後アクシオム. The additional aerial samples returned no images.",
                "nGuide nBulletin.pdf",
            )
        note(
            "Title and club interests",
            "unresolved",
            "Public recreation sources do not establish title, club interests, deed limits, assessed value or availability for sale. No registry request or grouping.",
            "yLaunch.pdf" if north else "nGuide",
        )
        if h == prev()["sites"][0]["id"]:
            assert all(info(current(u))[0] == "empty" for u in x["hazard"]["missingKeys"])
            note(
                "Runout",
                "unresolved",
                "Both elevation keys returned empty again. The upstream coverage gap remains unresolved (no DEM1A).",
                " ".join(x["hazard"]["missingKeys"]),
            )
        seg = [
            dict(way=t["way"], kind=t["highway"], start=t["start"], end=t["end"])
            for t in gate["segments"]
        ]
        for i, length in enumerate(gate["connectors"]):
            seg.append(dict(kind=["Base gap", "Road gap"][i], metres=length))
        for t in seg:
            t.update(access="unresolved", winter="unresolved")
        assert not m["inside"] and not m["buildings"][0]
        cuts = read(T / ("survey" + k))
        results.append(
            dict(
                k=k,
                id=h,
                group=x["group"],
                median=median,
                road=road,
                travel=x["travel"],
                status="survey pass, registry check pending",
                segments=seg,
                routeM=gate["metres"],
                areas=m["areas"],
                checks=checks,
                images=read(T / "photoindex")[h],
                overlaps={i: cuts[str(i)] for i in x["group"] if str(i) in cuts},
            )
        )
    return results


if __name__ == "__main__":
    write(T / "sites14", sites14())
