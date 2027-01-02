"""Only new GSI centreline tiles go to a separate cache."""

from snowrecon_b71_r23_measure import *
import shutil, urllib.request, subprocess

D24 = T / "lane24"
P24 = "docs/snowrecon_b71_r24"
R24 = CACHE / "hok-b71-r24"


def locate24(key):
    p = locate20(key)
    return p if p.exists() else R24 / p.name


def setup24():
    setup20()
    n.road.locate = locate24
    n.road.features.cache_clear()


def prove():
    setup24()
    R24.mkdir(exist_ok=True)
    log = D24 / "receipts"
    used = read(log) if log.exists() else {}
    for _ in range(21):
        rows = [n.road.nearest(tuple(x["line"][0])) for x in doc("b71_r22")["pair"]]
        print([(r.get("needed"), r.get("m")) for r in rows], flush=True)
        key = next((r["needed"] for r in rows if not r["exact"]), None)
        if not key or key in used or len(used) >= 20:
            break
        p = locate24(key)
        assert key.startswith("16/") and not p.exists()
        subprocess.run(["df", "-h", "."], check=True)
        assert shutil.disk_usage(".").free >= 6 * 2**30
        url = "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/" + key + ".geojson"
        used[key] = dict(url=url, status="unknown")
        write(log, used)
        try:
            with urllib.request.urlopen(url, timeout=25) as f:
                data = f.read(10**7)
            assert json.loads(data)["type"] == "FeatureCollection"
            with p.open("xb") as out:
                out.write(data)
            used[key].update(status="ok", sha256=sha(data), size=len(data))
        except OSError as exc:
            used[key]["status"] = str(exc)
        write(log, used)
        setup24()
    write(D24 / "roads", rows)


if __name__ == "__main__":
    prove()
