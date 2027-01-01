# Broadwater 05 · evidence guide

[Phone report](../../docs/snowrecon_us/report-ready/mt-43159405-163.html) · [Tables](../../docs/snowrecon_us/report-ready/mt-43159405-163.md)

All seven original layouts and three direct same-block additions were replayed from grid `0841aa5c842b6e7d0ba38fb041c1f607f8e935b53f39fd20833d04df4888e331`. These are alternatives on one site. No changes to tiers, claims, scores or discretion. A footprint touching a road may still have a substantial gap from the actual return stop.

- [Layouts](layouts.json) preserves the 1 m coverage, own R0 fit, 3 m routing analysis, travel distances, capacity and per-route checks. Rank 124 is the highest capacity among the original seven. The 05 + 32 pair has the highest capacity among the ten fresh replays. Earlier rank 124 days remain alongside the new result. The same native hash does not establish that different footprint versions have the same accessible area. The extra 33 pair fails vertical and never replaces 05.
- [Parcels](parcels.json) lists every adjoining cadastral feature for each checked lot. Contact lengths are projected in metres. Zero-length contacts do not connect. Four positive-edge neighbours of 05 match the same complete recorded identity. The fifth does not. No crossing is inferred from partial identity. Block identifiers are scoped to this survey. All source intersections fit within both 5 m limits. A successful ArcGIS IDs-only response with null IDs represents an empty selection. Errors remain errors.
- [Historical comparisons](historical.json) retains [review84](../../docs/snowrecon_us/review84/review.json) rows containing the northern pair separately. No larger layout inherits this pair’s measured road gap or clearance. The five-lot historical maximum remains outside the ten-replay comparison.
- [Source evidence](sources.json) contains both approach segments, station comparisons, map extents, road responses, the dated listing scan and Oregon retry times. The Montana state conservation data and cadastral service may share underlying records. There was no independent confirmation of recorded terms. The [earlier conservation check](../../docs/snowrecon_us/easement-labels/labels.json), [title review](../../docs/snowrecon_us/lead-title-review.json) and [county-road notes](../../docs/snowrecon_us/county-roads/cards.json) remain relevant to the pair. The road gap is measured from the projected stop centre. The line drawn after coordinate conversion differs by less than a millionth of a metre.
- [Run evidence](run.json) records the shared byte meter, disk check, MT96 and Sweet Grass replays and the hash of [Ravalli’s frozen two-lot control](../../docs/snowrecon_us/report-ready/ravalli/stop-100.json). S2 and S2-P calibration matched all 70 pinned hashes. No independent Ravalli terrain search was run.

## Reproduction

Use the SnowRecon GIS environment with the shared caches and fresh scratch at `/tmp/sra113`. Live stages depend on source availability. Requests use the same meter. The offline report command regenerates the HTML and Markdown from the committed JSON.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_mt163.py catalog meta screen check_names discovery more sources stations
python scripts/snowrecon_mt163.py grid measure stops sales access pair overlays travel maps
python scripts/snowrecon_mt163.py oregon controls
python data/s2p90/calibrate90.py > /tmp/sra113/s2
python scripts/snowrecon_mt163.py publish report
python -m pytest -q tests/test_mt163.py
node tests/mt163_browser.cjs
```

The Oregon log includes one TLS failure at row 16 with the failed batch’s log timestamp. No second request was made for any row. A repeated HTTP 504 stays pending. The four successful catalog responses reproduce the same tile as [the prior inventory](../snowrecon_us_warners96/layouts.json).
