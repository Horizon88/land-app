"""Greedy marginal completions. One anonymous request per missing key."""

from snowrecon_b71_r26_run import *
import requests, shutil, os


def roads26():
    old = set(u for f in T.glob("lane*/used16") for u in read(f))
    for i in range(12, 26):
        z = doc("b71_r" + str(i))
        for k in ("roads", "roadTile", "receipts"):
            if isinstance(z.get(k), dict):
                old.update(z[k])
    old.add("16/58056/25465")
    todo = [
        {
            u
            for u in x["road"]["missing"]
            if u not in old and not road25(u).with_suffix(".error").exists()
        }
        for group in read(D / "replay").values()
        for x in group
    ]
    todo = [s for s in todo if s]
    log = D / "roads"
    rows = read(log) if log.exists() else {}
    while todo:
        score = Counter(u for s in todo for u in s if u not in rows)
        if not score or any(x["status"] in (401, 403, 429) for x in rows.values()):
            break
        gain = Counter(next(iter(s)) for s in todo if len(s) == 1)
        key = min(score, key=lambda u: (-gain[u], -score[u], u))
        p = D / road25(key).name
        assert not p.exists() and not p.with_suffix(".error").exists() and len(rows) < 60
        assert not any(key in f.read_text() for f in T.glob("lane*/used16"))
        subprocess.run(["df", "-h", "."], check=True)
        assert shutil.disk_usage(".").free >= 6 * 2**30 and os.getenv("LANE26_FETCH") == "1"
        url = "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/" + key + ".geojson"
        r = rows[key] = dict(url=url, gain=gain[key], status="unknown")
        write(log, rows)
        try:
            with requests.get(url, allow_redirects=False, timeout=20, stream=True) as resp:
                r["status"] = resp.status_code
                if resp.status_code == 200:
                    raw = resp.raw.read(2**20)
                    assert json.loads(raw)["type"] == "FeatureCollection" and len(raw) < 2**20
                    with p.open("xb") as f:
                        f.write(raw)
                    r.update(size=len(raw), pin=sha(raw))
        except requests.RequestException as e:
            r["error"] = type(e).__name__
        write(log, rows)
        print(key, r, flush=True)
        if "pin" in r:
            todo = [s - {key} for s in todo if s - {key}]


if __name__ == "__main__":
    roads26()
