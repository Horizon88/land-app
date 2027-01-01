import sys, re, hashlib, json, gzip
from unittest.mock import Mock, patch
import pytest

sys.path.insert(0, "scripts")
import snowrecon_carbon83 as a
from check_snowrecon_story import safe
from snowrecon_carbon83 import base, read, sh, OUT, DOC, LOTS, PAIR

d = read(OUT / "carbon.json")


def test_benchmark():
    controls = read(OUT / "controls.json")
    assert controls == read(base.OUT / "controls.json")
    assert (
        controls["module"] == base.PIN
        and controls["sha256"]
        == hashlib.sha256((a.ROOT / "scripts/snowrecon_search_gate2.py").read_bytes()).hexdigest()
    )
    assert controls["ranking"][0]["result"] == "steep terrain review"
    assert controls["ranking"][-1]["land"] == base.gate.EXCLUDED
    assert base.gate.decision.__kwdefaults__["discretion_with_steep_review"]


def test_private_easement():
    assert d["classification"] == "easement_on_private" and d["easement_terms"] == "unverified"
    assert d["length_m"] == 513.6852897480994 and len(d["segments_m"]) == 164
    assert d["descent_label"]["easement_label"] == "near_total"
    assert d["labels"][PAIR]["easement_label"] == "majority"
    assert d["same_record"] and d["mail_match"] and d["shared_edge_m"] > 0
    assert len(d["polygons"]) == 5
    for p in d["polygons"]:
        if p["layer"] == "PAD-US":
            assert set(a.PAD_FIELDS) <= set(p["classes"])
        else:
            assert set(p["classes"]) == set(a.CLASS.split(","))
        if p["classes"].get("Category") == "Fee":
            assert not any(p["segments_m"])
        else:
            assert p["segments_m"] == d["segments_m"]
    assert all(not any(d[k]["segments_m"]) for k in ("SMA", "public_fee"))
    for k in ("county", "state"):
        assert d["lots"][LOTS[0]][k]["segments_m"] == d["segments_m"]
    assert all(not r["hold"] for r in d["lots"].values())


@pytest.mark.parametrize("layer", ["PAD-US", "SMA"])
@pytest.mark.parametrize("metric", ["width_m", "depth_m"])
def test_per_lot_boundary(layer, metric):
    layers = read(OUT / "carbon.json")["lots"][LOTS[1]]["layers"]
    layers[layer][metric] = 5
    assert not a.hold(layers)
    layers[layer][metric] = 5.0000000001
    assert a.hold(layers)


def test_fee_branch_preserves_grid_and_removes_public_piece():
    # Exercise the alternate branch with real map shapes as fixtures, not as a cadastral finding.
    card = read(DOC / "cards.json")[LOTS[0]]
    lot = sh.geometry.shape(card["map"]["site"])
    overlay = sh.geometry.shape(card["map"]["pad"])
    line = sh.LineString(card["survey_lines"]["return"])
    original = read(base.OUT / "native.json")[LOTS[0]]
    ref = original["grid"]
    x, y, X, Y = ref["bounds"]
    t = base.Affine(1, 0, x, 0, -1, Y)
    z = Mock(shape=(Y - y, X - x))
    measure = Mock(return_value=original["measurement"])
    with patch.object(a.nw, "measure", measure):

        def run(fee):
            return a.resolve_return(
                line,
                lot,
                fee,
                original["measurement"],
                lambda: a.lot_only(None, LOTS[0], lot, fee, z, t, None, ref),
            )

        assert run(sh.Polygon())["method"] == "original"
        measure.assert_not_called()
        assert run(overlay)["method"] == "lot_only"
        measure.assert_called_once()
        args = measure.call_args.args
        assert args[3] is z and args[4] is t
        assert args[2].is_valid and args[2].equals(
            sh.make_valid(a.transform(a.edge.ll, lot.difference(overlay)))
        )
        with pytest.raises(AssertionError):
            a.lot_only(None, LOTS[0], lot, overlay, z, t @ base.Affine.translation(1, 0), None, ref)


def test_reviews_only():
    cards = read(DOC / "cards.json")
    assert set(cards) == {LOTS[0], PAIR}
    for name, r in cards.items():
        assert d["returns"][name] == dict(method="original", return_m=172.336669921875)
        assert r["status"] == "review" and r["rule10"] == "unresolved"
        assert len(r["getting_there_km"]) == 7 and r["handoff"]["easement_terms"] == "unverified"
        assert r["clear"]["cat"] and r["clear"]["return"]
        assert base.gate.floor_status(r["fit"]) == "qualified"
    rings = read(base.OUT / "land.json")["rings"]
    assert all(
        x["same"] and x["edge_m"] > 0
        for x in rings[LOTS[0]]["adjoining"][LOTS[0]]
        if x["lot"] == LOTS[1]
    )


def test_retry_and_final():
    with gzip.open(base.OUT / "paths.jsonl.gz") as f:
        pending = {r["id"] for r in map(json.loads, f) if r["land"] == "no parcel geometry"}
    retry = read(OUT / "retry.json")
    assert len(retry) == 30 and pending == set(retry)
    assert all(
        r["land"] == "no_geometry (services3.arcgis.com)" and not r["intersecting"]
        for r in retry.values()
    )
    old = read(base.OUT / "seams.json")
    closure = read(OUT / "closure.json")
    assert len(closure["cores"]) == 38 and set(old) == set(closure["cores"])
    assert sum(x["missing"] for x in closure["cores"].values()) == 25472135
    for k, x in closure["cores"].items():
        assert x["missing"] == old[k]["missing"] and x["status"] == "partial_final (nodata)"
        assert all(
            closure["tiles"][t]["bytes"] == closure["tiles"][t]["previous_bytes"] for t in x["tiles"]
        )


def test_scope():
    log = read(OUT / "meter.json")
    assert len(log["retry"]["requests"]) == 30
    for key in ["research", "retry"]:
        r = log[key]
        assert r["bytes"] == sum(x["bytes"] for x in r["requests"]) <= 2**31
        assert min(min(x["before"], x["after"]) for x in r["requests"]) >= 5 * 2**30
    for folder in [DOC, OUT]:
        for p in folder.glob("*.json"):
            safe(read(p))
            assert not re.search(
                rb'"(?:ownername\d*|mailaddres|address|accountno|tax_id|person|name|holder|esmthldr|unique_id|grantee|applicant|zip|EIN|bookpage)"\s*:',
                p.read_bytes(),
                re.I,
            )


def test_point_only_pair_cannot_form_layout():
    prior = read(base.OUT / "land.json")
    for k, r in prior["rings"].items():
        for v in r["adjoining"][k]:
            if v["same"] and v["lot"] and v["edge_m"] == 0:
                assert "+".join(sorted([k, v["lot"]])) not in prior["layouts"]
    contact = next(
        v for v in prior["rings"]["19820110000300"]["adjoining"]["19820110000300"] if v["lot"] == LOTS[1]
    )
    assert contact["same"] and contact["gap_m"] == contact["edge_m"] == 0
    assert "19820110000300+" + PAIR in prior["layouts"]
