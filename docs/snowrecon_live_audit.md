# Plot Swipe eligibility audit

The live inventory checks rendered order, grouped and within-land order, option coverage, score arithmetic and resort holds. Reproduce with `node scripts/research_inventory.cjs --lands --tabs`. All 78 lists are included, including empty and rejected-only lists. Each land is counted once per list by its best visible option. The last two columns are mutually exclusive. Search areas with independent holds count as blocked.

Across 3,851 option appearances there are 1,378 visible land cards. Of these 53 qualify for ranking, 846 have insufficient return evidence, four are search areas and 475 are blocked. Fourteen nonempty lists contain only blocked lands. The Japan deck previously had 60 blocked lands. Its only qualifying card is now B3-01. After regrouping eligible list leaders across lists there are 11 Japanese lands with a passing grid measurement and 31 US lands with a passing single-profile lower bound. Neither category establishes legal, winter or commercial feasibility.

| List | Options | Shown lands | Eligible | Return unresolved | Search only | Other blocks | Resort or overlap |
|---|---:|---:|---:|---:|---:|---:|---:|
| japan | 61 | 60 | 1 | 1 | 0 | 52 | 6 |
| landsale | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hokkaido-batch | 14 | 14 | 1 | 9 | 0 | 4 | 0 |
| decisions | 9 | 9 | 1 | 2 | 0 | 6 | 0 |
| bst | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| returns | 4 | 4 | 0 | 0 | 0 | 4 | 0 |
| verify-doyu | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| resort-belt | 2 | 2 | 0 | 0 | 1 | 1 | 0 |
| hokkaido-screen | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| honshu | 37 | 37 | 0 | 1 | 0 | 15 | 21 |
| montana | 125 | 117 | 0 | 88 | 0 | 29 | 0 |
| bitterroot | 117 | 13 | 0 | 2 | 0 | 11 | 0 |
| orid | 40 | 40 | 0 | 0 | 0 | 40 | 0 |
| ruby | 18 | 18 | 0 | 0 | 0 | 18 | 0 |
| wy-sweep | 9 | 1 | 0 | 1 | 0 | 0 | 0 |
| nevada | 369 | 20 | 1 | 19 | 0 | 0 | 0 |
| rich | 15 | 15 | 0 | 14 | 0 | 1 | 0 |
| truckee | 7 | 7 | 0 | 4 | 0 | 3 | 0 |
| west-us | 686 | 264 | 4 | 241 | 0 | 5 | 14 |
| elsewhere | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| clearable | 11 | 11 | 0 | 0 | 0 | 11 | 0 |
| north44 | 15 | 14 | 0 | 1 | 3 | 10 | 0 |
| multiparcel | 20 | 20 | 0 | 3 | 0 | 17 | 0 |
| rankoshi | 20 | 20 | 0 | 1 | 0 | 19 | 0 |
| snowrecon-furano | 20 | 20 | 0 | 0 | 0 | 20 | 0 |
| r2-shadow | 39 | 39 | 0 | 0 | 0 | 37 | 2 |
| base-usfs | 2 | 2 | 0 | 2 | 0 | 0 | 0 |
| nvca-assemblies | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| sierra-west | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| yubari-ring | 87 | 5 | 0 | 0 | 0 | 5 | 0 |
| sapporo-verified | 21 | 3 | 1 | 0 | 0 | 2 | 0 |
| furano-verified | 11 | 9 | 1 | 0 | 0 | 8 | 0 |
| sweetgrass | 12 | 12 | 4 | 0 | 0 | 8 | 0 |
| alaska | 512 | 19 | 0 | 12 | 0 | 7 | 0 |
| verified-fringe | 13 | 8 | 1 | 0 | 0 | 7 | 0 |
| discretion-sweep | 2 | 2 | 0 | 0 | 0 | 2 | 0 |
| furano-amx | 5 | 5 | 0 | 0 | 0 | 5 | 0 |
| backlog-106 | 2 | 2 | 1 | 0 | 0 | 1 | 0 |
| furano-followup | 7 | 5 | 0 | 0 | 0 | 5 | 0 |
| backlog-105 | 1 | 1 | 0 | 0 | 0 | 1 | 0 |
| top-picks | 18 | 18 | 4 | 2 | 0 | 12 | 0 |
| fringe | 3 | 3 | 1 | 0 | 0 | 2 | 0 |
| capacity-new-sites | 13 | 13 | 4 | 0 | 0 | 9 | 0 |
| rankoshi-resume | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| furano-roads | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ashibetsu | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| nv-sweep | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| pnw-recovery | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| or-gaps | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mtidwy-recovery | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| mt-assemblies-3 | 25 | 1 | 0 | 1 | 0 | 0 | 0 |
| mt-assemblies-2 | 455 | 4 | 0 | 0 | 0 | 1 | 3 |
| orwa-assemblies-2 | 5 | 2 | 0 | 1 | 0 | 1 | 0 |
| pnw-assemblies | 5 | 3 | 0 | 3 | 0 | 0 | 0 |
| orwa-assemblies-3 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| pnw-sweep | 35 | 17 | 0 | 15 | 0 | 2 | 0 |
| id-sweep | 52 | 38 | 0 | 32 | 0 | 6 | 0 |
| fs-edge | 51 | 41 | 1 | 23 | 0 | 17 | 0 |
| owner-blocks | 123 | 52 | 3 | 43 | 0 | 4 | 2 |
| owner-windows | 16 | 4 | 0 | 2 | 0 | 0 | 2 |
| clearwater | 45 | 23 | 2 | 13 | 0 | 5 | 3 |
| swan-bigbelt | 23 | 8 | 5 | 3 | 0 | 0 | 0 |
| bigbelt-seam | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| swmt | 31 | 12 | 0 | 12 | 0 | 0 | 0 |
| central-mt | 14 | 2 | 1 | 1 | 0 | 0 | 0 |
| garnet | 31 | 1 | 0 | 0 | 0 | 1 | 0 |
| wy-ranch | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| wyoming | 41 | 9 | 0 | 9 | 0 | 0 | 0 |
| payette | 184 | 1 | 0 | 0 | 0 | 1 | 0 |
| plateaus | 26 | 26 | 0 | 24 | 0 | 1 | 1 |
| south-cascades | 34 | 34 | 0 | 34 | 0 | 0 | 0 |
| carson | 2 | 2 | 0 | 1 | 0 | 0 | 1 |
| utah | 40 | 40 | 16 | 20 | 0 | 3 | 1 |
| central-cascades | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wa-west | 6 | 3 | 0 | 3 | 0 | 0 | 0 |
| warners-east-cascades | 72 | 68 | 0 | 68 | 0 | 0 | 0 |
| east-or | 135 | 135 | 0 | 135 | 0 | 0 | 0 |
| colorado | 20 | 0 | 0 | 0 | 0 | 0 | 0 |

## Protection forest and smaller bases

The screen compared the published footprints against whole cadastral polygons from the pinned 2026 MOJ archives. It used lots at least 95% covered by the footprint, excluded district placeholders and ignored incidental edge contacts. The A13 check uses whole lots. An overlap up to 5 m wide remains a boundary concern. A private protection forest may be adjacent natural ski-through with no clearing. Neither use authorizes clearing a base.

* PF-021 covers a single core lot, Rankoshi 字讃岐 274. Protection forest covers 95.443% of that lot.
* PF-195 covers a single core lot, Fukagawa 音江町字音江 995-1. Protection forest covers 98.079%.
* E01-04 covers Kamisunagawa 字上砂川 65-138. Its 0.208% overlap reaches 19.44 m wide. Removing it leaves no core lot.
* SR-OSA-B01 also includes 65-138. Removing it leaves a possible contiguous 46.16 ha on 65-143, 65-106 and 65-139. The separate 0.0108 ha 65-142 is excluded. The three contiguous lots show zero A13 national and protection overlap. Sorachi prefectural coverage, the smaller layout’s return, station access and cat routes remain unknown. No smaller layout enters ranking.

All four original layouts remain blocked. The former ski area is mapped abandoned. A future ski-through would require confirming private status and preserving the no-clearing condition.
