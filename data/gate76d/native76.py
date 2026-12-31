from parcels76 import *
import native74 as native
import lidar
from records import web, ut, patch, retrieve, status


def run(i):
    w = setup(i)
    intersect.WORK = lots.WORK = native.WORK = lidar.W = w
    rows = read(D / f"{i}-lots.json.gz")
    claims = read(Path("data/snowrecon_us_lidar_claims.json"))
    keys = [
        k
        for s, k in native.ranked()
        if s == "UT" and "UT|" + k in rows and k.split("|")[1] not in claims
    ]
    out = D / f"{i}-native.json"
    if not keys:
        return
    count = sum(len(read(p)) for p in D.glob("*-native.json") if p != out)
    keys = keys[: max(0, 15 - count)]
    for k in keys:
        v = rows["UT|" + k]
        county, pid = k.split("|")
        if county == "Weber":
            ids = sorted(
                {pid}
                | {
                    r["parcel"]
                    for r in v["neighbours"]
                    if r["private"] and r["parcel"] and r["county"] == county
                }
            )
            try:
                with patch.object(web, "get", retrieve):
                    names = {a: web.identity(a)[0] for a in ids}
                v["blocks"] = lots.u.blocks(ids, names)
                if names[pid]:
                    v["identity"] = "checked"
            except Exception as e:
                v["identity"] = status(e)
    native.run(keys)
    results = {}
    for k in keys:
        r = read(lots.stem("UT", k).with_suffix(".lidar"))
        results["UT|" + k] = r
        rows["UT|" + k]["result"] = r["status"]
        assert r["status"] != "pass"
    save(out, results)
    win.dump(D / f"{i}-lots.json.gz", rows)


if __name__ == "__main__":
    run(int(sys.argv[1]))
