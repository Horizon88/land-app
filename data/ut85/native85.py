from catalog78 import products, n, lidar, measure, mosaic
from screen85 import *
from itertools import combinations
from shutil import disk_usage

edges.W = lots.WORK = lidar.W = n.WORK = measure.W = mosaic.W = W


def stem(k):
    return lots.stem("UT", k[3:])


def options():
    rows, anchors = inventory()
    geo = allgeo()
    flags = read(W / "flags")["checks"]
    meta = {k: read(stem(k)) for k in geo}

    def connected(a, b):
        _, c, i = b.split("|")
        return any(
            e["county"] == c and e["parcel"] == i and e["connected"]
            for e in meta[a]["neighbours"]
        )

    rank = {
        k: max(r["rank"] for r in rows.values() if k in r.get("lots", []))
        for k in anchors
    }
    out = {}
    for count in range(1, 4):
        for keys in combinations(sorted(geo), count):
            roots = [k for k in keys if k in anchors]
            if not roots:
                continue
            c = keys[0].split("|")[1]
            ids = [k.split("|")[-1] for k in keys]
            if count > 1:
                if not all(
                    k.split("|")[1] == c and set(ids) <= set(flags[k]["same"])
                    for k in keys
                ):
                    continue
                if not all(any(connected(k, j) for j in keys if j != k) for k in keys):
                    continue
            key = "UT|" + c + "|" + "+".join(ids)
            a = dict(
                parts=keys,
                rank=max(rank[k] for k in roots),
                basis="same_owner" if count > 1 else flags[key]["identity"],
                land="unresolved",
            )
            out[key] = a
            if any(flags[k]["land"] == gate.EXCLUDED for k in keys):
                a.update(status=gate.EXCLUDED, land=gate.EXCLUDED)
                continue
            if any(not meta[k]["boundary_ok"] for k in keys):
                a.update(status="boundary review")
                continue
            if any(meta[k].get("neighbour_errors") for k in keys):
                a.update(status="pending_retry")
                continue
            # Preserve original shared edges when all three public intersections are empty.
            p = sh.union_all(
                [
                    (
                        geo[k]
                        if count > 1
                        and not any(
                            b["area_m2"] for b in meta[k]["boundaries"].values()
                        )
                        else sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes())
                    )
                    for k in keys
                ]
            )
            if p.geom_type != "Polygon" and count > 1:
                a.update(status="disconnected after clipping")
                continue
            fit = gate.site_fit(transform(project(32612, 4326), p))
            a.update(fit=fit, status=fit["status"], area_m2=p.area)
            if count > 1:
                layers = {
                    str(i) + "-" + j: v
                    for i, k in enumerate(keys)
                    for j, v in meta[k]["boundaries"].items()
                }
                write(stem(key), dict(fit=fit, land=a["land"], boundaries=layers))
                stem(key).with_suffix(".wkb").write_bytes(p.wkb)
    singles = [
        k for k, a in out.items() if len(a["parts"]) == 1 and a["status"] == "qualified"
    ]
    more = []
    for k in sorted(singles, key=lambda k: -rank[k]):
        for count in [2, 3]:
            pool = [
                j
                for j, a in out.items()
                if len(a["parts"]) == count
                and a["status"] == "qualified"
                and k in a["parts"]
                and j not in more
            ]
            if pool:
                more.append(max(pool, key=lambda j: out[j]["area_m2"]))
    # Retain the best connected pair and trio across each distinct recorded block first.
    families = {}
    for j in more:
        a = out[j]
        block = tuple(flags[a["parts"][0]]["same"])
        families.setdefault((block, len(a["parts"])), j)
    chosen = list(dict.fromkeys(singles + list(families.values()) + more))[:15]
    write(W / "options", out)
    write(W / "chosen", chosen)
    print(len(out), chosen, flush=True)
    return chosen


def run():
    keys = options()
    for key in keys:
        if stem(key).with_suffix(".lidar").exists():
            continue
        if disk_usage(".").free < 5.5 * 2**30:
            print("disk reserve")
            break
        k = key[3:]
        with patch.object(n, "ranked", lambda: [("UT", k)]), patch.object(
            n, "budget", lambda: int((W / "bytes").read_text())
        ), patch.object(n, "products", lambda p: sorted(products("UT", p))):
            n.run([k])
        (W / stem(key).stem / "block.npy").unlink(missing_ok=True)


if __name__ == "__main__":
    run()
