from itertools import combinations
from pathlib import Path
import sys
import shapely as sh
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_p1_wholesite as run
import check_snowrecon_p1_wholesite as check


def test_report():
    with run.guard():
        check.check()


def test_ring():
    seed = sh.box(0, 0, 2, 2)
    others = [sh.box(x, 0, x + 1, 1) for x in [2, 32, 32.01, 302, 303, 400]]
    found = run.rings(seed, others, [sh.LineString([(2, 0), (304, 0)])])
    assert [i for i, n, _ in found if n == 1] == [
        i for i, g in enumerate(others) if g.distance(seed) <= 30
    ]
    assert [i for i, n, _ in found if n == 2] == [2, 3, 4]


def test_interfaces(monkeypatch):
    monkeypatch.setattr(
        run.b, "graph", lambda shapes, strips: list(combinations(range(len(shapes)), 2))
    )
    rec = {
        k: dict(kind=v)
        for k, v in enumerate(
            ["clearable", "national forest", "ski interface", "ski-through only"]
        )
    }
    assert list(
        run.blocks(dict(lots=[0], ring=rec), {k: [None] for k in rec}, rec, None)
    ) == [(0,), (0, 3)]


def test_needs():
    r = dict(
        delta=dict(vertical_m=1, length_m=0, drop_m=0, days=None, views=[]),
        needs=["tbar_flag"],
        stops=[],
    )
    assert not run.improvement(r, dict(needs=[]))
    assert run.improvement(r, dict(needs=["tbar_flag"]))


def test_stations():
    table = {
        str(i): dict(lon=[140, i], lat=[43, 0], alt=z, elems="000001")
        for i, z in enumerate([151, 152, 150, 1])
    }
    assert [
        (k, match) for k, _, _, match in run.station_choice([140, 43], 0, table)
    ] == [("0", False), ("1", False), ("2", True)]


@pytest.mark.parametrize(
    "mesh,normal,flag",
    [
        (150, 100, False),
        (151, 100, True),
        (249, 300, True),
        (61, 40, True),
        (20, 40, False),
        (None, 40, None),
    ],
)
def test_thresholds(mesh, normal, flag):
    assert run.disagree(mesh, normal) == flag


def test_guard():
    run.allowed(run.native.PREFIX + "17/1/1.png")
    for url in (
        "https://www.geospatial.jp/",
        "https://example.org/",
        run.native.PREFIX + "15/1/1.png",
    ):
        with pytest.raises(ValueError):
            run.allowed(url)


def test_live_inputs_unchanged():
    for path, expected in PINS.items():
        assert run.view.digest(run.ROOT / path) == expected


PINS = {
    "scripts/snowrecon_snowline.py": "897ed4b9dbb825663bd24faf61d884ce751f89ed0bdf277d5d1131d4e51a5103",
    "scripts/snowrecon_batch.py": "b3faf94437dda9a126be46b5b6bbfb13373baa10e6f71384836d9d6e84421c59",
    "scripts/snowrecon_hb035_tomamu.py": "d6e71146733f811f7c64e54682e24c505eb846b810fbd48e7999f6b043ce81e0",
    "scripts/snowrecon_us_gates.json": "25300ca0c5c20c29736e0ac39ab8443188637bf732e1377fe9da82296bb5e8f1",
    "scripts/snowrecon_site_rules_v3.json": "ec358f4eba860416e231ff201de7624075e2de4d40233a8e9697965558b21999",
    "data/snowrecon_snowline.json": "5a4bc9f0d2b57d0bef7e2a16197ce09f99b0e5bc2b2f29ffa5e2bc7856756dfd",
    "docs/snowrecon_candidate_book_v2.json": "5a132fd4db38d4dbbdd0d13dd9ed8acf4a1e78ecd08fc062bbbb18bae0cdae42",
    "docs/snowrecon_candidate_book.json": "361ed63468317ab6e4a013b84615ea1a264a970121575e13e4be63ab33cc2845",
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
}


def test_first_ring_reconciliation():
    doc = run.json.loads(run.REPORT.read_bytes())
    omitted = [
        doc["lots"][int(i)]
        for site in doc["sites"].values()
        for i in site["not_combined"]
    ]
    assert len(omitted) == doc["totals"]["neighbours_not_combined"] == 645
    assert (
        sum(
            lot["kind"] in ("clearable", "sliver_review", "ski-through only")
            for lot in omitted
        )
        == 585
    )
    for site in doc["sites"].values():
        for entry in site["not_combined"].values():
            if entry["minimum_lots"] is not None:
                assert entry["minimum_lots"] > 5


def test_neighbour_chain_and_point(monkeypatch):
    # Metric fixtures exercise the real shared-edge and mapped-strip graph.
    monkeypatch.setattr(run.core, "local_crs", lambda g: None)
    monkeypatch.setattr(run.core, "to_metres", lambda g, crs: g)
    parts = {i: (sh.box(10 * i, 0, 10 * (i + 1), 10),) for i in range(6)}
    parts[6] = (sh.box(-2, -2, 0, 0),)
    parts[7] = (sh.box(-3, 3, -1, 4),)
    parts[8] = (sh.box(-2, 5, 0, 7),)
    lots = [dict(kind="clearable", hash=i) for i in parts]
    ring = [
        [
            i,
            int(i >= 4),
            g.distance(sh.union_all([parts[k][0] for k in range(4)])),
            None,
        ]
        for i, (g,) in parts.items()
    ]
    site = dict(lots=[0, 1, 2, 3], ring=ring, blocks={}, untested=[[0, 1, 2, 3, 4]])
    out = run.neighbour_ledger(site, lots, parts, sh.STRtree([]))
    assert set(out) == {"5", "6", "7", "8"}
    assert out["5"]["minimum_lots"] == 6
    assert "Point contact" in out["6"]["reason"]
    assert "strip" in out["7"]["reason"]
    assert out["8"]["shared_edge_m"] == 2
