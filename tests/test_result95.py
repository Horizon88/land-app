"""Offline evidence and decision checks for the two January dossiers."""

import sys, re, json, hashlib
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_result95 as r
    import snowrecon_park95 as p
    from check_snowrecon_story import safe


def load(key):
    return r.read(r.OUT / (key + ".json"))


def test_network():
    log = load("requests")
    assert log["reserved"] <= log["limit"] == 2**31
    assert log["guard"] == 6 * 2**30
    blocked = set()
    for row in log["requests"]:
        assert row["date"] == "2027-01-01" and row["method"] == "GET"
        assert row["url"].startswith("https://") and row["free_bytes"] >= log["guard"]
        assert row["url"] not in blocked
        if row["http"] in (401, 403):
            blocked.add(row["url"])
    assert len(blocked) == 3
    with patch.object(r.subprocess, "check_output", return_value=b"disk 0 0 1 0"):
        with pytest.raises(RuntimeError, match="disk"):
            r.guard()


def test_scope():
    for path in [*r.OUT.iterdir(), r.US / "discretion-mt/park-49052034401010000.md"]:
        obj = path.read_text()
        if path.suffix == ".json":
            assert not re.search(
                r'"(?:owner\w*|grantee\w*|holder_name|address\w*|mailing\w*|street|zip)"\s*:',
                obj,
                re.I,
            )
            obj = json.loads(obj)
        safe(obj)
    for ext in ["md", "html"]:
        text = (r.OUT / ("index." + ext)).read_text()
        assert not re.search(r"\b(pass|lead)\b", text, re.I)
        for token in [
            "with Edmund",
            "482.558837890625",
            "804.4054647218741",
            "2236.420707153126",
            "17.7",
            "27.0",
            "71.1",
            "540.2",
            "26.9",
            "67.4",
            "134.3",
            *(r.c.sg.IDS[k] for k in r.trio),
        ]:
            assert token in text
    prior = ["sweetgrass", "sweetgrass-rule7", "sweetgrass-rule10", "site87", "site93"]
    # Combined path and byte digest of the #642 evidence with #697 navigation
    # and the #720 KML export. All 38 files remain byte-pinned.
    digest = hashlib.sha256()
    for file in sorted(
        x
        for d in prior
        for x in (r.US / d).rglob("*")
        if x.is_file() and not x.name.startswith(".")
    ):
        digest.update(
            file.relative_to(r.US).as_posix().encode() + b"\0" + file.read_bytes()
        )
    assert (
        digest.hexdigest()
        == "8916575834e6fbeb7ed0bba428f7acbaa34b792ab26e5b4ad2930ccd0b96f776"
    )


def test_evidence():
    rows = load("winter")["segments"]
    assert len(rows) == 18 and all(x["winter"] == "unknown" for x in rows[:-1])
    assert (
        rows[-1]["winter"] == "winter_maintained"
        and rows[-1]["length_m"] == 19.808054486620467
    )
    assert sum(x["length_m"] for x in rows) == pytest.approx(
        22875.289680353882, abs=1e-8
    )
    assert load("patent")["section_record"]["accession"] == "SER-25-2022-0004"
    lots = load("easements")
    for lot in r.plots:
        assert lots[lot]["percentage"] == (
            0.15684867282112955 if lot == "40111708101010000" else 0
        )
    for sources in [load("sale")["sources"], load("park-checks")["sale"]]:
        assert len(sources) == 4 and all(
            not any(x["within250_m"].values()) for x in sources
        )


def test_park():
    data = load("park-checks")
    assert data["groups"] == 1 and len(data["rows"]) == 6
    for lot in r.pair:
        row = data["rows"][lot]
        assert row["subdivision_m2"] == row["zoning_m2"] == 0
        assert not any(row["full_matches"].values()) and not row["excluded"]
    adjacent = data["rows"]["49052034301010000"]
    assert adjacent["subdivision_m2"] == 159.0147852528926 and not adjacent["excluded"]
    assert not p.excluded(False, 159.01264565501748, False)
    assert not p.excluded(False, 0, True)
    assert p.excluded(False, 1, True) and p.excluded(True, 0, False)
