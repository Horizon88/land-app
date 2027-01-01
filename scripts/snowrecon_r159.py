"""Run 159. Local source inventory and native rechecks only."""

import json, hashlib, subprocess, gzip, shutil, os, collections, datetime, io
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.error import HTTPError
import numpy as np
import shapely as sh
from snowrecon_dem import decode_gsi, GSI
from PIL import Image
from check_snowrecon_r147 import read, inp

T = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr159"))
L10 = "6885f060c11fd8eedfe2ba66cc493d4b38de575e"
L9 = "ab2e541e0b4486580a78673b77f689722f545aa6"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def write(f, x):
    Path(f).write_text(
        json.dumps(x, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    )


def other(s):
    return json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                (L10 if s.startswith("10") else L9)
                + ":docs/snowrecon_b71_r"
                + s
                + ".json",
            ]
        )
    )


def hashes(gs):
    return [
        sha(w)
        for w in sh.to_wkb(
            sh.normalize(sh.transform(gs, lambda a: np.round(a, 6))), byte_order=1
        )
    ]


def lane():
    d = other("10_census")
    work = Path("/tmp/b71r10")
    banned = set()
    for k in sorted({x["k"] for x in d["order"]}):
        with gzip.open(work / ("whole" + k)) as f:
            gs = sh.from_wkb(f.read().splitlines())
        flags = json.loads((work / ("land" + k)).read_bytes())["flags"]
        gs = gs[np.array(flags) == ""]
        assert len(gs) == d["towns"][k]["eligible"]
        hs = hashes(gs)
        for x in d["order"]:
            if x["k"] == k:
                assert hashes(np.array([sh.union_all(gs[x["group"]])])) == [x["shape"]]
                banned.update(hs[j] for j in x["group"])
    write(T / "lane", sorted(banned))


def disk():
    line = subprocess.check_output(["df", "-h", "/"], text=True).splitlines()[-1]
    print(line, flush=True)
    if shutil.disk_usage("/").free < 6 * 2**30:
        raise RuntimeError("disk guard")
    return line.split()[3]


def share(b):
    if not b:
        return 0
    with Image.open(io.BytesIO(b)) as img:
        return int(np.isfinite(decode_gsi(np.asarray(img.convert("RGB")))).sum())


def fetch(k):
    f = T / k.replace("/", "-")
    if f.exists():
        return
    url = GSI.format(layer="dem1a_png", **dict(zip(("z", "x", "y"), k.split("/"))))
    for n in range(2):
        try:
            with urlopen(url, timeout=15) as r:
                b = r.read()
            assert b.startswith(b"\x89PNG")
            break
        except HTTPError as e:
            if e.code == 404:
                b = b""
                break
            if e.code < 500 or n:
                raise
        except (OSError, TimeoutError):
            if n:
                raise
    f.write_bytes(b)


def download():
    keys = list(read(T / "queue"))
    assert len(keys) <= 1500
    with ThreadPoolExecutor(2) as pool:
        for i in range(0, len(keys), 40):
            if all((T / k.replace("/", "-")).exists() for k in keys[i : i + 40]):
                continue
            print(i, disk(), flush=True)
            list(pool.map(fetch, keys[i : i + 40]))


def cached(pins):
    import re

    root = Path.home() / ".cache/snowrecon"
    out = {}
    for folder in [
        *root.glob("hok-b71*"),
        *root.glob("r1*"),
        Path("/tmp/bst125/dem"),
        Path("/tmp/dem_cache"),
    ]:
        for base, _, files in os.walk(folder):
            for f in files:
                m = re.fullmatch(r"(?:dem1a_png-)?(17-\d+-\d+)\.png", f)
                if not m:
                    continue
                k = m[1].replace("-", "/")
                if k in pins and k not in out:
                    b = (Path(base) / f).read_bytes()
                    if sha(b) == pins[k]:
                        out[k] = share(b)
    return out


def prep():
    a = read(inp.R155)
    q = other("9_ledger")
    h = [
        x
        for x in other("9")["rows"]
        if x["verdict"] in ("unresolved (no DEM1A)", "unresolved (route void)")
    ]
    pins = {**read(inp.R153)["pins"], **read(inp.R154)["pins"], **a["nativePins"]}
    needed = {k for v in a["results"].values() for k in v["keys"]}
    for x in h:
        for k in x["keys"]:
            assert pins.get(k, q["pins"][k][0]) == q["pins"][k][0]
            pins[k] = q["pins"][k][0]
            needed.add(k)
    pins = {k: pins[k] for k in sorted(needed)}
    valid = cached(pins)
    for k, v in pins.items():
        if v == sha(b""):
            valid[k] = 0
    write(T / "baseline", dict(pins=pins, valid=valid))
    print(len(pins), len(valid), sum(v < 65536 for v in valid.values()), flush=True)


def scope():
    old = read(T / "baseline")
    pins = old["pins"]
    valid = old["valid"]
    held = set(read(T / "lane"))
    r = read(inp.R155)["results"]
    d = read(inp.R157)
    north = read(inp.R153_CENSUS)
    south = read(inp.HOK_B71_R4_CENSUS)
    records = {}

    def add(i, reason, keys, lots, **data):
        overlap = sorted(set(lots) & held)
        records[i] = dict(reason=reason, keys=sorted(keys), reserved=overlap, **data)

    for i, x in r.items():
        c = north if i.startswith("T") else south
        members = [c["ids"][j] for j in c["groups"][int(i[1:])]]
        keys = set(x["empty"]) | set(x.get("missingPixels", {}))
        if not x.get("missingPixels"):
            keys.update(k for k in x["keys"] if valid.get(k, 0) < 65536)
        add(i, x["cause"], keys, members, coverage=x["coverage"], towns=x["towns"])
    for x in other("9")["rows"]:
        if x["verdict"] not in ("unresolved (no DEM1A)", "unresolved (route void)"):
            continue
        keys = [k for k in x["keys"] if valid.get(k, 0) < 65536]
        add(
            x["id"],
            x["reason"],
            keys,
            [],
            coverage=x["valid"] / x["pixels"],
            code=x["code"],
            point=x["reference"]["point"],
        )
    for i, x in d["rows"].items():
        if x["status"] != "unresolved":
            continue
        # Use the parent component's recorded void tiles as a conservative superset.
        parent = "H" + x["group"]
        add(
            i,
            "native void",
            r[parent]["missingPixels"],
            x["lots"],
            parent=parent,
            voids=x["voids"],
        )
    assert len(records) == 695
    ordered = sorted(records, key=lambda i: (len(records[i]["keys"]), i))
    keys = dict.fromkeys(
        k for i in ordered if not records[i]["reserved"] for k in records[i]["keys"]
    )
    print(
        len(records),
        len(keys),
        sum(bool(x["reserved"]) for x in records.values()),
        [i for i, x in records.items() if not x["keys"]][:12],
    )
    write(T / "records", records)
    write(T / "queue", {k: pins[k] for k in list(keys)[:1500]})


def finish():
    old = read(T / "baseline")
    records = read(T / "records")
    queue = read(T / "queue")
    log = (T / "download").read_text().splitlines()
    budget = [line.split()[1] for line in log if line.split()[0].isdigit()]
    tiles = {}
    for k in sorted({k for x in records.values() for k in x["keys"]}):
        f = T / k.replace("/", "-")
        x = dict(
            old=old["pins"][k],
            oldPixels=old["valid"][k],
            new=None,
            status="stage 1 key cap",
        )
        if k in queue:
            raw = f.read_bytes()
            assert sha(raw) == x["old"], "changed native tile requires replay"
            x.update(
                new=sha(raw),
                pixels=share(raw),
                status="unchanged",
                date=datetime.datetime.fromtimestamp(f.stat().st_mtime)
                .date()
                .isoformat(),
            )
        tiles[k] = x
    for i, x in records.items():
        x["deferred"] = [k for k in x["keys"] if not tiles[k]["new"]]
        x["outcome"] = (
            "reserved for lane 10"
            if x["reserved"]
            else (
                "held · key cap"
                if x["deferred"]
                else (
                    "held · no missing native pixels for route void"
                    if not x["keys"]
                    else "held · unchanged"
                )
            )
        )
    assert not any(x["reserved"] for x in records.values())
    data = dict(
        tiles=tiles,
        records=records,
        free=budget,
        lane=dict(head=L10, members=read(T / "lane"), intersection=[]),
        hills=L9,
    )
    print(
        collections.Counter(x["outcome"] for x in records.values()),
        len(tiles),
        len(budget),
        collections.Counter(x.get("date") for x in tiles.values()),
    )
    write(T / "stage1", data)
