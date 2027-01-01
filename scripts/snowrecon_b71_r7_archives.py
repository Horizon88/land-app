"""Offline local MOJ inventory. Absolute paths stay in external scratch."""

import os, re
from collections import defaultdict, Counter
from snowrecon_b71_r7_scope import *

T = Path(os.environ["SNOWRECON_SCRATCH"])
OUT = "docs/snowrecon_b71_r7_archives.json"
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
        ["find", "/System/Volumes/Data", "-iname", "?????-????-20??.zip", "-print0"], capture_output=True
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
    names = set(n for v in [key, *a.values()] if isinstance(v, str) for n in re.findall(NAME, v))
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
        subprocess.check_output(["git", "grep", "-IlE", NAME, BASE, "--", "*.json", "*.geojson"])
        .decode()
        .splitlines()
    )
    for entry in paths:
        path = entry.split(":", 1)[1]
        for name, size, pin in sorted(
            set(walk(json.loads(subprocess.check_output(["git", "show", entry])))), key=str
        ):
            out[name].append(dict(file=path, size=size, sha256=pin))
    return out


def build():
    files, denied = inventory()
    pins = manifests()
    names = defaultdict(set)
    for f in set(pins) | set(files):
        names[f[:5]].add(f)
    for name, items in files.items():
        for row in items:
            row["matches"] = [
                p["file"] for p in pins[name] if (row["size"], row["sha256"]) == (p["size"], p["sha256"])
            ]
    towns = {}
    counts = Counter()
    for x in seeds():
        for k, n in x["towns"].items():
            choices = sorted(names[k])
            cached = [f for f in choices if f in files]
            usable = [f for f in cached if any(t["matches"] for t in files[f])]
            status = "now usable" if usable else "cached but unpinned" if cached else "not cached"
            towns.setdefault(k, dict(name=n, choices=choices, status=status, ids=[]))["ids"].append(
                x["id"]
            )
        counts[
            min(
                (towns[k]["status"] for k in x["towns"]),
                key=["now usable", "cached but unpinned", "not cached"].index,
            )
        ] += 1
    print(counts, len(files), sum(map(len, files.values())), denied)
    write(
        OUT,
        dict(commit=BASE, unreadablePaths=denied, files=files, pins=pins, towns=towns, counts=counts),
    )


if __name__ == "__main__":
    build()
