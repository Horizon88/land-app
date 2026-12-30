# Benewah lidar and title review

[Benewah in Plot Swipe](../docs/index.html?plot=FSE-291-ID-49468D04D3066FF9#snowrecon-fs-edge) · [Route evidence](snowrecon_us_benewah_lidar.json) · [Lot evidence](snowrecon_us_benewah_title.json)

## Benewah

RP46N01E044800 remains discretion only. The 1 m COG replay gives 285.84621307759176 m above the R0 floor of 1319.7895291099082 m. The 15–25° return measures 149.01953125 m, exactly 0.98046875 m below 150 m. This is the only missed gate. The road cell is reachable on the private grid. Legal access, winter maintenance, title, availability and mineral ownership remain unknown.

The original adjoining-lot study examined 7 neighbours, 5 matching, and 421 layouts. Its five-lot comparison returns 149.0194091796875 m. See the existing [Idaho follow-up](snowrecon_us_id_counties_follow.json) for that separate footprint. This replay holds the published single lot fixed.

The shared #302 method reads 1 m project tiles on the original aligned 3 m analysis grid. The comparison rectangle reproduces the outer bounds. Its buffered crop has a different digest from the original multi-layout union. Both digests are recorded. The per-lot vertical and return reproduce exactly. The completed COG replay metered 67,829,760 bytes. An earlier diagnostic read of the same window stopped at the crop comparison before persisting a meter. The GIS query cache recorded 427,063 bytes. The disk guard is 5 GiB. Shared source tiles were retained.

## What the title evidence covers

The supplement keys each #395 site to its exact lot IDs. Each distinct lot has only title_history and subsurface. The 124 sites exclude all eight Sweet Grass rows. They cover 149 distinct lots, processed with confirmed lidar first, then fewer lots first. Existing title and mineral evidence comes from the pinned #393 and #397 revisions. The supplement fills title gaps on 13 lots and mineral gaps on seven Washington lots. It leaves original diligence, listing, access, travel, tiers and verdicts untouched.

All lots have positive-area CadNSDI survey intersections and three section searches covering BLM acquisitions, historic sales and USFS exchange project boundaries. The #393 replay reproduces 29 lots with a patent section match across its entire inventory. Fourteen of those lots are in this subset. Historic section matches and mapped mineral interests do not prove present rights. The 13 additional lots yielded 15 distinct cash-entry serial referrals. The GLO API returned HTTP 401. The referrals link to manual public searches. No reservation or grant terms were inferred. SOPA returned HTTP 403, Idaho's state portal timed out, and Washington transaction notices did not establish parcel history. Recorder links include office directory referrals for Benewah and Pierce. No deeds were obtained or requests sent.

## Replay

Run scripts/snowrecon_benewah_lidar.py and scripts/snowrecon_benewah_title.py with the repository GIS dependencies and the pinned revisions available locally. The title builder reads the reviewed upstream methods from those revisions in ignored scratch. Portal availability observations are dated 2026-12-30. Tests use the checked-in outputs and #393 extract offline.
