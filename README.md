# Land App

A personal land and home hunting app for special places: ski-in/ski-out, sea and lake
frontage, real views. It pulls listings from 20+ countries, throws out the ordinary and
the legally broken, and surfaces the few worth a look.

**Open it:** https://raw.githack.com/Horizon88/land-app/main/docs/index.html

In Plot Swipe, expand [Getting there](docs/snowrecon_access.md) for straight-line distances to airports and towns. Major airports are FAA large and medium hubs in the US and Japan’s 28 designated 拠点空港, including New Chitose.

GitHub Pages (`https://horizon88.github.io/land-app/`) is not enabled for this repo.
Plot Swipe on the SnowRecon deck: add `#snowrecon` to that URL. Japan is the
default tab; Montana, Elsewhere, and Clearable are tabs on that screen, and
the last tab is remembered. `#snowrecon-us` opens Montana. `#snowrecon-clear`
opens the 11-card Clearable deck. `#snowrecon-north44` and
`#snowrecon-multiparcel` open the newer Hokkaido decks. SnowRecon cards open
on a live Leaflet map with zoom, satellite, topo and slope. Cards use listing
markers until the separately reviewed parcel outlines are deployed. Slides
keeps the photo carousel. Click **Add comment pin** to drop a numbered note
on the map; per-plot notes save in this browser. A commit-pinned
`https://rawcdn.githack.com/Horizon88/land-app/<sha>/docs/index.html#snowrecon`
skips the CDN cache. Add `?plot=RN-17` to jump to one card.

It's a single static page (`docs/index.html`): no build step, no server. Everything it
shows comes from JSON files in `docs/`, refreshed by the Python scripts in `scripts/`.

## Using it

| | |
|---|---|
| **✨ Gems** (opens here) | A top-300 feed across every country. A listing only qualifies if it is strong on at least two of: value (price vs similar listings nearby), setting (water, ski lift, view, station), motivated seller, real size. Each row says why. |
| **🎯 Hunts** | One-click definitions of special: 🌅 Best views, 🎿 Japan ski homes / ski land, 🌊 Japan by the sea, ♨️ Onsen, 🗼 Tokyo value flats, ⛷ Austria ski-in/out, 🏞 Austria lakeside, 🏛 Vienna below-district. Deal-killers are hidden. |
| **🃏 Triage** | The top 20 untriaged listings of whatever you're viewing, one at a time: **K** keep (★ shortlist), **S** skip (archive), **M** maybe (👁 watchlist). Gems and hunts learn from it. |
| **Region tabs** | 🏠 Massachusetts, 🗼 Tokyo, 🏛 Vienna: land and homes for one area in one view. |
| **🚫 Hide countries** | Remove whole countries everywhere. Defaults for every device live in `docs/prefs.json`. |
| **🌍 Country ranking** (`countries.html`) | Countries plotted by price per acre (comparable ¼–50 ac plots), quality of life (UN HDI) + weather for the months you pick (10 yrs of daily data where your listings are), bubble size = low tax for a foreign buyer. Bubble or rotatable 3D view, plus a ranked table. Rebuild with `python3 scripts/country_stats.py`. |
| **Detail panel** | Photos, ⛔ deal-killers, ⚠ warnings, ✓ perks, zoning / tenure / road facts, sea & lake distance, Claude's photo review, bid guidance, offers, packages. |
| **Archive / star** | Saved per browser, synced via ☁ Sync, and made permanent in `docs/archived.json` (use **📋 Copy archive list**). |

## Coverage

37.6k listings in the app (the ordinary rest is archived in `data/raw/`):

| Country | In app | Main sources |
|---|---:|---|
| Japan | 11,775 | SUUMO: land + used houses (all 47 prefectures, sea / ski only), Tokyo apartments, abandoned ski resorts |
| Canada | 5,097 | REW, LandQuest, mountain/ski sweeps |
| USA | 3,874 | Redfin (South Coast MA land + homes), LandSearch |
| Austria | 3,245 | willhaben: lake / ski land + chalets, Vienna apartments; JamesEdition alpine |
| Portugal, Malaysia, Thailand, Chile, Poland, Romania, Brazil, Indonesia, NZ, Argentina, Turkey, Switzerland, Fiji, Georgia, New Caledonia, Vanuatu, Grenada, Australia | 13.6k | imovirtual, mudah.my, FazWaz / DotProperty / PropertyHub / thailand-property, Portal Inmobiliario, OLX, chavesnamao, realtor.com/international … |

## How listings get filtered

1. **Scrape** list pages per source (`scripts/*_scrape.py`), then **merge** into the per-country shards in `docs/shards/` (`*_merge.py`, through `scripts/shards.py`; tests: `python scripts/check_shards.py`).
2. **Geo enrichment** (`scripts/geo_enrich.py`): real distance to the sea (Japan) and to lakes (Austria), from Natural Earth plus hand-drawn lake axes.
3. **Quality gate** (`scripts/quality_gate.py`): Japan and Austria listings stay only if they're near the sea, a ski lift or a lake (or are Tokyo / Vienna apartments). Everything else goes to `data/raw/*.json.gz`.
4. **Detail checks** (`scripts/detail_enrich.py`): for the candidates that pass, the listing's own page is read for deal-killers (leasehold, unbuildable zone, farmland, can't-rebuild, no road, Grünland, Baurecht), warnings and perks (onsen rights, sea / Fuji / lake views, ski-in), plus photos. Cached in `data/detail_cache.json`.
5. **Clean** (`scripts/clean_listings.py`): sanity checks, value flags, stable plot codes (e.g. `TH-HV81KH`), local units (rai, ฿/rai). When the optional `data/owner_picks.json` is present, the cleaner restores missing listings by URL through their `restore_until` date. Listings flagged with both `owner_pick` and `poa` can keep a null price. Run `python scripts/check_owner_picks.py` to test this offline.
6. **View score** (`scripts/viewshed.py`): from free terrain elevation (AWS Terrain Tiles), cast 72 rays 7 km out from each candidate and measure how much open sea or lake is actually visible, plus how near it is, how far the plot rises above its surroundings (prominence), its elevation and how much of the horizon opens onto ground ≥100 m below (mountain panorama). Flat bare-earth pixels nearer than the coastline are land, not sea, and flat lots more than 0.3 km from the coast cap at 35. Flat means the ground within 1 km varies by less than 30 m (local relief), so an even hillside, whose prominence reads ~0, keeps its view. `--rescore` recomputes scores offline from stored fields; `scripts/check_viewshed.py` tests it. That combines with view words in the listing and photo reviews into a 0–100 `view_score`. View leads the Gems ranking, and an outstanding view (≥80) qualifies on its own. **🌅 Best views** hunt; sort by view.
7. **Photo review**: Claude looks at finalists' photos and writes verdicts into `docs/reviews.json` (👍 lifts a listing in Gems, 👎 removes it).

8. **Rank** (`scripts/rank_listings.py`, run at the end of `clean_listings.py` and again after `snapshot_history.py`): one 0–100 `rank_score` that is comparable across countries, a `rank_tier` and up to four `rank_reasons`. See [Ranking](#ranking).

Approximate locations are flagged: listings pinned to a town centre (common on willhaben)
can't claim ski-in/out or lakeside from distance alone.

## Ranking

Each source scores on its own scale (`r`: USA median ~31, Thailand ~53, Cyprus a flat 50), so `r` can't be sorted across countries. `scripts/rank_listings.py` adds a market-relative rank to every row:

- **Value (40)**: share of similar listings that cost more per m² plus the discount to the median of other asking prices. Local estimates need five other listings. Wider rank-only cohorts need eight rows and may use bedroom count when a feed lacks floor area. Anything under 20% of the median is flagged `⚠ suspiciously cheap` and can't be a pick.
- **Scale (15)**, **setting (25)**: the best of sea / lift / lake distance, view score, view words, station walk. **Motivation (15)**: the strongest of price cut, days listed, distress. **Quality (5)**.
- **Penalties**: no price, no pin, no area, estimated area, approximate pin, no photos, foreign ownership restricted, listing warnings, deal-killers.
- **Tiers**: `strong` = strong on 2+ dimensions, no deal-killer, score ≥ 60. `top` = the best gated rows per country (0.5% of the market, at least 10, at most 25 per region, duplicates dropped), so every market contributes. Verified open views get first priority within these limits and can qualify independently of score. Within each group, qualifying view listings with photos lead when priced at or below the local median. They can qualify at rank 40 or higher. All eligibility blocks still apply. Other rows are `standard`, or `weak` below 25 or when blocked. The raw land view preset puts confirmed open views first, then sorts by existing view score.

All weights and limits sit in `WEIGHTS` and the constants at the top of the script. `python scripts/rank_listings.py --report` prints tier counts per country without writing. The app opens on **⭐ Top Picks** (the `top` tier, interleaved by country); **All listings** loads the full feed. A cleanup run also writes `docs/top_picks.json` (every top row plus strong rows, at most 5,000, compact fields) for a fast first paint; it is committed. The app then fetches only the country shards the view needs (selected countries, narrowed by the tax tier) from `docs/shards/manifest.json`, falls back to a single `listings.json` on deployments without shards, (and to the in-browser Gems engine when rows have no rank fields). The digest leads with new or improved Top Picks and keeps a small rank snapshot in `data/digest_state.json`. Tests: `python scripts/check_rank_listings.py`.

### Finding view deals

Open **Views at or below comps** in Hunts or Plot Swipe. The hunt sorts by **Local value**. Use **Discount vs comps** to focus on price alone. The existing cheap-for-area and forced-sale filters remain separate. A view signal can come from a listing tag, a view score of 60+, or a coastal outlook with at least 90° of visible water, 20 m elevation and a view score of 40+. Only explicitly verified views get a verification label.

The ranker compares USD asking prices within country, property type and size band. It tries similar views in the area, then the region, then mixed views in the same geographic order. It separates lot-based villa and house prices from floor-area prices. The median excludes the subject. Duplicate URLs, estimated areas, official valuations, deal-breakers and restricted listings cannot contribute. National or mixed-size groups can inform rank but never produce a local discount.

**Land class and tenure** also constrain local comps, national fallbacks, benchmarks and saved offer estimates. The ranker sets `land_class` from source land type, zoning or use, then listing text. Agricultural, forest, unbuildable and mixed parcels each have their own pool. Unknown land can still support ordinary building plots. A Panama listing offering rights of possession (`tenure_class=rop`) needs other possession-rights listings in its land pool. A strong or top automatic recommendation for any of these restricted interests requires a positive local discount. Existing limits on automatic farm and unbuildable picks still apply.

**Thai land, houses and villas** use a radius search within the normalized region or island. A plot must be between ⅓ and 3 times the subject size. Homes use ½ to 2 times the size. Houses, villas, plot-only homes and living-area prices stay separate. Known agricultural, forest, mixed or unbuildable parcels stay out of the building pool. Each pin, area and ask combination contributes at most once.

- Search 3, 5 and 10 km for at least five other eligible asks. Prefer scores within 10 view points at the first supported radius. A wider view match can replace that mixed sample only with at least ten asks and at least as many as the nearer sample. Missing view scores count only in mixed samples.
- `comp` gives the selected median, estimate, `radius_km`, `n`, `view_matched` and `confidence`. With fewer than five nearby peers, `comp_thin_n` records the local count. A regional estimate needs at least five peers and carries a null radius and low confidence. Low-confidence estimates have no discount, value score, bid guidance or deal promotion. Thai plots and homes use only the radius cohort for price points. Their separate `bench` can still flag implausible prices or areas.
- Verified views can still qualify for Top Picks and Plot Swipe with few peers, a regional estimate or an approximate pin. Approximate pins do not supply or receive local price credit.
- An `at sea` warning suppresses view, setting and discount points. The listing keeps its valuation, can supply a comparable ask and stays eligible for Swipe. Missing coordinates, pins outside Thailand or off Samui, and distant district or subdistrict mismatches still block ranking. Distance checks use at least six distinct pins, a threshold of four times the median distance from the group centre and a minimum of 30 km for districts or 12 km for subdistricts. An island within its stated district can be distant from the mainland cluster.
- The offline mask adapts the 2019 Thai district boundaries from the Royal Thai Survey Department and OCHA ROAP via [geoBoundaries](https://www.geoboundaries.org/api/current/gbOpen/THA/ADM2/) under [CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/). The builder clips and combines the districts, allows about 650 m of shoreline uncertainty and simplifies the outlines. See `scripts/geo/build_th_land.py` for the pinned source and rebuild instructions.

- DotProperty keeps the asking currency and native amount in `cur` and `lp`. Foreign offers use `country_stats.FX_USD` and Thai listings use ฿36 per dollar. Missing or unsupported currency codes are skipped. Re-scrape before merging older dumps that lack currency. Search-card land areas take precedence over title estimates.
- Before splitting land by size or view, the ranker checks Thai land prices against at least five other eligible asks in the same district. Below 5% of the median per rai, it sets `price_suspect`, withholds the cheap-for-area badge and excludes the row from comps and picks. Bank and asset management company NPA lots still count as peers but are exempt from this district-wide check because large rural lots can be much cheaper per rai than town plots. The listing stays in the inventory and the flag is recalculated on each ranking pass.
- Land below 50 m² and homes below 15 m² are excluded from comparisons and picks. Premiums above 500% are too uncertain to display or sort by.
- Discounts over 50% need at least ten other local asks for promotion. With fewer peers, the ranker flags the price and area for verification and excludes the listing from Top Picks, strong listings and Swipe promotion. The 20% minimum price ratio still applies. A listing needs a photo for priority in the hunt or Swipe opening selection.
- The estimated value is the median USD/m² times the subject area. One rai is 1,600 m². A positive discount means the asking price is below that estimate. Check closed sales, title and access before relying on it.
- Local value ranges from 0 to 100. The price earns 30 points at the median, plus one per percentage point below or minus one per point above, bounded to 0–60. The strongest seller signal earns up to 40 more. Full credit requires a 10% cut in 30 days, 15% cumulative cut, 365 days listed or seller pressure of 60/100.
- Snapshot history measures the net cut from the ask in effect 30 days earlier or the first observation if newer. A watch can supply missing history when its currency and latest active price match. Watches without a currency can only supply USD history. Price rebounds reduce the net cut.

The regular clean and snapshot runs publish `comp` in the preview and keep it on Thai plots and homes, Top Picks, view listings and motivated sellers in the shards. The family deck picks it up on the next `scripts/swipe_deck.py` build. Its opening selection draws from existing Thai and Tier 1 quotas after personal picks. Saved packages outside the Thai radius model retain separate bid guidance. Restricted plots require at least five other same-segment asks within 15 km or in the same region. An apparent discount above 50% requires ten peers, and offers below one fifth of the median receive no estimate. Run `python -m unittest tests.test_comp_pricing tests.test_swipe_deck` and `node --test tests/test_shard_ui.js` for focused coverage.

#### All-market benchmark (`bench`)

Outside the Thai radius model, most rows lack a published `comp`. Each ranking pass also computes `bench` for every eligible land, house/villa and apartment row in every country. The preview (`top_picks.json`) keeps it on every row; to stay within the feed budget the full shards keep it on Top Picks and on rows at least 10% below their benchmark or flagged:

- Basis: land, houses (incl. villas) and apartments never share a cohort. Land is split into size bands (<1,000, 1,000–5,000, 5,000–20,000, 20,000–100,000, 100,000+ m²); homes use living area unbanded. Homes whose only area is the lot are skipped. Agricultural, forest, unbuildable and mixed land each have a separate benchmark pool. Mixed parcels combine building and restricted uses. The zoning label “Mixed” means mixed-use development and stays in the building pool. A forest label or a use phrase such as “forest land” counts, while forest scenery and street names do not. Thai crops and plantations alone do not establish an agricultural restriction. Look for Sor Por Kor (ส.ป.ก.) or an explicit agricultural-only title. Negations (negrađevinsko or "ne građevinsko" with any spacing or punctuation, izvan građevinske zone, not buildable, non edificabile) are read first. Words that name the place (`a`, `city`, `rg`, e.g. Šumber or Kneževi Vinogradi) or a nearby feature in the same phrase ("overlooking a vineyard", "uz maslinik", "pogled na vinograde") are ignored, unless the cue word is itself the locality ("Donji Kraj").
- Locality: the finest of district (`a`), region (`rg`), then country holding at least 8 other asks (12 for country). The same plot listed by two agencies (equal rounded USD price and area) counts once, at the mean of its log asks, so input order never matters. A row never benchmarks against itself or its duplicates.
- Median: the median of log USD/m² after removing asks outside 1.5 × the log-space IQR. Fences, spread and the typical plot size come from the peers alone, so a thin sample cannot hide its own outlier. Feeds convert asks to `usd`, so source currencies mix safely.
- Fields: `lvl`, `n`, `usd_m2`, `rai` (Thai land, USD per rai), `disc` (% below the benchmark; negative means above), `conf` (high / medium / low from level, sample size and spread; medium needs a district or a large, not-wide regional sample, and country level is always low) and `score`.
- `score` (0–100) is the negotiation-leverage deal score: discount (40, full credit at 50% below), view or shore (30, from `view_score`, the view tag or `coast_km`), seller leverage (20, the strongest of recent cut, total cut, days listed or distress) and confidence (10).
- `flag`: "verify area" when land is at least 20× the locality's median plot size at under 30% of its unit ask (for example, a 75,700 m² parcel at $61/m² among ~1,000 m² plots near $270/m²) or fails the existing area guards; "verify price" when the ask is over 80% below the benchmark, or beyond the outlier fence and at least half off. Flagged rows keep their numbers but carry no score. Unless they are personal picks they rank weak, so they never reach Top Picks, opening Swipe deals or `comp` priority. `comp.priority` is never emitted for a flagged row or known farm, forest, unbuildable or mixed land, and the app, the Plot Swipe deck and its "Views at or below comps" filter also ignore the bit and hide the valuation when a flag is present. The app shows the warning and leaves them out of the discount and value sorts.

Outside the Thai radius model, a row with `view_score` ≥ 60 (or a confirmed open view), `disc` ≥ 30, medium or high confidence, a photo, an exact pin and no flag is a view deal (`rank_listings.bench_deal`). Exceptions: discounts of 50% or more need at least 10 peers, known agricultural, forest, unbuildable or mixed land (and homes on `ag_land` parcels) never qualify, and neither does a row whose displayed local `comp` puts it under 10% below market. It earns a 10-point rank bonus and a 💎 reason, can be a Top Pick without two other strong signals, sorts after confirmed views and supported Thai deals when Top Picks are chosen, and, unless the ranker marked it weak, gets a Swipe score bonus and a slot in the opening run after personal picks. Known farm, forest, unbuildable or mixed land (and homes on `ag_land` parcels) is never an automatic Top Pick by any path. Owner and user picks are never set or moved. Run `python -m unittest tests.test_benchmark` for focused coverage.

## Refreshing

```bash
bash scripts/hourly_refresh.sh       # Thai sources: scrape, merge, score, clean; pushes only real new listings
bash scripts/deadlink_sweep.sh 2500  # re-check listing URLs, drop expired ones
# Japan / Austria
python3 scripts/suumo_japan_scrape.py land,house,apartment && python3 scripts/suumo_japan_merge.py
python3 scripts/willhaben_scrape.py && python3 scripts/willhaben_merge.py
python3 scripts/geo_enrich.py apply && python3 scripts/quality_gate.py \
  && python3 scripts/detail_enrich.py && python3 scripts/clean_listings.py
```

Scrapers that hit bot-protected sites go through a small Cloudflare Worker relay
(`cloudflare-worker.js`, deployed with `wrangler.toml`).

## Repo layout

| Path | What |
|---|---|
| `docs/` | The app (`index.html`) and its data: `shards/` (per-country listings + `manifest.json`), `top_picks.json`, `archived.json`, `reviews.json`, `prefs.json`, `saved_plots.json`, plans |
| `scripts/` | Scrapers, merges, enrichment, gate, cleaner, refresh jobs; `scripts/geo/` coastline + lake point sets |
| `data/` | Raw archives, detail-page cache, history |
| `browser_ext/` | Chrome extension to capture listings from Facebook groups, BAM and Thailand's DOL map |
| `.github/workflows/` | Scheduled refresh workflows |
| `cloudflare-worker.js` | The scraping relay |

`docs/AI_HANDOFF.md` is the briefing for another AI picking this up (data model,
scoring, legal rules, open threads). `HANDOVER.md` holds older notes.

Moved here from `Horizon88/hello`, which keeps the full earlier history.

### SnowRecon research map

Open [Research map](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#snowrecon-research-map) from Plot Swipe or use `docs/index.html?plot=<ID>#snowrecon-research-map`. Select a plot, then **Research**, or Shift-click a dot or outline. On phones, expand **Filters & research**. Zoom in for plot outlines and steepness (zoom 10), and parcel context where available (zoom 13). RB-001 uses its published terrain marker. Repeated IDs with distinct footprint centroids retain separate card links. The near-miss filter includes discretion and near rows. Pass only includes explicit pass rows. Review groups the rest. Original tiers are shown on selection and no vote or gate is changed. A dash means the measurement is absent. Travel uses the existing Getting there table. For newer sites without a record, the map labels the straight-line distance to the closest scheduled airport in that limited table as approximate.

**Read-only room access.** Research selections and short notes are saved under `snowrecon_research_v1` on this device. Connected rooms have separate local caches keyed by database URL and room. Private device selections are never seeded into another room. While connected, edits write one child of `rooms/<room>/picks/research` at a time, separate from Keep and Pass. A removal deletes that child. A pending edit retries on reconnect. Do not put personal information in notes.

An authorized outside reader can make this single GET using the database URL from Sync and the URL-encoded room name. Keep both private.

```sh
curl --fail --silent --show-error "${DATABASE_URL%/}/rooms/${ENCODED_ROOM}/picks/research.json"
```

The result is null for an empty list or an object keyed by deck and plot ID (periods encoded as %2E), with fields `id`, `tab`, `region`, `lat`, `lon`, `note`. Use the fields, not the key, for display. The app has no shared database URL or deployed security rules in this repository. Anonymous read access **cannot be confirmed from the checkout**. Press **Check anonymous read** in a connected research panel to make a credential-free GET with `?shallow=true` at the same path. A successful Firebase JSON response confirms anonymous read at that time. HTTP 401 or 403 means access is denied. Stop there. No rules changes or write permissions are needed to perform this check.

**Inventory refresh.** From the repo root run `python scripts/build_research_map.py /path/to/tl_2025_us_county.zip` with the cached Census TIGER 2025 US county archive, Python access-table dependencies, Playwright and Chrome. The build enumerates the real Swipe registry, including rejected plots, uses the Getting there centroid method, and writes a compact index plus content-addressed geometry files under `docs/research/`. Commit the regenerated directory with catalog changes. The map reads the index at launch and loads only shards intersecting the viewport at outline zoom. Run `node tests/research_map_browser.cjs` and `node --test tests/test_research_sync.cjs` for browser and room checks.
