"""Find all saved numeric gate vectors, including nested and compressed ledgers."""

from baseline import *
import subprocess, re


def walk(a, path):
    if isinstance(a, list):
        for i, v in enumerate(a):
            yield from walk(v, path + [str(i)])
    elif isinstance(a, dict):
        if all(
            isinstance(a.get(i), dict) and "pass" in a[i]
            for i in ("steep", "intermediate", "floor", "capacity", "road", "transport")
        ):
            failed = {
                k
                for k, v in a.items()
                if isinstance(v, dict) and v.get("pass") is False
            }
            if "steep" in failed and len(failed) == 2:
                k = next(iter(failed - {"steep"}))
                if (
                    k in ("intermediate", "floor", "vertical")
                    and -5 <= a[k]["margin"] < 0
                ):
                    yield path, k, -a[k]["margin"]
        for k, v in a.items():
            if isinstance(v, (list, dict)):
                yield from walk(v, path + [k])


def scan():
    files = (
        subprocess.check_output(
            [
                "git",
                "ls-tree",
                "-r",
                "--name-only",
                "57a967a04e118177e4816c3e129939ffc2cb98fb",
            ]
        )
        .decode()
        .splitlines()
    )
    count = 0
    matches = []
    for name in files:
        if not re.search(r"\.(?:geojson|json|jsonl)(?:\.gz)?$", name):
            continue
        p = Path(name)
        count += 1
        b = gzip.open(p).read() if name.endswith(".gz") else p.read_bytes()
        if not all(
            v in b
            for v in (
                b'"steep"',
                b'"intermediate"',
                b'"transport"',
                b'"capacity"',
                b'"margin"',
            )
        ):
            continue
        for line in (b.splitlines() if ".jsonl" in name else [b]):
            for path, gate_name, miss in walk(json.loads(line), []):
                matches.append([name, path, gate_name, miss])
    print(count, len(matches))
    save(Path(".west/d76/count"), count)
    save(Path(".west/d76/matches"), matches)


def screened_lots():
    screen = Path("docs/snowrecon_us/land-screen.js").read_text()
    blocks = re.findall(
        r'\["MB-([0-9-]+)", "operating resort or private club land"', screen
    )
    assert blocks
    return {lot for block in blocks for lot in block.split("-")}


def report():
    from itertools import groupby
    from collections import Counter

    excluded = screened_lots()
    records = []
    for name, group in groupby(read(Path(".west/d76/matches")), lambda r: r[0]):
        data = read(Path(name))
        for _, path, bind, miss in group:
            v = data
            for i in path[:-1]:
                v = v[int(i) if isinstance(v, list) else i]
            g = v["gates"]
            row = dict(
                steep_sustained=True,
                return_15_25_m=g["intermediate"]["value"],
                transport=g["transport"]["value"],
                road_m=g["road"]["value"],
                vert_above_floor_m=g["floor"]["value"],
                ski_ac_above_floor=g["floor"]["ski_ac"],
                models={
                    gate.us.CFG["active"]: dict(
                        days_without_refill=g["capacity"]["value"]
                    )
                },
            )
            if "vertical" in g:
                row["drop"] = g["vertical"]["value"]

            def clear(key):
                direct = v.get(key + "_clear", v.get("safe", {}).get(key))
                if direct is not None:
                    return direct
                route = v.get("routes", {}).get(key)
                if isinstance(route, dict) and "clear" in route:
                    return route["clear"]
                return v.get(key + "_hits") == 0

            old = gate.us.evaluate(row)["tier"]
            change = gate.steep_discretion(row, clear("cat"), clear("return"), True)
            state = v.get("lidar_class", v.get("status", ""))
            hold = None
            if state.startswith("not checked") or state in (
                "pending_lidar",
                "boundary_review",
            ):
                hold = state
            elif not change:
                hold = "route or gate evidence insufficient"
            lots = v.get("lots", v.get("parcels"))
            if not isinstance(lots, list) or not all(isinstance(z, str) for z in lots):
                lots = []
            matches = sorted(excluded.intersection(z.split(":")[-1] for z in lots))
            terrain_hold = hold
            if matches:
                hold = gate.EXCLUDED
            item = dict(
                source=name,
                path=path,
                gate=bind,
                shortfall_m=miss,
                old=old,
                new="discretion_with_steep_review" if not hold else old,
                hold=hold,
            )
            if matches:
                item.update(
                    land=gate.EXCLUDED,
                    reason="Operating resort or private club land in land-screen.js · "
                    + " + ".join(matches),
                    terrain_hold=terrain_hold,
                )
            if lots:
                item["lots"] = lots
            records.append(item)
    records.sort(key=lambda r: r.get("land") == gate.EXCLUDED)
    print(Counter(a["hold"] for a in records))
    save(
        D / "comparison.json",
        dict(
            base="57a967a04e118177e4816c3e129939ffc2cb98fb",
            files=read(Path(".west/d76/count")),
            records=records,
        ),
    )


if __name__ == "__main__":
    scan()
    report()
