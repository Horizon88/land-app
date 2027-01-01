"""Offline local MOJ inventory. Absolute paths stay in external scratch."""

import os, re
from collections import defaultdict, Counter
import json, hashlib, subprocess
from pathlib import Path

BASE = "5b925f5f3ca1f0c1f2faa2c4d9cbc1de01ba2196"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write(p, d):
    Path(p).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n")


T = Path(os.environ["SNOWRECON_SCRATCH"])
NAME = r"[0-9]{5}-[0-9]{4}-20[0-9]{2}\.zip"


def hashfile(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def inventory():
    assert Path.cwd() not in T.resolve().parents
    T.mkdir(exist_ok=True)
    files = defaultdict(list)
    hashes = {}
    private = {}
    proc = subprocess.run(
        ["find", "/System/Volumes/Data", "-iname", "?????-????-20??.zip", "-print0"],
        capture_output=True,
    )
    for raw in sorted(set(proc.stdout.split(b"\0")) - {b""}):
        p = Path(os.fsdecode(raw))
        if not re.fullmatch(NAME, p.name) or not p.is_file():
            continue
        st = p.stat()
        idx = (st.st_dev, st.st_ino)
        if idx not in hashes:
            hashes[idx] = hashfile(p)
        key = sha(raw)
        private[key] = str(p)
        files[p.name].append(dict(pathKey=key, size=st.st_size, sha256=hashes[idx]))
    write(T / "paths", private)
    return files, len(proc.stderr.splitlines())


def walk(a, key=""):
    if isinstance(a, list):
        for v in a:
            yield from walk(v)
    if not isinstance(a, dict):
        return
    names = set(
        n for v in [key, *a.values()] if isinstance(v, str) for n in re.findall(NAME, v)
    )
    if len(names) == 1:
        size = a.get("bytes", a.get("size", a.get("size_bytes")))
        pin = a.get("sha256")
        if not isinstance(size, int):
            size = None
        if not re.fullmatch("[a-f0-9]{64}", str(pin)):
            pin = None
        yield next(iter(names)), size, pin
    for k, v in a.items():
        if isinstance(v, (list, dict)):
            yield from walk(v, k)


def manifests():
    out = defaultdict(list)
    paths = (
        subprocess.check_output(
            ["git", "grep", "-IlE", NAME, BASE, "--", "*.json", "*.geojson"]
        )
        .decode()
        .splitlines()
    )
    for entry in paths:
        path = entry.split(":", 1)[1]
        for name, size, pin in sorted(
            set(walk(json.loads(subprocess.check_output(["git", "show", entry])))),
            key=str,
        ):
            out[name].append(dict(file=path, size=size, sha256=pin))
    return out


EXTRA = {
    "01402": "岩内町",
    "01393": "黒松内町",
    "01224": "千歳市",
    "01231": "恵庭市",
    "01392": "寿都町",
}


def reconcile(census, previous, files, denied, pins):
    catalog = {}
    for name in sorted(files.keys() | pins.keys()):
        copies = Counter((x["size"], x["sha256"]) for x in files.get(name, []))
        refs = [x for x in pins.get(name, []) if x["size"] and x["sha256"]]
        catalog[name] = dict(
            pins=refs,
            copies=[
                dict(
                    size=n,
                    sha256=h,
                    count=count,
                    matched=any((n, h) == (x["size"], x["sha256"]) for x in refs),
                )
                for (n, h), count in copies.items()
            ],
        )
    towns = {}
    blocks = {}
    gaps = {
        i: x for i, x in previous.items() if x.get("reason") == "no verified archive"
    }
    for code in sorted(set(EXTRA) | {k for x in gaps.values() for k in x["towns"]}):
        names = [
            n for n in catalog if n.startswith(code + "-") and n.endswith("-2026.zip")
        ]
        copies = [x for name in names for x in catalog[name]["copies"]]
        state = (
            "now usable"
            if any(x["matched"] for x in copies)
            else "cached but unpinned" if copies else "not cached"
        )
        towns[code] = dict(
            town=EXTRA[code] if code in EXTRA else census["towns"][code]["town"],
            extra=code in EXTRA,
            status=state,
            files=names,
            blocks=[],
            primary=0,
            best=None,
        )
    for i in census["queue"]:
        if i not in gaps:
            continue
        x = gaps[i]
        q = census["rows"][i]
        missing = [k for k in x["towns"] if towns[k]["status"] != "now usable"]
        state = (
            "now usable"
            if not missing
            else (
                "partially usable"
                if len(missing) < len(x["towns"])
                else (
                    "cached but unpinned"
                    if any(towns[k]["status"] == "cached but unpinned" for k in missing)
                    else "not cached"
                )
            )
        )
        blocks[i] = dict(
            status=state,
            missing=missing,
            drop=q["drop"],
            grade=q["grade"],
            view=q["view"],
            **{k: x[k] for k in ("towns", "band", "lots", "area")}
        )
        for k in missing:
            t = towns[k]
            t["blocks"].append(i)
            t["primary"] += int(k == missing[0])
            if t["best"] is None or q["drop"] > t["best"]:
                t["best"] = q["drop"]
    assert len(blocks) == 1638
    assert not any(not x["missing"] for x in blocks.values()) and all(
        towns[k]["status"] != "now usable" for k in EXTRA
    ), "New search required"
    return dict(
        base=BASE,
        inventory=catalog,
        scanWarnings=denied,
        towns=towns,
        blocks=blocks,
        order=list(blocks),
        counts=Counter(x["status"] for x in blocks.values()),
    )


if __name__ == "__main__":
    write(T / "inventory", inventory())
    write(T / "manifests", manifests())
