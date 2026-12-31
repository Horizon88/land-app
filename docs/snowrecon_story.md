# Plot Swipe site stories

## Schema v1

Each research lane supplies a JSON object with `_schema` equal to 1 and a `plots` dictionary keyed by exact Plot Swipe ID. The optional files are `data/snowrecon_story_facts_jp.json` and `data/snowrecon_story_facts_us.json`. An ID belongs in one file. A missing record stays automatic (Tier 2). A reviewed record (Tier 1) supplies these fields.

| Field | Contents |
| --- | --- |
| resort | name_en, name_ja, opened and closed (integer years where known), sources |
| owner_type | value from municipal, company, private, national, prefectural, unknown and sources |
| sales | Array of reviewed year, kind, url and retrieved records. Kinds are sale, municipal tender, auction or listing. |
| current_use | value, as_of and sources |
| easements | value and sources |
| history_note | Optional paraphrase, at most 140 characters, supported by the resort or location sources |

Use `{"unknown":true,"searched":[...]}` for unresolved facts, with at least two distinct source URLs actually searched. Missing evidence never establishes an absence of sales, rights or restrictions. Each sources array contains URL, title, kind and ISO retrieval date under keys `url`, `title`, `kind`, `retrieved`. No personal or operator names, street locations or contact details. A resort name identifies a facility. A municipal facility does not establish title to nearby parcels.

The generated file contains a shared citation index and a record per inventory ID. Tab variants use the same overrides as Getting there. Facts are context only. The live gates, votes, rank, score and inventory remain authoritative.

## What readers can rely on

The visible summary uses three or four sentences. Whole metres are for reading only. Expand Sources for exact measurements, model labels, nearby resorts and uncertainty. HON-010 distinguishes mapped lift endpoints, survey relief and the full resort. Akaigawa uses the two-lot candidate book entry throughout.

The top block uses the same ID and tab as Getting there. The warning and unscored explanation on Honshu are the existing display-order findings. A disused lift identifies a piece of infrastructure. Its mapped status need not match the surrounding resort. Neither the resort name nor the municipal facility's management history establishes ownership of a particular parcel. Sale, transfer, easement and operating details remain unknown outside the cited evidence.

The Japan research file covers 365 IDs. The [site log](evidence/site_story_jp/README.md) lists the searches and their limits. The archived operator suspension notice for HON-013 and Kawasaki council closure record for HON-018 take precedence over the operating map labels. Sweet Grass has separate reviewed background. An unknown result means the evidence does not establish the fact. No private title records were accessed.

The [US research log](evidence/site_story_us/README.md) covers 705 IDs and 706 footprints. A named resort means the marker falls within its mapped boundary. The opening year refers to the facility. Map overlaps warrant a deed check even for a small sliver. Only the three-lot Sweet Grass card carries the reported exchange history. No sale was confirmed.

Run `python3 scripts/snowrecon_story_us.py --check` to reproduce the US facts, citations and log offline. The public map pins hash the sorted list of SHA-256 digests of the geometry objects, using sorted JSON keys and compact separators at both steps. This excludes response ordering and service metadata. Live search counts are stored separately as dated observations.

| Card text | Evidence |
| --- | --- |
| Inside operating / disused / abandoned | Same polygon coverage test as Honshu order, using the marker or whole footprint. The operating area takes priority over lift status. |
| Nearest | Global OpenSkiMap ski areas with explicit status. Same WGS84 origin as travel. Distance to a point on the mapped area, rounded to hundredths of a kilometre. A spherical shortlist with 10% squared-distance slack retains potential winners for the ellipsoidal comparison. This is neither road nor boundary distance. |
| Lift status | Intersecting OpenSkiMap lift features. The Honshu lead's own OSM ways and status are listed separately. No conclusion about standing equipment or other land uses. |
| Model label | Plot Swipe's existing V2, V2 estimate or Western screen value. No new formula. Component labels require actual components. |
| From measured checks | The displayed top, vertical, road offset or return, or a recorded check. Inventory top and lift vertical refer only to that footprint. |
| Not scored | The deck provides no score for that record. Honshu uses its specific inventory or boundary-review reason. |
| Risk | The existing blocker, review tier or an explicit verification reminder. Labels do not modify admission, rank or saved marks. |

### Aspect and wind

For Japan, average the measured samples within aligned 16 × 16 GSI DEM1A or 4 × 4 DEM5A blocks in Web Mercator, with local ground spacing corrected for latitude. Priority sites try DEM1A first. Partial blocks are counted. For the US use USGS 3DEP gridded at one arcsecond and local WGS84 spacing. Take central differences at cell centres inside the footprint. Require all analysis cells and gradient neighbours, with no missing block filled or centroid substitution. Missing coverage, no qualifying slopes and a vanishing circular resultant each yield unknown.

Select 15–35° cells. Take the unweighted circular mean of downhill azimuths clockwise from north. Report the share of selected cells within the 45° compass sector containing that mean. A small share can indicate mixed slopes. This is terrain context only.

| Northern hemisphere direction | Exposure phrase |
| --- | --- |
| N | less direct winter sun |
| NE / E / SE | early / morning / morning and midday sun |
| S | midday sun |
| SW / W / NW | midday and afternoon / afternoon / late sun |

Japan reports the nearest matched JMA AMeDAS station's most frequent wind direction for each of December, January and February. Station names and coordinates must match the normals table. Missing or unsupported tables stay unknown. US cards use the nearest US NOAA 1991–2020 hourly normals station. Sum hourly wind vectors from HLY-WIND-VCTDIR and HLY-WIND-VCTSPD by month, requiring complete winter months, then report the nearest compass sector. Station wind is regional context. Local shelter, loading and crust are unknown.

### Reviewed background

- HON-010 uses OSM way 1201230619 and Wikidata Q11386108. Lift ways 453532969 and 453532970 are disused. The facility report (pp. 1 and 3), Matsumoto's strategy (pp. 4–8) and Japanese Wikipedia revision 100336562 document the dates, resort size, west slope, expansion and transfer study. The reported management term has ended. The study is not evidence of a sale. Funding for a later master plan remains unknown.
- The supplied project history identifies a January 2022 closing and a conservation easement in the 2021 decision for [USFS Custer Gallatin project 56687](https://www.fs.usda.gov/project/?project=56687). The project page returned HTTP 403 on this recheck. The [prior audit](snowrecon_us/sweetgrass/README.md) could not confirm the recorded instrument. The three-lot vertical is measured above the snow line and the single base lot’s pass does not transfer to the block.
- Sweet Grass uses the Montana due-diligence summary and the separate site audit. A state-layer non-hit cannot clear the PAD-US historic or cultural overlap. Winter access, federal terms and sale availability still require verification.

### Rebuild

Run `python3 scripts/snowrecon_story.py` and `python3 scripts/check_snowrecon_story.py` offline. The small presentation product is built from the committed gazetteer, station observations, source manifest and any regional files. For Japan, run `python3 scripts/snowrecon_story_japan.py` first. Document and canonical source hashes are distinct from the dated search summaries described in the [Japan evidence log](evidence/site_story_jp/README.md). Only the selected facility names, status, representative points and derived measurements are retained. OpenSkiMap uses OpenStreetMap contributors' data (ODbL). The maps and checks are for screening only.

For a new inventory, use Playwright with Chrome, the pinned Honshu area file, and the lifts and elevation cache under `~/.cache/snowrecon/story`. Run `python3 scripts/snowrecon_story_snapshot.py`. Terrain filenames encode the source and tile indices for `snowrecon_story_terrain.source`. Null pins indicate unavailable inputs. Run `python3 scripts/snowrecon_story_wind.py --retrieved YYYY-MM-DD` with a cache retrieved on that date. Review all changed hashes and free text before updating the privacy digest. Run `node tests/snowrecon_story_browser.cjs --capture` for six screenshots. The browser test compares the live registry digest including coordinates, score fields and lazy cards.
