"""Package completed windows, preserving explicit missing and unscheduled rows."""

from scan import *
import gzip, subprocess


def package(s):
    counts = Counter()
    keys, index = holdings(s)
    windows_out = {}
    paths = []
    for q in load(OUT / (s + "-queue.json.gz")):
        f = dest(s, q)
        key = f.stem
        summary = f.with_suffix(".summary")
        failure = f.with_suffix(".error")
        r = dict(status="pending_budget")
        if summary.exists():
            r = read(summary)
            if r["status"] == "screened":
                for a in ("origins", "kept"):
                    counts[a] += r[a]
                winners = load(f.with_suffix(".lines.gz"))
                r["terminals"] = len(winners)
                for w in winners:
                    y, x = np.divmod(w["cells"], 1000)
                    line = sh.LineString(
                        np.column_stack((q["x"] - 995 + x * 10, q["y"] + 8995 - y * 10))
                    )
                    w["ledger_hits"] = sorted(
                        keys[i] for i in index.query(line, predicate="intersects")
                    )
                    if w["ledger_hits"]:
                        counts["with_ledger_hits"] += 1
                    w.update(tile=key, triage_only=True)
                paths.extend(winners)
                for i, probe in enumerate(r["probes"]):
                    if not probe["upper"]["keep"]:
                        continue
                    counts["probes"] += 1
                    if s == "AK":
                        continue
                    h = f.with_suffix(".hit" + str(i))
                    rows = read(h)
                    probe["parcels"] = [
                        {k: v for k, v in a.items() if k != "shape"} for a in rows
                    ]
                    counts["query_errors"] += sum("error" in a for a in rows)
        elif failure.exists():
            r = dict(status="pending_retry", error=failure.read_text())
        counts[r["status"]] += 1
        windows_out[key] = r
    counts.update(scheduled=len(windows_out), terminals=len(paths))
    dump(OUT / (s + "-windows.json.gz"), windows_out)
    paths.sort(key=lambda v: -v["rank_m"])
    with gzip.GzipFile(str(OUT / (s + "-paths.jsonl.gz")), "wb", mtime=0) as archive:
        for path in paths:
            archive.write(
                (
                    json.dumps(path, separators=(",", ":"), allow_nan=False) + "\n"
                ).encode()
            )
    print(s, counts, flush=True)
    return counts


def report():
    regions = {s: package(s) for s in CRS}
    minimum = min(
        [int(k) * 1024 for k in (WORK / "df").read_text().split()]
        + pinned()["free_bytes"]
    )
    save(
        OUT / "summary.json",
        dict(
            regions=regions,
            acquired_bytes=budget(),
            minimum_free_bytes=minimum,
            after_bytes=int(
                subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3]
            )
            * 1024,
            scope="partial",
            claims=[],
            promotions=[],
        ),
    )


if __name__ == "__main__":
    report()
