"""Overlap network and CPU while retaining only outstanding DEM cores."""

from pack import *
import shutil


def run(index):
    w = setup(index)
    tasks = schedule()[350 * index : 350 * (index + 1)]

    def tile(item):
        p = win.dest(*item)
        if not p.with_suffix(".lines.gz").exists():
            if shutil.disk_usage(w).free < 7 * 2**30:
                p.with_suffix(".error").write_text("disk reserve")
            else:
                win.fetch(item)
        return p

    def finish(p):
        if p.exists():
            process(p)
            if p.with_suffix(".lines.gz").exists():
                p.unlink()

    with ThreadPoolExecutor(4) as pool:
        for p in pool.map(tile, tasks):
            finish(p)
    queries(w)
    pack(index)


if __name__ == "__main__":
    for a in sys.argv[1:]:
        run(int(a))
