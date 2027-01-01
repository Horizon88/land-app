"""Assemble the compact phone index from the audited ledgers."""

from snowrecon_remainder104 import Counter, D, W, meter, r, read, save, shutil, sys
from snowrecon_close104 import EX
from snowrecon_west104 import UNITS, digest
from snowrecon_cascades104 import policy


def release():
    mt = read(D / "layouts.json")
    west = read(D / "west-layouts.json")
    refs = read(W / "cascade/refs")

    summary = {}
    controls = read(D / "citations.json")["controls"]
    items = []
    for label, rows in [("Montana", mt), ("Cascades", west)]:
        summary[label] = dict(
            layouts=len(rows),
            results=Counter(x["reason"] for x in rows.values()),
            screened=sum("screen" in v for v in rows.values()),
            native=sum("measurement" in x for x in rows.values()),
        )
        for k, x in rows.items():
            if x["land"] == EX:
                controls.append(
                    dict(
                        source=label + " rank " + str(x["ranks"][0]),
                        lots=x["lots"],
                        land=EX,
                    )
                )
            elif "grid" in x:
                info = {
                    i: z
                    for i, z in x.items()
                    if i
                    not in (
                        "products",
                        "identity",
                        "native",
                        "prior",
                        "screen",
                        "parts_m2",
                    )
                }
                info["region"] = label
                info["ids"] = [refs[i] if label == "Cascades" else i for i in x["lots"]]
                if "measurement" in info:
                    info["measurement"].pop("line", None)
                items.append(info)
    summary["cards"] = sorted(
        items,
        key=lambda v: (
            v["reason"] == "fail",
            -v.get("measurement", {}).get("return_m", 0),
        ),
    )
    summary["controls"] = controls
    summary["batches"] = read(D / "batches.json")
    coverage = {}
    for st in UNITS:
        coverage.update(policy(st))
        corners = read(D / (st + "-corners.json"))
        summary[st] = dict(
            reasons=Counter(x["reason"] for x in corners.values()),
            n5=sum(
                x.get("floor_triage", {}).get("n", 0) >= 5 for x in corners.values()
            ),
        )
    summary["counties"] = coverage
    summary["west"] = []
    for block in read(W / "west-top"):
        rows = [x for x in west.values() if block["rank"] in x["ranks"]]
        if all(x["land"] == EX for x in rows):
            continue
        summary["west"].append(
            dict(
                rank=block["rank"],
                county=block["county"],
                corner=block["corner"],
                above_m=block["above_m"],
                reasons=Counter(x["reason"] for x in rows if x["land"] != EX),
            )
        )
    summary["blocks"] = [
        dict(status=k, count=n)
        for k, n in Counter(x["reason"] for x in read(D / "west-blocks.json")).items()
    ]
    save(D / "summary.json", summary)
    print({k: summary[k] for k in ["Montana", "Cascades", "WA", "OR", "blocks"]})


def logs():
    logs = {}
    for file in sorted(D.glob("*-requests.json")):
        x = read(file)
        assert x["reserved"] <= 2**30
        for row in x["requests"]:
            if "/Elevation/13/" in row["url"]:
                row["source"] = "USGS 1/3 arc-second"
            if "?" in row["url"]:
                url, params = row["url"].split("?", 1)
                row.update(url=url, params_sha256=digest(params.encode()))
        logs[file.stem[:-9]] = x
    assert logs
    save(D / "requests.json", logs)
    for file in D.glob("*-requests.json"):
        file.unlink()


def clean():
    assert W == meter.ROOT / ".west/corners104"
    disk = {}
    for file in sorted(D.glob("*-disk.json")) + sorted(D.glob("mt*-terrain.json")):
        disk[file.stem] = read(file)
        file.unlink()
    for item in sorted(W.iterdir()):
        before = r.guard()
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
        disk[item.name] = dict(
            before=before, after=r.guard(), removed=not item.exists()
        )
    W.rmdir()
    save(D / "disk.json", disk)
    for file in D.glob("[45]????-coverage.json"):
        file.unlink()


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
