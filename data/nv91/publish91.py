from blocks91 import *
from check_snowrecon_story import safe


def publish():
    allrows = [read(W / f"region-{i}.gz") for i in range(len(queue))]
    assert all(
        v["source_sha256"] == a["source_sha256"]
        for v, a in zip(allrows, archive["windows"])
    )
    ids = read(W / "identity")
    gaps = read(W / "skigaps")
    controls = read(W / "nvcontrol")
    maps = read(W / "nvmap")
    details = {}
    for k in sorted(gaps):
        v = read(stem91(k))
        mark = ids.get(k.split("|")[-1], {})
        mark["affiliation_signal"] = mark.pop("operator_signal", None)
        details[k] = dict(
            v,
            control=controls.get(k),
            identity="checked" if "same" in mark else "ownership_unverified",
            flags=mark,
            ski_gap_m=gaps[k],
        )
    options = read(W / "layouts")
    chosen = read(W / "chosen")
    travel = read(W / "travel")
    for k, v in options.items():
        if k in chosen:
            v["travel"] = travel[k]
            v["maps"] = maps[k]
            path = stem91(k).with_suffix(".lidar")
            if not path.exists():
                v.update(
                    status="pending_lidar",
                    reason=(
                        "Acquisition paused below 6 GiB"
                        if (W / "stop").exists()
                        else "Native measurement outstanding"
                    ),
                )
                continue
            l = read(path)
            alt = path.with_suffix(".avoid")
            if alt.exists():
                v["alternate"] = read(alt)
                shape = sh.from_wkb(path.with_suffix(".wkb").read_bytes())
                v["outline"] = sh.geometry.mapping(
                    transform(project(32611, 4326), shape)
                )
                l.update(original_status=l["status"], original_safe=l["safe"])
                l["safe"] = dict(
                    l["safe"], **{n: o["clear"] for n, o in v["alternate"].items()}
                )
                layers = [
                    {
                        n: dict(
                            width_m=b.get("width_m", 0), depth_m=b.get("depth_m", 0)
                        )
                        for n, b in details[i]["boundaries"].items()
                    }
                    for i in v["parts"]
                ]
                l["status"] = gate.decision(
                    l["inputs"],
                    v["fit"],
                    native_verified=True,
                    lots=layers,
                    cat_clear=l["safe"]["cat"],
                    descent_clear=l["safe"]["return"],
                    land=v["land"],
                )
            v.update(status=l["status"], lidar=l, travel=travel[k])
        elif v["status"] == "qualified":
            v["status"] = "pending_lidar · batch cap"
        assert v["status"] != "pass"
    ranges = read(W / "selected")
    for name, a in ranges.items():
        batch = [r for r in allrows if r["area"] == name]
        keys = sorted(
            {j["parcel"] for v in a["selected"] for j in v["hits"] if j["parcel"]}
        )
        related = set(keys)
        for j in keys:
            related.update(
                "NV|Elko|" + e["parcel"]
                for e in details[j]["neighbours"]
                if e["connected"] and e["parcel"] in details[j]["flags"].get("same", [])
            )
        a["extensions"] = sorted(related - set(keys))
        a.update(
            windows=len(batch),
            lots=keys,
            measured=[
                k
                for k in chosen
                if set(options[k]["parts"]).intersection(related)
                and "inputs" in options[k].get("lidar", {})
            ],
            near=[k for k in keys if details[k]["fit"]["status"] == "floor_near_miss"],
            **{key: sum(r[key] for r in batch) for key in ("origins", "s2", "s3")},
        )
    for row in allrows:
        row["kept_terminals"] = len(row.pop("leaders"))
    cache = (
        read(W / "cache91")
        if (W / "cache91").exists()
        else dict(
            status="unresolved",
            reason="Disk stop during operating parcel comparison. No partial match inferred.",
        )
    )
    cache["easements"] = {
        k: v["pct"]
        for k, v in read(W / "title91/ce").items()
        if v["status"] == "checked"
    }
    cache["maps"] = {k: v["hits"] for k, v in read(W / "title91/title").items()}
    log = {k: (W / k).read_text().split() for k in ["before", "df", "root"]}
    assert len(log["root"]) == len(log["df"]) >= len(log["before"])
    stats = meter(W)
    stats.update(
        attempts=len(log["root"]),
        checks=len(log["before"]),
        blocked=len(log["root"]) - len(log["before"]),
        minimum_free_bytes=1024 * min(map(int, log["before"])),
    )
    result = dict(
        assessor_counts=dict(Counter(a["source"] for a in ids.values())),
        pin="655ec33849ea1c237daa8809c966a32b137eccda",
        module_sha256=hashlib.sha256(Path(private.__file__).read_bytes()).hexdigest(),
        meter=stats,
        windows=allrows,
        ranges=ranges,
        lots=details,
        options=options,
        chosen=chosen,
        candidates=[],
        claims=[],
        cache=cache,
    )
    safe(result)
    write(D / "review.json", result)
    write(D / "disk.json", log)
    print(stats, Counter(v["status"] for v in options.values()))


if __name__ == "__main__":
    publish()
