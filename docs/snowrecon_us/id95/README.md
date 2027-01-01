# Idaho private returns · 1 January 2027

[Phone cards](index.html) · [Sources](sources.json) · [Manual checks](manual.json) · [Counts and disk log](summary.json) · [Native pixel checks](grids.json)

**Partial coverage. No new lead.** The two complete USGS 1 m layouts both have zero supported vertical and zero days at their own snow floors. No single miss qualifies for 5 m discretion. No changes to scores, tiers, claims or the search modules.

| County and lot | Fit n / r² | Floor (m) | Relief (m) | Return (m) | Margin to 150 m |
|---|---|---:|---:|---:|---:|
| [Franklin RP03969.00](index.html#Caribou10) | 11 / 0.8792602263260115 | 2169.266482245331 | 404.091064453125 | 188.3280029296875 | +38.3280029296875 |
| [Bear Lake RP15S44E136800](index.html#Caribou34) | 14 / 0.6407465817276072 | 2177.2878301235446 | 222.9146728515625 | 20.47021484375 | −129.52978515625 |

The five associated traces share two layouts. All 1,309,137 and 167,857 required cells respectively were present. [Full gates and routes](Caribou/layouts.json) include steep share, longest steep section, overhead exposure and road gaps. Steep terrain calls for review when a cat route and descent avoid sustained slopes over 35°. Both failures follow from snow support and capacity.

## Salmon River ranges

[Original terrain traces](../recovery93/Salmon/corridors.json) from #644 retain their original private-by-exclusion labels. [Current outcomes](sites.json) come from separate parcel checks. A recorded match means all keyed intersections on that trace share a record, possibly a single lot. Only independently keyed polygons enter the [layout checks](Salmon/layouts.json).

| Source | Traces | Result |
|---|---:|---|
| Custer layer 55 | 26 | 19 recorded matches, 3 multi-owner, 4 unverified |
| Lemhi RVR covered | 10 | Ranks 1, 2, 4, 8, 11, 18, 24, 25, 27, 34 remain ownership_unverified |
| Lemhi uncovered | 4 | Ranks 6, 9, 15, 22 remain no_open_parcel_geometry |

Custer has 6,628 features with Parcel_ID and Owner fields. [Adjacency](Salmon/contacts.json) yielded 65 layouts. 59 need boundary review and five contain only part of a trace. RP13N18E100601 contains a whole trace but has only three stations, r² 0.7336512955279954. No qualifying floor. Lemhi has 192 subset features with no verified parcel key or recorded-owner field. Mailing data cannot establish common ownership. [Earlier source attempts](../recovery93/sources.json) include the restricted county service.

## Southern and eastern Idaho

| Group and union hashes | Windows | Without DEM | Distinct bottoms | S3 rejects | Below cutoff | Selected | Layouts |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Big Hole](Big-Hole/unions.json) | 191 | 52 | 100 | 93 | 0 | 7 | 12 |
| [Caribou](Caribou/unions.json) | 149 | 0 | 1372 | 259 | 1073 | 40 | 44 |
| [Albion](Albion/unions.json) | 75 | 0 | 10 | 6 | 0 | 4 | 2 |

Ten complete county extracts. Cassia returned HTTP 403 and zero statewide features, so Albion covers Twin Falls only. A window with some elevation cells can still have gaps. Each coverage file lists contributing tiles, valid cells, and exact upper-terrain rejections. No negative regional inference.

* S2 0105f964 and S2-P a8a61903. County parcels intersect IDL private land, with PAD-US fee, BLM SMA public and tribal land cut away. A downhill graph first bounds possible 10 m paths without ownership or barriers, using slightly wider grade limits. The pinned module traverses only the private intersection with the padded search area. Each selected line must be covered by its hashed polygon. The DEM and uphill halo stay intact. No snow mask or bottom-floor test.
* [Prior Idaho checks](../private91/README.md) and earlier ledgers are cited on matching layouts. The M1 queue and Benewah and Shoshone dossiers stay outside this run. In-memory comparisons use the recorded field. Blank, ambiguous and repeated keys stay unresolved. The manual list includes two ambiguous Franklin neighbor keys. Contacts include exact gaps, shared lengths and overlaps within 5 m. Positive shared edges allow same-record expansion through five lots. Singles remain available. One to three lots take priority. Each lot independently allows at most 5 m width and depth per public layer, and even those strips are removed. The whole remaining connected footprint must contain a trace before fitting its own floor. Two layouts qualified under the cap of 15.
* [Operating controls](operating.json) include Lost Trail and all six southern references. Pebble Creek is point-only. Operating polygons within 5 m or matching operators exclude before lidar. Run or lift proximity and [IRS ski or club matches](id-source.json) trigger review. No map result establishes clearance. Custer planning and plan-map pages did not establish parcel zoning. The catalog zoning hit covers Montana. Lemhi zoning remains unknown. Corporate ties, mailing matches, built-out subdivisions, improvements, assessed values, deed or swap limits, easements, legal and winter access and sale status remain unknown. Travel distances in km appear on every card and layout. A mapped road does not establish access rights.

Alaska — closed: no 1 m coverage (Kenai 0 hits, #594/#584) + AWDB location-blocked. No Alaska run.

## Replay

Use a fresh disposable SNOW_NEIGHBOUR_WORK directory, the existing SnowRecon source caches and a C compiler. Run `python scripts/snowrecon_id95.py collect plan native result` from the repository root. Sources can change. Stop below 6 GiB free. This run metered 1,754,650,919 bytes. Minimum recorded free space was 7,569,711,104 bytes. Remove only this run's scratch.

Run `python -m pytest -q tests/test_id95.py data/s2p90/test_private.py data/gate76d/test_module.py` and `node tests/id95_browser.cjs`. CAL-SG-YC reproduced the Sweet Grass trio in both modes with M1 enabled, 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical, steep review. Yellowstone Club remained excluded and last.
