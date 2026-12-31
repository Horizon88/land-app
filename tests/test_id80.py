"""Offline Idaho dossier acceptance, including the pinned maximum-return search."""

import re, sys
from pathlib import Path
from unittest.mock import patch
import numpy as np

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id80 as d
    from check_snowrecon_story import safe

report = d.read(d.D / "evidence.json")


def test_coverage():
    assert (
        d.gap_audit()
        == report["audit"]
        == dict(originals=425, extensions=94, measured=510, held=19)
    )
    assert (
        d.blob(d.b.gate.__file__)
        == report["module"]
        == "639e9d5b48280e4d83a252400cbc9f5b9386950d"
    )
    assert (
        d.blob(d.b.gate.rt.__file__)
        == report["route"]
        == "8cd11b5ead68ee5516996305abc4a5a3285002a5"
    )
    assert min(report["disk_free"]) >= 5 * 2**30 and 0 < report["meter"] < 2**31
    for c, k in d.SITES.items():
        v = report["sites"][c]
        assert v["lots"] == d.H[k]["lots"] and v["audit"] == d.audit(k)
        assert len(v["audit"]["sets"]) == {"Shoshone": 17, "Benewah": 271}[c]
        assert v["decision"] == "discretion_final" and v["land"] == "unresolved"
        assert v["return_m"] == v["audit"]["max_return_m"] == d.R[k]["return_m"]
        assert v["travel"] == d.H[k]["travel"] and set(v["travel"]) == d.b.TRAVEL
        assert (
            v["cat_clear"]
            and v["return_line_clear"]
            and v["exposure"] == d.R[k]["exposure"]
        )
        assert all(d.b.criteria(d.R[k]).values())
        chain = d.read(d.D / (c.lower() + "-chain.json"))
        assert (
            abs(sum(x["length_m"] for x in chain["crossings"]) - chain["total_m"])
            < 0.01
        )
        assert chain["sources"][c] == d.county(c)[0] and not chain["missing"]
        md = (d.D / (c.lower() + ".md")).read_text()
        assert "pass" not in md.lower() and "tier" not in md.lower()
        assert f"return {v['return_m']} m, {150-v['return_m']} m under 150 m" in md
        assert "unsent draft" in (d.D / (c.lower() + "-packet.md")).read_text()


def test_branching_return():
    # A shorter horizontal branch loses to the lower base. A steeper edge is ineligible.
    z = np.array([1600.0, 1500.0, 1451.0, 1449.0, 1400.0])
    edges = tuple(
        map(
            np.asarray,
            (
                [0, 0, 1, 0],
                [2, 1, 3, 4],
                [410.0, 275.0, 140.0, 325.0],
                [-20.0, -20.0, -20.0, -31.0],
            ),
        )
    )
    path = d.b.gate.rt.descent(edges, z, np.full(5, 20.0), 1550.0)
    assert list(path) == [0, 1, 3]
    assert z[path[-1]] < 1550 and z[path[0]] - z[path[-1]] == 151


def test_exact_identity_and_irs():
    full = d.unit("A", "B", "C", "D")
    bank = d.index([("x", full)])
    assert d.match(("y", d.unit("A", "B", "C", "E")), bank) == (False, False)
    assert d.match(("y", d.unit("A", "B", "C", None)), bank) == (False, False)
    assert d.match(("y", full), bank) == (False, True)
    assert d.match(("x", None), bank) == (True, False)
    rec = dict(SUBSECTION="03", NTEE_CD="N20", NAME="X")
    assert d.old.category(rec, set()) == "non_club_exempt"
    assert d.old.category(dict(rec, SUBSECTION="07"), set()) == "ski_or_club"
    assert d.old.category(rec, {"x"}) == "ski_or_club"
    assert report["operating"]["controls"] == 3
    for c, v in report["operating"]["results"].items():
        assert not d.flagged(v)
        assert set(v["lots"]) == set(d.ids(c))
        for x in v["lots"].values():
            assert set(x) == {"checked", "full_tuple", "matches"}
            assert x["checked"] and x["full_tuple"] == (c == "Benewah")
            for pair in x["matches"].values():
                assert set(pair) == {"exact_name", "full_tuple"} and all(
                    type(t) is bool for t in pair.values()
                )


def test_privacy():
    for p in d.D.iterdir():
        raw = p.read_text()
        if p.suffix == ".json":
            safe(d.read(p))
        assert not re.search(
            r'\b[A-Z]{4}\d{7,}\b|\b\d{2}-\d{7}\b|[\w.+-]+@[\w.-]+\.\w+|"(?:owner|mail|street|grantee|agent|ein|registry|address|full_name|phone|email)"\s*:',
            raw,
            re.I,
        )
