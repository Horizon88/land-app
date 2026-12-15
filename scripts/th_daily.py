"""Daily distressed-Thai-property run: every mechanical step, made hard to break.

Runs each step with a time limit and keeps going when one fails. A step that would shrink the data
(an empty or broken scrape, which the merge scripts would otherwise treat as "everything was sold")
is refused and the listings file is put back. At the end it writes a report:

  docs/th_daily.md               the latest report (health of every source, alerts, candidates)
  data/th_daily/YYYY-MM-DD.json  the same, as data (alerts and candidates in full)

Steps
  propertyhub   scripts/propertyhub_th_scrape.py -> scripts/propertyhub_th_merge.py
                (every page of 13 provinces; merged only if the scrape finished and found at least 80% of the rows we hold;
                since 8 Dec 2026 a bot check blocks the whole site, so this reports "incomplete" and keeps the old rows)
  fazwaz-south  scripts/fazwaz_south_th_scrape.py -> scripts/fazwaz_south_th_merge.py (same guards;
                FazWaz has been blocking us, so this usually reports "blocked" and keeps the old rows)
  dotproperty   scripts/dotproperty_scrape.py -> scripts/dotproperty_merge.py (same guards; ~3,700 land
                listings in the hunt provinces, the widest source still open to us since Dec 2026)
  thailand-property  off: its scraper reads at most 500 detail pages a run, so it never yields a complete
                snapshot for the replace-all merge (needs an incremental merge first)
  bam           off: BAM loads its foreclosure list in the browser, the relay can't read it yet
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

Usage: python3 scripts/th_daily.py [--skip-scrape]   (exit code is 0 unless listings.json is unreadable)
"""
import json, os, re, shutil, subprocess, sys, time
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIST = os.path.join(ROOT, "docs", "listings.json")
LOG = os.path.join(ROOT, "data", "th_distressed_log.json")
OUT_DIR = os.path.join(ROOT, "data", "th_daily")
MD = os.path.join(ROOT, "docs", "th_daily.md")
APP = "https://raw.githack.com/Horizon88/land-app/main/docs/index.html#"
ISLANDS = re.compile(r"samui|pha-?ngan|koh tao|ko tao|bophut|lamai|chaweng|maenam|lipa noi|taling ngam|thong sala|haad rin", re.I)
TODAY = date.today().isoformat()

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

class Guard:
    """Snapshot listings.json; put it back if a step loses rows it shouldn't."""
    def __init__(self):
        self.bak = LIST + ".bak"
        shutil.copyfile(LIST, self.bak)
        self.n = len(load(LIST, []))
    def check(self, max_drop=0.02):
        d = load(LIST, None)
        if d is None or len(d) < self.n * (1 - max_drop):
            shutil.copyfile(self.bak, LIST)
            return f"undone: listings went {self.n} -> {len(d) if d is not None else 'unreadable'}"
        self.n = len(d); shutil.copyfile(LIST, self.bak)
        return None
    def done(self):
        if os.path.exists(self.bak): os.remove(self.bak)

def scrape_and_merge(name, scrape, merge, tmp, src, health_file=None):
    held = sum(1 for r in load(LIST, []) if (r.get("rb") or "").split("+")[0] == src)
    for path in (tmp, health_file):
        if path and os.path.exists(path):
            os.remove(path)
    ok, secs, out = run(scrape, 1500)
    got = len(load(tmp, []))
    h = {"step": name, "seconds": secs, "held": held, "scraped": got, "at": time.strftime("%H:%M UTC", time.gmtime())}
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
    snap = load(LIST, None)
    ok, s2, out = run(merge, 600)
    h["seconds"] += s2
    now = sum(1 for r in load(LIST, []) if (r.get("rb") or "").split("+")[0] == src)
    if ok and now < held * 0.8 and snap is not None:      # the source itself lost more than a fifth of its rows
        json.dump(snap, open(LIST, "w"), separators=(",", ":"), ensure_ascii=False)
        h.update(status="failed", note=f"undone: {src} rows went {held} -> {now}"); return h
    h.update(status="ok" if ok else "failed", note=tail(out))
    return h

def main():
    if load(LIST, None) is None: sys.exit("docs/listings.json is unreadable")
    before = {r.get("u"): r for r in load(LIST, []) if thai(r) and r.get("u")}
    try:
        head = json.loads(subprocess.run(["git", "show", "HEAD:docs/listings.json"], cwd=ROOT, capture_output=True,
                                         text=True, timeout=120).stdout)
        before = {r.get("u"): r for r in head if thai(r) and r.get("u")}
    except Exception:
        pass
    g = Guard(); health = []
    if "--skip-scrape" not in sys.argv:
        health.append(scrape_and_merge("propertyhub", "propertyhub_th_scrape.py", "propertyhub_th_merge.py",
                                       "/tmp/propertyhub_th.json", "src:propertyhub-th", "/tmp/propertyhub_th_health.json"))
        health[-1]["note"] = g.check(0.10) or health[-1].get("note")
        health.append(scrape_and_merge("fazwaz-south", "fazwaz_south_th_scrape.py", "fazwaz_south_th_merge.py",
                                       "/tmp/fazwaz_south.json", "src:fazwaz-southth"))
        health[-1]["note"] = g.check(0.10) or health[-1].get("note")
        # Dot Property and Thailand-Property still answer when PropertyHub / FazWaz / Hipflat / DDproperty block us
        health.append(scrape_and_merge("dotproperty", "dotproperty_scrape.py", "dotproperty_merge.py",
                                       "/tmp/dotproperty.json", "src:dotproperty", "/tmp/dotproperty_health.json"))
        health[-1]["note"] = g.check(0.10) or health[-1].get("note")
    else:
        # a score-only refresh (e.g. after adding news): keep this morning's scrape results in the report
        prev = load(os.path.join(OUT_DIR, f"{TODAY}.json"), {}).get("health") or []
        health += [dict(h, note=f"{h.get('note') or ''} (scraped at {h.get('at', 'earlier today')})".strip())
                   for h in prev if h.get("step") in ("propertyhub", "fazwaz-south", "dotproperty")]
    health.append({"step": "thailand-property", "status": "off",
                   "note": "its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up)"})
    health.append({"step": "bam", "status": "off", "note": "BAM's list loads in the browser; needs its API (follow-up)"})
    for name, script, t in (("clean", "clean_listings.py", 900), ("history", "snapshot_history.py", 900),
                            ("companies", "th_company_lookup.py", 900), ("pressure", "th_pressure.py", 600)):
        ok, secs, out = run(script, t)
        h = {"step": name, "seconds": secs, "status": "ok" if ok else "failed", "note": tail(out)}
        if name == "companies" and re.search(r"401|403|APIFY|token", out, re.I) and not ok:
            h.update(status="skipped", note="Apify key not set (add it in the environment's network secrets)")
        undo = g.check()
        if undo: h.update(status="failed", note=undo)
        health.append(h)
    g.done()

    now = [r for r in load(LIST, []) if thai(r) and r.get("u")]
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
    alerts.sort(key=lambda x: (not island(x[0]), -(x[0].get("pressure") or 0)))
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
    json.dump(rep, open(os.path.join(OUT_DIR, f"{TODAY}.json"), "w"), ensure_ascii=False, indent=1)

    icon = {"ok": "✅", "off": "⏸", "skipped": "⚠️", "blocked": "⛔", "too few": "⛔", "incomplete": "⛔", "failed": "❌"}
    L = [f"# Thai distressed run · {TODAY}", "", f"{len(now)} Thai land and house listings tracked.", "", "## Sources", "",
         "| Step | Status | Rows | Note |", "|---|---|---|---|"]
    for h in health:
        rows = f"{h['scraped']} scraped / {h['held']} held" if "scraped" in h else ""
        L.append(f"| {h['step']} | {icon.get(h['status'], '')} {h['status']} | {rows} | {(h.get('note') or '').replace('|', '/')[:160]} |")
    def line(x):
        p = str(x.get("price") or "")
        money = (f"฿{int(p):,} (${x['usd'] or 0:,})" if x["cur"] == "THB" else f"{x['cur']} {int(p):,}") if p.isdigit() else f"${x['usd'] or 0:,}"
        if x.get("price_check"): money = f"{int(p) if p.isdigit() else 0:,} (FazWaz: currency unverified, check the listing)"
        return (f"- [{x['where'] or x['name'][:40]}]({x['app']}) · {money} · {x['rai'] or '?'} rai · "
                f"pressure {x['pressure']}" + (f" · **{'; '.join(x['change'])}**" if x.get("change") else "") + (f" · {'; '.join(x['why'])}" if x['why'] else ""))
    for title, key in (("Alerts: they just blinked", "alerts"), ("New today", "new"), ("Candidates to check by hand", "candidates")):
        L += ["", f"## {title}", ""] + ([line(x) for x in rep[key]] or ["Nothing today."])
    open(MD, "w").write("\n".join(L) + "\n")
    bad = [h["step"] for h in health if h["status"] in ("failed", "blocked", "too few", "incomplete")]
    print(f"th_daily: {len(alerts)} alerts, {len(new)} new, {len(cands)} candidates; "
          f"sources needing attention: {', '.join(bad) or 'none'} -> docs/th_daily.md", file=sys.stderr)

if __name__ == "__main__":
    main()
