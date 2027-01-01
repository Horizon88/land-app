from native92 import *
from publish88 import decision
from check_snowrecon_story import safe
from hashlib import sha256


def document():
    windows = []
    county = {}
    for c in counties:
        n = len(read(W / (c + ".ids")))
        count = sum(1 for _ in features(c))
        county[c] = dict(indexed=n, usable=count, missing_or_unlabelled=n - count)
    for r in jobs:
        i = r["index"]
        m = read(W / f"union-{i}")
        f = W / f"region-{i}.gz"
        if f.exists():
            a = read(f)
            assert a["source_sha256"] == m["source_sha256"]
            m.update(
                status=a["status"],
                **{k: a[k] for k in ("origins", "s2", "s3", "shortfalls")},
            )
            if "dem_sha256" in a:
                m["dem_sha256"] = a["dem_sha256"]
        else:
            assert m["area_m2"] and not tile(r).exists()
            m.update(status="pending terrain · transfer cap")
        m["group"] = group(r, square(r).centroid)
        windows.append(m)
    options = read(W / "options")
    chosen = read(W / "chosen")
    traveldata = read(W / "travel")
    flags = read(W / "flags")
    op = read(W / "operating")
    detail = {
        k: dict(read(stem(k)), identity=flags["checks"][k]["identity"], operating=op[k])
        for k in sorted(geos())
    }
    for k, v in options.items():
        v["candidate"] = False
        if k not in chosen:
            if v["status"] == "qualified":
                v["status"] = (
                    "pending · 15-layout cap"
                    if v["land"] == "unresolved"
                    else v["land"]
                )
            continue
        v["travel"] = traveldata[k]
        f = stem(k).with_suffix(".lidar")
        v["status"] = "pending_lidar"
        if not f.exists():
            continue
        l = read(f)
        v["lidar"] = l
        if f.with_suffix(".transport").exists():
            v["first_attempt"] = read(f.with_suffix(".transport"))
        if "inputs" in l:
            v["status"] = decision(l, v, detail)
            assert v["status"] != "pass"
    ranges = read(W / "selected")
    for g, a in ranges.items():
        w = [m for m in windows if m["group"] == g]
        anchors = sorted(
            {k for x in a["rows"] for k, y in x["hits"].items() if y == "check"}
        )
        related = set(anchors)
        for k, v in read(W / "extension").items():
            if k in related:
                related.update(j for j, z in v.items() if z == "same")
        a["rows"].sort(key=lambda x: gate.EXCLUDED in x["hits"].values())
        a.update(
            anchors=anchors,
            prior_top_n=read("data/ut85/review.json")["groups"][g]["corridors"],
            prior_measured=read("data/ut85/review.json")["groups"][g]["measured"],
            windows=len(w),
            coverage=dict(Counter(m["status"] for m in w)),
            **{k: sum(m.get(k, 0) for m in w) for k in ("origins", "s2", "s3")},
            measured=[
                k
                for k, v in options.items()
                if related.intersection(v["parts"]) and "inputs" in v.get("lidar", {})
            ],
            near=[
                k
                for k, v in options.items()
                if related.intersection(v["parts"])
                and ("near" in v["status"] or "discretion" in v["status"])
            ],
        )
    log = {k: (W / k).read_text().split() for k in ["before", "df", "root"]}
    stats = meter(W)
    stats.update(
        attempts=len(log["root"]),
        checks=len(log["before"]),
        blocked=len(log["root"]) - len(log["before"]),
        minimum_free_bytes=1024 * min(map(int, log["before"])),
    )
    assert len(log["root"]) == len(log["df"]) >= len(log["before"])
    ruby = {
        n: read(W / n)
        for n in ["corner", "ops", "adjacent", "pages", "land", "sale", "zone", "ms"]
    }
    new_cache = dict(
        indicators=read(W / "indicators"),
        easements={k: v.get("pct") for k, v in read(W / "title91/ce").items()},
        maps={k: v.get("hits") for k, v in read(W / "title91/title").items()},
    )
    out = dict(
        new_cache=new_cache,
        targets=read(W / "targets"),
        pin="a8a6190304bbed36aa25f69bd970aec3e0c485b7",
        module_sha256=sha256(Path(private.__file__).read_bytes()).hexdigest(),
        meter=stats,
        ruby=dict(
            ruby, status="steep terrain review", rule10="unresolved", candidate=False
        ),
        cache=read(W / "cache92"),
        county=county,
        windows=windows,
        ranges=ranges,
        options=options,
        chosen=chosen,
        lots=detail,
        flags=flags,
        extension=read(W / "extension"),
        claims=[],
        candidates=[],
        excluded=excluded,
    )
    safe(out)
    write(D / "review.json", out)
    write(D / "disk.json", log)
    print(stats, Counter(v["status"] for v in options.values()))


if __name__ == "__main__":
    document()
