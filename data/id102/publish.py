"""Produce public diagnostics only. No parcel geometry or comparison keys."""

from layouts import *
from check_snowrecon_story import safe
from summary76 import meter
import gzip, subprocess, shutil, sys


def checked(path, data):
    safe(data)
    write(D / path, data)


def ledger():
    strips = []
    tables = {}
    blocks = []
    for p in sorted(W.glob("*.log")):
        c = p.stem
        report = read(p)
        entries = read(W / (c + ".heights"))
        b = read(W / (c + ".rank"))
        report.update(
            status=Counter(x["status"] for x in entries.values()),
            floor_triage=sum(v.get("floor_triage", False) for v in entries.values()),
            source=next(u for k, u, s, b in jobs() if k == c),
        )
        strips.append(report)
        for k, v in b["notes"].items():
            entries[k]["hold"] = v
        tables[c] = entries
        blocks.extend(b["blocks"])
    assert len(strips) == 15
    checked(
        "strips.json",
        dict(
            strips=strips,
            excluded=sorted(exclude),
            sources=[IDL, SMA],
            gaps={"Butte": "zero parcel features", "Lemhi": "192-feature subset only"},
            previous=prior(),
        ),
    )
    data = dict(
        tables=tables,
        blocks=sorted(
            blocks, key=lambda b: -(b["priority"] if b["priority"] != None else -1e99)
        ),
    )
    safe(data)
    (D / "inventory.json.gz").write_bytes(
        gzip.compress(
            json.dumps(data, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )
    print(len(blocks))


def verdict(records):
    return EXCLUDED if any(r["rule10"] == EXCLUDED for r in records) else "unresolved"


def review():
    records = {}
    cards = []
    tr = read(W / "travel")
    runs = read(W / "runs")
    reach = read(W / "reach")
    for p in sorted(W.glob("*.layouts")):
        c = p.stem
        d = read(p)
        refs = read(W / (c + ".references"))
        flags = read(W / (c + ".flags"))
        records[c] = d["records"]
        clipped = read(W / (c + ".strip"))
        keys = Counter(a["parcel"] for a in records[c].values())
        for i, r in records[c].items():
            assert re.fullmatch(r"[a-zA-Z0-9. _-]+", r["parcel"])
            r["duplicate_key"] = keys[r["parcel"]] > 1
            for n in r["neighbours"]:
                if n["same"] and n["connected"] and str(n["feature"]) not in records[c]:
                    n["hold"] = (
                        "outside private strip"
                        if str(n["feature"]) not in clipped
                        else "separate clipped component"
                    )
            r.update(flags[i], travel=tr[c + i], operating=refs[i])
            if c == "Clearwater" and runs["matches"][i]["tuple_hit"]:
                r.update(
                    rule10=EXCLUDED,
                    reason="Recorded entity and full mailing tuple match a parcel crossed by operating downhill runs.",
                )
            if r["nearest_m"] == 0:
                r.update(
                    rule10=EXCLUDED,
                    reason="Mapped operating ski area intersects this lot.",
                )
        for pos, b in enumerate(ranked()[:20], 1):
            if b["county"] != c:
                continue
            sites = []
            for j, s in enumerate(d["sites"]):
                if s["rank"] != pos:
                    continue
                s.pop("shape", None)
                s.update(reach[c + str(j)])
                s["rule10"] = verdict([records[c][str(i)] for i in s["parts"]])
                f = (
                    W
                    / ("native-" + str(pos) + "-" + "-".join(map(str, s["parts"])))
                    / "result"
                )
                if f.exists():
                    s["native"] = read(f)
                    s["status"] = s["native"]["status"]
                elif s["status"] == "native queue":
                    s.update(status="pending_lidar", reason="native batch limit")
                sites.append(s)
            lots = {str(i): records[c][str(i)] for i in b["parts"]}
            cards.append(
                dict(
                    b,
                    rank=pos,
                    travel=tr[str(pos)],
                    lots=lots,
                    sites=sorted(
                        sites,
                        key=lambda s: (s["rule10"] == EXCLUDED, "native" not in s),
                    ),
                    rule10=verdict(lots.values()),
                    candidate=False,
                )
            )
    assert len(cards) == 20
    cards.sort(key=lambda r: (r["rule10"] == EXCLUDED, r["rank"]))
    sites = [s for b in cards for s in b["sites"]]
    print(
        len(sites),
        Counter(s["status"] for s in sites),
        Counter(s["rule10"] for s in sites),
    )
    checked(
        "review.json",
        dict(
            cards=cards,
            claims=[],
            controls=json.loads(Path(".west/cal102.log").read_text().splitlines()[-1]),
            run_crossings=runs["crossings"],
        ),
    )


def finish():
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    stats = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) <= len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and stats["acquired_bytes"] < 2**30
    )
    checked(
        "disk.json",
        dict(
            **logs,
            **stats,
            requests=len(logs["root"]),
            extra_preflight_checks=len(logs["df"]) - len(logs["root"])
        ),
    )
    if (
        not (W / "ut102-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    if "finish" in sys.argv:
        finish()
    else:
        ledger()
        review()
