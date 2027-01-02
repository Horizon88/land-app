"""Offline bounded inventory. Only verified copies, no symlink traversal."""

from pathlib import Path
import hashlib, json, os, shutil, subprocess
from collections import Counter


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1048576), b""):
            h.update(b)
    return h.hexdigest()


def pins():
    from snowrecon_b71_r7_archives import walk

    a = json.load(open("docs/snowrecon_b71_r7_archives.json"))["pins"]
    for p in Path("scripts").glob("snowrecon*json"):
        if b"-2026.zip" in p.read_bytes():
            for name, size, h in walk(json.loads(p.read_bytes())):
                a.setdefault(name, []).append(dict(file=str(p), size=size, sha256=h))
    out = {}
    for name, v in sorted(a.items()):
        if name.startswith("01"):
            continue
        for h in sorted(set(x["sha256"] for x in v if x["sha256"])):
            rows = [x for x in v if x["sha256"] == h]
            sizes = set(x["size"] for x in rows if x["size"])
            assert len(sizes) <= 1
            out[h] = dict(
                name=name,
                sha256=h,
                size=next(iter(sizes), None),
                manifests=sorted(set(x["file"] for x in rows)),
                status="absent",
            )
    return out


if __name__ == "__main__":
    a = pins()
    cache = Path.home() / ".cache/snowrecon"
    tmp = Path("/private/tmp")
    sizes = {x["size"] for x in a.values()}
    names = {x["name"] for x in a.values()}
    added = 0
    for root in [
        cache,
        Path.cwd(),
        *tmp.glob("b71r[0-9]*"),
        tmp / "bst125",
        tmp / "r165",
        *tmp.glob("snowrecon-*"),
    ]:
        if root.is_symlink():
            continue
        for d, dirs, files in os.walk(root):
            for name in files:
                p = Path(d) / name
                try:
                    if (
                        p.is_symlink()
                        or not p.is_file()
                        or (name not in names and p.stat().st_size not in sizes)
                    ):
                        continue
                    h = digest(p)
                except OSError:
                    continue
                if h not in a or a[h]["status"] == "preserved":
                    continue
                x = a[h]
                size = p.stat().st_size
                assert x["size"] in (None, size)
                if cache not in p.parents:
                    if added + size > 2**30:
                        x["status"] = "local only, copy cap"
                        continue
                    subprocess.run(["df", "-h", "."], check=True)
                    assert shutil.disk_usage(cache).free > 5 * 2**30 + size
                    dest = cache / "honshu22" / h / x["name"]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    assert dest.resolve() == dest
                    with p.open("rb") as f, dest.open("xb") as g:
                        shutil.copyfileobj(f, g)
                    added += size
                    p = dest
                assert digest(p) == h
                x.update(status="preserved", verifiedBytes=size)
    print(Counter(x["status"] for x in a.values()), added)
    Path("docs/snowrecon_b71_r22_inventory.json").write_text(
        json.dumps(dict(pins=list(a.values()), added=added, restoreRequests=0), indent=1) + "\n"
    )
