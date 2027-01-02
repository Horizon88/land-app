"""Replay the frozen graph with native lot bounds. No missing terrain counts against relief."""

from snowrecon_b71_r28_native import *


def compile_filter():
    source = Path("scripts/snowrecon_b71_r28_graph.cpp")
    assert hashfile(source) == packed(CENSUS)["enumerator"]
    s = source.read_text().replace(
        "count28[level][reason]++;", "count28[level][reason]++;record28(group28,level,reason);"
    )
    (D / "enumerate28.inc").write_text(s.rstrip()[:-1] + "return 0;}\n")
    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-O3",
            "-I",
            str(D),
            "scripts/snowrecon_b71_r28_filter.cpp",
            "-o",
            str(D / "filter"),
        ],
        check=True,
    )


def filter28(k):
    t = read(D / ("graph" + k))
    data = read(D / ("detail" + k))
    pins = {
        u: hashfile(tile(u)) if tile(u).exists() and tile(u).stat().st_size else None
        for u in sorted({u for r in data for u in r["keys"]})
    }
    with (D / ("evidence" + k)).open("w") as f:
        for r in data:
            low = r.get("lowest", {})
            print(
                r.get("lo", 1e10),
                r.get("hi", -1e10),
                low.get("z", 1e10),
                int(low.get("live") == "pass"),
                int(bool(r.get("void") or any(not pins[u] for u in r["keys"]))),
                file=f,
            )
    with (D / ("input" + k)).open() as f:
        out = subprocess.check_output(
            [D / "filter", D / ("evidence" + k), D / ("jobs" + k)], stdin=f
        ).decode()
    counts = [list(map(int, row.split())) for row in out.splitlines()]
    assert counts[:5] == read(D / ("counts" + k))
    assert all(a[:2] == b0[:2] and a[2] == sum(b0[2:]) for a, b0 in zip(counts, counts[5:]))
    print(k, counts[5:], flush=True)
    write(D / ("limits" + k), dict(counts=counts[5:], pins=pins, detail=data))


if __name__ == "__main__":
    compile_filter()
    for k in reversed(TOWNS):
        filter28(k)
