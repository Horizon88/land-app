from population110 import inventory, TRIPLE, Path, json, Counter

D = Path("data/ut113")


def queue():
    rows = []
    for k, v in inventory().items():
        if not v["bands"]:
            continue
        status = v["status"]
        if status == "enumerate" or k == TRIPLE:
            stage = "already_stopped"
        elif status == "contiguity_only":
            stage = "queued"
        else:
            stage = status
        gap = min(
            abs(o[b + "_m"] - (1000 if b == "road" else 150))
            for o in v["observations"]
            for b in o["bands"]
        )
        rows.append(dict(key=k, gap_m=gap, stage=stage))
    return sorted(
        rows, key=lambda r: (r["stage"].startswith("not a lead"), r["gap_m"], r["key"])
    )


def batch():
    return [r["key"] for r in queue() if r["stage"] == "queued"][:30]


if __name__ == "__main__":
    print(Counter(r["stage"] for r in queue()))
    print(*batch(), sep="\n")
