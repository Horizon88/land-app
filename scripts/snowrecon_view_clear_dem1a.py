"""Run 110. Reopen only the ten pending Run 104 clear-view components."""

import argparse
import hashlib
import io
import json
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

import shapely as sh
import snowrecon_backlog_105 as previous
import snowrecon_cache_complete as complete
import snowrecon_view_first as view
from PIL import Image
from snowrecon_tile_plan import order
from snowrecon_view_first import b, c, fringe, inputs, require

ROOT = inputs.ROOT

CAP = 3500
SCRATCH_LIMIT = 1536 * 1024**2
PREFIX = "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/"
KEY = re.compile(r"17/[0-9]+/[0-9]+")
CACHE = Path(os.environ.get("SNOWRECON_DEM_CACHE", "/tmp/bst125/dem"))


def allowed(url):
    require(
        previous.COARSE.fullmatch(url)
        or url.startswith(PREFIX)
        and url.endswith(".png")
        and KEY.fullmatch(url[len(PREFIX) : -4]),
        "network denied",
    )


@contextmanager
def guarded():
    with (
        patch.object(view, "allowed", allowed),
        view.guard(),
        patch.object(
            socket.socket, "connect_ex", side_effect=ValueError("network denied")
        ),
        patch.object(socket.socket, "sendto", side_effect=ValueError("network denied")),
        patch.object(os, "system", side_effect=ValueError("network denied")),
    ):
        yield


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


class Budget(view.LocalBudget):
    def __init__(self, verified, limit, folder):
        super().__init__(verified)
        self.components = 80
        self.tiles = len(verified) + limit
        self.limit = limit
        self.folder = folder
        self.manifest = {}
        self.peak = 0
        self.bytes = 0
        self.paths = {}
        self.replay = {}
        self.load = lru_cache(128)(self._load)

    def cached_or_fetch(self, key):
        # Only frozen Run 110 bytes may be reused. Always probe the eight controls live.
        path = view.native_path(key)
        if (
            key in self.replay
            and path.is_file()
            and view.digest(path) == self.replay[key]
        ):
            return path.read_bytes()
        return fetch(key)

    def acquire(self, keys):
        todo = sorted(set(keys) - self.verified.keys() - self.manifest.keys())
        if not todo or len(self.manifest) + len(todo) > self.limit:
            return
        view.space()
        with ThreadPoolExecutor(max_workers=4) as pool:
            for k, raw in zip(todo, pool.map(self.cached_or_fetch, todo)):
                view.space()
                if raw is None:
                    self.manifest[k] = "404"

                    continue
                self.bytes += len(raw)
                h = hashlib.sha256(raw).hexdigest()
                dest = CACHE / ("dem1a_png-" + k.replace("/", "-") + ".png")
                if dest.exists() and dest.stat().st_size and view.digest(dest) != h:
                    dest = CACHE / (h + ".png")
                if not dest.exists() or not dest.stat().st_size:
                    self.peak = max(self.peak, len(raw))
                    require(self.peak <= SCRATCH_LIMIT, "scratch cap")
                    temp = self.folder / "tile.png"
                    temp.write_bytes(raw)
                    temp.replace(dest)

                require(view.digest(dest) == h, "cache drift")
                self.paths[k] = dest
                self.manifest[k] = self.verified[k] = h

    def reserve(self, keys, count=1):
        self.acquire(f"17/{x}/{y}" for x, y in keys)
        return super().reserve(keys, count)

    def _load(self, x, y, z, layer="dem1a_png"):
        key = f"{z}/{x}/{y}"
        require(
            z == 17 and layer == "dem1a_png" and key in self.verified,
            "unreserved tile " + key,
        )
        path = self.paths.get(key) or view.native_path(key)
        require(view.digest(path) == self.verified[key], "native drift")
        return b.core.read_tile(path, japan=True)


def probes(rows, ash):
    controls = [min(r["missing"]) for r in rows[:3]]
    recorded = [r for r in ash["order"] if r["gate"] == "measured"]
    windows = {}
    for r in recorded[:: (len(recorded) - 1) // 4][:5]:
        keys = sorted(
            f"17/{x}/{y}"
            for x, y in r["keys"]
            if ash["native"].get(f"17/{x}/{y}") == "404"
        )
        windows[r["code"]] = keys[len(keys) // 2]
    require(
        len(set(controls)) == 3 and len(set(windows.values())) == 5, "probe windows"
    )
    return controls, windows


def preflight(cap, rows, ash):
    controls, windows = probes(rows, ash)
    cap.acquire(controls)
    cap.acquire(windows.values())
    codes = {k: 404 if v == "404" else 200 for k, v in cap.manifest.items()}
    status = (
        "dem1a_available"
        if any(codes[k] == 200 for k in windows.values())
        else (
            "no_dem1a_coverage"
            if all(codes[k] == 200 for k in controls)
            else "inconclusive"
        )
    )
    return dict(controls=controls, windows=windows, codes=codes, ashibetsu=status)


def cohort(prior):
    rows = [r for r in prior["rows"] if r["gate"] == "dem1a_pending" and r["clear"]]
    require(len(rows) == 10, "Run 104 cohort")
    return rows


@contextmanager
def workspace():
    view.space()
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr110"))
    folder.mkdir(mode=0o700)
    try:
        with guarded():
            yield folder
    finally:
        shutil.rmtree(folder)


# Public lot digests projected from the audited packet's source at #254.
RUN109 = "1738f04f5a5b0a91f6e9b541bf605383c5eb7f98"
EXCLUDED = [
    "1fcd928d929a953bdbfddeca5e841d757a853583fe50a2994467e2516323ec82",
    "2c0ad21eb738f71e76fbf7d7942f7658f106605d16472872ab1f36ee9b23f36e",
    "87e3ba94d10e65c082a2dcb60ca74d5f425cb168ebb2a55932068d5ea51850a0",
    "a7c5841d3d7f8217d258526abdfff6a8493889ba4bb56a98548ae52187c5566c",
    "d2c89edaadf41bb5b4f7a8ac25c6d4edf438079adc4944950233e83182461d2c",
    "dae527c7e4660337b49f40884270de8a4ff9c5e7e5ffc3769f42f92f006176d9",
    "dbc74a1e3e21565deb4599afe58ab371fead4a4f15e59eb7d0111df1fadcc0a7",
]


def inventory(rows, prior):
    names = sorted({r["town"] for r in rows})
    depths = view.cells(names)
    out = {}
    for name, pin, path, boundary in view.archives(names, depths):
        view.space()
        require(
            pin["verified"]
            and all(prior["towns"][name][k] == x for k, x in pin.items()),
            "archive " + name,
        )
        group = [r for r in rows if r["town"] == name]
        wanted = set(h for r in group for h in r["lots"])
        box = sh.union_all([sh.box(*r["bounds"]) for r in group])
        sh.prepare(box)
        selected = {}
        print("Reading", name, flush=True)
        for g, p in b.whole_lots(fringe.stream(path)):
            if box.intersects(g):
                key = c.digest(g)
                if key in wanted:
                    require(key not in selected and boundary.covers(g), "ambiguous lot")
                    selected[key] = (g, p, pin["sha256"])
        require(
            wanted == selected.keys(),
            f"{name} unresolved {len(wanted - selected.keys())}",
        )
        for r in group:
            key = r["fingerprint"]
            base = [selected[h] for h in r["lots"]]
            geom = sh.union_all([g for g, _, _ in base])
            require(
                c.digest(geom) == key and view.keys(geom) == r["keys"],
                "component drift " + key,
            )
            require(set(r["codes"]) <= depths[name].keys(), "pass cells")
            window = clip(r, geom)
            print(
                key[:12],
                len(base),
                window.area / geom.area,
                len(view.keys(window)),
                flush=True,
            )
            out[key] = (base, geom, window)
    require(len(out) == 10, "inventory")
    return out


def clip(r, g):
    if r["ha"] <= 200:
        return g
    halo = {
        x
        for code in r["codes"]
        for i, (x, _) in enumerate(b.climate.neighborhood(code))
        if 1 <= i // 5 <= 3 and 1 <= i % 5 <= 3
    }
    area = sh.union_all([b.cell(code) for code in sorted(halo)])
    return g if area.covers(g) else g.intersection(area)


def schedule(rows, footprints, cap):
    # Order within the Run 100 greedy planner supplies the deterministic tie breaks.
    def priority(r):
        return (
            min(("yotei", "niseko", "rusutsu").index(t) for t in r["clear"]),
            -r["margin_cm"],
            min(r["km"].values()),
            r["fingerprint"],
        )

    ids = [r["fingerprint"] for r in sorted(rows, key=priority)]
    groups = [ids]
    if len(set.union(*footprints.values())) > cap:
        big = {r["fingerprint"] for r in rows if r["ha"] > 200}
        groups = [[k for k in ids if (k in big) == large] for large in (False, True)]
    return order(groups, footprints, cap)


def clipped_share(geom, window):
    # Measure the cut itself. Reprojection of inserted edge vertices can add
    # rounding area even when the halo retains the entire polygon.
    crs = b.core.local_crs(geom)
    return (
        b.core.to_metres(geom.difference(window), crs).area
        / b.core.to_metres(geom, crs).area
    )


def evaluate(src, base, geom, window, runner, idx, pistes):
    cap = runner.budget
    crs = b.core.local_crs(geom)
    lost = clipped_share(geom, window)
    row = dict(
        fingerprint=src["fingerprint"],
        town=src["town"],
        keys=view.keys(window),
        outline=sh.geometry.mapping(window.simplify(0.000015)),
        clipped_share=lost,
        missing=[],
        no_data=[],
        trims=[],
    )
    cap.missing.clear()
    cap.acquire(row["keys"])
    cap.missing.update(set(row["keys"]) - cap.verified.keys())
    if not cap.missing:
        # Measure only inside the halo. c.trims receives the original archive lots.
        m, ev = c.measure(window, cap, graded=True)
        if m is None:
            row["gate"] = "limit"
        else:
            row.update(
                {
                    k: m[k]
                    for k in (
                        "coverage_ratio",
                        "relief_1a",
                        "graded_3m",
                        "graded_5m",
                        "dem1a_sha256",
                    )
                }
            )
            if not m["return_msr"]:
                row["gate"] = "coverage"
            else:
                row.update(
                    median=m["return_msr"]["median"],
                    p25=m["return_msr"]["p25"],
                    steep=m["steep_msr"]["median"],
                )
                if (
                    not c.natural(m)
                    and (m["graded_1a"] or 0) < inputs.RETURN_MIN
                    and not fringe.resume.exception(m)
                ):
                    row["gate"] = "return"
                else:
                    band = c.corridor(window, ev)
                    row["gate"] = "corridor"
                    for ids in c.trims([p[0] for p in base], idx[-1], band, crs):
                        trial = dict(town=src["town"], stage="trim")
                        subset = [base[i] for i in ids]
                        with previous.historical_overlay():
                            runner.test(trial, subset, idx, pistes)
                        trial["indices"] = ids
                        trial["parcels"] = [
                            dict(ref, geometry=sh.geometry.mapping(g))
                            for g, ref, _ in subset
                        ]
                        row["trims"].append(trial)
                        row["gate"] = trial["gate"]
                        if trial["gate"] != "tbar":
                            break
    if cap.missing:
        row["no_data"] = sorted(k for k in cap.missing if cap.manifest.get(k) == "404")
        row["missing"] = sorted(cap.missing - set(row["no_data"]))
        row["gate"] = "no_dem1a_coverage" if row["no_data"] else "dem1a_pending"
    return row


def run(folder, limit):
    require(8 <= limit <= CAP, "tile cap")
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    rows = cohort(prior)
    CACHE.mkdir(parents=True, exist_ok=True)
    budget = Budget(dict(prior["native"]), limit, folder)
    checks = preflight(budget, rows, inputs.cached_payload(inputs.ASHIBETSU))
    print("Controls", checks, flush=True)
    require(checks["ashibetsu"] != "inconclusive", "GSI unavailable")
    if (ROOT / inputs.VIEW_CLEAR).exists():
        pins = b.read(inputs.VIEW_CLEAR)["manifest"]
        if (
            hashlib.sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest()
            == "612ecf755b97d7d788d1b7ae293a3779aabdc0c71290e4315e2624fb4708bbde"
        ):
            budget.replay = pins
    table = inventory(rows, prior)
    by_id = {r["fingerprint"]: r for r in rows}
    footprints = {
        k: set(view.keys(w)) - budget.verified.keys() for k, (_, _, w) in table.items()
    }
    queue = schedule(rows, footprints, limit - len(budget.manifest))
    idx, pistes, rdcl = previous.layers(prior)
    with patch.object(fringe, "claimed", view.claimed):
        runner = fringe.Search(prior["towns"], {})
    runner.budget = budget
    runner.hashes.update(EXCLUDED)
    for site in inputs.cached_payload(inputs.BACKLOG_105)["sites"]:
        runner.hashes.update(
            c.digest(sh.geometry.shape(p["geometry"])) for p in site["map"]["parcels"]
        )
    result = []
    with (
        patch.object(b.lidar, "load", budget.load),
        patch.object(b.scan, "gsi_road_index", lambda *a, **kw: rdcl),
    ):
        for step in queue:
            view.space()
            key = step["code"]
            src = by_id[key]
            print("Measuring", src["town"], key[:12], flush=True)
            before = len(runner.sites)
            row = evaluate(src, *table[key], runner, idx, pistes)
            result.append(row)
            for site in runner.sites[before:]:
                site["id"] = "R110-" + site["fingerprint"][:12]
                site["parent"] = key
                site["map_link"] = (
                    "https://raw.githack.com/Horizon88/land-app/main/docs/index.html?plot="
                    + site["id"]
                    + "#snowrecon-view-clear"
                )
            print(
                "Gate",
                key[:12],
                row["gate"],
                budget.used,
                len(budget.manifest),
                flush=True,
            )
    data = dict(
        preflight=checks,
        manifest=budget.manifest,
        limit=limit,
        rows=result,
        sites=runner.sites,
        order=queue,
        slots=budget.used,
        cache_bytes=budget.bytes,
        peak_bytes=budget.peak,
    )

    del idx, pistes, rdcl, runner
    budget.load.cache_clear()
    return observations(folder, data, table, prior)


def observations(folder, d, table, prior):
    """Run 105 observer grid with Run 108's batched rays, then scalar winner replay."""
    terrain = view.Terrain(folder)
    extra = {k: h for k, h in d["manifest"].items() if h != "404"}
    cap = Budget({**prior["native"], **extra}, 0, folder)
    for k, h in extra.items():
        if (CACHE / (h + ".png")).exists():
            cap.paths[k] = CACHE / (h + ".png")

    def partial(x, y, z):
        return cap.load(x, y, z) if f"{z}/{x}/{y}" in cap.verified else None

    targets = {k: t["point"] for k, t in prior["targets"].items()}

    def look(row, g):
        view.space()
        row["view"] = previous.viewpoints(g, partial, terrain, targets)
        print(
            "View",
            row["fingerprint"][:12],
            row["view"]["samples"],
            row["view"].get("clear"),
            flush=True,
        )

    for row in d["rows"]:
        view.space()
        _, geom, window = table[row["fingerprint"]]
        row["clipped_share"] = clipped_share(geom, window)
        row["window_hash"] = c.digest(window)
        if set(row["keys"]) <= cap.verified.keys():
            with patch.object(b.lidar, "load", cap.load):
                diagnostics(row, window)
            look(row, window)
        else:
            row["coverage"] = complete.pixels(window, row["keys"], partial)
    for site in d["sites"]:
        look(site, sh.geometry.shape(site["map"]["base"]))
    d["sites"].sort(key=complete.rank_key)
    terrain.account()
    d["coarse"] = terrain.pins
    d["peak_bytes"] = max(d["peak_bytes"], terrain.peak)
    require(d["peak_bytes"] <= SCRATCH_LIMIT, "scratch cap")
    return d


def diagnostics(row, window):
    # Run 96's read-only bounds evaluator. Never feed its results back into the gates.
    from snowrecon_niseko_g02_22 import bounds

    if row["gate"] == "coverage" and not row["trims"]:
        task = bounds.item(
            "r110",
            "view-clear",
            row["town"],
            "component",
            window,
            [(window, {}, None)],
            record=dict(row, outline=c.digest(window)),
        )
        study, _ = bounds.measure(task)
        patches = study.get("patches")
        if patches is None:
            patches, _ = bounds.patches(
                bounds.surface(task[0], window), b.core.local_crs(window)
            )
        row["bounds"] = {
            k: study[k]
            for k in (
                "verdict",
                "reason",
                "terrain",
                "relief_lb",
                "return_lb",
                "steep_lb",
                "steep_ub",
            )
            if k in study
        }
        row["bounds"]["patches"] = patches
        print("Bounds", row["town"], row["coverage_ratio"], len(patches), flush=True)
    elif row.get("median") is not None:
        raw, src, _, _, sha = b.lidar.surface(window, tile_keys=c.study_keys(window))
        require(sha == row["dem1a_sha256"], "display drift")
        grid, dst, inside = b.lidar.resample(window, raw, src, 3)
        masks = fringe.display_masks(window, grid, inside, dst)
        row["masks"] = {
            k: sh.geometry.mapping(sh.geometry.shape(v).simplify(0.000008))
            for k, v in masks.items()
            if v
        }


def publish(d):
    # The read-only bounds replay consumes one additional MSR per coverage stop.
    d["bounds_slots"] = sum("bounds" in r for r in d["rows"])
    require(d["slots"] + d["bounds_slots"] <= 80, "MSR cap")
    d["run109"] = dict(commit=RUN109, excluded=EXCLUDED)
    require(
        not d["sites"],
        "Register any new lookup assemblies in Plot Swipe before release",
    )
    (ROOT / inputs.VIEW_CLEAR_PACKET).write_text(complete.packet(d["sites"]))
    (ROOT / inputs.VIEW_CLEAR).write_text(
        fringe.encode(inputs.stamped(inputs.VIEW_CLEAR, d))
    )
    from collections import Counter

    print(
        len(d["rows"]),
        "Run 110 components",
        Counter(r["gate"] for r in d["rows"]),
        len(d["sites"]),
        "finds",
        d["preflight"]["ashibetsu"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-new-tiles", type=int, default=CAP)
    args = parser.parse_args()
    with workspace() as folder:
        d = run(folder, args.max_new_tiles)
    publish(d)


if __name__ == "__main__":
    main()
