"""Daily distressed-Thai-property run: every mechanical step, made hard to break.

Runs each step with a time limit and keeps going when one fails. A step that would shrink the data
(an empty or broken scrape, which the merge scripts would otherwise treat as "everything was sold")
is refused and the listings file is put back. At the end it writes a report:

  docs/th_daily.md               the latest report (health of every source, alerts, candidates)
  data/th_daily/YYYY-MM-DD.json  the same, as data (alerts and candidates in full)

Steps
  propertyhub   scripts/propertyhub_th_scrape.py -> scripts/propertyhub_th_merge.py
                (GraphQL at api.propertyhub.in.th; the HTML is behind Bunny Shield.
                merged only if every province finished and the scrape found at least 80% of the rows we hold.
                "Finished" allows a few rows of pagination drift (scripts/th_guard.py) and a few listings
                without coordinates; a page that did not load or a real gap still blocks the merge)
  fazwaz-south  scripts/fazwaz_south_th_scrape.py -> scripts/fazwaz_south_th_merge.py (same guards).
                Datacenter IPs get a Cloudflare challenge; the scraper uses the relay's
                headless browser (?render=1) and reads the search page JSON-LD.
  dotproperty   scripts/dotproperty_scrape.py -> scripts/dotproperty_merge.py (same guards; ~3,700 land
                listings in the hunt provinces, the widest source still open to us since Dec 2026)
  bam           scripts/bam_scrape.py -> scripts/bam_merge.py
                (POST https://bam-bo-api-prd.bam.co.th/api/v3/properties/search/list; land, commercial, condos)
  thailand-property  off: its scraper reads at most 500 detail pages a run, so it never yields a complete
                snapshot for the replace-all merge (needs an incremental merge first)
  clean         scripts/clean_listings.py         (refused if it drops more than 2% of all rows)
  history       scripts/snapshot_history.py       (price cuts and days on market)
  companies     scripts/th_company_lookup.py      (DBD via Apify; "key not set" is reported, not fatal)
  pressure      scripts/th_pressure.py            (seller-pressure score)

Report
  alerts      Thai land / houses (not Bangkok condos) whose pressure rose 10+ since the last commit,
              or that got a new price cut; Samui / Phangan / Tao first
  new         Thai listings first seen today with pressure 20+
  candidates  the 15 highest-pressure Thai plots (pressure 30+) not yet in data/th_distressed_log.json,
              for the scheduled task to check by hand

Usage: python3 scripts/th_daily.py [--skip-scrape]   (exits nonzero if inventory verification fails)
"""
import glob, hashlib, json, os, re, subprocess, sys, time
from datetime import date
from functools import partial
from pathlib import Path

if __package__:
    from . import rank_listings, shards
else:
    import rank_listings, shards

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIST = os.path.join(ROOT, "docs", "listings.json")
LOG = os.path.join(ROOT, "data", "th_distressed_log.json")
OUT_DIR = os.path.join(ROOT, "data", "th_daily")
MD = os.path.join(ROOT, "docs", "th_daily.md")
APP = "https://raw.githack.com/Horizon88/land-app/main/docs/index.html#"
ISLANDS = re.compile(r"samui|pha-?ngan|koh tao|ko tao|bophut|lamai|chaweng|maenam|lipa noi|taling ngam|thong sala|haad rin", re.I)
TODAY = date.today().isoformat()
# a source that is blocked / incomplete / failed on this many daily runs in a row
# (counting today) is called out in the report. One bad day is already a status;
# a streak is how the outage that started on 2026-12-08 stayed quiet.
LOUD_AFTER = 2
FAIL_STATES = {"failed", "blocked", "too few", "incomplete"}
# the sources th_daily scrapes and merges (thailand-property is reported as "off" until it has an incremental merge)
SCRAPED = ("propertyhub", "fazwaz-south", "dotproperty", "bam")

def load(p, d):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return d

def run(script, timeout):
    """Run one script; returns (ok, seconds, last lines of output)."""
    t = time.time()
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script)], cwd=ROOT,
                           capture_output=True, text=True, timeout=timeout)
        out = (p.stdout + p.stderr).strip()
        return p.returncode == 0, round(time.time() - t), out[-1500:]
    except subprocess.TimeoutExpired:
        return False, round(time.time() - t), f"stopped after {timeout} s"

def tail(out, n=2):
    return " / ".join(l.strip() for l in out.splitlines()[-n:] if l.strip())[:300]

def thai(r):
    return r.get("cf") == "Thailand" and not (r.get("rb") or "").startswith("src:bkk-rooftop") and r.get("tp") != "apartment"

def git_show(rev_path):
    """Bytes of `rev:./path` (relative to ROOT), or None when that revision has no such file."""
    p = subprocess.run(["git", "show", rev_path], cwd=ROOT, capture_output=True, timeout=300)
    return p.stdout if p.returncode == 0 else None


def committed_thai(rev="HEAD"):
    """{url: row} for the Thai rows of one commit: the shard manifest and its Thai parts, all
    read from `rev`, else that commit's monolithic listings.json. None when `rev` has neither.

    A --skip-scrape rerun compares against this, so the alerts and new listings of the morning's
    scrape survive it. The working tree already holds the refreshed rows."""
    docs = os.path.relpath(os.path.dirname(LIST), ROOT).replace(os.sep, "/")
    manifest = git_show(f"{rev}:./{docs}/shards/manifest.json")
    if manifest is not None:
        m = json.loads(manifest)
        if m.get("schema") != shards.SCHEMA or not isinstance(m.get("shards"), list):
            raise ValueError(f"invalid shard manifest at {rev}")
        rows = []
        for e in m["shards"]:
            if e.get("cf") != "Thailand":
                continue
            data = git_show(f"{rev}:./{docs}/{e['path']}")
            if data is None or len(data) != e["bytes"] or \
                    hashlib.sha256(data).hexdigest() != e["path"].rsplit(".", 2)[-2]:
                raise ValueError(f"shard {e['path']} missing or altered at {rev}")
            part = json.loads(data)
            if not isinstance(part, list) or len(part) != e["rows"]:
                raise ValueError(f"shard {e['path']} disagrees with its manifest at {rev}")
            rows.extend(part)
        if sum(e["rows"] for e in m["shards"] if e.get("cf") == "Thailand") != \
                (m.get("countries", {}).get("Thailand") or {}).get("rows", 0):
            raise ValueError(f"Thai shard counts disagree at {rev}")
    else:
        legacy = git_show(f"{rev}:./{docs}/{os.path.basename(LIST)}")
        if legacy is None:
            return None
        rows = json.loads(legacy)
    return {r.get("u"): r for r in rows if thai(r) and r.get("u")}


def prior_health():
    """Earlier daily reports, newest first, not including today."""
    out = []
    for path in sorted(glob.glob(os.path.join(OUT_DIR, "*.json")), reverse=True):
        day = os.path.splitext(os.path.basename(path))[0]
        if day >= TODAY or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            continue
        rep = load(path, {})
        if rep.get("health"):
            out.append(rep["health"])
    return out

def annotate_streaks(health):
    """Mark a source that has been down on consecutive daily runs."""
    prev = prior_health()
    for h in health:
        note = re.sub(r"^FAILING FOR \d+ CONSECUTIVE DAYS\. ", "", h.get("note") or "")
        h["note"] = note
        if h.get("status") not in FAIL_STATES:
            h.pop("failing_days", None)
            continue
        n = 1
        for day in prev:
            ph = next((x for x in day if x.get("step") == h.get("step")), None)
            if ph and ph.get("status") in FAIL_STATES:
                n += 1
            else:
                break
        h["failing_days"] = n
        if n >= LOUD_AFTER:
            h["note"] = f"FAILING FOR {n} CONSECUTIVE DAYS. {note}".strip()

def source_count(rows, src):
    return sum(1 for r in rows if (r.get("rb") or "").split("+")[0] == src)


class Guard:
    """Keep the last accepted snapshot independent of subprocess writes."""
    def __init__(self):
        self.store = shards.store_for(LIST) or shards.Store(Path(LIST).parent)
        with self.store.locked():
            self._accept(self._snapshot())

    def _snapshot(self):
        # A subprocess can fail *after* the manifest switches but before the
        # compatibility copy changes. Never judge a sharded save by that copy.
        manifest = self.store.manifest()
        if manifest is None:
            return self.store.load()  # also refuses a missing manifest after migration
        rows = self.store.read_parts(manifest)
        if self.store._mirror_edited() and load(LIST, None) != rows:
            raise RuntimeError("Unexpected direct mirror edit, refusing to publish")
        return rows

    def _accept(self, rows):
        # Do not copy an unverified or rejected generation over a good mirror.
        if self.store.manifest_path.exists() and not self.store._mirror_current():
            self.store._write_mirror(rows)
        self.rows = rows

    def _restore(self, rows):
        # Re-rank copies so rollback preserves every field in the accepted rows.
        # A failure leaves no rejected preview and stops the run before staging.
        rank_listings.invalidate_preview(LIST)
        shards.write_json(LIST, rows)
        restored = self._snapshot()
        # The store groups countries but preserves order within each country.
        def country(row):
            return row.get("cf") or ""
        if sorted(restored, key=country) != sorted(rows, key=country):
            raise RuntimeError("Inventory rollback verification failed")
        self._accept(restored)
        preview = rank_listings.prepare_feeds([dict(r) for r in restored])
        shards._atomic_write(Path(LIST).with_name("top_picks.json"), shards.row_line(preview).encode())

    def check(self, max_drop=0.02, src=None):
        with self.store.locked():
            current = self._snapshot()
            reason = None
            if len(current) < len(self.rows) * (1 - max_drop):
                reason = f"listings went {len(self.rows)} -> {len(current)}"
            elif src:
                held, now = source_count(self.rows, src), source_count(current, src)
                if now < held * 0.8:
                    reason = f"{src} rows went {held} -> {now}"
            if reason:
                self._restore(self.rows)
                return "undone: " + reason
            self._accept(current)
            return None

    def restore_snowrecon(self, snow):
        if not snow:
            return 0
        with self.store.locked():
            current = self._snapshot()
            have = {r.get("u") for r in current}
            missing = [r for r in snow if r.get("u") not in have]
            if missing:
                self._restore(current + missing)
            return len(missing)


def scrape_and_merge(name, scrape, merge, tmp, src, health_file=None, *, guard=None):
    guard = guard or Guard()
    held = source_count(guard.rows, src)
    for path in (tmp, health_file):
        if path and os.path.exists(path):
            os.remove(path)
    ok, secs, out = run(scrape, 1500)
    undo = guard.check(0.10, src)
    got = len(load(tmp, []))
    h = {"step": name, "seconds": secs, "held": held, "scraped": got, "at": time.strftime("%H:%M UTC", time.gmtime())}
    if undo:
        h.update(status="failed", note=undo)
        return h
    if health_file: h["detail"] = load(health_file, {})
    if not ok:
        # a failed or timed-out scrape can still leave checkpoint rows behind; the merge would read the
        # missing ones as sold, so never merge it
        h.update(status="failed", note=f"scrape failed, kept the old rows, did not merge: {tail(out)}"); return h
    if health_file and (not isinstance(h["detail"], dict) or not h["detail"]):
        h.update(status="incomplete", note="missing scrape health, kept the old rows")
        return h
    broken = {k: v["error"] for k, v in (h.get("detail") or {}).items() if isinstance(v, dict) and v.get("error")}
    if broken:
        # the merge replaces every row of this source, so a partial snapshot would read as delistings
        h.update(status="incomplete", note="not merged, kept the old rows: " + "; ".join(f"{k}: {v}" for k, v in broken.items())[:240]); return h
    if got < max(10, held * 0.8):          # no real day sells a fifth of a source
        h.update(status="blocked" if got == 0 else "too few",
                 note=f"scrape found {got} vs {held} held: kept the old rows, did not merge"); return h
    ok, s2, out = run(merge, 600)
    h["seconds"] += s2
    undo = guard.check(0.10, src)
    if undo:
        h.update(status="failed", note=undo)
        return h
    h.update(status="ok" if ok else "failed", note=tail(out))
    # gaps the scraper put down to drift: merged, but named so a slow leak shows up in the report
    warn = {k: v["warn"] for k, v in (h.get("detail") or {}).items() if isinstance(v, dict) and v.get("warn")}
    if warn and ok:
        h["note"] = (f"{h['note']} / drift: " + "; ".join(f"{k}: {v}" for k, v in warn.items()))[:400]
    return h

def note_dead_regions(h):
    """Regions whose every URL is a 404 don't block the merge; name them in the row note."""
    dead = [k for k, v in (h.get("detail") or {}).items() if isinstance(v, dict) and v.get("dead_region")]
    if dead:
        h["dead_regions"] = dead
        h["note"] = f"dead regions (every URL a 404, fix slugs): {', '.join(dead)}. {h.get('note') or ''}".strip()
    return h

def main():
    os.environ["LAND_LISTINGS_MIRROR"] = "1"
    g = Guard()
    rerun = "--skip-scrape" in sys.argv
    # alerts compare with the last commit: manifest and Thai parts from that one revision
    try:
        before = committed_thai()
        why = None if before is not None else "no committed inventory"
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as e:
        before, why = None, str(e)
    if before is None:
        if rerun:
            # the working rows are already this morning's refresh: comparing with them would
            # report no alerts and no new listings and overwrite the morning's report
            raise SystemExit(f"th_daily: cannot read the committed Thai baseline ({why}); "
                             "kept the existing report, rerun after fixing git")
        print(f"th_daily: no committed baseline ({why}), comparing with the rows at the start of this run",
              file=sys.stderr)
        before = {r.get("u"): r for r in g.rows if thai(r) and r.get("u")}
    snow = [r for r in g.rows if (r.get("rb") or "").startswith("src:snowrecon")]
    health = []
    if not rerun:
        refresh_source = partial(scrape_and_merge, guard=g)
        print("th_daily: propertyhub", file=sys.stderr, flush=True)
        health.append(refresh_source("propertyhub", "propertyhub_th_scrape.py", "propertyhub_th_merge.py",
                                       "/tmp/propertyhub_th.json", "src:propertyhub-th", "/tmp/propertyhub_th_health.json"))
        print(f"th_daily: propertyhub {health[-1].get('status')} {health[-1].get('scraped')}/{health[-1].get('held')}", file=sys.stderr, flush=True)
        print("th_daily: fazwaz-south", file=sys.stderr, flush=True)
        health.append(refresh_source("fazwaz-south", "fazwaz_south_th_scrape.py", "fazwaz_south_th_merge.py",
                                       "/tmp/fazwaz_south.json", "src:fazwaz-southth", "/tmp/fazwaz_south_health.json"))
        note_dead_regions(health[-1])
        print(f"th_daily: fazwaz-south {health[-1].get('status')} {health[-1].get('scraped')}/{health[-1].get('held')}", file=sys.stderr, flush=True)
        # Dot Property and Thailand-Property still answer when PropertyHub / FazWaz / Hipflat / DDproperty block us
        print("th_daily: dotproperty", file=sys.stderr, flush=True)
        health.append(refresh_source("dotproperty", "dotproperty_scrape.py", "dotproperty_merge.py",
                                       "/tmp/dotproperty.json", "src:dotproperty", "/tmp/dotproperty_health.json"))
        print(f"th_daily: dotproperty {health[-1].get('status')} {health[-1].get('scraped')}/{health[-1].get('held')}", file=sys.stderr, flush=True)
        print("th_daily: bam", file=sys.stderr, flush=True)
        health.append(refresh_source("bam", "bam_scrape.py", "bam_merge.py",
                                       "/tmp/bam_full.json", "src:bam", "/tmp/bam_health.json"))
        print(f"th_daily: bam {health[-1].get('status')} {health[-1].get('scraped')}/{health[-1].get('held')}", file=sys.stderr, flush=True)
    else:
        # a score-only refresh (e.g. after adding news): keep this morning's scrape results in the report
        prev = load(os.path.join(OUT_DIR, f"{TODAY}.json"), {}).get("health") or []
        for h in prev:
            if h.get("step") not in SCRAPED:
                continue
            note = re.sub(r" \(scraped at [^)]*\)$", "", h.get("note") or "")
            h = dict(h, note=f"{note} (scraped at {h.get('at', 'earlier today')})".strip())
            health.append(h)
    health.append({"step": "thailand-property", "status": "off",
                   "note": "its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up)"})
    for name, script, t in (("clean", "clean_listings.py", 900), ("history", "snapshot_history.py", 900),
                            ("companies", "th_company_lookup.py", 900), ("pressure", "th_pressure.py", 600)):
        ok, secs, out = run(script, t)
        h = {"step": name, "seconds": secs, "status": "ok" if ok else "failed", "note": tail(out)}
        if name == "companies" and re.search(r"401|403|APIFY|token", out, re.I) and not ok:
            h.update(status="skipped", note="Apify key not set (add it in the environment's network secrets)")
        undo = g.check()
        if undo: h.update(status="failed", note=undo)
        health.append(h)
    put_back = g.restore_snowrecon(snow)
    if put_back:
        health.append({"step": "snowrecon", "status": "ok",
                       "note": f"restored {put_back} SnowRecon rows a Thai merge had dropped"})
    annotate_streaks(health)

    now = [r for r in g.rows if thai(r) and r.get("u")]
    logged = {x.get("url") for x in load(LOG, [])}
    alerts, new = [], []
    for r in now:
        b = before.get(r["u"]); p = r.get("pressure") or 0
        if b is None:
            if (r.get("first_seen") or "") >= TODAY and p >= 20: new.append(r)
            continue
        why = []
        if p - (b.get("pressure") or 0) >= 10: why.append(f"pressure {b.get('pressure') or 0} -> {p}")
        fresh = (r.get("price_drops") or [])[len(b.get("price_drops") or []):]
        for x in fresh:
            pct = x.get("pct") or 0
            why.append(f"price corrected ({pct:g}%: a typo fix, not a cut)" if pct > 70 else f"price cut {pct:g}%")
        if why: alerts.append((r, why))
    # the same % cut on 5+ listings the same day = one seller marking down a whole portfolio (often an asset company)
    from collections import Counter
    same = Counter(w for _, ws in alerts for w in ws if w.startswith("price cut"))
    for _, ws in alerts:
        for i, w in enumerate(ws):
            if same[w] >= 5: ws[i] = w + f" (portfolio markdown: same cut on {same[w]} listings today)"
    alerts = [(r, ws) for r, ws in alerts if not all(w.startswith("price corrected") for w in ws)]
    island = lambda r: bool(ISLANDS.search(f"{r.get('a') or ''} {r.get('rg') or ''} {r.get('name') or ''} {r.get('u')}"))
    # a price cut is what "just blinked"; a pressure bump from a re-score follows it
    cut = lambda ws: any(w.startswith("price cut") for w in ws)
    alerts.sort(key=lambda x: (not cut(x[1]), not island(x[0]), -(x[0].get("pressure") or 0)))
    cands = sorted((r for r in now if (r.get("pressure") or 0) >= 30 and r["u"] not in logged),
                   key=lambda r: -(r.get("pressure") or 0))[:15]

    def row(r):
        return {"code": r.get("code"), "url": r["u"], "app": APP + str(r.get("code")), "where": f"{r.get('a') or ''}, {r.get('rg') or ''}".strip(", "),
                "name": (r.get("name") or "")[:120], "price": r.get("lp"), "cur": r.get("cur") or "USD", "usd": r.get("usd"), "rai": round((r.get("m2") or 0) / 1600, 2) or None,
                "pressure": r.get("pressure"), "why": (r.get("pressure_why") or [])[:3], "islands": island(r),
                # older FazWaz rows sometimes carry a baht figure labelled USD: say so instead of trusting it
                "price_check": (r.get("rb") or "").startswith("src:fazwaz") and r.get("cur") == "USD"}
    rep = {"date": TODAY, "health": health, "alerts": [dict(row(r), change=w) for r, w in alerts[:40]],
           "new": [row(r) for r in sorted(new, key=lambda r: -(r.get("pressure") or 0))[:20]], "candidates": [row(r) for r in cands],
           "thai_listings": len(now)}
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, f"{TODAY}.json"), "w") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)

    icon = {"ok": "✅", "off": "⏸", "skipped": "⚠️", "blocked": "⛔", "too few": "⛔", "incomplete": "⛔", "failed": "❌"}
    L = [f"# Thai distressed run · {TODAY}", "", f"{len(now)} Thai land and house listings tracked.", "", "## Sources", "",
         "| Step | Status | Rows | Note |", "|---|---|---|---|"]
    for h in health:
        rows = f"{h['scraped']} scraped / {h['held']} held" if "scraped" in h else ""
        st = h["status"]
        if h.get("failing_days", 0) >= LOUD_AFTER:
            st = f"{st} · {h['failing_days']}d FAILING"
        L.append(f"| {h['step']} | {icon.get(h['status'], '')} {st} | {rows} | {(h.get('note') or '').replace('|', '/')[:220]} |")
    def line(x):
        p = str(x.get("price") or "")
        money = (f"฿{int(p):,} (${x['usd'] or 0:,})" if x["cur"] == "THB" else f"{x['cur']} {int(p):,}") if p.isdigit() else f"${x['usd'] or 0:,}"
        if x.get("price_check"): money = f"{int(p) if p.isdigit() else 0:,} (FazWaz: currency unverified, check the listing)"
        return (f"- [{x['where'] or x['name'][:40]}]({x['app']}) · {money} · {x['rai'] or '?'} rai · "
                f"pressure {x['pressure']}" + (f" · **{'; '.join(x['change'])}**" if x.get("change") else "") + (f" · {'; '.join(x['why'])}" if x['why'] else ""))
    for title, key in (("Alerts: they just blinked", "alerts"), ("New today", "new"), ("Candidates to check by hand", "candidates")):
        L += ["", f"## {title}", ""] + ([line(x) for x in rep[key]] or ["Nothing today."])
    Path(MD).write_text("\n".join(L) + "\n", encoding="utf-8")
    bad = [h["step"] for h in health if h["status"] in ("failed", "blocked", "too few", "incomplete")]
    print(f"th_daily: {len(alerts)} alerts, {len(new)} new, {len(cands)} candidates; "
          f"sources needing attention: {', '.join(bad) or 'none'} -> docs/th_daily.md", file=sys.stderr)

if __name__ == "__main__":
    main()
