"""Continuation only. Separate metered runs for northern and southern Utah."""

from search92 import *

old = read("data/ut92/review.json")
pending = [a for a in old["windows"] if a["status"].startswith("pending")]
assert len(pending) == 777


def rows(phase):
    return [
        jobs[a["index"]]
        for g in list(groups)[1:]
        for a in pending
        if a["group"] == g and (phase == "all" or (phase == "north") == (g == "Uintas"))
    ]


def fetch94(r):
    if not tile(r).exists() and not (W / "stop").exists():
        win.fetch(("UT", r))


def batch(phase):
    with patch.object(edges.requests, "request", checked), ThreadPoolExecutor(
        5
    ) as pool:
        list(pool.map(fetch94, rows(phase)))


def screen(r):
    i = r["index"]
    if not tile(r).exists():
        return
    assert read(W / f"union-{i}")["source_sha256"] == old["windows"][i]["source_sha256"]
    search(r)


if __name__ == "__main__":
    phase = sys.argv[1]
    if phase == "screen":
        with get_context("spawn").Pool(3) as pool:
            list(pool.imap_unordered(screen, rows("all")))
    else:
        batch(phase)
