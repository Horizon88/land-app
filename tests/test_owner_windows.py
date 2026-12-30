import gzip
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_owner_windows as check
    import snowrecon_block_sources as meta
    import snowrecon_owner_windows as w


def test_metadata_only():
    rows = w.load(meta.OUT)
    assert len(rows) == 57
    assert sum(bool(r["fields"]) for r in rows) == 25
    assert sum(r["fields"] is None for r in rows) == 5
    assert not any(
        meta.NAME.fullmatch(k)
        for k in [
            "owner_hash",
            "OwnerAddLine1",
            "OwnerCSZ",
            "Taxpayer",
            "Ownership",
            "owner_phone",
        ]
    )


def test_no_name_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "WORK", tmp_path)
    (tmp_path / "queries").write_text(
        json.dumps({"zone": {"bounds": [-111.1, 46, -111, 46.1], "ids": [1]}})
    )
    monkeypatch.setattr(w, "objects", lambda b: [1, 2, 3])
    monkeypatch.setattr(
        w,
        "page",
        lambda ids: [
            (
                str(i).zfill(17),
                sh.box(-111.02 + i * 0.01, 46.04, -111.02 + (i + 1) * 0.01, 46.05),
                "synthetic" if i < 3 else "unrelated",
            )
            for i in ids
        ],
    )
    with patch.object(w.fiona, "open") as src:
        src.return_value.__enter__.return_value.filter.return_value = []
        w.blocks()
    with gzip.open(tmp_path / "lots.gz", "rt") as src:
        text = src.read()
    assert "synthetic" not in text and "unrelated" not in text
    d = json.loads(text)
    assert len(d["roots"]) == 1 and len(d["blocks"][0]) == 2 and len(d["lots"]) == 3


def test_cap_and_window_are_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "WORK", tmp_path)
    np.savez(tmp_path / "edges.npz", a=[0, 1], b=[1, 2], length=[500, 500])
    ids = ["a", "b", "c"]
    p = np.array(
        [
            sh.box(-111, 46, -110.98, 46.02),
            sh.box(-110.98, 46, -110.96, 46.02),
            sh.box(-110.96, 46, -110.94, 46.02),
        ]
    )
    windows = {
        "one": {"bounds": [-111.1, 45.99, -110.965, 46.03], "floor_m": 1, "ids": [1, 2]}
    }
    monkeypatch.setattr(w, "inputs", lambda: windows)
    report, *_ = w.audit_pairs(ids, p, set(ids), [ids[:2]])
    assert report["matching"] == {"pairs": 1, "cap": 1, "edge": 0, "either": 1}
    assert report["mixed"] == {"pairs": 1, "cap": 1, "edge": 1, "either": 1}
    windows["two"] = {
        "bounds": [-110.99, 45.99, -110.93, 46.03],
        "floor_m": 1,
        "ids": [2, 3],
    }
    assert w.audit_pairs(ids, p, set(ids), [ids[:2]])[0]["mixed"]["edge"] == 0


def test_publication():
    check.check()
    data = w.load(w.OUT)
    assert len(data["windows"]) == 139
    assert data["root_lots"] == 231973
    assert sum(data["block_sizes"].values()) == 17826
    assert all(
        sum(data["ordered"][k].values()) == n for k, n in data["evaluated"].items()
    )
    rows = w.load(w.DECK)["rows"]
    assert rows == sorted(rows, key=w.ob.rank)
    for row in rows:
        assert len(row["parcel_shapes"]) <= 5
        if row["tier"] in ("pass", "discretion", "steep terrain review"):
            for key in ("cat_line", "descent"):
                assert (
                    sh.geometry.shape(row["geometry"])
                    .buffer(1e-8)
                    .covers(sh.LineString(row[key]))
                )
