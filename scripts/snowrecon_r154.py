"""Read only committed reservations and verified local archives."""

from snowrecon_r153_native import *
from subprocess import check_output
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
import shutil

spec = read("scripts/snowrecon_r154_scope.json")
baseline = read(inp.R153)
north153 = read(inp.R153_CENSUS)
pending = {k: x for k, x in baseline["results"].items() if x["status"] == "unresolved"}
cache154 = ROOT / "r154"
cache154.mkdir(exist_ok=True)
pins.update(baseline["pins"])


def guard154():
    print(check_output(["df", "-h", "/"], text=True).splitlines()[-1], flush=True)
    if shutil.disk_usage("/").free < 6 * 2**30:
        raise RuntimeError("disk below 6 GiB")


def fetch(url, f):
    if f.exists():
        return f
    for attempt in range(2):
        guard154()
        try:
            with urlopen(url, timeout=60) as stream:
                raw = stream.read()
            break
        except HTTPError as e:
            if e.code == 404 and f.suffix == ".png":
                raw = b""
                break
            if e.code < 500 or attempt:
                raise
        except (TimeoutError, URLError, ConnectionError):
            if attempt:
                raise
    if f.suffix == ".png":
        assert not raw or raw.startswith(b"\x89PNG")
    f.write_bytes(raw)
    return f


def parent(k):
    _, x, y = map(int, k.split("/"))
    return f"15-{x//4}-{y//4}.png"


def coarse154():
    def get(name):
        _, x, y = name[:-4].split("-")
        for folder in (cache154,):
            f = folder / name
            if f.exists():
                return digest(f)
        return digest(
            fetch(r.dem.GSI.format(layer="dem5a_png", z=15, x=x, y=y), cache154 / name)
        )

    names = sorted({parent(k) for v in pending.values() for k in v["keys"]})
    with ThreadPoolExecutor(2) as pool:
        dump(T / "five", dict(zip(names, pool.map(get, names))))


def inventory154():
    windows()
    seeds = read(T / "seeds")
    files = {
        p.name: p
        for folder in [
            ROOT / "preserved-pr197-scan" / "p1",
            ROOT / "closed",
            *Path("/tmp").glob("*"),
        ]
        if folder.is_dir()
        for p in folder.glob("?????-*-2026.zip")
        if p.is_file()
    }
    out = {}
    for pref in ["02", "03", "05", "06", "15", "20"]:
        n = f"N03-20260101_{pref}"
        f = ROOT / "closed" / (n + "_GML.zip")
        assert digest(f) == seeds["boundaries"][pref]["sha256"]
        meta, _, geoms, cols = pyogrio.raw.read(
            "/vsizip/" + str(f.resolve()) + "/" + n + ".shp",
            columns=["N03_004", "N03_007"],
        )
        names, codes = [
            cols[list(meta["fields"]).index(k)] for k in ("N03_004", "N03_007")
        ]
        for code, name in sorted({(c, n) for c, n in zip(codes, names) if c and n}):
            pin = seeds["archive"].get(code, {})
            x = out[code] = dict(
                name=name, status="no usable archive", reason="not cached"
            )
            if north153["towns"].get(code, {}).get("status") == "verified":
                x.update(status="prior", reason=inp.R153_CENSUS)
                continue
            file = files.get(pin.get("archive"))
            if not file:
                continue
            x.update(size=file.stat().st_size, sha=digest(file))
            if not pin.get("size") or not pin.get("sha256"):
                x.update(reason="missing committed size or hash")
                continue
            if x["size"] != pin["size"] or x["sha"] != pin["sha256"]:
                x.update(reason="pin mismatch")
                continue
            x.update(status="verified", reason=spec["seeds"])
            (
                (T / (code + ".zip")).symlink_to(file.resolve())
                if not (T / (code + ".zip")).exists()
                else None
            )
            g = sh.union_all(sh.from_wkb(geoms[codes == code]))
            save("town" + code, g)
            print(code, name, flush=True)
    dump(T / "inv", out)


if __name__ == "__main__":
    inventory154()
