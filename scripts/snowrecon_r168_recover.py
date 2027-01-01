"""Offline recovery. Private error details never enter the survey product."""

from collections import Counter
from pathlib import Path
import hashlib, json, os, shutil, stat, subprocess, tempfile


def read(path):
    return json.loads(Path(path).read_bytes())


def targets():
    towns = read("docs/snowrecon_r167_census.json")["towns"]
    missing = {k: v for k, v in towns.items() if v["status"].startswith("unresolved")}
    pins = {}
    for r in read("scripts/snowrecon_moj2026.json"):
        name = r["url"].split("/")[-1]
        if name[:5] in missing and r["sha256"] == missing[name[:5]]["pin"]:
            pins[name] = dict(
                size=r["bytes"], sha256=r["sha256"], town=missing[name[:5]]["town"]
            )
    assert len(pins) == len(missing) == 10
    return dict(
        sorted(pins.items(), key=lambda x: (not x[0].startswith("01397"), x[0]))
    )


def matches(path, name, pin):
    if path.name != name:
        return False
    st = path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_size != pin["size"]:
        return False
    if getattr(st, "st_flags", 0) & 0x40000000:
        raise OSError("dataless placeholder")
    return hashlib.sha256(path.read_bytes()).hexdigest() == pin["sha256"]


def persist(path, pin, cache):
    subprocess.run(["df", "-h", "/"], check=True)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    if shutil.disk_usage(cache).free - pin["size"] < 5 * 2**30:
        raise RuntimeError("disk floor")
    dest = cache / path.name
    if dest.exists() and not matches(dest, path.name, pin):
        dest = cache / pin["sha256"] / path.name
        dest.parent.mkdir(mode=0o700, exist_ok=True)
    if not dest.exists():
        with tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
            with path.open("rb") as src:
                shutil.copyfileobj(src, tmp)
            tmp.flush()
            assert (
                hashlib.sha256(Path(tmp.name).read_bytes()).hexdigest() == pin["sha256"]
            )
            os.link(tmp.name, dest)
    assert matches(dest, path.name, pin)
    return dest


def recover():
    os.umask(0o077)
    scratch = Path(os.environ["SNOWRECON_SCRATCH"])
    assert not scratch.resolve().is_relative_to(Path.cwd().resolve())
    home = Path.home()
    cache = home / ".cache" / "snowrecon" / "moj"
    pins = targets()
    stats = {}
    hits = {k: Counter() for k in pins}
    paths = {}
    roots = [
        ("home", home),
        ("shared", Path("/Users/Shared")),
        ("temporary", Path("/private/tmp")),
        ("user temp", Path("/private/var/folders")),
        ("other scratch", Path("/private/var/tmp")),
        ("local cache", Path("/Library/Caches")),
        ("local tools", Path("/opt")),
        ("local projects", Path("/usr/local")),
    ]

    def scope(path, default):
        if default != "home":
            return default
        parts = path.relative_to(home).parts
        for prefix, label in [
            ((".t3", "worktrees"), "worktrees"),
            (("Library", "Caches"), "library caches"),
            (("Downloads",), "downloads"),
        ]:
            if parts[: len(prefix)] == prefix:
                return label
        if ".cache" in parts or ".west" in parts:
            return "project caches"
        return default

    with (scratch / "errors.private").open("w") as log:
        for default, root in roots:
            stack = [root]
            while stack:
                path = stack.pop()
                tag = scope(path, default)
                row = stats.setdefault(tag, Counter())

                def issue(exc):
                    row[
                        "denied" if isinstance(exc, PermissionError) else "otherErrors"
                    ] += 1
                    print(path, exc, file=log)

                try:
                    with os.scandir(path) as entries:
                        row["directories"] += 1
                        for e in entries:
                            try:
                                if e.is_dir(follow_symlinks=False):
                                    stack.append(Path(e.path))
                                elif e.name in pins:
                                    h = hits[e.name]
                                    h["named"] += 1
                                    try:
                                        if matches(Path(e.path), e.name, pins[e.name]):
                                            h["exact"] += 1
                                            paths.setdefault(e.name, Path(e.path))
                                        else:
                                            h["mismatch"] += 1
                                    except FileNotFoundError:
                                        h["broken"] += 1
                                    except OSError as exc:
                                        issue(exc)
                                        h["unreadable"] += 1
                            except OSError as exc:
                                issue(exc)
                except OSError as exc:
                    issue(exc)
            print(default, stats[default], flush=True)
    saved = {k: str(persist(paths[k], pins[k], cache)) for k in pins if k in paths}
    (scratch / "saved.private").write_text(json.dumps(saved))
    (scratch / "scan.json").write_text(json.dumps(dict(stats=stats, hits=hits)))
    print(hits)


if __name__ == "__main__":
    recover()
