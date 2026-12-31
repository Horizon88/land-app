"""Honshu Phase 0. Only the explicitly invoked, rate-limited probe uses the network."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import snowrecon_inputs as inputs

OUT = "docs/snowrecon_honshu_reopen.json"
QUEUE = "scripts/snowrecon_honshu_reopen_queue.json"
SOURCES = "scripts/snowrecon_honshu_reopen_sources.json"
ROOT = inputs.ROOT


def require(ok, message):
    if not ok:
        raise ValueError(message)


def replay(which):
    """Run in separate processes since the two sweep builders configure global tile paths."""

    def offline(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
            raise RuntimeError("offline control")

    sys.addaudithook(offline)
    import snowrecon_sugawa as u

    b, s, a = u.b, u.s, u.a
    pins = b.read(b.SOURCES)
    if which == "tsukioka":
        a.offline()
        captured = []

        def check_tiles(keys):
            for key in keys:
                require(a.existing(key).is_file(), f"missing {key}")

        def record(rows):
            regression(rows)
            captured.extend(rows)

        regression = s.regression
        with patch.object(s, "acquire", check_tiles), patch.object(s, "write"), patch.object(
            s, "regression", record
        ):
            s.control()
        (row,) = captured
        expected = pins["control"]
    else:
        data = u.start()
        a.DEM = u.RUN / "site"
        site = next(r for r in data["rows"] if r["site"] == u.CORE)
        town = u.restore(next(t for t in data["towns"] if t["code"] == u.CODE))
        row = u.evaluator(town)(site["lot_indices"])
        require(all(site[k] == v for k, v in row.items()), "Sugawa regression")
        expected = {**pins["tiles"], **b.read(ROOT / u.PINS)["tiles"]}
    require(s.DEM and all(expected.get(k) == v for k, v in s.DEM.items()), "DEM1A pin mismatch")
    print(which, len(s.DEM), {k: row[k] for k in ("relief_m", "return_m", "median_m", "p25_m")})


START = datetime.fromisoformat("2027-01-03T18:00:00+09:00")
INTERVAL = timedelta(hours=6)
API = "https://www.geospatial.jp/ckan/api/3/action/package_search"
NOTICE = "https://aigid.jp/2026/12/3563/"
TERMS = ["航空レーザ", "点群", "3次元地形", "DEM", "グラウンドデータ", "林野庁 森林資源 航空レーザ"]
MANIFESTS = ["scripts/snowrecon_moj2026.json", "scripts/snowrecon_honshu_swarm_a_sources.json"]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def product(name):
    return read(f"docs/snowrecon_honshu_{name}.json")


def archive_queue():
    retry = product("retry")
    archives = retry["archives"]
    town = product("sweep")["towns"]["06201"]
    require(town["status"] == "pinned_cache_missing" and town["funnel"]["qualified"] == 30, "Yamagata")
    rows = [dict(code="06201", reason=town["status"], qualified_cells=town["funnel"]["qualified"])]
    windows = []
    for row in product("closed")["rows"]:
        d = row["diagnosis"]
        if d.get("reason") != "archive_unavailable":
            continue
        w = dict(site=row["site"], code=d["code"], missing=row["coverage"]["missing"])
        require(w["code"] in w["missing"] and set(w["missing"]) <= archives.keys(), "window archives")
        windows.append(dict(**w, status=d["reason"]))
        rows.append(dict(**w, reason=d["reason"], first_stop=row["first_stop"]))
    require(
        len(windows) == 19
        and sorted(windows, key=lambda w: w["site"])
        == sorted(retry["unavailable_windows"], key=lambda w: w["site"]),
        "retry window mismatch",
    )
    cards = product("cardlots")["cards"]
    refs = {r["id"]: r["code"] for r in product("swarm_a")["sites"] if r["id"] in ("HON-007", "HON-018")}
    require(len(refs) == 2, "local archives")
    for site, code in sorted(refs.items()):
        require(cards[site]["xml"] is None, "lot table already available")
        rows.append(dict(code=code, site=site, reason="local_xml_missing", label=cards[site]["label"]))
    require(len(archives) == 27, "retry count")
    for code, item in sorted(archives.items()):
        require(item["status"] == "archive_unavailable", "retry status")
        rows.append(dict(code=code, reason="failed_lookup", original=item["original"]))

    resources = {r["code"]: dict(url=None, action="resolve_after_reopen", entries=[]) for r in rows}
    for manifest in MANIFESTS:
        for pin in read(manifest):
            code = Path(pin["url"]).name[:5]
            if code in resources:
                entry = resources[code]
                require(entry["url"] is None and pin["url"].endswith("-2026.zip"), "conflicting pin")
                entry.update(
                    action="verify_pin",
                    manifest=manifest,
                    **{k: pin[k] for k in ("url", "sha256", "bytes")},
                )
    for code, item in archives.items():
        entry = resources[code]
        queries = {h["url"] for h in item["history"] if h["kind"] == "catalogue"}
        require(len(queries) == 1 and next(iter(queries)).startswith(API + "?"), "catalogue history")
        entry["previous_query"] = queries.pop()
        for h in item["history"]:
            if h["kind"] == "resource" and h["url"] != NOTICE:
                require(entry["url"] == h["url"], "resource changed")
    for index, row in enumerate(rows):
        row["source"] = resources[row["code"]]["url"] or "resolve_after_reopen"
        for code in row.get("missing", [row["code"]]):
            resources[code]["entries"].append(index)
    # Preserve all original indices and pins. Unresolved codes must be searched.
    ranked = []
    for row in product("amx_belt")["queue"]:
        resource = resources.get(row["code"], {})
        ranked.append(dict(**row, source=resource.get("url") or "resolve_after_reopen"))
    south = [dict(**r, source=resources.get(r["code"], {}).get("url") or "resolve_after_reopen")
             for r in product("amx_south")["queue"]]
    replay = [dict(**r, archive=resources.get(r["code"], {}).get("url") or "resolve_after_reopen")
              for r in product("amx_nearmiss")["queue"]]
    return dict(entries=rows, resources=resources, ranked_additions=ranked, south_additions=south,
                nearmiss_additions=replay)


def census():
    data = product("closeout")
    pools = {}
    for name in ("belt_sweep", "amx"):
        pools[name] = {
            c: t["no_dem1a"] for c, t in data["unmeasured"][name]["towns"].items() if t["no_dem1a"]
        }
    pools["near_threshold"] = {c: len(rows) for c, rows in data["sugawa"]["band"]["requests"].items()}
    totals = {name: sum(pool.values()) for name, pool in pools.items()}
    require(totals == dict(belt_sweep=20974, amx=36515, near_threshold=184), "coverage changed")
    prefs = ["15", "21", "02", "03", "05", "06"]
    prefs += sorted({c[:2] for pool in pools.values() for c in pool} - set(prefs))
    extra = {code: t["funnel"]["stops"]["no_dem1a"]
             for code, t in product("amx_belt")["towns"].items()
             if t["funnel"]["stops"].get("no_dem1a")}
    prefs += sorted({code[:2] for code in extra} - set(prefs))
    return dict(
        amx_belt_requests=extra,
        amx_belt_unresolved={r["code"]: dict(roots=r["unresolved_roots"], assemblies=r["unresolved_assemblies"])
                             for r in product("amx_belt")["queue"] if r["unresolved_roots"] or r["unresolved_assemblies"]},
        totals=totals,
        pools=pools,
        searches=[dict(prefecture=p, terms=TERMS, status="pending") for p in prefs],
        gifu=dict(host="gis-gifu.jp/gifu/Map?mid=7", status="retry_after_reopen"),
    )


def encode(data):
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode()


def build():
    queue = archive_queue()
    dependencies = inputs.PRODUCTS[OUT][0]
    sources = dict(
        notice=NOTICE,
        notice_date="2026-12-29",
        planned_resume="2027-01-04T00:00:00+09:00",
        probe_url=API + "?rows=0",
        earliest=START.isoformat(),
        interval_hours=INTERVAL.total_seconds() / 3600,
        sha256={
            p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
            for p in dependencies
            if p not in (QUEUE, SOURCES)
        },
    )
    report = dict(
        phase=0,
        queue=QUEUE,
        sources=SOURCES,
        entries=len(queue["entries"]),
        archives=len(queue["resources"]),
        census=census(),
        probes=[],
        fetches=[],
        funnels=[],
        calibration=[],
        tiers=[],
    )
    return queue, sources, report


def publish():
    queue, sources, report = build()
    for path, data in ((QUEUE, queue), (SOURCES, sources)):
        (ROOT / path).write_bytes(encode(data))
    (ROOT / OUT).write_bytes(encode(inputs.stamped(OUT, report)))


def public_check():
    queue, sources, report = build()
    for path, data in ((QUEUE, queue), (SOURCES, sources), (OUT, inputs.stamped(OUT, report))):
        require((ROOT / path).read_bytes() == encode(data), f"unexpected reopening data: {path}")


def request():
    import requests

    response = requests.get(API + "?rows=0", timeout=20, allow_redirects=False)
    if response.status_code == 200:
        try:
            body = response.json()
            result = body.get("result")
            return 200, body.get("success") is True and isinstance(result, dict) and isinstance(
                result.get("results"), list
            )
        except (ValueError, AttributeError):
            pass
    return response.status_code, False


def probe():
    """One manual attempt. Reserve the slot durably even if the process dies mid-request."""
    import fcntl
    import os

    log = Path.home() / ".cache/snowrecon/honshu-reopen/probes.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        events = [json.loads(line) for line in stream]
        now = datetime.now(timezone.utc)
        if now < START or any(event.get("ready") for event in events):
            return
        if events and now - datetime.fromisoformat(events[-1]["utc"]) < INTERVAL:
            return

        def append(event):
            stream.write(encode(event).decode())
            stream.flush()
            os.fsync(stream.fileno())

        utc = now.isoformat()
        append(dict(utc=utc, event="attempt"))
        try:
            status, ready = request()
        except OSError:
            status, ready = None, False
        result = dict(utc=utc, event="response", status=status, ready=status == 200 and ready)
        append(result)
        print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("queue", "check", "dry-run", "probe", "tsukioka", "sugawa"))
    step = parser.parse_args().step
    if step == "dry-run":
        for case in ("tsukioka", "sugawa"):
            subprocess.run([sys.executable, __file__, case], check=True)
    elif step in ("tsukioka", "sugawa"):
        replay(step)
    else:
        {"queue": publish, "check": public_check, "probe": probe}[step]()
