# Nevada screening close-out

The [window report](report.json) covers the nine expansion windows, three Nevada Carson windows and three White Pine windows. It does not repeat the original Ruby deck. The three published terrain passes are the Ruby and Spooner pairs and an existing Diamond Peak control. The first two still need title, access and permit checks.

The report uses the pinned PR versions in its sources table. Window centres use the shared US inventory. They describe coverage, while card decisions use the original local fits. Carson also uses California stations, so its card fits can qualify even where the shared centroid fit is missing. Wider radii are diagnostics only. No gate, parcel or tier changes here.

* At the East Humboldt reference point the 80 km floor is 2,537 m with 104 m standard error, higher than all six unresolved card tops.
* At Santa Rosa the 100 km fit is 2,458 m with 144 m standard error. Only 4020109 + 4020110 reaches the nominal floor plus 150 m. Its margin of about 4 m is well inside that uncertainty. All five unresolved cards stay unverified, including 4014113 with a measured 145.63569963221198 m return, 4.36430036778802 m short of 150 m. Its binding gate is return. The snow floor and capacity remain unknown.
* No eligible White Pine parcel reached the lower screening bound. No further Nevada searches are proposed under the current gates.

Run `python scripts/snowrecon_nevada_closeout.py` with the pinned commits available locally. The shared discretion rule recomputes the binding gate for each published card. The decisions list includes exact measurements for qualifying shortfalls. Empty windows have no published rows.

## Sierra follow-up

[Truckee and north Elko](../snowrecon_us/truckee/README.md) adds a separate [adjoining parcel and USFS diagnostic](../snowrecon_us/truckee/evidence.json). The original Nevada deck lists the return as the first failed gate for 63 of 83 failed cards. The report preserves those counts in `published_failures`. Its separate `binding` totals use the shared discretion rule, which checks a measured return miss before other failures. No additional independent site passed in the screened Nevada ranges.
