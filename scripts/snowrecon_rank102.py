"""Rank connected private holdings and cite the previous endpoint search."""

from snowrecon_terrain102 import B, N, WEST, load, fill
from snowrecon_edge102 import P, W, c, edge, read, save, sh, u
from snowrecon_park102 import D, US
from collections import Counter, defaultdict
import sys, hashlib


def digest(data, field):
    h = hashlib.sha256()
    for k, x in sorted(data.items()):
        h.update(k.encode() + b"\0" + sh.to_wkb(sh.normalize(x[field]), byte_order=1))
    return h.hexdigest()


def groups():
    data = load()
    prior = defaultdict(set)
    for x in read(US / "site91/intersections.json").values():
        for y in x["parcels"].values():
            if y.get("pid"):
                prior[y["pid"]].add("site91/intersections.json")
    for file in ["site91/field", "corners97/layouts", "sweep100/layouts"]:
        obj = read(US / (file + ".json"))
        for v in obj.get("layouts", obj).values():
            for i in v["lots"]:
                prior[i].add(file + ".json")
    for file in ["corners97/lots", "corners97/peaks", "sweep100/peaks"]:
        for i in read(US / (file + ".json")):
            prior[i].add(file + ".json")
    carbon = read(US / "park101/windows.json")
    save(
        D / "citations.json",
        dict(
            lots={k: sorted(v) for k, v in sorted(prior.items())},
            excluded={k: v["status"] for k, v in carbon.items()},
        ),
    )
    available = {k: x for k, x in data.items() if x["q"].area}
    stats = dict(
        **read(P / "counts"),
        retained=len(data),
        private=len(available),
        empty=len(data) - len(available),
        edge_length_m=sh.from_wkb((P / "nf").read_bytes()).length,
        units=read(P / "names"),
        source_sha256=digest(data, "p"),
        private_sha256=digest(data, "q"),
        within5=sum(x["nf_m"] <= 5 for x in available.values()),
        sma_features=len(read(W / "sma/ids")),
        sources=[c.url, u.SMA, "PAD-US 4.0 Fee MT", "TIGER 2025 AIANNH"]
    )
    print(stats, flush=True)
    grouped = list(c.components(available, {k: v["q"] for k, v in available.items()}))
    print("groups", len(grouped), flush=True)
    save(P / "groups", grouped)
    stats.update(connected=len(grouped))
    save(D / "strips.json", stats)


def margins():
    """Retain exact cell-edge misses in the second five metres."""
    maxima = defaultdict(list)
    for tile in read(P / "plan"):
        for i, v in read(P / (tile + ".max")).items():
            if i != "unavailable" and v:
                maxima[i].append(v)
    gaps = {}
    for i, values in sorted(maxima.items()):
        v = min(values, key=lambda x: (-x["high_m"], x["cell_gap_m"]))
        if 5 < v["cell_gap_m"] <= 10:
            gaps[i] = dict(
                high_m=v["high_m"],
                cell_gap_m=v["cell_gap_m"],
                over_m=v["cell_gap_m"] - 5,
            )
    save(D / "outside5.json", gaps)
    print(len(gaps))


def rank():
    data = load()
    plan = read(P / "plan")
    maxima = defaultdict(list)
    gaps = defaultdict(list)
    for tile, ids in plan.items():
        obs = read(P / (tile + ".max"))
        for i in ids:
            if "unavailable" in obs:
                gaps[i].append(tile)
            elif obs[i]:
                maxima[i].append(dict(tile=tile, **obs[i]))
    prior = read(D / "citations.json")
    prior_corners = set(read(US / "corners97/peaks.json"))
    carbon = {i for k in prior["excluded"] for i in k.split("+")}
    peaks = {}
    stats = Counter()
    triage = Counter()
    for i in sorted(set().union(*plan.values())):
        if not maxima[i] or i in gaps:
            peaks[i] = dict(
                reason="no_10m_window" if i in gaps else "no cell centre",
                tiles=gaps.get(i, []),
            )
            stats[peaks[i]["reason"]] += 1
            continue
        v = min(maxima[i], key=lambda x: (-x["high_m"], x["cell_gap_m"]))
        if v["cell_gap_m"] > 5:
            stats["beyond5"] += 1
            continue
        x = peaks[i] = dict(**v, nf_m=data[i]["nf_m"])
        fit = x["fit"] = fill.provisional(sh.Point(v["lon"], v["lat"]))
        triage[fit["status"]] += 1
        x["reason"] = (
            "Carbon pending_lidar_final"
            if i in carbon
            else (
                "previous corner sample"
                if i in prior_corners
                else (
                    "under five stations"
                    if fit["n"] < 5
                    else (
                        "no positive fit"
                        if fit["provisional_m"] is None
                        else "unresolved group" if not data[i]["group"] else "rank"
                    )
                )
            )
        )
        stats[x["reason"]] += 1
    save(D / "peaks.json", peaks)
    blocks = []
    for ids in read(P / "groups"):
        if {WEST, N, B} <= set(ids):
            save(
                D / "benchmark.json",
                dict(
                    lots=sorted([WEST, N, B]),
                    corner=WEST,
                    cell_gap_m=peaks[WEST]["cell_gap_m"],
                    group_count=len(ids),
                ),
            )
        eligible = [i for i in ids if peaks.get(i, {}).get("reason") == "rank"]
        if not eligible:
            continue
        height = lambda i: peaks[i]["high_m"] - peaks[i]["fit"]["provisional_m"]
        corner = max(eligible, key=height)
        area = sh.union_all([data[i]["q"] for i in ids]).area
        blocks.append(
            dict(
                id=edge.bid("MT", ids),
                corner=corner,
                area_m2=area,
                above_m=height(corner),
                product=area * height(corner),
                sample_lots=len(ids),
                recorded_class=data[corner]["recorded_class"],
            )
        )
    blocks.sort(key=lambda v: (-v["product"], v["id"]))
    for j, x in enumerate(blocks, 1):
        x["rank"] = j
    save(D / "blocks.json", blocks)
    save(
        D / "floor_triage.json",
        dict(
            corners=sum(triage.values()),
            status=triage,
            outcomes=stats,
            blocks=len(blocks),
            n5=sum(x.get("fit", {}).get("n", 0) >= 5 for x in peaks.values()),
        ),
    )
    print(stats, triage, len(blocks), flush=True)
    print(
        [(x["corner"], x["sample_lots"], round(x["above_m"])) for x in blocks[:20]],
        flush=True,
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
