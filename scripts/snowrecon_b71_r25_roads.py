"""Stop at the first unsupported ring. Keep the existing corridor witness as an upper bound."""

from snowrecon_b71_r25_tiles import *


def road25(u):
    p = locate24(u)
    return p if p.exists() else R25 / p.name


def prove():
    init25()
    n.road.locate = road25
    n.road.features.cache_clear()
    f = D25 / "roadlog"
    log = read(f) if f.exists() else {}
    front = read(D25 / "front")
    previous = set(u for p in T.glob("lane*/used16") for u in read(p))
    while True:
        for x in front:
            x["road"] = n.road.nearest(tuple(x["snow"]["point"]))
        needs = Counter(
            x["road"]["needed"]
            for x in front
            if "needed" in x["road"] and x["road"]["needed"] not in previous | set(log)
        )
        if not needs or len(log) >= 30 or any(x["status"] in (401, 403, 429) for x in log.values()):
            break
        u = needs.most_common(1)[0][0]
        p = road25(u)
        assert not p.exists() and not p.with_suffix(".error").exists()
        subprocess.run(["df", "-h", "."], check=True)
        assert os.getenv("LANE25_FETCH") == "1" and shutil.disk_usage(".").free >= 6 * 2**30
        url = "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/" + u + ".geojson"
        r = log[u] = dict(url=url, status="unknown")
        write(f, log)
        try:
            with requests.get(url, timeout=18, stream=True, allow_redirects=False) as resp:
                r["status"] = resp.status_code
                if resp.status_code == 200:
                    data = resp.raw.read(5000000)
                    assert json.loads(data)["type"] == "FeatureCollection"
                    with p.open("xb") as out:
                        out.write(data)
                    r.update(pin=sha(data), size=len(data))
        except requests.RequestException as e:
            r["error"] = type(e).__name__
        write(f, log)
    write(D25 / "proofs", front)
    print(len(log), sum(x["road"]["exact"] for x in front))


if __name__ == "__main__":
    prove()
