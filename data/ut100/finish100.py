"""Publish only closed-schema outcomes, then release the completed stage's own workspace."""

from budget100 import bounded
from road100 import *
from datetime import date


def archive(stage, out):
    stats = meter(W)
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    assert all(len(v) == stats["checks"] for v in logs.values())
    assert (
        min(map(int, logs["before"])) >= 6 * 2**20 and stats["acquired_bytes"] <= 2**30
    )
    safe(out)
    write(D / (stage + ".json"), out)
    write(D / (stage + "-disk.json"), dict(**stats, **logs))
    print(stage, stats)
    if not (W / "ut100-scratch").exists():
        raise ValueError("unmarked scratch")
    assert (
        W == Path(".west/nv90")
        and not W.is_symlink()
        and W.resolve().parent == Path.cwd() / ".west"
    )
    shutil.rmtree(W)


def summit():
    retry = read(W / "retry")
    areas = retry["areas"]
    assert sum(v["requested"] for v in areas.values()) == 72
    assert not any(
        b["entity"] or b["mail"]
        for v in areas.values()
        for b in v.values()
        if isinstance(b, dict)
    )
    options = {}
    for k, keys in groups():
        f = stem(k).with_suffix(".result")
        if not f.exists():
            assert old["options"][k]["status"] == "disconnected after clipping"
            options[k] = dict(
                parts=keys,
                status="disconnected after clipping",
                land="unresolved",
                candidate=False,
            )
            continue
        r = read(f)
        assert r["parts"] == list(keys)
        if k in old["options"]:
            r["prior"] = dict(
                road_m=old["options"][k]["base_to_road_m"],
                return_m=old["options"][k]["lidar"]["inputs"]["return_15_25_m"],
            )
        r["outcome"] = (
            "terrain_clears_held_rule10"
            if r["terrain"] in ("review", "steep terrain review")
            and r["audit"]["reachable"]
            else "no_road_reach_layout"
        )
        options[k] = r
    keys = [k for k, r in options.items() if "lidar" in r]
    keys.sort(
        key=lambda k: (
            options[k]["outcome"] != "terrain_clears_held_rule10",
            "CD-729" not in k,
            len(options[k]["parts"]),
            k,
        )
    )
    print(Counter(options[k]["terrain"] for k in keys), flush=True)
    archive(
        "review",
        dict(
            date=date.today().isoformat(),
            retry=retry,
            options=options,
            chosen=keys,
            lots=old["lots"],
            claims=[],
            candidates=[],
            excluded=old["excluded"],
        ),
    )


def cache():
    r = read(W / "cache100")
    refs = [v[k] for v in r["runs"].values() for k in ["Cache", "Weber"] if k in v]
    assert sum(v["requested"] for v in refs) == 20
    r["remaining"] = sum(v["remaining"] for v in refs)
    r["status"] = (
        "not a lead: resort or club land"
        if any(
            v["entity"] or v["mail"] or v["retry"]["entity"] or v["retry"]["mail"]
            for v in refs
        )
        else "unresolved"
    )
    archive("cache", r)


def east():
    from alternate97 import east as check

    with patch.object(edges.requests, "request", bounded):
        check()
    a = read(W / "east")
    a["checked"] = date.today().isoformat()
    a["since_657"] = sorted(set(a["tnm"]) - set(old["nv"]["east"]["tnm"]))
    assert not a["since_657"] and not a["added"]
    archive("east", a)


if __name__ == "__main__":
    import sys

    {"summit": summit, "cache": cache, "east": east}[sys.argv[1]]()
