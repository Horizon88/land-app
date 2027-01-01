from freeze113 import *
from queue113 import batch, queue, Counter
from pathlib import Path
import shutil, sys


def report():
    stops = load("stops")
    flags = load("flags")
    rows = queue()
    assert list(stops) == batch()
    cards = []
    lines = [
        "# Utah band · native diagnostics only",
        "",
        "[All 1,183 layouts and queue dispositions](queue.json) · [Shared edges and source cuts](blocks.json) · [External contacts](ring.json) · [Native stops](stops.json)",
        "",
        "|Wasatch layout|Best in reach, m|Short, m|Gap, m|Endpoints|Start, m|Own floor, m|n|r²|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        k = row["key"]
        if k not in stops:
            continue
        v = stops[k]
        row["stage"] = "replayed · no verified block"
        ids = k.split("|")[-1]
        f = v["fit"]
        a = v["inside"]
        assert not v["qualifying"] and a["start_m"] >= f["floor_m"]
        lines.append(
            f"|{ids}|{a['return_m']}|{a['short_m']}|{a['road_m']}|{v['endpoints']}|{a['start_m']}|{f['floor_m']}|{f['n']}|{f['r2']}|"
        )
        cards.append(dict(key=k, flags={i: flags[i] for i in ids.split("+")}, **v))
    return (
        dict(counts=Counter(r["stage"] for r in rows), rows=rows),
        cards,
        "\n".join(lines) + "\n",
    )


def finish():
    from summary76 import meter

    W = Path(".west/nv90")
    write = lambda p, d: p.write_text(json.dumps(d))
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    m = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) == len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] < 2**30
    )
    print(m)
    write(D / "disk.json", dict(**logs, **m))
    if (
        not (W / "ut113-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    q, c, table = report()
    for file, obj in [("queue", q), ("cards", c)]:
        (D / (file + ".json")).write_text(json.dumps(obj, separators=(",", ":")))
    (D / "ledger.md").write_text(table)
    if "finish" in sys.argv:
        finish()
