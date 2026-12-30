# Conservation easement checks · 30 December 2026

[Meagher on Plot Swipe](../../index.html?plot=FSE-40-MT-9E932E6F128AC778#snowrecon-fs-edge) · [Park on Plot Swipe](../../index.html?plot=FSE-6-MT-13EA6937E34E8E9D#snowrecon-fs-edge) · [Comparison inputs](inputs.json) · [Checked layers and parcel keys](labels.json) · [Source and disk log](audit.json)

The 165 records cover all 132 sites from #411, its ten separately identified alternatives, 14 additional sale/title inventory sites, five distinct forest-edge alternatives and four further neighbour layouts. Shared parcel sets can appear on several parent cards. The 156 card IDs retain their existing decisions and pins. An `@corner` or `layout-` key identifies comparison evidence only. Neither creates a new plot.

## How to read the label

Measure the area of the parcel union covered by each layer in EPSG:5070. Dissolve overlapping features **within** a layer. Choose the largest single percentage, without adding coverage between layers. The previous forest-edge ledger's combined coverage answers a different question. It is never used to classify a layout here.

Zero mapped coverage gives `none_mapped`. Positive coverage below 5% gives `edge`, 5% to below 50% gives `partial`, 50% to below 95% gives `majority`, and 95% or more gives `near_total`. A missing statewide check overrides the label with `not_verifiable`. This applies to 14 Idaho, five Nevada, four Washington and six Oregon footprints checked against NCED and PAD-US only. Zero on those two sources cannot clear a site. There are 72 none mapped, 39 edge, four partial, seven majority and 14 near-total records.

The 21 majority or near-total records add `easement_terms` to the comparison input. No open item is cleared. Holder classes are limited to agency or organization categories and unknown. No instrument terms are verified. Obtain the recorded restrictions, amendments and legal description before relying on a footprint for building, subdivision or lifts. Keep legal access, winter service and sale status separate. Existing resort exclusions and all tiers remain in force.

## Search results

All six graphs include same-record adjoining lots and connected subsets of one to five lots. Meagher and Park each have one shared search across the parent and the #431 alternative. The alternative is a subset of the same graph. Each file below lists every tested set, its individual layers and its outcome. Summit received a label only.

| Site | Parent max (%) | Sets | Minimum max (%) | Below 5% |
|---|---:|---:|---:|---:|
| [Meagher 9E93](FSE-40-MT-9E932E6F128AC778.json) | 99.99974959117206 | 22 | 99.99939682770751 | 0 |
| [Park 13EA](FSE-6-MT-13EA6937E34E8E9D.json) | 61.636319592318756 | 333 | 0 | 64 |
| [Park BC68](ASM-MT-BC680900DA48F490.json) | 99.99673810875754 | 24 | 99.97995349751584 | 0 |
| [Park E35F](FSE-13-MT-E35FD609B5C6C5D3.json) | 99.99060782010824 | 127 | 0.1913230697529459 | 3 |
| [Gallatin E0EB](FSE-12-MT-E0EBF246D0D6F66C.json) | 100 | 31 | 99.98713765034937 | 0 |
| [Madison 5C0A](FSE-19-MT-5C0A3CA49977601A.json) | 100 | 259 | 99.98655641712142 | 0 |

No qualifying layout among 796 sets. The Meagher alternative is at 99.99964410192291% and the Park three-lot alternative at 53.811390138348926%. All 67 sets below 5% failed a terrain or access gate on 1 m lidar. Park lot 49025930401010000 had the strongest return at 155.029541015625 m, with zero sustained steep hits on both routes. Its road gap of 1016.2801255180741 m exceeds 1000 m, and capacity of 1.5073623369732887 days falls below three. E35F topped out at 130.7318115234375 m return. No discretion case or new lead resulted.

## Sources and reproduction

[Exact PAD-US changes](pad-changes.md) · 42 displayed maxima changed. Three zeroes became edge overlaps. The 21 terms flags are unchanged. Run the `refresh-pad` stage for a PAD-only rebuild. All six state archives must match the SHA-256 pins in the audit. Each record gives the area and unique overlap in square metres, measured in native USGS Albers coordinates equivalent to EPSG:5070.

- #428 supplies 12 original footprints, including the checks on the reconstructed Meagher parcel union and Summit. The Sweet Grass replay gives 0.05228189873746158% on the published geometry, consistent with #424’s 0.05228187751703812% at five decimal places. Its image-only NCED inspection is not an area measurement.
- Remaining card checks use the existing parcel geometry and the public endpoints in the audit. The Montana statewide layer and PAD-US 4 in #431 use gross cadastral boundaries. Only the state and NCED checks use web overlays. All PAD-US values use the pinned state files. Slight differences reflect polygon precision and source versions. The search uses the same gross cadastral layer pair throughout, plus NCED. No earlier title estimate overrides this comparison.
- #431 provides five graphs and the three qualifying-by-coverage E35F lidar replays. The same builder collected BC68 and rechecked Park 13EA, using in-memory record matching, tribal exclusions and subtraction of public strips up to 5 m deep. Wider overlaps stay outside the eligible graph with exact measurements. Park's 64 replays use the #431 USGS 1 m sources, shared 3 m analysis grid, original R0 floor and strict route checks. No coarse terrain substitutions.
- Use a full checkout with the pinned revisions in the audit, the Montana PAD-US and TIGER caches, and a fresh private directory in `SNOW_NEIGHBOUR_WORK`. Run `python scripts/snowrecon_easement_labels.py` once per stage in order, passing `prepare`, `collect`, `holders`, then `publish`. Only holder classes leave memory. The meter conservatively reserves the full 4 MiB allowance for each class request. Failed required layer requests must be retried before publication.
