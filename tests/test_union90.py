import sys, hashlib, re

sys.path.insert(0, "scripts")
from snowrecon_union90 import DOC, read, split, digest, sh, URL
from check_snowrecon_story import safe


def test_public_cut_and_unknown():
    # Synthetic geometry only. Trust next to the lot is not included even at sub-5 m widths.
    county = sh.box(0, 0, 100, 100)
    lot = sh.box(0, 0, 80, 100)
    trust = sh.box(79, 0, 90, 100)
    fee = sh.box(10, 0, 30, 100)
    sma = sh.box(20, 0, 50, 100)
    private, gap, public = split(county, lot, fee, trust, sma)
    assert private.area == 3900 and gap.area == 1000 and public.area == 5100
    assert private.touches(trust) and private.intersection(public).area == 0
    assert digest(private) == digest(sh.reverse(private))


def test_manifest():
    data = read(DOC / "coverage.json")
    safe(data)
    assert set(data["sources"]) == set(URL)
    assert data["sources"]["WY"]["records"] == 373666
    assert sum(x["records"] for k, x in data["sources"].items() if k != "WY") == 105768
    assert sum(x["bytes"] for x in data["disk"].values()) <= 2**31
    assert min(x["minimum_free"] for x in data["disk"].values()) >= 6 * 2**30
    for group, prefix, n in [("Wyoming", "56", 23), ("Eastern Oregon", "41", 6)]:
        meta = data["groups"][group]
        rows = {k: r for k, r in sorted(data["counties"].items()) if k.startswith(prefix)}
        assert len(rows) == meta["counties"] == n
        hashes = "".join(k + " " + r["private"]["sha256"] + "\n" for k, r in rows.items())
        assert hashlib.sha256(hashes.encode()).hexdigest() == meta["manifest_sha256"]
        for field in ["trust", "private", "gap"]:
            assert meta[field] == sum(r[field]["m2"] for r in rows.values())
        for r in rows.values():
            assert r["trust_overlap_m2"] == 0
            assert (
                abs(
                    r["county_m2"]
                    - r["excluded_m2"]
                    - r["private"]["m2"]
                    - r["gap"]["m2"]
                    - r["guard_m2"]
                )
                < 2
            )
            assert re.fullmatch("[0-9a-f]{64}", r["private"]["sha256"])
    assert not re.search(
        r'"(?:geometry|address|owner|mail|registry|name|coordinates|parcel_id)"',
        (DOC / "coverage.json").read_text(),
        re.I,
    )


def test_previous_decisions():
    report = read(DOC.parent / "coverage88/summary.json")
    assert report["carbon"]["manual"] == "recorded instrument"
    assert {"41163530000200", "41163530000300", "41063-204905-6400"} <= {
        r["id"] for r in report["excluded"]
    }
    five = read(DOC.parent / "coverage88/five.json")
    assert len(five) == 16 and all(r["status"] == "floor_near_miss" and not r["candidate"] for r in five)
