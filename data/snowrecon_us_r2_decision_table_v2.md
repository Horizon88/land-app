# What holds on lidar?

**R2 adds 32 potential sites on 10 m terrain. Of the 19 checked on lidar, zero held. The other 13 are unchecked.** All five R2 sites that held in the wider sample share parcels with published R0 passes. The two R2 discretion sites have no lidar verdict.

**R0 confirms 11 of 55 measurable pass representatives.** Another 10 sampled passes lacked usable lidar. The original inventory contains 104 R0 pass sites. Audits checked representative layouts, and #304 combined some groups linked by discretion parcels. The checked sample cannot establish an overall confirmation rate.

| State | R0 pass sites, 10 m | R0 confirmed / measured | R2 shadow sites, 10 m | R2 held / checked | R2 unchecked | R2 discretion, 10 m |
|---|---:|---:|---:|---:|---:|---:|
| MT | 26 | 11 / 24 | 12 | 5 / 12 | 0 | 1 |
| ID | 60 | 0 / 26 | 13 | 0 / 9 | 4 | 0 |
| WA | 13 | 0 / 4 | 11 | 0 / 4 | 7 | 1 |
| OR | 1 | Pending | 1 | Pending | 1 | 0 |
| NV | 3 | Pending | 1 | Pending | 1 | 0 |
| WY | 1 | 0 / 1 | 0 | — | 0 | 0 |

[Decision table and source commits](snowrecon_us_r2_decision_table_v2.json) · [Plot Swipe](../docs/index.html#snowrecon-r2-shadow)

## Reading the numbers

- **Sites.** #278 groups shared parcels transitively. The table uses one dossier per R2 site and fills Nevada from #286. One Idaho dossier superseded by R0 stays in the historical #291 comparison. It is excluded from additions and stays hidden in Plot Swipe. Counts of additions exclude any shared parcel with a published R0 pass.
- **Lidar.** #291 compared the 25 selected shadow sites. The 20 failures all missed the intermediate return, and one also missed capacity. #302 and #304 supply the R0 pass checks. Their separate discretion and R2 comparisons are excluded from the R0 denominator. The route method also changed, so these differences cannot be attributed solely to resolution.
- **Snow floors.** The #288 manual station additions changed no audited shadow fit. Neither of #296’s two Wyoming replays changed its outcome. The raised-floor inventory and #297’s five lowered sweep cells had no prior routed rows to compare. No new Wyoming sites came from either rescreen.
- **Controls.** The original 17 operating areas had 12, 11 and 15 clears under R0, R1 and R2 respectively. The remaining cases were unverified. No negative controls were available to estimate false positives.
- **Scope.** This is a diagnostic comparison. R0 decisions, thresholds and all card geometry remain unchanged. The five shadow shards add only the lidar verdict and its supporting measurements.

Run `python scripts/snowrecon_r2_table_v2.py` with the cited Git objects available locally. The builder reads only committed JSON. Optional audits without a local commit yield pending results. A source key in each row resolves to its file and full commit in `sources`. No elevation tiles, parcel services or weather services are needed.
