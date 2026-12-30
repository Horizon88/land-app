"""Offline boundary fixtures and full inventory reconciliation."""

import json, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_p1_bnb as run
import check_snowrecon_p1_bnb as check


def test_published():
    check.check()


@pytest.mark.parametrize(
    "kind,width,verdict",
    [
        ("kokuyu", 5, "public_edge"),
        ("public_road", 5, "public_edge"),
        ("public_river", 5.01, "blocked"),
        ("kokuyu", 5.01, "blocked"),
        ("hoan", 4.99, "sliver_review"),
        ("park", 5, "sliver_review"),
        ("farm", 5.01, "blocked"),
    ],
)
def test_boundary(kind, width, verdict):
    assert run.overlap(kind, width) == verdict


def test_resort():
    row = dict(kind="clearable", blocks=[], overlaps={})
    assert not run.resort(row)
    assert run.resort(dict(row, kind="ski interface"))
    assert run.resort(dict(row, ski_lease=True))
    assert run.resort(dict(row, overlaps={"winter_sports": [1, 1, 5.001]}))


def test_sample():
    d = json.loads(run.REPORT.read_bytes())
    # Exact seam intersections on archive footprints, not a sample of index counts.
    audits = [x for x in d["proofs"] if x["seams"]]
    assert len(audits) >= 200
    for entry in audits:
        assert any(
            ("sliver_review" if seam["width_m"] <= 5 else "seam") in entry["extra"]
            for seam in entry["seams"]
        )
        assert all(
            set(x["pair"]) <= set(entry["ids"]) and x["area_m2"] > 0
            for x in entry["seams"]
        )


@pytest.mark.parametrize("metric", ["path_length_m", "path_drop_m", "days"])
def test_gain_tolerance(metric):
    from types import SimpleNamespace

    runner = SimpleNamespace(switches=set)
    site = dict(needs=[], lot_count=3)
    row = dict(
        stops=[],
        needs=[],
        mode="natural",
        lots=[1, 2, 3],
        view=dict(clear=[]),
        relief_1a=200,
        path_length_m=150,
        path_drop_m=150,
        capacity=dict(days=4.69),
        delta=dict(vertical_m=1, length_m=0, drop_m=0),
    )
    best = dict(run.objective(row), views=[])
    target = row["capacity"] if metric == "days" else row
    start = target[metric]
    target[metric] = start + 0.009999
    assert not run.gains(runner, row, site, best)
    target[metric] = 4.70 if metric == "days" else 150.01
    assert run.gains(runner, row, site, best) == [metric.removeprefix("path_")]


def test_biei_real_gains():
    site = json.loads(run.REPORT.read_bytes())["sites"]["148237f25f0eafac"]
    assert set(site["kept"]) == {
        "4c51c133cf15a396",
        "907c54cd0744ad32",
        "a88cad55ba1851d5",
    }
    assert next(iter(site["display"])) == site["kept"][0]
    assert not site["tested"]["a24f6ad77ef0d41e"]["gain"]


def test_grid_bound():
    pixels = [[0, 30, 15], [150, 90, 72], [101, 120, 125]]
    import itertools

    for size in range(1, 4):
        for selected in itertools.combinations(pixels, size):
            upper = run.bound([dict(high_m=max(x), low_m=min(x)) for x in selected])
            assert all(
                z - w <= upper for x in selected for y in selected for z in x for w in y
            )
    assert run.bound([{}]) is None


@pytest.mark.parametrize(
    "z,ok", [([0, 100], False), ([0, 10, 99], False), ([0, 10, 100], True)]
)
def test_snow(z, ok):
    stations = [
        dict(id=i, period="1991–2020", cm=100 + v, elevation=v, km=i)
        for i, v in enumerate(z)
    ]
    r = run.fit(stations, 50, 200, 150)
    assert (r["status"] == "fit") == ok
    if ok:
        assert r["adjusted_cm"] == pytest.approx(150)
        assert r["mesh_high_risk"]


def test_pins():
    for path, h in UNCHANGED.items():
        assert run.sha((run.ROOT / path).read_bytes()) == h


UNCHANGED = {
    "scripts/snowrecon_snowline.py": "897ed4b9dbb825663bd24faf61d884ce751f89ed0bdf277d5d1131d4e51a5103",
    "scripts/snowrecon_batch.py": "b3faf94437dda9a126be46b5b6bbfb13373baa10e6f71384836d9d6e84421c59",
    "scripts/snowrecon_hb035_tomamu.py": "d6e71146733f811f7c64e54682e24c505eb846b810fbd48e7999f6b043ce81e0",
    "scripts/snowrecon_us_gates.json": "25300ca0c5c20c29736e0ac39ab8443188637bf732e1377fe9da82296bb5e8f1",
    "scripts/snowrecon_site_rules_v3.json": "ec358f4eba860416e231ff201de7624075e2de4d40233a8e9697965558b21999",
    "data/snowrecon_snowline.json": "5a4bc9f0d2b57d0bef7e2a16197ce09f99b0e5bc2b2f29ffa5e2bc7856756dfd",
    "docs/snowrecon_registry_worklist.json": "8b85ceaba49bb51d8dc06c2eb99d012967108c93cc0db4ce10b749fe883ff635",
    "data/snowrecon_registry_worklist.csv": "5e448da3d97e547a15a81863483ea5755a66f1cfc8d3582aaf0eff06c05ab93b",
    "data/snowrecon_handoff_ashibetsu.csv": "5d1a208d1a8a1113a1c4ba248c8e7c780043c3202c343a2c138d5d08aa7d4c17",
    "data/snowrecon_handoff_backlog_105.csv": "851e48223fcef5b9aac5551b5d660c68bbb35226b9944b819c31bb01a9de25aa",
    "data/snowrecon_handoff_backlog_106.csv": "c8f65658cd36b63fbee09990885bd8c05f16d6c20e12ec642e561e15a9a64e7c",
    "data/snowrecon_handoff_batch.csv": "b13386f96a02366200b795e1395e837b70d196be894fd079e56ead2eec51cc9d",
    "data/snowrecon_handoff_cache_complete.csv": "5af4293e015c1a32a118c76e4457e4da6764f0df075ad7af95fc1df50cc449e8",
    "data/snowrecon_handoff_conditional.csv": "6bef8c905c45816d8d8edf5383a33fd4497a9c2be1eb6a9050962b2309dc956f",
    "data/snowrecon_handoff_coverage.csv": "6a7fec115b39ab3015f0f25ee8c58f22dab0e49389eb771ca0a7d060f0f99d04",
    "data/snowrecon_handoff_discretion.csv": "597452187117db9a7379d039fabdd762179afee1ed17a599555f77e288a484c1",
    "data/snowrecon_handoff_exclusions.csv": "a3a8da4a7378cf7bf52a6d02cc2551620c17d38439e96c298fe62347eb0a694a",
    "data/snowrecon_handoff_fewlot.csv": "a7aca2a3b2c90d49b4db43c7f95a729672ea268b9f180e79d78df5cfd3ac161b",
    "data/snowrecon_handoff_fringe.csv": "4d5efe55323d39a77547786aaac69f515e8492410c563d354c3418b2296cc2e2",
    "data/snowrecon_handoff_furano.csv": "5d1a208d1a8a1113a1c4ba248c8e7c780043c3202c343a2c138d5d08aa7d4c17",
    "data/snowrecon_handoff_lift_growth.csv": "5d1a208d1a8a1113a1c4ba248c8e7c780043c3202c343a2c138d5d08aa7d4c17",
    "data/snowrecon_handoff_lot_min.csv": "4e0309a597435dcea2f06ed9e5773f6ddec0681ecbfeba4436899c657b539fde",
    "data/snowrecon_handoff_niseko.csv": "7965ac6418dbd0d41aad57658c8610497d99bb3eed0231cb21248bedfeaa515b",
    "data/snowrecon_handoff_preview.csv": "dbf1b3b0ff182ba5ef90f0976288dda9ff7aaf2a82fbd89b686353037740b9a0",
    "data/snowrecon_handoff_rankoshi.csv": "6a7fec115b39ab3015f0f25ee8c58f22dab0e49389eb771ca0a7d060f0f99d04",
    "data/snowrecon_handoff_rankoshi_finish.csv": "6a7fec115b39ab3015f0f25ee8c58f22dab0e49389eb771ca0a7d060f0f99d04",
    "data/snowrecon_handoff_resume.csv": "66e6665265ace002d0bf40e2ae7b3ebadbd7e1eb920343d13d20c7c9d4a9b471",
    "data/snowrecon_handoff_skithrough_preview.csv": "0121a914c47851c29be3ee68ac8222e36ea783c41b3c165859f4172cc45d2825",
    "data/snowrecon_handoff_view_clear.csv": "5af4293e015c1a32a118c76e4457e4da6764f0df075ad7af95fc1df50cc449e8",
    "data/snowrecon_handoff_view_first.csv": "5d1a208d1a8a1113a1c4ba248c8e7c780043c3202c343a2c138d5d08aa7d4c17",
    "docs/snowrecon_candidate_book.json": "361ed63468317ab6e4a013b84615ea1a264a970121575e13e4be63ab33cc2845",
    "docs/snowrecon_candidate_book_v2.json": "5a132fd4db38d4dbbdd0d13dd9ed8acf4a1e78ecd08fc062bbbb18bae0cdae42",
}
