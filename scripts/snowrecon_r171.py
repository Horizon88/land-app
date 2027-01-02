"""Build the blocked-source branch only. Successful responses require review."""

import json
from pathlib import Path
from datetime import datetime
import snowrecon_inputs as inp
from snowrecon_r171_sources import ROOT, NOTICE, sources, photo_url
from snowrecon_r170_sources import read

QUOTE = "【サービス停止期間】 2026年12月29日（火）0時 ～ 2027年1月3日（日）24時（予定） サービスは、安全性を確認したうえで、順次再開する予定です。"


def fields(row, *names):
    return {k: row[k] for k in names}


def index():
    packet = read(inp.R158)
    roads = read(inp.R166)["roads"]
    out = []
    for x in roads:
        old = packet["rows"].get(x["id"])
        out.append(
            dict(
                **fields(
                    x,
                    "id",
                    "town",
                    "point",
                    "median",
                    "p25",
                    "travel",
                    "road",
                    "count",
                    "penalty",
                    "status",
                    "config",
                    "km",
                ),
                source="r166",
                rule10=fields(old, "screen", "resorts") if old else None,
            )
        )
    otaru = read(inp.OTARU_R142)["rows"]
    by_id = {x["id"]: x for x in otaru}
    for key, x in read(inp.SNOW_R141)["sites"].items():
        detail = by_id.get(key, x)
        out.append(
            dict(
                id=key,
                **fields(x, "town", "point"),
                **fields(detail, "travel", "median", "p25", "road"),
                count=len(detail["lots"]),
                status="wait" if key in by_id else "Below floor",
                source="otaru_r142" if key in by_id else "snow_r141",
                rule10=fields(
                    detail,
                    "ski_m",
                    "piste_m",
                    *(["resorts"] if key in by_id else ["area_overlap"]),
                ),
            )
        )
    history = {x["id"]: x for x in read(inp.OTARU_R143)["backup"]["rows"]}
    for x in packet["snow"]:
        h = history[x["id"]]
        out.append(
            dict(
                **fields(x, "id", "town", "median", "p25", "road", "travel"),
                source="r158",
                point=h["paths"]["lift"][0],
                count=len(h["lots"]),
                status="snow hold",
                km=min(x["km"].values()),
                rule10=fields(
                    h,
                    "resort",
                    "ski_m",
                    "piste_m",
                    "building",
                    "overlap_m2",
                    "piste_contact",
                ),
            )
        )
    assert len(out) == len({x["id"] for x in out}) == 264
    assert all(len(x["travel"]) == 7 and 1 <= x["count"] <= 5 for x in out)
    return sorted(out, key=lambda x: x.get("km", float("inf")))


def build(receipts, rounds=3):
    notice = receipts["notice"]
    assert (
        notice["url"] == NOTICE
        and notice["sha256"]
        == "a8b0a752f02a9527d7667b9d8a6bc9de8ef3a7e4e5cb34c45c4cb2d1df43ded3"
    )
    assert notice["http"] == 200 and len(QUOTE) < 200
    photo = receipts["photo-留寿都村"]
    assert photo["http"] == 403 and photo["url"] == photo_url(
        read(inp.R166)["roads"][0]["point"]
    )
    previous = None
    for n in range(1, rounds + 1):
        for j, source in enumerate(sources()):
            r = receipts[f"{n}-{j}"]
            assert r["url"] == source and (
                r["http"] == 503 or r.get("error") == "gaierror"
            )
            start = datetime.fromisoformat(r["start"])
            if previous:
                assert (start - previous).total_seconds() >= (7200 if j == 0 else 0)
            previous = datetime.fromisoformat(r["end"])
            assert previous >= start
    assert len(receipts) == 2 + rounds * 10 and all(
        x["free"] >= 6 * 2**30 for x in receipts.values()
    )
    old = read(inp.R170)
    return dict(
        rows=index(),
        receipts=receipts,
        rounds=rounds,
        quote=QUOTE,
        totalHa=old["totalHa"],
        targets=[
            dict(
                **fields(x, "town", "file", "liveHa"),
                status="not available (suspension, no replacement URL)",
            )
            for x in old["rows"]
        ],
        forest=old["forest"]["towns"],
        released=0,
        scope=dict(region="Hokkaido", newLots=0, honshu=0, lane20Intersection=0),
        status="unresolved",
        newDEM=0,
        newRoad=0,
        archives=0,
    )


if __name__ == "__main__":
    import sys

    rounds = 1 if sys.argv[1:] == ["--preview"] else 3
    receipts = {
        p.stem: read(p)
        for p in ROOT.glob("*.json")
        if p.stem in {"notice", "photo-留寿都村"} or p.stem[0] in "123"
    }
    result = build(receipts, rounds)
    Path(inp.R171).write_text(
        json.dumps(
            inp.stamped(inp.R171, result), ensure_ascii=False, separators=(",", ":")
        )
        + "\n"
    )
