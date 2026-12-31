from adjacent import *
from snowrecon_broadwater5 import e, a, read, save, PAD, STATE
import subprocess


def check():
    free = (
        int(
            subprocess.check_output(["df", "-k", "."], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )
    if free < 5 * 2**30:
        raise SystemExit("space")
    return free


n.LIMIT = 2**31 - sum(int(p.read_text()) for p in WORK.glob("*/bytes"))
e.WORK = WORK
e.guard = check
e.setup()


def inputs(rank):
    file = next(D.glob(str(rank) + "-*.json"))
    r = read(file)
    data = read(WORK / (file.stem + ".geo"))
    ids = r["parents"]
    ledger = r["ledger"]
    geo = {
        k: sh.geometry.shape(data[k])
        for k, x in ledger.items()
        if k in ids
        or (
            x["block"]
            and any(
                v["connected"] and ledger[j]["block"] == x["block"]
                for j, v in x["contacts"].items()
            )
        )
    }
    return r, geo


def main():
    jobs = {}
    for rank in sites:
        r, g = inputs(rank)
        p = sh.union_all(list(g.values()))
        jobs[str(rank)] = n.row(str(rank), p)
        print(rank, len(g), p.bounds, flush=True)
    save(WORK / "jobs", jobs)
    for pid in jobs:
        try:
            e.acquire(pid)
            info = read(WORK / (pid + ".info"))
            save(D / (pid + ".windows.json"), info)
        except Exception as err:
            print(pid, type(err).__name__, str(err)[:120], flush=True)


if __name__ == "__main__":
    main()
