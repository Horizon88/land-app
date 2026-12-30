"""Validate public parcel files, closed rings, counts and geodesic search margins."""

from collections import Counter
from pathlib import Path
import gzip
import hashlib
import json
import re

import numpy as np
from pyproj import Geod
import shapely as sh

ROOT = Path(__file__).resolve().parents[1] / "docs/parcel_context"
GEOD = Geod(ellps="WGS84")
NOTES = {
    "No surrounding parcel data here.",
    "Some nearby parcel data is unavailable.",
    "Plot edge unavailable. Parcel distances are approximate.",
}


def check(folder):
    manifest = json.loads((folder / "index.json").read_bytes())
    report = json.loads((folder / "coverage.json").read_bytes())
    assert set(manifest) == {"tiles", "notes"}
    assert manifest["notes"] == {i: d["note"] for i, d in report.items() if d["note"]}
    assert set(manifest["notes"].values()) <= NOTES
    files = {folder / "index.json", folder / "coverage.json"}
    lines = []
    for key, *bounds in manifest["tiles"]:
        assert re.fullmatch("[0-9a-f]{16}", key)
        file = folder / (key + ".bin")
        assert file not in files
        files.add(file)
        raw = file.read_bytes()
        assert hashlib.sha256(raw).hexdigest()[:16] == key
        data = np.frombuffer(gzip.decompress(raw), dtype="<i4")
        n = int(data[0])
        lengths = data[1 : n + 1]
        assert n > 0 and len(lengths) == n and lengths.min() >= 4
        xy = data[n + 1 :].reshape(-1, 2).cumsum(axis=0)
        assert len(xy) == lengths.sum()
        ends = lengths.cumsum() - 1
        starts = np.r_[0, ends[:-1] + 1]
        xy -= np.repeat(np.vstack(([0, 0], xy[ends[:-1]])), lengths, axis=0)
        assert np.array_equal(xy[starts], xy[ends])
        assert bounds == [*xy.min(axis=0), *xy.max(axis=0)]
        assert (
            -180e6 <= bounds[0] <= bounds[2] <= 180e6
            and 20e6 <= bounds[1] <= bounds[3] <= 65e6
        )
        lines.extend(sh.linestrings(xy / 1e6, indices=np.repeat(np.arange(n), lengths)))
    assert (
        set(folder.iterdir()) == files
        and max(f.stat().st_size for f in files) < 5_000_000
    )
    tree = sh.STRtree(lines)
    decks, ok = Counter(), Counter()
    for i, d in report.items():
        assert set(d) == set(
            "decks plot window rings oldExtentM sources missing note".split()
        )
        assert re.fullmatch(r"[A-Za-z0-9_.-]+", i), i
        assert all(re.fullmatch("[a-z0-9-]+", t) for t in d["decks"])
        assert all(
            re.fullmatch(
                r"AMX:(?:[0-9]{5}|Honshu)|(?:[0-9]{2,5}|ID)(?::[A-Za-z ]+)?|cached:stevens-pass-w",
                k,
            )
            for k in d["sources"] + d["missing"]
        )
        assert d["oldExtentM"] is None or isinstance(d["oldExtentM"], int)
        decks.update(d["decks"])
        w, s, e, n = d["window"]
        assert d["rings"] == len(
            tree.query(sh.box(w, s, e, n), predicate="intersects")
        ), i
        if not d["plot"] or d["missing"] or not d["sources"] or d["rings"] < 2:
            assert d["note"], i
        if d["note"]:
            continue
        x, y, X, Y = d["plot"]
        assert w < x <= X < e and s < y <= Y < n
        assert (
            min(
                GEOD.inv(*pair)[2]
                for pair in [(w, n, x, n), (X, n, e, n), (x, s, x, y), (X, Y, X, n)]
            )
            >= 3000
        ), i
        ok.update(d["decks"])
    print(
        folder.name,
        len(report) - len(manifest["notes"]),
        "/",
        len(report),
        sum(f.stat().st_size for f in files),
        "bytes",
    )
    for deck, total in decks.items():
        print(deck, ok[deck], total)


if __name__ == "__main__":
    for folder in sorted(ROOT.iterdir()):
        if folder.is_dir():
            check(folder)
