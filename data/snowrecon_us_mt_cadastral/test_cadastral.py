import sys, os, re, json
from pathlib import Path

D = Path(__file__).parent
sys.path[:0] = list(
    map(str, [D, D.parent / "snowrecon_us_sweetgrass_rule10", Path("scripts")])
)
os.environ.setdefault("SG_WORK", os.devnull)
from affiliation import eligible, match, identity, sh, PICKS, sites, TRIO, PAIRS, read

m = read(D / "match.json")


def test_filter():
    area = sh.box(0, 0, 1, 1)
    outside = sh.box(2, 2, 3, 3)
    assert eligible(area, area, None)
    assert not eligible(outside, area, None)
    assert eligible(outside, area, PICKS[0])


def test_exact():
    def pair(token, unit):
        return identity(
            dict(
                OwnerName=token,
                OwnerAddress1="TOKEN STREET",
                OwnerAddress2=unit,
                OwnerAddress3=None,
                OwnerCity="TOKEN",
                OwnerState="MT",
                OwnerZipCode="00000",
                agent="COMMON",
            )
        )

    ref = {pair("A", "SUITE A")}
    assert match(pair("A", "SUITE B"), ref) == "match (exact name)"
    assert match(pair("B", "STE A"), ref) == "match (mailing address)"
    assert match(pair("B", "STE B"), ref) == "no_match"
    assert match(pair("B", ""), ref) == "no_match"
    assert match((None, None), {(None, None)}) == "incomplete identity"


def test_scope():
    assert set(sites[TRIO]) == set(
        "40111705101010000 40111707101010000 40111708101010000".split()
    )
    assert m["sites"] == sites
    assert set(m["lots"]) == {v for ids in sites.values() for v in ids}
    assert m["reference_entities"] == 1668 and m["polygons"] == 39
    for k, v in m["lots"].items():
        assert set(v) == set(
            "mapped_intersection cadastral_affiliation officer_parent edgar outcome".split()
        )
        assert (
            v["edgar"] == "endpoint_unavailable"
            and v["officer_parent"] == "not_available (SOS 403)"
        )
        if k in PICKS:
            assert (
                v["cadastral_affiliation"] == "match (exact name)"
                and v["outcome"] == "not a lead: resort or club land"
            )
        else:
            assert (
                v["cadastral_affiliation"] == "no_match"
                and not v["mapped_intersection"]
                and v["outcome"] == "unresolved"
            )


def test_checks():
    rows = read(D / "checks.json")
    routes = read(D / "access.json")
    assert len(rows) == 10 and set(rows) == set(read(D / "sale.json")["lots"])
    for k, x in rows.items():
        assert set(x) == set(
            "owner_class block rule10 triggers value acres per_ha ratio high_assessed_value footprint_m2 built_on sale rights winter deeds sections acquisitions sales forest_exchange easements coverage recorder".split()
        )
        assert x["owner_class"] in ("unknown", "company_or_llc", "ranch_entity")
        assert x["rule10"] == m["lots"][k]["outcome"]
        assert x["coverage"]["percentage"] == max(x["easements"].values())
        assert x["rights"] == x["winter"] == x["sale"] == "unknown"
        assert routes[k]["winter_source"]["status"] == "unknown"
    layouts = {k: v for k, v in routes.items() if "travel" in v}
    assert len(layouts) == 10
    for r in PAIRS:
        assert layouts[r["layout"]]["travel"] == r["getting_there_km"]
    for k, v in layouts.items():
        assert v["owners"] == len({rows[i]["block"] for i in k.split("+")}) == 1
        assert set(v["travel"]) == set(
            "strip public airline major town city50k city100k".split()
        )
        c = v["chain"]
        if isinstance(c, str):
            assert (
                Path(c).stem == "MB-" + k.replace("+", "-") + ".access"
                and read(Path(c))["winter_road_evidence"]
            )
        else:
            assert (
                abs(sum(j["length_m"] for j in c["intervals"]) - c["gap_m"]) < 1e-6
                and c["rights"] == "unknown"
            )


def test_privacy_packets():
    seen = []
    for p in D.glob("packet-*.md"):
        text = p.read_text()
        assert "unsent" in text
        seen.extend(re.findall(r"\b\d{17}\b", text))
    assert len(seen) == len(set(seen)) and set(read(D / "checks.json")) <= set(seen)
    for p in [
        *D.glob("*.json"),
        *D.glob("*.md"),
        Path("docs/snowrecon_us/mt-cadastral.json"),
    ]:
        assert not re.search(
            r"(?i)owner_?(name|address|city|zip)|registered_agent|registry_number|cik\d|\b\d+ [a-z]+ (street|road|avenue)\b|[\w.-]+@[\w.-]+",
            p.read_text(),
        )


def test_handoff_provenance():
    assert read(D.parent / "snowrecon_us_rank_nw/handoff.json") == read(
        D.parent / "snowrecon_us_rank21_30/handoff.json"
    )
    for k, v in read(D / "access.json").items():
        if "travel" not in v:
            continue
        assert v["rule7"] == "checked" and v["rule10"] == "unresolved"
        if isinstance(v["chain"], str):
            road = read(Path(v["chain"]))["winter_road_evidence"]
            assert (
                abs(sum(x["length_m"] for x in road["segments"]) - road["total_m"])
                < 0.01 * road["total_m"]
            )
    for path in D.glob("*.md"):
        assert "/Users/" not in path.read_text()
