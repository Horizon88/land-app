"""The original and expanded Uonuma approaches have separate endpoints."""

from snowrecon_b71_r15_sources import *


def evidence15():
    f = fourteen()
    trio, five = f["sites"][-2:]
    old = read(OLD + ".json")
    b = old["forest"]["expansions"][0]
    assert b["shape"] == five["id"] and set(trio["group"]) < set(five["group"])
    assert b["median"] == 193.4740179638953 and b["road"] == 741.1037581603414
    assert round(b["lift"]["gain_m"], 2) == 146.98
    assert b["boundary"]["protection"] == dict(width=2.837257811503391, m2=167.4247231352381)
    assert read(T / "checks14") == f["controls"]
    assert five["overlaps"]["218774"]["cuts"] == old["correction"]["control"]
    log = read(W / "public/log.json")
    prior = source.seen | {x["url"] for x in f["public"]}
    assert len({x["url"] for x in log}) == len(log) <= 40
    for x in log:
        assert x["url"] not in prior
        if x.get("status") == 200:
            assert hashfile(W / "public" / x["name"]) == x["sha256"]
    notes = []

    def add(topic, status, detail, refs):
        assert set(refs.split()) <= {t["name"] for t in log}
        notes.append(dict(topic=topic, status=status, detail=detail, sources=refs.split()))

    add(
        "Route 70",
        "unresolved",
        "The earlier Chūetsu restriction notice describes 1,100 m from 須川 to 向松川 and 900 m within 細野. Neither supplies precise matching endpoints for the approach. The prefectural index, MLIT road information and city closure notices supplied no closer match.",
        "closure ref153 ref69 ref70 ref20 ref158",
    )
    add(
        "Snow clearing",
        "unresolved",
        "Niigata describes general dispatch after 10 cm of snow. The November 10 city bulletin (p. 5) mentions roads outside the plowing network. Neither that issue nor the December 25 notice identifies continuous plowing here. No separate matching plow route map found.",
        "ref139 nov.pdf dec.pdf ref173 ref85",
    )
    add(
        "Connector classification",
        "unresolved",
        "Public, forestry, farm or private status is unverified for each gap. The city points to its GIS for route names. No terms accepted. Road rules and the 2026 council decisions index do not tie a recognized route or permit to these endpoints.",
        "ref161 ref160 ref170 ref172 motions votes",
    )
    add(
        "Seasonal activity",
        "confirmed nearby",
        "Suhara posted January 2 lift plans after a January 1 suspension. Keep it in the operating screen. Koide also publishes winter operations. Retain all six nearby mapped areas, including those with unresolved current status. No mapped pistes, lifts, development or buildings intersect the site or its 500 m ring. Mapping gaps and subdivision interests remain unresolved.",
        "ref108 suharaJan ref109 ref114 extra37 extra38 ref116",
    )
    add(
        "Former 越後アクシオム",
        "unresolved",
        "Earlier inventory distance 922.93 m. No operator closure record found in the tourism or assembly material. Internet Archive returned zero matches. GSI gazo2 (1979–83) and gazo4 (1987–90), both 14/14518/6360, returned 404. Presence check only. No historical boundary inferred.",
        "archive gazo2 gazo4 votes ref116",
    )
    add(
        "Title and club interests",
        "unresolved",
        "Registry check pending. Recorded title type, common control, development ties, transfer restrictions, easements, assessed value and sale status remain unknown. No registry request, payment or outreach.",
        "ref176 ref161 votes",
    )
    return dict(
        public=log,
        trio=trio,
        five=dict(
            five,
            status="survey pass, rule-10 registry check pending",
            lift=b["lift"],
            boundary=b["boundary"],
            mapped={k: v for k, v in b["mapped"].items() if k != "nearestGeometry"},
            p25=b["p25"],
            votes=b["votes"],
            snow=b["snow"],
        ),
        notes=notes,
    )


if __name__ == "__main__":
    write(W / "evidence", evidence15())
