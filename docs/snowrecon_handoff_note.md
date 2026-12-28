# Snow check before parcel lookup

**Pause lookup on eight sites.** The 1991–2020 JMA normals in MLIT G02-22 put each base cell below the current snow requirement. The historical baseline uses 1981–2010 normals (G02-12).

| Site | Municipality | G02-12 → G02-22 base depth (cm) | Live status |
|---|---|---:|---|
| HB-001 | 伊達市 | 303 → 71 | Unverified (snow hold) |
| HB-004 | 伊達市 | 252 → 101 | Unverified (snow hold) |
| HB-005 | 壮瞥町 | 247 → 126 | Unverified (snow hold) |
| HB-007 | 壮瞥町 | 236 → 119 | Unverified (snow hold) |
| HB-008 | 壮瞥町 | 241 → 118 | Unverified (snow hold) |
| HB-021 | 伊達市 | 331 → 88 | Conditional |
| HB-025 | 伊達市 | 177 → 135 | Conditional |
| HB-031 | 留寿都村 | 161 → 140 | Conditional |

The G02-22 v1 pass threshold here is 158.1 cm including the uncertainty margin. The old field has a sharp edge near HB-001, HB-004 and HB-008. Those passes look like a data artefact. The difference between editions cannot establish a local climate trend.

## Still passing snow under the conditional settings

- 小樽市 — HB-026 requires grading. HB-032, HB-033 and HB-034 require grading and treating T-bar fit as optional.
- 美瑛町 — HB-029 requires grading and the Kamikawa v2 floor.

These five sites remain conditional. Review the [decision cards](index.html#snowrecon-decisions) before proceeding. The [comparison and source checks](https://github.com/Horizon88/land-app/pull/157) support adopting G02-22, pending a policy decision.

## Separate G02-22 search

[HB-035 · 占冠村 字トマム 1827](index.html?plot=HB-035#snowrecon-decisions) is conditional on both G02-22 and the Kamikawa v2 floor. Its base has 114 cm against 108.61 cm required under v2. It fails G02-22 v1. The natural return, cat route, T-bar and parcel audit passed. At 12 riders doing six laps per day, estimated supply is only 0.46 days against 17.05 days between storms. None of the larger capacity envelopes improved that estimate.
