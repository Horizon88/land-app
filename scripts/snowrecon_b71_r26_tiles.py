"""Greedy marginal completions. One anonymous request per missing key."""

from snowrecon_b71_r26_run import *
import requests, shutil, os


def acquire26():
    old = set(u for f in T.glob("lane*/used17") for u in read(f))
    for i in range(12, 26):
        z = doc("b71_r" + str(i))
        for k in ("dem", "tiles", "receipts"):
            if isinstance(z.get(k), dict):
                old.update(z[k])
    todo = [
        {
            u
            for u in r.get("keys", [])
            if not lookup(u).exists() and u not in old and not lookup(u).with_suffix(".error").exists()
        }
        for j, r in map(json.loads, (D / "out").open())
    ]
    todo = [s for s in todo if s]
    log = D / "tiles"
    rows = read(log) if log.exists() else {}
    while todo:
        score = Counter(u for s in todo for u in s if u not in rows)
        if not score or any(x["status"] in (401, 403, 429) for x in rows.values()):
            break
        gain = Counter(next(iter(s)) for s in todo if len(s) == 1)
        key = min(score, key=lambda u: (-gain[u], -score[u], u))
        p = local(key)
        assert not p.exists() and not p.with_suffix(".error").exists() and len(rows) < 600
        assert not any(key in f.read_text() for f in T.glob("lane*/used17"))
        subprocess.run(["df", "-h", "."], check=True)
        assert shutil.disk_usage(".").free >= 6 * 2**30 and os.getenv("LANE26_FETCH") == "1"
        url = "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/" + key + ".png"
        r = rows[key] = dict(url=url, gain=gain[key], status="unknown")
        write(log, rows)
        try:
            with requests.get(url, allow_redirects=False, timeout=20, stream=True) as resp:
                r["status"] = resp.status_code
                if resp.status_code == 200:
                    raw = resp.raw.read(2**20)
                    assert raw.startswith(b"\x89PNG") and len(raw) < 2**20
                    with p.open("xb") as f:
                        f.write(raw)
                    r.update(size=len(raw), pin=sha(raw))
        except requests.RequestException as e:
            r["error"] = type(e).__name__
        write(log, rows)
        print(key, r, flush=True)
        if "pin" in r:
            todo = [s - {key} for s in todo if s - {key}]
    write(D / "acquired", rows)


if __name__ == "__main__":
    acquire26()
