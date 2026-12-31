"""Combine the anonymous evidence. There is deliberately no promotion path."""

from pairs import *
from prior import PIN
from retry import retry
from edges import jobs as edge_jobs
from lots import inventory
from layers import SERVICES
from records import ids
from collections import Counter


def check10(near, flags):
    if (
        near
        or flags.get("plat_match")
        or any(any((flags.get(k) or {}).values()) for k in ("irs", "control"))
    ):
        return "not a lead: resort or club land"
    return "unresolved"


def state_gate(path):
    return "100cm" in path["TILE_INDEX"] and "femahq-2020/QL2/DEMs/" in path["PATH"]


def measurements(i):
    folder = W / str(i)
    meta = read(folder / "block.info")
    if meta["missing"]:
        assert not any(state_gate(a) for a in read(W / f"{i}.ut"))
        return dict(
            grid=meta,
            status="pending_lidar",
            lidar_reason="No complete native coverage or two same-project state controls",
            state_catalog=sorted({a["TILE_INDEX"] for a in read(W / f"{i}.ut")}),
        )
    result = read(folder / "result")
    assert result["assessment"] in ("fail", "discretion")
    for route in result["routes"].values():
        if route["line"]:
            route["line"] = {
                k: v
                for k, v in route["line"].items()
                if k in ("polyline", "vertical_m", "length_m")
            }
    return dict(grid=meta, status="measured", terrain=result)


def publish():
    for c, j, batch in edge_jobs():
        assert (W / f"{c}.{j}.ids").exists() or all(
            (W / f"{county}.{idx}.ids").exists()
            for county, idx, _ in retry((c, j, batch))
        )
    flags = read(W / "records")
    wanted = ids()
    flags["counties"] = {
        c: dict(
            sources=v["sources"],
            lots={k: a for k, a in v["lots"].items() if k in wanted[c]},
        )
        for c, v in flags["counties"].items()
        if c in wanted
    }
    save(D / "flags.json", flags)
    ski = read(W / "ski")
    ledger = load(W / "audit.gz")
    pad = load(W / "pad.gz")
    compare = load(W / "compare.gz")
    t = load(W / "triaged.gz")
    travel = read(W / "travel")
    for r in ledger:
        if r["reason"] != "check edge":
            continue
        k = r["county"] + "|" + r["parcel"]
        r.update(pad=pad[k], operating=ski[k])
        if not pad[k]["ok"]:
            r.update(reason="PAD-US boundary")
            continue
        r.update(compare[k])
        if k not in t:
            r.update(reason="SMA or state boundary")
            continue
        r.update(reason="candidate")
    dump(D / "ledger.json.gz", ledger)
    boards = {}
    for k, v in t.items():
        c, pid = k.split("|")
        rec = flags["counties"].get(c, {}).get("lots", {}).get(pid, {})
        v.update(
            ski_gap_m=ski[k]["gap_m"],
            rule10=check10(ski[k]["trigger"], rec),
            getting_there_km=travel[k],
        )
    ranked = dict(
        sorted(
            t.items(), key=lambda a: (a[1]["rule10"] != "unresolved", *rank(a[1]), a[0])
        )
    )
    dump(D / "triage.json.gz", ranked)
    for i, k in targets():
        assert t[k]["rule10"] == "unresolved"
        c, pid = k.split("|")
        flag = flags["counties"][c]["lots"][pid]
        boards[k] = dict(
            **t[k],
            basis="recorded" if flag["block"] else "ownership_unverified",
            **measurements(i),
        )
    extensions = load(W / "extensions.gz")
    for k, r in extensions.items():
        c, pids = k.split("|")
        records = flags["counties"][c]["lots"]
        r.update(
            basis=basis(pids.split("+"), records),
            rule10=next(
                (
                    check10(False, records[pid])
                    for pid in pids.split("+")
                    if check10(False, records[pid]) != "unresolved"
                ),
                "unresolved",
            ),
        )
    for i, k, p, r in proposals():
        boards[k] = dict(**extensions[k], **measurements(i))
    save(D / "cards.json", boards)
    dump(D / "extensions.json.gz", extensions)
    dump(D / "neighbours.json.gz", load(W / "contacts.gz"))
    counts = Counter(r["reason"] for r in ledger)
    print(
        counts,
        Counter(a["status"] for a in boards.values()),
        Counter(a["basis"] for a in extensions.values()),
    )
    df = list(map(int, (W / "df").read_text().split()))
    save(
        D / "run.json",
        dict(
            pin551=PIN,
            source=SOURCE,
            land=SERVICES,
            terrain="https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current",
            acquired_bytes=int((W / "bytes").read_text()),
            limit=2**31,
            free_before_requests_KiB=df,
            after_KiB=int(
                subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3]
            ),
            records={c: len(v) for c, v in inventory().items()},
            counts=counts,
        ),
    )


if __name__ == "__main__":
    publish()
