# Wyoming snow evidence

[Open Converse in Plot Swipe](../docs/index.html?plot=WY-SNOW-32773410000800#snowrecon-wyoming) · [Full station tables, controls and polylines](snowrecon_us_wy_snow_evidence.json) · [Original terrain screen](snowrecon_us_wy_terrain_first.json)

The six representative layouts cover 56 terrain-ready combinations. The original screen has no snow floor or capacity for them. None of the six GHCN-only comparisons supports assigning a floor. This analysis changes no live decision.

| County and first parcel | Layouts | Stations within 60 km | R0 n / r² | R2 n / r² | Highest floor for 150 m |
|---|---:|---:|---:|---:|---:|
| Converse 32773410000800 | 1 | 72 | 3 / .124 | 5 / .812 | 2,069.97 m |
| Natrona 32790640001300 | 28 | 65 | 3 / .124 | 5 / .812 | 2,086.86 m |
| Natrona 32790540001300 | 5 | 65 | 3 / .124 | 5 / .812 | 2,069.73 m |
| Natrona 32791230001100 | 10 | 64 | 3 / .124 | 5 / .812 | 2,235.98 m |
| Fremont 41071020300300 | 9 | 31 | 13 / .145 | 14 / .198 | 2,317.03 m |
| Fremont 42082610200500 | 3 | 31 | 14 / .144 | 15 / .159 | 2,387.67 m |

Converse and Natrona lack the required six usable stations even with COOP. Both Fremont fits fall below r² 0.4. Counts use parcel centroids, which can differ from the earlier grid centres. The GHCN-only comparison uses USS coordinates directly and does not consult a separate station registry.

## Converse 32773410000800

The 515.86-acre parcel is centred at 42.699241, −106.054585. The original 25 m terrain grid runs from 1,913.07 to 2,219.97 m. Relief is 306.90 m, the 15–25° return drops 213.33 m, the longest steep run is 50 m and the road distance is 767.17 m. About 523.63 m of perimeter lies within 10 m of public fee land. Private status is a screening proxy based on the state parcel layer and exclusion of public and tribal overlap. It establishes neither title nor access.

Subtracting 150 m from the top gives a ceiling of 2,069.969482421875 m for a hypothetical snow floor. Capacity could impose a lower limit. Two nearby COOP records have no complete winters in the recent window. USS0006G01S, 22 km away at 2,407.9 m, has 106.5 days on average and a median seasonal maximum of 115.55 cm over eight complete recent winters. Its ten latest complete winters yield 109.6 days. Both are below the target even though the station is above the parcel.

## Local controls

[Hogadon Basin](https://www.openstreetmap.org/way/664509572) spans 2,229.11–2,421.13 m. [Casper Nordic Center](https://www.openstreetmap.org/way/664507547) spans 2,344.11–2,462.96 m. Both mapped winter-sports areas are near the four Converse and Natrona sites. Neither has a qualifying fit. Hogadon's base is above the Converse parcel's summit. The Wyoming extract contained no qualifying closed way within 60 km of either Fremont site. OpenStreetMap contributors, ODbL, via Geofabrik. These polygons do not independently verify operations or natural snow reliability.

## Reading and reproducing the evidence

The JSON joins each site's inventory to 108 distinct GHCN-Daily station records by ID. The inventory includes inactive records, CoCoRaHS and WBAN. Only USS and USC contribute to the respective fits. A snow day has at least 50 cm of quality-checked SNWD. Recent means and median seasonal maxima use only fully observed July–June winters ending in 2017–2026. Zero complete seasons gives null. The shared station metric separately requires ten complete winters, reaching further back if needed, with observations in the final season. Nearby tables use 25 km and the terrain elevation range extended by 300 m at each end. The exact target is stored in the JSON.

Run `python scripts/snowrecon_wy_snow_evidence.py` with the shared Wyoming PAD-US and Geofabrik caches. The builder checks the two USGS tile hashes against the original screen, replays all six routes and records disk usage. Only the four original parcel fields are requested. Snow inputs come exclusively from NOAA. The output retains full precision, with return coordinates in longitude, latitude order.
