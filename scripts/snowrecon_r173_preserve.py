"""Copy verified Hokkaido archives only. No links followed, no network."""

import json, os, re, shutil, time
from pathlib import Path
from snowrecon_r168_recover import matches, persist


def pins():
    return {
        p["url"].split("/")[-1]: dict(size=p["bytes"], sha256=p["sha256"])
        for p in json.loads(Path("scripts/snowrecon_moj2026.json").read_bytes())
        if p["url"].split("/")[-1].startswith("01")
    }


def preserve():
    start = time.monotonic()
    cache = Path.home() / ".cache/snowrecon"
    dest = cache / "moj"
    targets = pins()
    found = {}
    added = 0
    roots = [
        p
        for p in Path("/private/tmp").iterdir()
        if re.match(r"^(snowrecon|sr\d|r\d|bst\d|b71(?:r|l|hok))", p.name)
    ]
    for root in [dest, *roots, cache, Path.cwd()]:
        if root.is_symlink() or not root.is_dir():
            continue
        for base, dirs, files in os.walk(root, followlinks=False):
            if time.monotonic() - start > 550:
                raise TimeoutError
            for name in set(files) & targets.keys() - found.keys():
                src = Path(base) / name
                pin = targets[name]
                if src.is_symlink() or not matches(src, name, pin):
                    continue
                if dest in src.parents:
                    found[name] = src
                    continue
                if added + pin["size"] > 2**30:
                    raise RuntimeError("copy budget")
                if shutil.disk_usage("/").free - pin["size"] < 5 * 2**30:
                    raise RuntimeError("disk floor")
                found[name] = persist(src, pin, dest)
                added += pin["size"]
                print(name, pin["size"], flush=True)
    assert all(matches(path, k, targets[k]) for k, path in found.items())
    return dict(
        inventory={
            k: dict(**v, present=k in found, preserved=k in found)
            for k, v in targets.items()
        },
        added=added,
    )


if __name__ == "__main__":
    os.umask(0o077)
    d = preserve()
    print(d["added"], sum(x["preserved"] for x in d["inventory"].values()))
    with Path(os.environ["SNOWRECON_SCRATCH"], "inventory.json").open("x") as receipt:
        json.dump(d, receipt)
