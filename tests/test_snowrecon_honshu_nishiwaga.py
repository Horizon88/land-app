"""Tsukioka remains one held site, even after a clean map screen."""

import csv
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_nishiwaga as n


@pytest.fixture(scope="module")
def site():
    return n.inputs.cached_payload(n.OUT)


def rows():
    with (n.ROOT / n.CSV).open(newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


def test_selection_and_holds(site):
    n.check()
    edge = n.inputs.cached_payload(n.sweep.EDGE)["card"]
    pick = n.sweep.read("tests/fixtures/honshu_picks.json")[edge["id"]]
    assert site["selected"] == edge["key"] == site["options"][0]["key"]
    assert edge["tier"] == pick["tier"] == "pass"
    assert edge["registry"] == site["registry"] == pick["registry"] == "hold"
    assert site["pref_forest"] == "unverified" and edge["first_stop"] == "registry_hold"
    for opt, expected in zip(site["options"], [["622-2"], *pick["alternatives"]]):
        assert sorted(site["lots"][str(i)]["地番"] for i in opt["lots"]) == sorted(expected + ["622-1"])
        assert opt["low_on_base"] and 1 <= len(opt["lots"]) <= 3
    assert site["options"][1:] == edge["site"]["options"]
    assert len(site["screen"]) == 6
    for i, check in site["screen"].items():
        assert check == dict(buildings=0, resort_fraction=0, residential_m2=0)
        assert site["lots"][i]["assessed_value"] == site["lots"][i]["subdivision"] == "unknown"
    packet = rows()
    assert {r[-2] for r in packet[1:]} == {"not_sent"}
    assert n.status(site, packet) == site["packet"] == "hold"
    for task in pick["requires_clear"]:
        assert {r[2] for r in packet if r[0] == task} == {
            "622-1",
            "622-2",
            "652-8",
            "652-10",
            "652-37",
            "652-38",
        }
    for r in packet[1:]:
        r[-2] = "answered_clear"
    assert n.status(site, packet) == "review_required"
    for row in packet[1:]:
        if row[0] in pick["requires_clear"]:
            for state in ["answered_block", "sent", "not_sent"]:
                row[-2] = state
                assert n.status(site, packet) == "hold"
            row[-2] = "answered_clear"


@pytest.mark.parametrize("field", ["owner", "name", "address", "phone", "reply"])
def test_reject_private_fields(site, field):
    packet = rows()
    packet[0].append(field)
    with pytest.raises(ValueError):
        n.status(site, packet)
    for i in range(len(n.FIELDS)):
        packet = rows()
        packet[1][i] = "injected"
        with pytest.raises(ValueError):
            n.status(site, packet)


def test_disk_stop():
    log = n.sweep.read(n.LOG)["prior"]
    assert log["next_index"] == 11732 and log["remaining"] == 788
    assert log["stop"] == "deferred_disk" and log["sha256"] == {}
    assert log["total"] == 7100 and log["additional"] == 6852
    assert log["df_kib"]["shortfall"] == 758376
    assert sum(log["removed_run94_scratch_bytes"].values()) == 407424821
    assert all(path.startswith("/tmp/r94/r") for path in log["removed_run94_scratch_bytes"])


def test_canopy_display_only():
    edge = n.sweep.read(n.sweep.EDGE)
    card = edge["card"]
    pick = n.sweep.read("tests/fixtures/honshu_picks.json")[card["id"]]
    canopy = n.sweep.read("docs/snowrecon_tsukioka_canopy.json")
    selected = canopy["options"][0]
    assert selected["key"] == card["key"] and canopy["lot"] == "622-1"
    assert canopy["source"]["acquisition_start"] == "2018-11-04"
    assert (selected["return"]["under_2m_pixels"], selected["return"]["pixels"]) == (50, 1068)
    assert card["canopy_advisory"] == pick["canopy_advisory"]
    assert card["blocker_advisory"] == "canopy_closed"
    assert card["tier"] == "pass" and card["registry"] == "hold"
    assert n.inputs.cached_payload(n.inputs.HONSHU_ORDER)["cards"][card["id"]]["class"] == 0
    terrain = n.inputs.cached_payload(n.sweep.EDGE)
    assert n.inputs.stamped(n.sweep.EDGE, terrain) == edge
    assert "blocker_advisory" not in terrain["card"]
    assert "canopy model closed on all four routes; visit should confirm" in rows()[-1][-3]
