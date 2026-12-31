from region import *
from collections import Counter


def pack(index):
    w = setup(index)
    out = {}
    tasks = tasks_for(index)
    for s, q in tasks:
        p = win.dest(s, q)
        log = p.with_suffix(".summary")
        if not log.exists():
            err = p.with_suffix(".error")
            assert err.exists() and not p.exists(), p
            out[p.stem] = dict(status="pending_retry", error=err.read_text())
            continue
        v = read(log)
        if v["status"] == "screened":
            v["terminals"] = len(read(p.with_suffix(".lines.gz")))
            for j, a in enumerate(v["probes"]):
                if s == "AK" or not a["upper"]["keep"]:
                    continue
                hits = read(p.with_suffix(f".hit{j}"))
                a["parcels"] = [
                    {n: b for n, b in r.items() if n != "shape"} for r in hits
                ]
        out[p.stem] = v
    assert len(out) == len(tasks)
    with gzip.open(D / (str(index) + "-paths.jsonl.gz")) as f:
        assert sum(1 for line in f) == sum(v.get("terminals", 0) for v in out.values())
    win.dump(D / (str(index) + "-windows.json.gz"), out)
    print(index, Counter(v["status"] for v in out.values()), flush=True)
    # Remove only this batch's generated DEMs after verifying both archives.
    for p in w.glob("locked-*.tif"):
        assert p.stem in out
        p.unlink()


if __name__ == "__main__":
    pack(int(sys.argv[1]))
