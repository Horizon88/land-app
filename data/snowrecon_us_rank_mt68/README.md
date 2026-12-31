# Sweet Grass W2 and the 19 Montana and Utah ranks

[Ranking replay](ranking.json) · [Station fits and travel](sites.json) · [Cluster contacts](clusters.json) · [Operating checks](screen.json) · [Meter and disk](sources.json)

**No R0 floor qualified.** The 16 Montana sites have three to five stations. Wasatch 524 has 24 stations and r² 0.39002026540032825, below 0.4 by 0.009979734599671775. Sevier 537 and 540 have 12 and 16 stations with r² 0.05583782845451242 and 0.16879190745389439. Returns from the original cards remain terrain context. Supported vertical, capacity, steep exposure and route clearance are unknown. No lidar mosaic, alternative elevation product, tier, claim or score change.

## [504](504.json) · one recorded block

The original three share two edges of 1598.6883249467442 m and 1208.606533971756 m. The DNRC ledger includes those lots, four eligible neighbours and twelve other or unknown records. The original fit uses four stations with r² 0.9742860825703351. Of 47 connected layouts, 42 select four stations and five select five.

Two three-lot options connect the mapped road to a parcel within 5 m of national forest. Both use 40070802101010000 and improved, high-value 40070803101010000. The original third lot 40070801101010000 is 0.7044495186520979 m from the PAD-US forest and 1.1735401058247634 m from the SMA forest. The alternative 40070812101010000 is 0.6979875821826089 m and 1.1770178219805694 m away respectively. These are distances from private boundaries. High-cell elevation remains unknown.

Edmund liked 40111708101010000 + 40111705101010000 + 40111707101010000 for the combination of steep upper land, gentler return and road reach. Rank 504 has the spatial connection. Its upper and return slopes remain unverified. This comparison has no scoring effect.

## [508](508.json) · two recorded blocks

The three original lots have five stations with r² 0.9242965922972397. The first pair shares 1963.1152470465167 m. Improved, high-value 40070713202040000 shares 1557.2520202851615 m with the second lot but belongs to a different block. The closest candidate to forest is 40070819201010000 at 798.4855881128358 m from the SMA boundary. There is no qualifying forest corner.

The ledger has 17 keyed records and two separate DNRC features with a nonunique placeholder. Keep their real object IDs and exact contacts without assigning them parcel identities. Corner-only 40070723404040000 cannot join by a point. Of 113 same-block comparisons, 99 are connected after clipping and lack a floor. Ten remain disconnected. Four include 40070714104010000, with a PAD-US overlap 7.112392048892793 m wide and 7.089143848039627 m deep. Each record keeps its component count and gaps even when the boundary hold takes precedence.

## Evidence limits

Each W2 fit uses the centroid of its own union. Check both original published geometry and current DNRC lots. Form groups from shared edges or qualifying overlap. Clip public surfaces, test connectivity again and compute the fit and travel per private union. Road distance uses mapped TIGER roads. A zero gap does not prove winter or legal access. The three Northwest prefixes cover 116 ranked lots, 2781 pair checks and 25 same-block combinations involving current lots. None has a floor.

For the 19 W2 comparison lots, compare cadastral names and mailing tuples only in memory against mapped operating references and the three Yellowstone Club controls. Check the selected 218 Montana IRS records, OpenSkiMap, DNRC CertificateOfSurvey and Subdivision. No direct match or populated survey or subdivision field. The flags report improvement indicators and assessed value per acre at least three times the median of keyed records in each ring.

Wasatch's nearest operating feature is 10202.86787054544 m away. The state file reports $4,440,000 market value, no named subdivision and blank building fields. The county service timed out. No full tuple was available for an IRS comparison. Mapped distance alone cannot clear a site. Official affiliations, title restrictions, easements, winter access and sale status remain unknown. No promotion or registry request.

## Replay

With cached station, travel, road and reference inputs, pinned Git objects and empty ignored scratch, run

```sh
mkdir -p .west/r68
node scripts/rank_mt68.cjs > .west/r68/ranks
python scripts/snowrecon_rank_mt68.py floors collect land forest cad survey wasatch rule10 clusters audit publish
node scripts/rank_mt68.cjs --verify
python -m pytest -q tests/test_rank_mt{68,67,65,63,61,59}.py tests/test_snowrecon_sweetgrass.py tests/test_rule10_us34.py tests/test_exposure.py tests/test_ut_blocks_finish.py
node tests/rank_mt59_madison.cjs
node --test tests/test_snowrecon_land_status.js tests/test_rule10_us34.js
node tests/rank_mt68_browser.cjs
```
