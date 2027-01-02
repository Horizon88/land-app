"""Offline checks with synthetic rows. Run python3 scripts/check_rank_listings.py."""
import copy, json, re, shutil, subprocess, tempfile, unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import deadlink_check
import digest
import rank_listings as rk


def plot(i, cf="Thailand", rg="Phuket", usd=None, upm=None, m2=4000, **extra):
    upm = upm if upm is not None else 100 + i * 5
    row = {"u": f"https://example.test/{cf}/{rg}/{i}", "cf": cf, "rg": rg, "tp": "land",
           "m2": m2, "upm": upm, "usd": usd or upm * m2, "lat": 8 + i / 100, "lon": 98 + i / 100,
           "imgs": ["https://example.test/a.jpg"]}
    if cf == "Thailand":
        row.update(lat=8 + i / 10000, lon=98.35)  # on land, within one local market
    row.update(extra)
    return row


def market(cf, n, base, rg="R1"):
    return [plot(i, cf=cf, rg=rg, upm=base * (1 + i / 20)) for i in range(n)]


def by_u(rows):
    return {r["u"]: r for r in rows}


class RankTest(unittest.TestCase):
    def test_confirmed_open_views_keep_scores_and_obey_blocks(self):
        row = plot(1, m2=200, v="sea_view", view_verified=True)
        plain = dict(row, view_verified=False)
        peers = [plot(i, m2=200, upm=105) for i in range(2, 7)]
        rk.rank_listings([plain] + peers)
        preview = rk.prepare_feeds([row] + peers)
        self.assertEqual(row["rank_score"], plain["rank_score"])
        self.assertEqual(row["rank_tier"], "top")
        self.assertTrue(preview["rows"][0]["view_verified"])
        self.assertNotIn("view_score", row)
        for change in ({"v": "no_view"}, {"v": "sea_visible"}, {"view_verified": False},
                       {"area_est": True}, {"deal": ["blocked"]}, {"restricted_foreign": True}):
            other = dict(row, **change)
            rk.rank_listings([other] + peers)
            self.assertNotEqual(other["rank_tier"], "top", change)


    def test_home_price_and_size_band_use_living_area(self):
        home = plot(0, tp="villa", m2=6000, plot_m2=6000, living_m2=200,
                    usd=8_532_000, upm=1422)
        unit, keys = rk.comparison(home)
        self.assertEqual(unit, 42_660)
        self.assertEqual(keys[0], ("Thailand", "villa", "Phuket", 2))  # 150–299 m²

    def test_fields_and_determinism(self):
        rows = market("Thailand", 40, 100) + market("USA", 40, 3)
        a, b = copy.deepcopy(rows), copy.deepcopy(rows)[::-1]
        rk.rank_listings(a); rk.rank_listings(b)
        b = by_u(b)
        for r in a:
            self.assertIsInstance(r["rank_score"], int)
            self.assertTrue(0 <= r["rank_score"] <= 100)
            self.assertIn(r["rank_tier"], ("top", "strong", "standard", "weak"))
            self.assertTrue(1 <= len(r["rank_reasons"]) <= 4)
            # Input order must not change scores, tiers or reasons.
            for k in ("rank_score", "rank_tier", "rank_reasons"):
                self.assertEqual(r[k], b[r["u"]][k], k)

    def test_cheap_market_does_not_take_all_top_slots(self):
        # USA is 30x cheaper per m² than Thailand, but each is judged against its own cohort.
        rows = market("Thailand", 60, 300) + market("USA", 60, 10)
        for r in rows:
            r["coast_km"] = 0.2
        rk.rank_listings(rows)
        top = Counter(r["cf"] for r in rows if r["rank_tier"] == "top")
        self.assertGreaterEqual(top["Thailand"], 5)
        self.assertGreaterEqual(top["USA"], 5)
        self.assertLessEqual(abs(top["Thailand"] - top["USA"]), 2)
        # The cheapest plot in each market scores the same, whatever the currency level.
        best = {cf: max(r["rank_score"] for r in rows if r["cf"] == cf) for cf in top}
        self.assertEqual(best["Thailand"], best["USA"])

    def test_top_share_and_region_cap(self):
        rows = market("USA", 5400, 10, rg="Big") + market("USA", 30, 10, rg="Small")
        for r in rows:
            r["coast_km"] = 0.2
        rk.rank_listings(rows)
        top = Counter(r["rg"] for r in rows if r["rank_tier"] == "top")
        self.assertEqual(sum(top.values()), 28)  # 0.5% of 5430, rounded up
        self.assertEqual(top["Big"], rk.REGION_CAP)
        self.assertGreater(top["Small"], 0)

    def test_missing_fields_penalised(self):
        base = market("Thailand", 30, 100)
        variants = {
            "photos": lambda r: r.pop("imgs"),
            "pin": lambda r: (r.pop("lat"), r.pop("lon")),
            "approx": lambda r: r.update(loc_approx=True),
            "price": lambda r: (r.pop("usd"), r.pop("upm")),
        }
        rows = copy.deepcopy(base)
        rk.rank_listings(rows)
        ref = rows[0]["rank_score"]
        for name, mutate in variants.items():
            rows = copy.deepcopy(base)
            mutate(rows[0])
            rk.rank_listings(rows)
            self.assertLess(rows[0]["rank_score"], ref, name)
            self.assertTrue(any(x.startswith("⚠") for x in rows[0]["rank_reasons"]), name)
        rows = copy.deepcopy(base)
        rows[0].pop("lat")
        rk.rank_listings(rows)
        self.assertNotEqual(rows[0]["rank_tier"], "top")

    def test_suspicious_cheap_guard(self):
        rows = market("Thailand", 30, 100)
        rows[0]["upm"] = 5          # 5% of the cohort median: probably a deposit or a typo
        rows[0]["usd"] = 5 * rows[0]["m2"]
        rows[0]["coast_km"] = 0.1
        rk.rank_listings(rows)
        self.assertEqual(rows[0]["rank_tier"], "weak")
        self.assertIn("⚠ suspiciously cheap", rows[0]["rank_reasons"])
        # A huge plot priced like a garden is a probable area error.
        rows = market("USA", 30, 1) + [plot(99, cf="USA", rg="R1", m2=2_000_000, usd=50_000, upm=0.025)]
        rk.rank_listings(rows)
        self.assertEqual(rows[-1]["rank_tier"], "weak")

    def test_tier_gating(self):
        rows = market("Thailand", 40, 100)
        for r in rows:
            r["coast_km"] = 0.2
        # Cheapest plot, but a deal-killer, an area estimate or a foreign-ownership block keeps it out.
        for flag in ("deal", "area_est", "restricted_foreign"):
            test = copy.deepcopy(rows)
            test[0][flag] = ["leasehold only"] if flag == "deal" else True
            rk.rank_listings(test)
            self.assertNotIn(test[0]["rank_tier"], ("top", "strong"), flag)
        # Value alone is one dimension. Without a second strong signal it is not a pick.
        plain = market("Thailand", 40, 100)
        for r in plain:
            r["m2"] = 300
            r["usd"] = r["upm"] * 300
        rk.rank_listings(plain)
        self.assertFalse([r for r in plain if r["rank_tier"] in ("top", "strong")])
        # Top always implies a clean pin, price and at least two strong dimensions.
        rk.rank_listings(rows)
        tops = [r for r in rows if r["rank_tier"] == "top"]
        self.assertTrue(tops)
        self.assertTrue(all(r["rank_score"] >= rk.MIN_CANDIDATE for r in tops))

    def test_reasons_present(self):
        rows = market("Thailand", 40, 100)
        rows[0].update(coast_km=0.3, total_drop_pct=12)
        rk.rank_listings(rows)
        reasons = rows[0]["rank_reasons"]
        self.assertTrue(any(x.startswith("💰 cheaper than") and "Thailand" not in x and "R1" in x for x in reasons), reasons)
        self.assertIn("🌊 300 m to sea", reasons)
        self.assertIn("📉 price cut 12%", reasons)
        self.assertTrue(all(len(x) <= 80 for x in reasons))

    def test_flat_placeholder_ratings_ignored(self):
        # Source ratings (Cyprus flat 50, Georgia negative) must not affect rank.
        rows = market("Cyprus", 30, 100)
        alt = copy.deepcopy(rows)
        for r, s in zip(alt, range(30)):
            r["r"] = -s
        rk.rank_listings(rows); rk.rank_listings(alt)
        self.assertEqual([r["rank_score"] for r in rows], [r["rank_score"] for r in alt])

    def test_write_ranked_slim_feed(self):
        rows = market("Thailand", 600, 100)
        for r in rows:
            r["coast_km"] = 0.2
        # A parity-priced confirmed view: a Top Pick that keeps its benchmark.
        parity = rows[300]
        parity.update(v="sea_view", view_verified=True)
        baseline = len(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode())
        for r in rows:
            r["rank_reasons"] = ["stale"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            rk.write_ranked(rows, path)
            full = json.loads(path.read_text())
            # Budget for score and tier plus occasional UTF-8 explanations. The
            # all-market benchmark has its own budget: below-market or flagged
            # rows only, each compact.
            bench = [len(json.dumps(r["bench"], separators=(",", ":"))) + 9 for r in full if "bench" in r]
            # Thai plots now publish their basis even without a view or seller signal.
            comps = [len(json.dumps(r["comp"], separators=(",", ":"))) + 8 for r in full if "comp" in r]
            self.assertTrue(comps and max(comps) <= 220)
            tenure_bytes = sum(len(json.dumps(r["tenure_class"])) + len(',"tenure_class":') for r in full)
            class_bytes = sum(len(json.dumps(r["land_class"])) + len(',"land_class":') for r in full)
            self.assertLessEqual(path.stat().st_size - baseline - sum(bench) - sum(comps) - tenure_bytes - class_bytes,
                                 42 * len(rows))
            self.assertTrue(all(size <= 120 for size in bench))
            self.assertTrue(all(r["bench"].get("flag") or r["bench"]["disc"] >= rk.BENCH_PUBLISH_DISC
                                or r["rank_tier"] == "top" for r in full if "bench" in r))
            kept = by_u(full)[parity["u"]]
            self.assertEqual(kept["rank_tier"], "top")
            self.assertLess(abs(kept["bench"]["disc"]), rk.BENCH_PUBLISH_DISC)
            slim = json.loads((Path(tmp) / "top_picks.json").read_text())
            # The preview keeps every benchmark: hold its total to the same per-row cap.
            preview = [len(json.dumps(r["bench"], separators=(",", ":"))) + 9 for r in slim["rows"] if "bench" in r]
            self.assertTrue(preview)
            self.assertLessEqual(sum(preview), 120 * len(slim["rows"]))
            self.assertEqual(by_u(slim["rows"])[parity["u"]]["bench"], kept["bench"])
            rk.write_ranked(copy.deepcopy(full), path)
            self.assertEqual(json.loads(path.read_text()), full)
        self.assertEqual(len(full), 600)
        self.assertEqual(slim["counts"], {"Thailand": 600})
        self.assertEqual({r["rank_tier"] for r in full}, {"top", "strong", "standard", "weak"})
        self.assertEqual(sum(r["rank_tier"] == "top" for r in full), rk.COUNTRY_FLOOR)
        for r in full:
            self.assertIsInstance(r["rank_score"], int)
            self.assertEqual("rank_reasons" in r, r["rank_tier"] == "top")
        self.assertEqual(set(by_u(slim["rows"])), {r["u"] for r in full if r["rank_tier"] in ("top", "strong")})
        self.assertTrue(all(r["rank_reasons"] and r["rank_reasons"] != ["stale"] for r in slim["rows"]))
        self.assertTrue(all(len(r.get("imgs", [])) <= 1 for r in slim["rows"]))

    def test_malformed_optional_signals(self):
        rows = [plot(0, price_drops=[None], rb=42), plot(1, price_drops={}), plot(2)]
        for r in rows:
            r.update(upm=100, usd=400000)
        rk.rank_listings(rows)
        self.assertEqual(len({r["rank_score"] for r in rows}), 1)
        self.assertEqual(rk.motivation({"price_drops": [{"pct": 15}]})[0], 1)

    def test_ranking_failure_removes_partial_and_previous_ranks(self):
        original = [plot(0, r=42), plot(1, r=50)]
        rows = copy.deepcopy(original)
        rows[-1].update(rank_score=99, rank_tier="top", rank_reasons=["stale"])

        def fail_after_first_row(batch):
            rk.score(batch[0], {})
            raise ValueError("bad signal")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            preview = path.with_name("top_picks.json")
            preview.write_text(json.dumps({"rows": rows}))
            with patch.object(rk, "rank_listings", fail_after_first_row), self.assertLogs(level="ERROR"):
                rk.write_ranked(rows, path)
            self.assertEqual(json.loads(path.read_text()), original)
            self.assertEqual(json.loads(preview.read_text())["rows"], [])

    def test_write_error_preserves_existing_feeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            preview = path.with_name("top_picks.json")
            path.write_text("[]")
            preview.write_text("{}")
            with patch.object(json, "dump", side_effect=[None, OSError("disk full")]):
                with self.assertRaises(OSError):
                    rk.write_ranked([plot(0)], path)
            self.assertEqual(path.read_text(), "[]")
            self.assertEqual(preview.read_text(), "{}")
            self.assertEqual(set(Path(tmp).iterdir()), {path, preview})

    def test_failed_preview_replace_leaves_no_old_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            preview = path.with_name("top_picks.json")
            path.write_text("[]")
            preview.write_text(json.dumps({"counts": {"Japan": 1}, "rows": [plot(0, cf="Japan", rank_tier="top")]}))
            replace, calls = Path.replace, []

            def fail_second(self, target):
                calls.append(target)
                if len(calls) == 2:
                    raise OSError("interrupted")
                return replace(self, target)

            rows = market("Thailand", 40, 100)
            with patch.object(Path, "replace", fail_second), self.assertRaises(OSError):
                rk.write_ranked(rows, path)
            self.assertEqual(len(json.loads(path.read_text())), 40)
            self.assertFalse(preview.exists())


class DeadLinkTest(unittest.TestCase):
    def test_prune_drops_preview_with_pruned_top_pick(self):
        rows = market("Thailand", 600, 100)
        for r in rows:
            r["u"] = r["u"].replace("example.test", "suumo.jp")
            r["coast_km"] = 0.2
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            preview = path.with_name("top_picks.json")
            rk.write_ranked(rows, path)
            picks = [r["u"] for r in json.loads(preview.read_text())["rows"] if r["rank_tier"] == "top"]
            self.assertTrue(picks)
            gone = picks[0]
            status = lambda url, cfg: "dead" if url == gone else "alive"
            with patch.multiple(deadlink_check, PATH=str(path), CACHE=str(Path(tmp) / "cache.json"), status=status), \
                 patch.object(deadlink_check.time, "sleep"):
                deadlink_check.main()
            self.assertNotIn(gone, {r["u"] for r in json.loads(path.read_text())})
            self.assertFalse(preview.exists())

    def test_sweep_drops_preview_before_checker_runs(self):
        sweep = (Path(__file__).parent / "deadlink_sweep.sh").read_text()
        self.assertLess(sweep.index("rm -f docs/top_picks.json"), sweep.index("scripts/deadlink_check.py"))


class SourceRatingTest(unittest.TestCase):
    """The source rating sort and cell use the feed's value, not the weighted r."""
    HTML = (Path(__file__).parent.parent / "docs" / "index.html").read_text(encoding="utf-8")

    def test_score_cell_shows_source_value(self):
        self.assertIn("state.sortKey==='r'?(srcRating(r)!=null?", self.HTML)
        self.assertIn("★${srcRating(r)}", self.HTML)
        self.assertIn("ratingClass(state.sortKey==='r'?srcRating(r):", self.HTML)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_sort_uses_source_value(self):
        src = re.search(r"  function srcRating.*?\n  function sortRows.*?\n  }\n", self.HTML, re.S).group(0)
        # applyWeights() left r=0 on both rows; the feed rated them 50 and 27.
        js = src + """
const state={sortKey:'r', sortAsc:false}; const rankOf=r=>r.rank_score;
const rows=[{u:'us', r:0, _r_base:27}, {u:'cy', r:0, _r_base:50}, {u:'none', r:5}];
console.log(sortRows(rows).map(r=>r.u+':'+srcRating(r)).join(','));"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, "cy:50,us:27,none:5")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_map_popup_details_after_full_load_match_table(self):
        # Run the real pin, popup and table handlers with a controlled feed swap.
        src = self.HTML[self.HTML.index("  function showOnMap"):self.HTML.index("  function renderTable")]
        src += self.HTML[self.HTML.index("tbody.querySelectorAll('tr')"):
                         self.HTML.index("tbody.querySelectorAll('[data-arch]')")]
        js = """
const u='https://example.test/top', preview={u, lat:8, lon:98, view_score:90, imgs:['a']};
const full={...preview, view_deg:235, imgs:['a','b','c']};
let DATA=[preview], slim=true, highlightUrl, request;
function ensureFull(){
  return request ??= Promise.resolve().then(()=>{ DATA=[{u:'other'},full]; slim=null; return true; });
}
const details={}, pin={dataset:{pin:encodeURIComponent(u)}}, tr={dataset:{u}, classList:{add(){}}};
const tbody={querySelectorAll:s=>s==='tr'?[tr]:s==='[data-pin]'?[pin]:[]};
const document={querySelector:s=>s==='[data-popdetail]'?details:null, querySelectorAll:()=>[]};
const window={matchMedia:()=>({matches:false})}, map={invalidateSize(){}, flyTo(){}};
const L={popup:()=>({setLatLng(){return this}, setContent(){return this}, openOn(){}})};
const setTimeout=f=>f(), fmtUsd=String, opened=[];
function openDetail(r){ opened.push([r.u,r.view_deg,r.imgs.length]); }
""" + src + """
(async()=>{
  pin.onclick({stopPropagation(){}});
  await request;
  if(slim) throw Error('pin did not load the full feed');
  await details.onclick({preventDefault(){}});
  tr.onclick({target:{tagName:'TD'}});
  console.log(JSON.stringify(opened));
})();"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        popup, table = json.loads(out)
        self.assertEqual(table, ["https://example.test/top", 235, 3])
        self.assertEqual(popup, table)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_section_opened_from_preview_is_saved(self):
        # The toolbar buttons run their toggle only after ensureFull() loads the full feed.
        src = re.search(r"  \{ // remember which sections are open.*?setInterval\(dots, 1200\); \}\n", self.HTML, re.S).group(0)
        src += re.search(r"  for\(const id of \['mCountries'.*?\n  \}\n", self.HTML, re.S).group(0)
        js = """
const store={}, localStorage={getItem:k=>store[k]??null, setItem:(k,v)=>{store[k]=String(v);}};
const classes=new Set(), listeners=[], buttons={};
const document={body:{classList:{add:c=>classes.add(c), contains:c=>classes.has(c),
    toggle:c=>(classes.has(c)?(classes.delete(c),false):(classes.add(c),true))}},
  getElementById:id=>buttons[id]||(buttons[id]={setAttribute(){}, querySelector(){}, append(){}}),
  querySelector:()=>({addEventListener:(t,f)=>listeners.push(f)})};
const setInterval=()=>{}, state={}, map={invalidateSize(){}};
const ensureFull=()=>new Promise(r=>setTimeout(()=>r(true),20));
""" + src + """
buttons.mFilters.onclick({}); listeners.forEach(f=>f());
setTimeout(()=>console.log(store.open_sections), 100);"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, '["m-filters"]')


class DigestTest(unittest.TestCase):
    def ranked(self, score, tier, first_seen="2026-01-01", i=0):
        return plot(i, rank_score=score, rank_tier=tier, first_seen=first_seen)

    def test_gain_from_below_floor_is_reported(self):
        # The baseline omits the 29, which is below the storage floor.
        changes, state = digest.rank_changes([self.ranked(29, "standard")], {})
        self.assertEqual((changes, state["scores"], state["top"], len(state["low"])), ([], {}, [], 1))
        changes, _ = digest.rank_changes([self.ranked(62, "strong")], state)
        self.assertEqual([why for _, why in changes], [f"up from below {digest.RANK_FLOOR}"])

    def test_new_listing_is_not_a_gain(self):
        state = {"scores": {"0" * 16: 50}, "top": []}
        changes, _ = digest.rank_changes([self.ranked(62, "strong", "2026-02-02")], state)
        self.assertEqual(changes, [])
        changes, _ = digest.rank_changes([self.ranked(62, "top", "2026-02-02")], state)
        self.assertEqual([why for _, why in changes], ["entered Top Picks (new listing)"])

    def test_listing_absent_from_baseline_is_not_a_gain(self):
        # Seen the same calendar day as the baseline, but never scored in it.
        _, state = digest.rank_changes([self.ranked(50, "strong", "2026-02-01", i=1)], {})
        changes, _ = digest.rank_changes([self.ranked(50, "strong", "2026-02-01", i=1),
                                          self.ranked(62, "strong", "2026-02-01")], state)
        self.assertEqual(changes, [])

    def test_state_without_low_reports_no_floor_gains(self):
        changes, state = digest.rank_changes([self.ranked(62, "strong")], {"scores": {}, "top": []})
        self.assertEqual(changes, [])
        self.assertEqual(state["scores"], {digest.hashlib.blake2b(plot(0)["u"].encode(), digest_size=8).hexdigest(): 62})

    def test_tracked_scores(self):
        row = self.ranked(62, "strong")
        _, state = digest.rank_changes([dict(row, rank_score=52)], {})
        changes, state = digest.rank_changes([row], state)
        self.assertEqual([why for _, why in changes], ["+10 points"])
        changes, _ = digest.rank_changes([dict(row, rank_score=70, rank_tier="top")], state)
        self.assertEqual([why for _, why in changes], ["entered Top Picks"])


if __name__ == "__main__":
    unittest.main()
