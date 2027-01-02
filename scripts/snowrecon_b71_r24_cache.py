"""Read-only cache audit. Publish Honshu pins only."""

from snowrecon_b71_r22_preserve import digest, Path, os, json

D = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane24"
BASE = "a5d7b10b0c3f047f9c0a3f683f019b115800d773"
cache = Path.home() / ".cache/snowrecon"


def manifest():
    return {
        str(f.relative_to(cache)): digest(f) for f in sorted((cache / "moj").rglob("*")) if f.is_file()
    }


def scan():
    pins = json.load(open("docs/snowrecon_b71_r22_inventory.json"))["pins"]
    sizes = {a["verifiedBytes"]: a for a in pins if a["status"] == "preserved"}
    found = {}
    for root, dirs, files in os.walk(cache):
        for name in files:
            p = Path(root) / name
            if p.is_symlink() or not p.is_file():
                continue
            a = sizes.get(p.stat().st_size)
            if a and digest(p) == a["sha256"]:
                print(a["name"], name, flush=True)
                found[a["name"][:5]] = dict(
                    pin=a["sha256"], size=a["verifiedBytes"], name=a["name"], path=str(p)
                )
    assert len(found) == len(sizes) == 23
    return found


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    result = dict(moj=manifest(), archives=scan())
    f = D / "before"
    if f.exists():
        assert json.loads(f.read_text()) == result
    else:
        f.write_text(json.dumps(result))
