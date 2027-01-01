"""Read only verified public-coordinate whole lots. Keep labels out of the cache."""

import gzip, multiprocessing as mp, os, json, subprocess
from pathlib import Path
from snowrecon_b71_r10_scope import REF, sha, write
from snowrecon_b71_r7_scope import read
from snowrecon_b71_r9_cadastre import verified
from snowrecon_b71_r9_scope import disk, T, v, sh, core
from snowrecon_hok_b71_r4 import circle


def towns():
    a = read("docs/snowrecon_b71_r7_archives.json")
    h = read("docs/snowrecon_hok_b71_census.json")["towns"]
    towns = {k: t["town"] for k, t in h.items() if t["nearest_m"] <= 40000}
    towns.update({k: t["name"] for k, t in a["towns"].items() if not k.startswith("01")})
    for n in [153, 154]:
        data = json.loads(
            subprocess.check_output(["git", "show", REF + ":docs/snowrecon_r" + str(n) + "_census.json"])
        )
        towns.update({k: t["name"] for k, t in data["towns"].items() if not k.startswith("01")})
    out = {}
    for k, name in towns.items():
        files = [
            f for f, vv in a["files"].items() if f.startswith(k + "-") and any(r["matches"] for r in vv)
        ]
        assert len(files) <= 1
        out[k] = dict(name=name, file=next(iter(files), None))
    return out


def extract(item):
    k, d = item
    f = T / ("whole" + k)
    if f.exists():
        return
    disk()
    src = verified(d["file"])
    rim = circle() if k.startswith("01") else None
    if rim is not None:
        sh.prepare(rim)
    n = m = 0
    temp = f.with_suffix(".part")
    with gzip.open(temp, "wb", compresslevel=1) as out:
        for g, _ in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(src)):
            n += 1
            if rim is not None and not rim.intersects(g):
                continue
            m += 1
            out.write(g.wkb_hex.encode() + b"\n")
            if m % 10000 == 0:
                disk()
    write(T / ("stats" + k), dict(whole=n, inside=m, bytes=src.stat().st_size, sha256=digest(src)))
    temp.replace(f)
    print(k, n, m, flush=True)


def digest(p):
    return sha(p.read_bytes())


if __name__ == "__main__":
    data = towns()
    write(T / "towns", data)
    jobs = [(k, d) for k, d in data.items() if d["file"]]
    print(len(jobs), [k for k, d in jobs], flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        list(pool.imap_unordered(extract, jobs))
