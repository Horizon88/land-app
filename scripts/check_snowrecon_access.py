"""Offline schema and category checks for Plot Swipe travel data."""

import json
import re
from pathlib import Path


def check():
    table = json.loads(
        (
            Path(__file__).resolve().parents[1] / "docs/snowrecon_access.json"
        ).read_bytes()
    )
    assert set(table) == {"points", "plots", "variants", "_inputs"}
    points = table["points"]
    for p in points:
        assert len(p) in (6, 10)
        assert -180 <= p[-2] <= 180 and -90 <= p[-1] <= 90
        if len(p) == 10:
            code, name, use, length, surface, scheduled, major, source = p[:-2]
            assert re.fullmatch("[A-Z0-9-]+", code), code
            assert use in ("private", "public", "unknown")
            assert type(length) is int and length >= 0 and isinstance(surface, str)
            assert type(scheduled) is bool and type(major) is bool
            assert source in ("commercial", "S", "U", "")
            if scheduled or major:
                assert use == "public"
        else:
            name, pop, year, code = p[:-2]
            assert (
                type(pop) is int and pop > 0 and year in (2020, 2025) and code.isdigit()
            )
        assert name and not re.search(r"@|https?:|[<>]|\d{3}[- ]\d{3}[- ]\d{4}", name)
    assert table["variants"].keys() <= table["plots"].keys()
    for rows in [table["plots"], *table["variants"].values()]:
        for row in rows.values():
            assert len(row) == 22 and all(type(n) is int and n >= 0 for n in row)
            p = [points[i] for i in row[::2]]
            assert all(len(a) == 10 for a in p[:6])
            assert all(len(a) == 6 for a in p[6:])
            assert all(a[2] == "public" for a in p[1:6])
            assert p[3][5] and p[4][5] and p[5][6]
            assert p[9][1] >= 50000 and p[10][1] >= 100000
            assert row[1] <= row[3] <= row[5] and row[3] <= row[7] <= row[9]
            assert row[13] <= row[15] <= row[17] and row[13] <= row[19] <= row[21]
    print("Checked travel records", len(table["plots"]))


if __name__ == "__main__":
    check()
