# US records review · 31 December 2026

**The Deschutes pair ranks 23rd when selected.** The [app replay](top5.json) at [e7261957](https://github.com/Horizon88/land-app/commit/e7261957af1217f586c0c3fa9113ff40795737a4) reproduces the five published leaders from [the earlier review](../top5-dd/README.md). For the second run the existing pair replaces the single among US list leaders before cross-list grouping. Both runs use the app's scores. No site was promoted. Select a county below for its single **unsent** packet.

| County packet | Published rank | Pair scenario | Evidence and next check |
|---|---:|---:|---|
| [Sweet Grass](sweet_grass.md) | 1 | 1 | One ranch entity. Verify the exchange, cabin exception and 1.03-acre reservation. PAD-US edge 0.07826894490309232%. |
| [Bonner](bonner.md) | 2 | 2 | One timber or resource company. Verify access and state trust records. Statewide easement map unverified. |
| [Deschutes](deschutes.md) | 3 single, 64.5 | 23 pair, 57.8 | DIAL confirms one entity for both lots. Review the high assessment and federal records below. Resort affiliation unresolved. |
| [Elko](elko.md) | 4 | 3 | Two distinct assessment records. Verify acquisition and 188.4976852104199 m² footprint on 7070007. Recorder blocked. Affiliation unresolved. |
| [Gallatin](gallatin.md) | 5 | 4 | One ranch entity. Verify the 294.13326781273156 m gap and access rights. No easement mapped in checked layers. |
| [Broadwater](broadwater.md) | Outside five | 5, 61.6 | One ranch entity. Verify grant terms and 10991.91706887633 m before published winter service. No mapped easement or resort evidence. |

Legal access, full winter service, recorded restrictions and sale status remain unverified throughout. Each packet maps seven requests to sites, parcels and earlier drafts. Road references retain the earlier county intervals and the applicable #433 and #440 annexes. The #445 Cache addendum is outside these counties. No broker contact was verified. Nothing was sent.

## Deschutes findings

[Exact pair evidence](pair.json) · [Adjoining lots and terrain](https://github.com/Horizon88/land-app/tree/e7261957af1217f586c0c3fa9113ff40795737a4/data/snowrecon_us_or3_pair) · [Independent resort review](https://github.com/Horizon88/land-app/tree/66e642d8d841c5f233917188dc9584270aab8a86/docs/snowrecon_us/rule10-us34)

- The upper lot misses capacity by 0.0686039786242305 days. The pair yields 9.229808698154741 days, 397.1921666984888 m above floor and 261.4051513671875 m return. Both routes avoid the steep cells. Higher slopes within 100 m of the return warrant avalanche review. Keep the 35.713655879404946 m² public boundary strip because its maximum depth is 0.045970886333955296 m.
- On 1710000000101 the federal maps show one acquisition, 44 historical sales intersections, zero forest exchange intersections and 0.00018054010915265138% mineral coverage. GLO evidence is section-only. The $1,260,988 assessment warrants review despite no mapped building. Only the exact 1710000000103 title record carries forward.
- NCED and PAD-US each show 0%. No verified statewide layer. The clerk index stops at a disclaimer. The 30 December snapshots show no listing within 250 m. Neither result establishes unrestricted use or availability.
- Road gap 0 m. All 24 crossings on the 12163.860670045195 m approach need review. Pending retry at gis.blm.gov and www.deschutes.org. TripCheck supplied no segment-specific maintenance proof.
- Straight-line km to airstrip, public airport, airline airport, major airport, town, 50k+ and 100k+ centres are **17 / 22.5 / 32.9 / 186.3 / 16.6 / 16.6 / 16.6**. Broadwater has **12.7 / 18.2 / 68.1 / 512.9 / 21.1 / 84.1 / 211.9**. [Original distances and source gaps](../top5-dd/README.md) remain attached to the original layouts.

## Reproduce

Run from the repository root with the pinned Git objects and shared source cache. The last command rebuilds evidence using live parcel and map services. Use an empty scratch directory.

```sh
node scripts/snowrecon_top5_rank.cjs --pair --check
python -m pytest -q tests/test_top5_pair.py tests/test_top5_dd.py
node tests/top5_dd_browser.cjs
python scripts/snowrecon_top5_pair.py "$(mktemp -d)"
```

Disk guard 5 GiB, 6.5 GiB free at start, about 5.1 GiB after measurement. Query meter 35,479,784 bytes. Scratch peaked at approximately 34 MiB. Shared tiles retained.
