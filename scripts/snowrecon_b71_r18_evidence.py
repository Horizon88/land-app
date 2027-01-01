"""Evidence tied to the Ajigasawa junction. No interpretation of unlocated boundaries."""

from snowrecon_b71_r18_roads import *


def scope():
    ref = "ad948153cd1733f0cce53ccaa04a9eb80312982b"
    raw = subprocess.check_output(["git", "show", ref + ":docs/snowrecon_r167_census.json"])
    north = set(json.loads(raw)["ids"])
    assert len(north) == 38438
    local = set(before()["site"]["land"]["lots"])
    for k in prior15()["towns"]:
        assert not k.startswith("01")
        local.update(ledger15(k)["members"].values())
    assert not north & local
    return dict(commit=ref, sha256=sha(raw), count=len(north), honshu=len(local), intersection=0)


def evidence():
    setup18()
    z = before()
    s = z["site"]
    land = s["land"]
    route = land["route"]
    checks = {
        "Winter closure": dict(
            sources=["regulation", "regulationPage", "mobile", "back"],
            finding="Route 30 岩木山環状線 closes for 6.9 km from 鰺ヶ沢町芦萢町 to 鰺ヶ沢町長平町, 30 November 2026 at 17:00 to 20 April 2027 at noon (guide row 21). The text does not place the junction on either side of the closure. Junction status unknown.",
        ),
        "Snow clearing": dict(
            sources=["dec", "nov", "jan", "plow", "townNotice"],
            finding="December bulletin 667 p. 3 gives a 140.6 km town programme from 15 November to 31 March, normally mobilising around 10 cm. No connector match. Storm repairs on 中村長平線 do not establish winter service. The plowing map refused access (403).",
        ),
        "Legal access": dict(
            sources=["roads", "dedication", "june", "history", "snapshot", "regulation", "townNotice"],
            finding="Article 2 sets criteria for town roads. The ordinance, minutes, notices and archived public works page do not identify a dedication here. No matching prefectural ledger entry found. The confirmed public road is a distance target. Rights over the approach remain unknown.",
        ),
        "Forest and farm roads": dict(
            sources=[
                "forestRoad",
                "forestry",
                "forest",
                "planText",
                "planChange",
                "planAnnex",
                "rural",
                "agriculture",
            ],
            finding="The town regulates forest roads and identifies recreation in the 長平 area. No route list or authorization links these segments to a forest or farm road. Use and permits unknown.",
        ),
        "Resort and club": dict(
            sources=["mountain", "trail", "status", "spring", "season", "hyaku"],
            finding="Aomori Spring’s trail guide shows lifts, courses and facilities without georeferenced lease or development limits. No mapped operating hit on the six lots. Private club ties, leases and subdivision interests remain unresolved.",
        ),
        "Former areas": dict(
            sources=["aerial79", "aerial87"],
            finding="Both prior GSI imagery checks returned 404. Abandoned inventory entries do not establish former land limits. No former boundary inferred.",
        ),
        "Land status": dict(
            sources=["plan", "planText", "planChange"],
            finding="Rules 6 and 7 as written apply to the US. In Japan, title type and grouping, deed and exchange restrictions, easements, assessed value and sale status are unknown. No registry request. The A09 and A29 urban layers for Aomori were unavailable.",
        ),
    }
    segments = []
    for a in route["segments"]:
        ll = route["line"][a["start"] : a["end"] + 1]
        tags = s["ways"][str(a["way"])]
        segments.append(
            dict(
                a,
                metres=v.local(sh.LineString(ll)).length,
                legal=(
                    "public" if tags.get("ref") == "30" and tags["highway"] == "primary" else "unknown"
                ),
                basis=(
                    "Route 30 · OSM reference and GSI prefectural gate"
                    if tags.get("ref") == "30"
                    else "OSM unclassified, no matched ledger"
                ),
                winter="unknown",
            )
        )
    for label, m in zip(["Base gap", "Road gap"], route["connectors"]):
        segments.append(
            dict(label=label, metres=m, legal="unknown", winter="unknown", basis="unmapped gap")
        )
    public = read(B / "public/log.json")
    assert len(public) <= 30
    for r in public:
        if r.get("status") == 200:
            assert hashfile(B / "public" / r["name"]) == r["sha256"]
    h = z["ranked"][0]
    x = z["rows"][h]
    proof = z["proofs"][dict(x["proof"])[x["best"]]]
    site = dict(
        s,
        checks=checks,
        segments=segments,
        parcels=read(B / "land"),
        primary=x,
        single=z["rows"][z["single"]],
        baseline=z["baseline"],
        proof=proof,
        verdict="survey pass, rule-10 registry check pending",
    )
    assert not any(x["mapped"]["inside"] for x in site["parcels"].values())
    with patch.object(n.road, "ring", ring):
        for family in ("extra", "six"):
            for t in z[family].values():
                if not t["distance"]:
                    continue
                pt = next(
                    z["proofs"][u]["base"]
                    for i, u in t["proof"]
                    if z["proofs"][u].get("m") == t["distance"]
                )
                rr = n.road.nearest(pt)
                assert rr["exact"] and rr["m"] == t["distance"]
    write(
        B / "baseline",
        dict(
            parent=hashfile(Path(P17)),
            scope=scope(),
            site=site,
            public=public,
            priorPublic=z["public"],
            controls=z["controls"],
            five=z["five"],
            north=z["north"],
            inherited=prior()["survey"],
            pitch=z["frontier"][0]["margin"],
        ),
    )


if __name__ == "__main__":
    evidence()
