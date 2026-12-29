"""Run 109: complete native checks for Run 106 lift-growth variants."""

import argparse
import hashlib
import io
import os
import re
import shutil
import socket
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import snowrecon_lift_growth as growth
from PIL import Image
from snowrecon_lift_growth import ROOT, b, bst, c, fringe, inputs, require
from snowrecon_tile_plan import order

CAP = 3000
SCRATCH_LIMIT = 1536 * 1024**2
PREFIX = "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/"
KEY = re.compile(r"17/[0-9]+/[0-9]+")
CACHE = Path(os.environ.get("SNOWRECON_DEM_CACHE", "/tmp/bst125/dem"))


def allowed(url):
    require(
        url.startswith(PREFIX)
        and url.endswith(".png")
        and KEY.fullmatch(url[len(PREFIX) : -4]),
        "network denied",
    )


@contextmanager
def guarded():
    with (
        patch.object(growth, "allowed", allowed),
        growth.guard(),
        patch.object(
            socket.socket, "connect_ex", side_effect=ValueError("network denied")
        ),
        patch.object(socket.socket, "sendto", side_effect=ValueError("network denied")),
        patch.object(os, "system", side_effect=ValueError("network denied")),
    ):
        yield


def controls(rows):
    # A real key from each of the first three distinct input windows.
    keys = []
    for _, v in rows:
        if not set(keys).intersection(v["missing"]):
            keys.append(min(v["missing"]))
        if len(keys) == 3:
            return keys
    raise ValueError("need three preflight windows")


def fetch(key):
    url = PREFIX + key + ".png"
    allowed(url)
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=25) as resp:
                raw = resp.read(1_000_001)
            require(len(raw) <= 1_000_000, "oversize GSI tile")
            with Image.open(io.BytesIO(raw)) as im:
                require(im.size == (256, 256) and im.format == "PNG", "GSI tile format")
                im.load()
            return raw
        except HTTPError as exc:
            if exc.code == 404:
                return None
            reason = str(exc)
        except (OSError, ValueError) as exc:
            reason = str(exc)
        if i < 3:
            time.sleep(2**i)
    raise RuntimeError(f"GSI unavailable {key} {reason}")


def pending(report):
    return [
        (s, v)
        for s in report["seeds"]
        for v in s["variants"]
        if v["review"]["gate"] == "dem1a_pending"
    ]


def priority(s, v, margin):
    visible = {
        k
        for k, x in s["view"].items()
        if x is not None and x >= inputs.MIN_VIEW_CLEARANCE_M
    }
    return (
        not v["lift"]["fits"],
        "yotei" not in visible,
        -len(visible),
        -margin,
        len(v["added"]),
    )


def schedule(rows, margins):
    groups = {}
    footprints = {}
    for s, v in rows:
        groups.setdefault(priority(s, v, margins[s["id"]]), []).append(v["fingerprint"])
        footprints[v["fingerprint"]] = set(v["missing"])
    return [
        r["code"] for r in order([groups[k] for k in sorted(groups)], footprints, CAP)
    ]


class Budget(growth.LocalBudget):
    def __init__(self, verified, limit, folder):
        super().__init__(verified)
        self.tiles = len(verified) + limit
        self.limit = limit
        self.folder = folder
        self.tiles109 = {}
        self.peak = self.writes = 0
        self.paths = {}
        self.load = lru_cache(128)(self._load)

    def acquire(self, keys):
        todo = sorted(set(keys) - self.verified.keys() - self.tiles109.keys())
        if not todo or len(self.tiles109) + len(todo) > self.limit:
            return
        growth.space()
        with ThreadPoolExecutor(max_workers=4) as pool:
            for k, raw in zip(todo, pool.map(fetch, todo)):
                if raw is None:
                    self.tiles109[k] = "404"
                    print(k, "404", flush=True)
                    continue
                h = hashlib.sha256(raw).hexdigest()
                dest = CACHE / ("dem1a_png-" + k.replace("/", "-") + ".png")
                if dest.exists() and dest.stat().st_size and growth.digest(dest) != h:
                    dest = CACHE / (h + ".png")
                if not dest.exists() or not dest.stat().st_size:
                    self.peak = max(self.peak, len(raw))
                    require(self.peak <= SCRATCH_LIMIT, "scratch cap")
                    temp = self.folder / "tile.png"
                    temp.write_bytes(raw)
                    temp.replace(dest)
                    self.writes += len(raw)
                require(growth.digest(dest) == h, "cache drift")
                self.paths[k] = dest
                self.tiles109[k] = self.verified[k] = h

    def reserve(self, keys, count=1):
        self.acquire(f"17/{x}/{y}" for x, y in keys)
        return super().reserve(keys, count)

    def _load(self, x, y, z, layer="dem1a_png"):
        key = f"{z}/{x}/{y}"
        require(
            z == 17 and layer == "dem1a_png" and key in self.verified,
            "unreserved tile " + key,
        )
        path = self.paths.get(key) or growth.native_path(key)
        require(growth.digest(path) == self.verified[key], "native drift")
        return b.core.read_tile(path, japan=True)


def replay(seed, v, base, idx, pistes, runner, rdcl):
    require(c.digest(growth.shape(base)) == v["fingerprint"], "changed assembly")
    require(growth.eligibility(growth.shape(base), idx, pistes), "land or piste")
    require(
        len(b.filter_lots([p[0] for p in base], *idx[:2])[0]) == len(base), "forest"
    )
    observed = {}
    lift = bst.lift_line

    def profile(*args, **kwargs):
        result = lift(*args, **kwargs)
        if not kwargs.get("diagnose"):
            if result:
                observed["lift"] = {
                    "reason": "fits",
                    "line": list(result[1].coords),
                    "metrics": result[0],
                }
            else:
                detail = lift(*args, **kwargs, diagnose=True)
                observed["lift"] = {
                    k: detail[k] for k in ("reason", "line") if k in detail
                }
        return result

    with (
        patch.object(b.lidar, "load", runner.budget.load),
        patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl),
        patch.object(bst, "lift_line", profile),
    ):
        review, site = growth.assess(seed, base, idx, pistes, runner)
    if runner.sites:
        (card,) = runner.sites
        observed.update(cat=card["map"]["cat"], audit=card["audit"]["status"])
    return dict(review=review, **observed), site


def run(folder, limit):
    require(3 <= limit <= CAP, "tile cap")
    prior = inputs.cached_payload(inputs.LIFT_GROWTH)
    rows = pending(prior)
    require(len(rows) == 140, "Run 106 cohort")
    CACHE.mkdir(parents=True, exist_ok=True)
    source = b.read(growth.SOURCES)["native"]
    budget = Budget(dict(source), limit, folder)
    preflight = controls(rows)
    budget.acquire(preflight)
    print("Preflight", {k: budget.tiles109[k] for k in preflight}, flush=True)
    cells = {s["id"]: b.climate.mesh_code(*s["low"][::-1]) for s, _ in rows}
    cm = fringe.grid.depths(set(cells.values()), True, source="G02-22")
    threshold = b.read("data/snowrecon_snowline.json")[b.climate.region_key("G02-22")][
        "Shiribeshi"
    ]["mesh_cm_star"]
    margins = {k: cm[code] - threshold for k, code in cells.items()}
    schedule_ids = schedule(rows, margins)
    lookup = {v["fingerprint"]: (s, v) for s, v in rows}
    # Finish archive verification up front. Retain only the exact trial lots.
    used = growth.claimed()
    lots = {}
    towns = {}
    for seed, parts, idx, pistes, rdcl, pins in growth.inventory(prior["seeds"]):
        require(pins == prior["roads"], "road pins")
        towns[seed["town"]] = {"region": "Shiribeshi", "registry": seed["registry"]}
        base = growth.resolve(seed, parts)
        _, _, pool = growth.options(seed, base, parts, idx, pistes, used)
        lots[seed["id"]] = (base, {c.digest(r[0]): r for _, r, _ in pool})
    del parts
    with patch.object(fringe, "claimed", lambda: (set(), set())):
        runner = fringe.Search(towns, {})
    runner.budget = budget
    output = []
    sites = []
    for key in schedule_ids:
        growth.space()
        seed, v = lookup[key]
        budget.acquire(v["missing"])
        base, choices = lots[seed["id"]]
        full = base + [choices[x["fingerprint"]] for x in v["added"]]
        miss = sorted(set(v["missing"]) - budget.verified.keys())
        if miss:
            out = {"review": {"gate": "dem1a_pending", "missing": miss}}
        else:
            out, site = replay(seed, v, full, idx, pistes, runner, rdcl)
            if site:
                sites.append(site)
        out.update(seed=seed["id"], fingerprint=key)
        output.append(out)
        print(
            len(output),
            seed["id"],
            key[:12],
            out["review"]["gate"],
            out.get("lift", {}).get("reason"),
            len(budget.tiles109),
            flush=True,
        )
    return {
        "rows": output,
        "preflight": preflight,
        "manifest": budget.tiles109,
        "limit": limit,
        "margin_cm": margins,
        "sites": sites,
        "peak_bytes": budget.peak,
        "cache_bytes": budget.writes,
    }


def rank(row, variant):
    """Prefer a smaller decision set, then the smallest change to the seed."""
    review = row["review"]
    return (
        review["gate"] != "improved",
        len(review.get("needs", [])) if review["gate"] == "improved" else 0,
        review["gate"] != "no_reduction",
        review["gate"] == "dem1a_pending",
        "lift" not in row,
        len(variant["added"]),
        variant["growth"],
        row["fingerprint"],
    )


def binding(row):
    gate = row["review"]["gate"]
    if gate == "improved":
        return "reduced needs"
    if gate in ("return", "steep", "relief"):
        return "growth · " + gate
    if gate == "no_reduction":
        reason = row["lift"]["reason"]
        return ("terrain" if reason in ("pitch", "cross") else "lift") + " · " + reason
    return gate


def summarize(rows, prior):
    from collections import Counter

    summary = {}
    for s in prior["seeds"]:
        trials = [r for r in rows if r["seed"] == s["id"]]
        variants = {v["fingerprint"]: v for v in s["variants"]}
        best = min(
            trials, key=lambda r: rank(r, variants[r["fingerprint"]]), default=None
        )
        summary[s["id"]] = {
            "best": best and best["fingerprint"],
            "limits": dict(Counter(map(binding, trials))),
        }
    return summary


def winners(report, prior):
    # One lookup per seed. All mutually exclusive trials remain in the survey.
    cards = {s["fingerprint"]: s for s in report["sites"]}
    used = set()
    hashes = set()
    for seed in prior["seeds"]:
        key = report["summary"][seed["id"]]["best"]
        if key not in cards:
            continue
        card = cards[key]
        require(growth.improves(seed, card), "non-improvement")
        parts = card["map"]["parcels"]
        keys = bst.parcel_keys(card["town"], parts)
        shapes = {c.digest(growth.sh.geometry.shape(p["geometry"])) for p in parts}
        if used & keys or hashes & shapes:
            continue
        used.update(keys)
        hashes.update(shapes)
        yield dict(card, id="R109-" + key[:12], seed=seed["id"])


def packet(sites):
    text = fringe.packet(sites)
    for s in sites:
        text = text.replace(
            "snowrecon_fringe_g02_22.html#" + s["id"],
            "index.html?plot=" + s["id"] + "#snowrecon-backlog-106",
        )
    return text


def publish(report):
    prior = inputs.cached_payload(inputs.LIFT_GROWTH)
    report["summary"] = summarize(report["rows"], prior)
    report["sites"] = list(winners(report, prior))
    (ROOT / inputs.BACKLOG_106_PACKET).write_text(packet(report["sites"]))
    (ROOT / inputs.BACKLOG_106).write_text(
        fringe.encode(inputs.stamped(inputs.BACKLOG_106, report))
    )
    print(
        len(report["rows"]),
        "trials",
        len(report["manifest"]),
        "keys",
        len(report["sites"]),
        "lookups",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-new-tiles", type=int, default=CAP)
    args = parser.parse_args()
    growth.space()
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr109"))
    folder.mkdir(mode=0o700)
    try:
        with guarded():
            report = run(folder, args.max_new_tiles)
    finally:
        shutil.rmtree(folder)
    publish(report)


if __name__ == "__main__":
    main()
