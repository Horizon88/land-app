"""Owner evidence is closed vocabulary. Layout alternatives never enter the deck."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/snowrecon_us_owner_travel"
CARDS = json.loads((ROOT / "docs/snowrecon_us/owner-travel.json").read_text())
AUDIT = json.loads((DATA / "audit.json").read_text())
HANDOFF = json.loads((DATA / "handoff.json").read_text())
SHOSHONE = "43N07E010200+44N07E250200+44N07E360200"
SWEET = "MT-4794AFC2C63919B1"


def test_closed_owner_schema():
    assert len(CARDS) == 61 and SWEET not in CARDS
    assert sum("owner_type" in r for r in CARDS.values()) == 58
    for key, r in CARDS.items():
        assert re.fullmatch("[A-Z0-9+_-]+|FSE-MonteCristo-UT-[A-F0-9]+", key)
        assert set(r) <= {
            "source",
            "status",
            "owner_type",
            "owners_count",
            "one_block",
            "one_class",
            "getting_there",
            "comparisons",
            "assessment",
            "vertical_m",
            "return_m",
            "cat_clear",
            "return_clear",
            "shortfall",
            "resort",
        }
        if "owner_type" not in r:
            assert set(r) == {"comparisons"}
            continue
        assert r["source"] in (
            "MT",
            "ID-Bonner",
            "ID-Boundary",
            "ID-Shoshone",
            "UT-Rich",
            "UT-Morgan",
        )
        assert r["status"] in (
            "matched",
            "pending_retry",
            "category only",
            "inconclusive",
        )
        assert r["owner_type"] in (
            "individual",
            "trust",
            "ranch or agricultural entity",
            "LLC or company",
            "nonprofit",
            "government",
            "mixed",
            "unknown",
        )
        assert (r["owner_type"] == "unknown") == (r["status"] != "matched")
        assert r["one_class"] in (None, True, False)
        n = r["owners_count"]
        assert n is None or type(n) is int and 1 <= n <= 5
        assert r["one_block"] is (None if n is None else n == 1)
        assert ("getting_there" in r) == (key in AUDIT)
        if key not in HANDOFF:
            assert not (
                set(r)
                & {
                    "assessment",
                    "vertical_m",
                    "return_m",
                    "cat_clear",
                    "return_clear",
                    "shortfall",
                    "resort",
                }
            )


def test_travel():
    assert len(AUDIT) == 23 and SWEET in AUDIT
    for k, r in AUDIT.items():
        assert set(r) == {"origin_lon_lat", "getting_there", "prior"} | (
            {"parents"} if k in HANDOFF else set()
        )
        assert r["prior"] == "current"
        km = r["getting_there"]
        assert set(km) == set(
            "strip public airline major town city50k city100k".split()
        )
        assert all(isinstance(x, (float, int)) and x > 0 for x in km.values())
        if k != SWEET:
            assert CARDS[k]["getting_there"] == km
        assert len(r["origin_lon_lat"]) == 2
        assert all(type(x) is float for x in r["origin_lon_lat"])
        for point in r.get("parents", {}).values():
            assert len(point) == 2 and all(type(x) is float for x in point)
            assert (point == r["origin_lon_lat"]) == (k == SHOSHONE)


def test_comparisons_only():
    assert len(HANDOFF) == 8
    links = [(p, k) for p, r in CARDS.items() for k in r.get("comparisons", [])]
    assert len(links) == len(set(links)) == 9
    assert set(links) == {(p, k) for k, v in HANDOFF.items() for p in v["parents"]}
    for k, v in HANDOFF.items():
        assert set(v) == {"parents", "lots"} and v["lots"] == k.split("+")
        assert set(v["parents"]) == set(AUDIT[k]["parents"])
        assert all(re.fullmatch(r"[0-9NWE-]+", x) for x in v["lots"])
        assert all(re.fullmatch(r"(MB|OBW|MT)-[A-Z0-9-]+", p) for p in v["parents"])
        r = CARDS[k]
        assert r["assessment"] in ("pass", "discretion", "steep terrain review")
        assert r["cat_clear"] is r["return_clear"] is True
        assert r["resort"] == "pending (owned elsewhere)"
        assert r["vertical_m"] >= 150
        if k == SHOSHONE:
            assert r["assessment"] == "discretion"
            assert r["return_m"] == 149.9532470703125
            assert r["shortfall"] == dict(
                gate="intermediate",
                value=r["return_m"],
                threshold=150,
                margin=-0.0467529296875,
            )
        else:
            assert r["shortfall"] is None and r["return_m"] >= 150
    js = (
        (ROOT / "docs/index.html")
        .read_text()
        .split("function ownerTravelPanel(pid){")[1]
        .split("const gapLines")[0]
    )
    assert not re.search("claims|snowrecon_id|\\.tier|decks\\.push", js)


def test_public_files_no_contact_or_registry_fields():
    for path in [
        DATA / "handoff.json",
        DATA / "audit.json",
        ROOT / "docs/snowrecon_us/owner-travel.json",
    ]:
        text = path.read_text()
        assert not re.search(
            r"(?i)owner_?name|owner_full|address|street|mailing|phone|grantee|holder|registry|@|https?://",
            text,
        )
