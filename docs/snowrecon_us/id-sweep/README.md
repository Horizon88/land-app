# Idaho high ground

Open `#snowrecon-id-sweep` in Plot Swipe. The deck keeps all pass, discretion, near and unverified results plus one rejected example per routed cell. A site is a connected group of passes sharing parcel IDs. A parcel can appear in several assemblies. Counts in the report include every routed rejection.

## Coverage

The 391 centers are spaced by 0.32° latitude and 0.40° longitude. TIGER 2025 state boundaries derived from Idaho counties admit 54 centers with qualifying 60 km fits. The other in-state centers are listed in `unverified_cells`. The eight northern reference points match the planning table. At state edges we use the center test, then clip the mask to Idaho. A cell outside Idaho is skipped even if it touches Idaho.

The binary masks store USGS 3DEP 1/3 arc-second ground at least 150 m above each fitted floor, packed row-major with NumPy packbits and zlib. The report includes grid transforms, dimensions, high pixel counts and SHA-256 digests. Queries remove PAD-US 4.0 non-private fee land and TIGER 2025 tribal areas with a two-cell edge allowance. The exact parcel screen rejects tribal intersections and non-touching public intersections. Sources with a public flag exclude flagged records. Missing or exempt class codes in classified county layers are treated as ambiguous. Private status inferred by exclusion needs title verification.

The statewide layer returned records in 13 counties. Ten county layers supplement it. The inventory gives count-only results and the exact requested fields. Restricted counties show their statewide count. No restricted service was queried. A reachable service may still have unusable IDs, including blank parcel identifiers in Idaho County. Counties without a usable layer are gaps, even where another county in that cell was screened. Per-county coverage counts are eligible pixels, not parcels.

The first priority cell encountering a distinct parcel claims it. Conflicting geometries, missing IDs and invalid polygons are skipped. The report lists prior deck matches in `also_in`. Assemblies are limited to three parcels within the same group, so cross-cell opportunities may be missed. Neighbour lines use only returned shapes and can be sparse.

## Reproduce

Run `python scripts/snowrecon_id_sweep.py masks inventory fetch screen publish` and then `python scripts/snowrecon_id_sweep.py check`. The builder imports the Clearwater functions and supplies Idaho paths, geography, field rules and parcel keys. It uses local source tiles where available and streams missing 3DEP windows. Raster reads stop on missing data. If Payette is absent from the checkout, its pinned Git commit must be available locally.

Candidate centroids get a fresh 60 km fit. The shared private tracked model requires 3 days of capacity, 150 m of supported vertical, 150 m of intermediate return, road distance at most 1 km, feasible transport and no sustained slope over 35°. Only a single eligible shortfall of at most 5 m can receive discretion, with every other gate verified. Winter access, title, permits and sale availability are unknown. Public adjacency confers no access rights.

## Pass and discretion parcels

These 35 pass rows represent 33 sites. The discretionary return measured 149.79077572411757 m, exactly 0.20922427588243 m below the cutoff. Areas are computed from projected polygons. Coordinates are centroids.

Tier | County | Parcel IDs | Acres | Latitude | Longitude | Vertical above floor (m) | Return (m)
--- | --- | --- | ---: | ---: | ---: | ---: | ---:
pass | Clearwater, ID | RP41N02E100001 | 596.18 | 46.91347984002472 | -116.19517919435832 | 185.78214602631942 | 219.95055029027412
pass | Shoshone, ID | 44N07E190200 | 578.67 | 47.14431254867922 | -115.62806176320397 | 314.0687255859375 | 182.73512319603083
pass | Clearwater, ID | RP41N02E020001 | 647.11 | 46.92742598632002 | -116.17384160624542 | 375.0758471981944 | 253.8162216245039
pass | Clearwater, ID | RP40N05E120002 | 635.48 | 46.82513783626729 | -115.77470154465763 | 211.3181608669338 | 182.70274498753952
pass | Shoshone, ID | 45N04E310200 | 640.38 | 47.202974082769195 | -116.00043667671832 | 286.2583107866121 | 323.96302068864543
pass | Shoshone, ID | 43N07E100200 | 598.48 | 47.08629917535271 | -115.56608415540312 | 495.7169189453125 | 206.3972542203096
pass | Shoshone, ID | 43N07E040200 | 644.65 | 47.100506542621034 | -115.5867166746515 | 370.1190185546875 | 179.83671000247045
pass | Clearwater, ID | RP41N02E280001 | 590.33 | 46.86959877192996 | -116.2145405310682 | 187.33427004975692 | 236.919096737048
pass | Clearwater, ID | RP39N06E220001 | 624.06 | 46.70920899072456 | -115.69168294818515 | 159.05430837803033 | 160.86085702646278
pass | Shoshone, ID | 42N03E330200 | 636.20 | 46.9422924583971 | -116.09005944828255 | 219.08544254966637 | 283.48273866178897
pass | Valley, ID | RP13N05E090005 | 641.84 | 44.475369068201275 | -115.86840079902694 | 365.7904273127717 | 178.92191403919742
pass | Clearwater, ID | RP39N06E140001 | 633.93 | 46.72349357715112 | -115.67058165392282 | 185.76231619053033 | 203.66533734528116
pass | Clearwater, ID | RP41N03E270001 | 602.48 | 46.87058784300948 | -116.06977803596459 | 259.1102092504909 | 191.73662475060587
pass | Clearwater, ID | RP38N06E110001 | 644.87 | 46.65115394046573 | -115.66658546152061 | 221.53115635212976 | 162.18793608473038
pass | Shoshone, ID | 43N02E060200 | 590.46 | 47.10198134934563 | -116.25841755145665 | 229.26984619752625 | 150.1703308634203
pass | Shoshone, ID | 44N01E010200 | 596.43 | 47.18844969141316 | -116.2794014137165 | 180.60132836473713 | 190.54316285512346
pass | Clearwater, ID | RP39N06E206600 | 629.66 | 46.709535948371304 | -115.73312977247934 | 178.9108177970445 | 182.10911729193936
pass | Shoshone, ID | 44N07E340200 | 649.67 | 47.11505038935739 | -115.56549414588233 | 317.2212276522673 | 233.3414265410713
pass | Valley, ID | RP15N04E330006 | 440.00 | 44.594110460544975 | -115.97671412316397 | 308.3826268955347 | 161.3179496050343
pass | Valley, ID | RP15N04E330006 + RP15N04E331805 | 479.99 | 44.59416373869237 | -115.97617753186346 | 324.3269628330347 | 161.3179496050343
pass | Shoshone, ID | 42N03E350200 | 667.29 | 46.942142892607 | -116.04767967865804 | 204.30809879966637 | 197.07290400716124
pass | Clearwater, ID | RP40N05E130001 | 639.67 | 46.81072741663747 | -115.77470951766712 | 219.0795134059963 | 210.9585211456099
pass | Shoshone, ID | 44N07E200200 | 398.55 | 47.14158624025579 | -115.60791999222447 | 299.7286376953125 | 202.67730441319782
pass | Clearwater, ID | RP40N06E180002 | 584.51 | 46.81111135131504 | -115.75442175367665 | 328.8339079372463 | 173.30386187205863
pass | Shoshone, ID | 44N01E130200 | 651.81 | 47.159842718941846 | -116.27920133186757 | 192.96702836976806 | 213.71295250700882
pass | Valley, ID | RP15N04E170605 | 479.69 | 44.63639184093895 | -116.0007266543326 | 192.2789892002222 | 195.9590170371921
pass | Shoshone, ID | 45N03E210200 | 442.79 | 47.231106930468194 | -116.08239620342748 | 171.48206566942463 | 204.73961166487152
pass | Valley, ID | RP15N04E180004 + RP15N04E180605 | 319.63 | 44.636415475241634 | -116.01338277659082 | 201.7978025500729 | 200.66603825142147
pass | Valley, ID | RP15N04E200605 | 358.72 | 44.62373751092001 | -115.99731671161217 | 172.5260595127222 | 151.68110132531933
pass | Valley, ID | RP15N04E180605 | 159.81 | 44.636424112963965 | -116.01591411667225 | 179.6686521594479 | 164.84948390392333
pass | Shoshone, ID | 43N07E020200 | 648.18 | 47.10034690422123 | -115.54430238706844 | 578.0727901522673 | 249.02034739946635
pass | Valley, ID | RP14N05E170005 | 639.97 | 44.54943667669095 | -115.87700192737636 | 416.47963841604474 | 159.632178021526
pass | Shoshone, ID | 44N07E200800 | 242.45 | 47.14880911071796 | -115.60788744745862 | 256.477294921875 | 204.05422934812395
pass | Valley, ID | RP15N04E280006 | 440.33 | 44.60923454281472 | -115.97858147497732 | 189.9439061924097 | 165.07891237906756
pass | Shoshone, ID | 43N07E030200 | 645.75 | 47.100432234633956 | -115.5655126889712 | 357.6902217928923 | 209.03315169097482
discretion | Clearwater, ID | RP39N06E230001 | 617.74 | 46.70922687793712 | -115.67065810193496 | 187.57261892490533 | 149.79077572411757
