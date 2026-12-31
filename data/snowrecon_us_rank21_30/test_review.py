import sys, json, re, hashlib
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path[:0] = [str(D), str(Path("scripts").resolve())]
import oregon, cards


def read(name):
    return json.loads((D / (name + ".json")).read_text())


def test_rank_and_display():
    r = read("ranking")
    assert len(r["ranking"]) == 30 and r["benchmark"]["option"] == 8
    assert r["benchmark"]["leader"] == r["ranking"][0][0]
    expected, registry = cards.build()
    assert registry == read("rule10")
    assert all(
        r["rule10"] == "unresolved" and not r["boundary_verified"]
        for r in registry.values()
    )
    assert set(expected) == {r["ranking"][i - 1][0] for i in (3, 4, 21, 25, 27, 29, 30)}
    assert expected == json.loads(Path("docs/snowrecon_us/rank21-30.json").read_text())
    assert set(read("oregon")["lots"]) == set(oregon.f.IDS["OR"])


def test_registry():
    def profile(name, role, unit, parent=None):
        return oregon.profiles(
            [
                dict(
                    business_name=name,
                    registry_number=1,
                    associated_name_type=role,
                    address="TOKEN ROAD",
                    address_continued=unit,
                    city="TOKEN",
                    state="OR",
                    zip="TOKEN",
                    entity_of_record_name=parent,
                )
            ],
            [name],
        )

    a = profile("A", "MAILING ADDRESS", "UNIT A")

    def match(b):
        return oregon.decide(a, b, ["A"])

    assert match(profile("B", "REGISTERED AGENT", "UNIT A", "A")).startswith("no_match")
    assert (
        match(profile("B", "PRINCIPAL PLACE OF BUSINESS", "UNIT A"))
        == "match (address)"
    )
    assert match(profile("B", "MAILING ADDRESS", "UNIT B")).startswith("no_match")
    assert (
        match(profile("B", "AUTHORIZED REPRESENTATIVE", "UNIT B", "A"))
        == "match (entity of record)"
    )
    assert match(a) == "match (entity)"
    assert oregon.decide([], a, ["B"]) == "not_in_open_data"


def test_geometry_and_survey():
    travel = read("travel")
    for rank in [21, 25, 27, 29, 30]:
        r = read(f"{rank}.layouts")
        assert r["parent"] in r["rows"]
        for k, v in r["rows"].items():
            assert len(k.split("+")) <= 5 and len(travel[k]) == 7
            if v["status"] == "public overlap over 5 m":
                assert v["depth_m"] > 5
            if v.get("assessment") == "discretion":
                assert -5 <= v["shortfall"]["margin"] < 0
            if v.get("source"):
                prior = json.loads(
                    Path(
                        "data/snowrecon_us_neighbour_evidence/layouts.json"
                    ).read_text()
                )
                assert prior[k]["fits"][str(v["floor_m"])]["return_m"] == v["return_m"]
        if rank != 27:
            controls = read(f"{rank}.controls")
            assert sum(c["identical"] for c in controls) > 0
            assert all(c["layout"] == "COG" for c in controls)
    assert read("27.windows")["missing"] == 2658447
    assert read("30.windows")["missing"] == 322501
    assert read("21.diagnostic")["result"]["shortfall"]["margin"] == -1.10302734375
    park = read("25.layouts")
    assert park["rows"][park["parent"]]["assessment"] == "pass"
    assert park["details"]["49034101301010000"]["depth_m"] < 5
    assert park["details"]["49043036101010000"]["high"]["distance_m"] <= 5


def test_handoff():
    a = read("access")
    for k, v in read("handoff").items():
        assert a[k]["owners"] == 1 and a[k]["travel"] == v["getting_there_km"]
        assert a[k]["rights"] == a[k]["winter"] == "unknown"
        for i in k.split("+"):
            assert i in read("sale")["lots"]
            assert read("56.checks")[i]["rule10"] == "owner not checked"
    for v in a.values():
        if "intervals" in v:
            assert abs(sum(x["length_m"] for x in v["intervals"]) - v["gap_m"]) < 0.01


def test_privacy_and_packets():
    for file in D.glob("*.json"):
        assert not re.search(
            r'"(?:ownername|address|address_continued|business_name|holder|email|registry_number|entity_of_record_name|phone|grantee|mailing)"\s*:|[\w.-]+@[\w.-]+',
            file.read_text(),
            re.I,
        )
    for file in D.glob("*.checks.json"):
        for v in json.loads(file.read_text()).values():
            assert v["owner_class"] in {"company_or_llc", "ranch_entity", "unknown"}
    packets = list(D.glob("packet-*.md"))
    assert len(packets) == 4
    for p in packets:
        lines = [line for line in p.read_text().splitlines() if line.startswith("- ")]
        assert len(set(lines)) == len(lines) == 7 and "unsent" in p.read_text()


def test_pierce_control_and_exact_parents():
    from pyproj import Transformer

    r = read("27.windows")
    b = Transformer.from_crs(32610, 3857, always_xy=True).transform_bounds(*r["bounds"])
    prior = json.loads(Path("data/snowrecon_us_wa_lpc/results.json").read_text())
    check = next(
        x for x in prior["rows"].values() if "WA_PierceCounty_1_2020" in x["projects"]
    )
    assert check["projects"]["WA_PierceCounty_1_2020"]["bounds_3857"][2] < b[0]
    assert check["control"]["covered_1m"] / check["control"]["required_1m"] < 0.99
    assert read("27.layouts")["parent"] == "0718291000"
    assert read("27.layouts")["rows"]["0718291000"]["status"] == "pending_lidar"


def test_published_digest():
    digest = hashlib.sha256()
    for f in sorted(D.glob("*.json")) + [Path("docs/snowrecon_us/rank21-30.json")]:
        digest.update(f.name.encode() + b"\0" + f.read_bytes())
    assert (
        digest.hexdigest()
        == "3519bbaf23cd55baa09010042b21eca7ae4688761a07ee0274d93291399152fe"
    )
