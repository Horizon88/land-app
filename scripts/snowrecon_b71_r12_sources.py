"""Budgeted downloads of public notices, layers and historical aerials only."""

from pathlib import Path
from hashlib import sha256
import json, os, shutil, requests, sys, time

root = Path(os.environ["SNOWRECON_SCRATCH"]) / "public"
root.mkdir(exist_ok=True)
manifest = root / "log.json"
log = json.loads(manifest.read_bytes()) if manifest.exists() else []


def get(name, url, pin=None):
    file = root / name
    if any(x["name"] == name for x in log):
        if file.exists():
            assert sha256(file.read_bytes()).hexdigest() == next(
                x["sha256"] for x in log if x["name"] == name and "sha256" in x
            )
        return
    for attempt in range(2):
        free = shutil.disk_usage(root).free
        assert free > 7 * 2**30 and len(log) < 60
        item = dict(name=name, url=url, free=free)
        log.append(item)
        try:
            r = requests.get(url, timeout=30, allow_redirects=False)
            h = sha256(r.content).hexdigest()
            item.update(status=r.status_code, sha256=h, bytes=len(r.content))
            if r.status_code == 200:
                assert not pin or pin == h
                file.write_bytes(r.content)
            elif r.is_redirect:
                item["destination"] = r.headers["location"]
            if r.status_code < 500:
                return
        except requests.RequestException as e:
            item["error"] = type(e).__name__
        finally:
            manifest.write_text(json.dumps(log, indent=2))
            print(len(log), item, flush=True)
        time.sleep(1)


def layers():
    from snowrecon_b71_r10_restore import pins

    for pre in ("16", "21", "20", "02", "03", "05", "06"):
        file = f"A45-24_{pre}_SHP.zip"
        get(file, "https://nlftp.mlit.go.jp/ksj/gml/data/A45/A45-24/" + file, pins()[file])
        if (root / file).exists() and not (root.parent / file).exists():
            (root.parent / file).symlink_to(root / file)
    for version in ("A09-18", "A29-19"):
        file = version + "_15_GML.zip"
        get(file, "https://nlftp.mlit.go.jp/ksj/gml/data/" + version[:3] + "/" + version + "/" + file)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        if arg == "layers":
            layers()
        else:
            get(*arg.split("=", 1))


def aerials():
    for layer in ("gazo4", "gazo3", "gazo2", "gazo1", "ort_old10", "seamlessphoto"):
        for x in [58073, 58074]:
            for y in [25440, 25441]:
                key = f"{layer}/16/{x}/{y}.jpg"
                get(key.replace("/", "-"), "https://cyberjapandata.gsi.go.jp/xyz/" + key)
