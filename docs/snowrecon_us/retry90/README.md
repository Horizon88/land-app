# Washington county checks and private land coverage · 1 January 2027

[Phone cards](index.html) · [76 site ledgers](sites.json) · [115 distinct layouts](layouts.json) · [Public land overlaps](layers.json) · [353 deferred sites](deferred.json)

## Results

All 16 earlier county gaps remain open after one retry per site with backoff. Of the next 60 in #622 order, 37 have county geometry and 23 remain open. The 39 open sites retain the #613 statewide contact geometry as a separate list. Neither missing county evidence nor a tax-contact match establishes common ownership.

| County | Retries pending | Next sites checked | Next sites pending | Evidence or limitation |
| --- | ---: | ---: | ---: | --- |
| King | 0 | 21 | 0 | Parcel boundaries and improvements. Tax contacts cannot prove ownership. |
| Klickitat | 0 | 10 | 0 | Normalized county parcel record matches compared in memory |
| Pierce | 0 | 1 | 0 | Geometry only |
| Yakima | 1 | 5 | 1 | Geometry only where keys resolved |
| Chelan | 6 | 0 | 9 | Connection timed out |
| Kittitas | 2 | 0 | 12 | Connection timed out |
| Lewis | 4 | 0 | 0 | Web response instead of parcel service |
| Skagit | 2 | 0 | 0 | Unresolved parcel keys |
| Cowlitz | 1 | 0 | 0 | No verified keyed layer |
| Okanogan | 0 | 0 | 1 | Assessor site timed out |

The source URL and reason accompany each hold. Recheck county geometry and recorded ownership when the service is available. Ranks without numbers follow numbered sites in parcel-key order.

### Terrain

The [TNM check](tnm.json) found no new USGS 1 m products for #622's 16 Klickitat extensions. The file preserves each missing-cell count. Two of these exact sets occur in the new search too. We cite them once each. For each positive shared edge we retained the same-record options of up to five lots containing an original lot. Point contacts and gaps cannot join parcels. The search covers the direct adjoining ring. Shared layouts list all parents.

Of 115 distinct options, 68 need boundary review, 12 lack qualifying own-footprint snow evidence, 12 are unchanged original subsets, and two reuse those prior holds. Of 21 new options checked on [native windows](grids.json), 15 have incomplete coverage and six at rank 446 return 65.74951171875 m. All six fail with zero vertical above the snow floor. No new lead. No substitute DEM, DNR or interpolation was used to fill missing cells. Native identity checks compare each nonempty 1 m source with the grid. Each lot must stay within 5 m on every public layer. The route checks retain steep share, sustained length and exposure above the return. No score, claim or tier is changed.

All reported sites carry operating-area checks, including the Snoqualmie, Crystal Mountain, Stevens Pass and Mission Ridge areas where nearby. The operating maps cannot clear an affiliation. Improved value flags possible construction, and assessed totals of at least $1 million flag high value. Missing evidence is unknown. Verify controlling interests and subdivision status before pursuit. Deed and swap limits, easement terms, winter rights and sale availability require instruments, road-authority evidence and a current listing. Travel in km covers an airstrip, public, airline and major airports, a town and 50k and 100k population centres.

Bonner 113 stays closed at 2.3162677174122224 days of capacity. Benewah's 31 returns stay 0.985595703125 m short under discretion_final.

## Regional preparation

[Union hashes](unions.json) cover the Washington county parcel geometry distributed by the statewide Current Parcels service and the available Idaho county services. County assignments appear in that file. We intersected Idaho parcels with IDL private geometry and removed non-private PAD-US 4.0 fee, BLM surface management public polygons and TIGER 2025 tribal areas. County tiles use a 0.1° grid, with area measured in EPSG:5070. Each county SHA-256 covers nonempty WKB tiles ordered by longitude then latitude. The group hash covers the concatenated binary county digests in manifest order. Feature counts exclude null geometries. These masks schedule work only. They cannot establish title or clear individual boundaries.

Adams uses the open D3 county layer. Custer and Lemhi public listings required permissions. Their IDL-only masks are separate diagnostics. Salmon therefore has no parcel-union result. Benewah and Shoshone dossiers are outside the union inventory. The Idaho M1 queue remains reserved. The S2-P module was still awaiting merge at close-out, so the prescribed backup stops at union preparation. No private traversal or regional verdict is implied. The [S2 replay](calibration.json) reproduces Sweet Grass and keeps Yellowstone Club last. [Controls and meter](summary.json) include both Wyoming exclusions. Run-only proximity retains operating land review for Idaho County.

## Rebuild

Use the shared public caches and a fresh absolute SNOW_NEIGHBOUR_WORK directory. Run the controls in its ctrl subdirectory. Use the parent directory for the remaining commands. The acquisition guard checks df -h / and exact free bytes before requests. Stop below 6 GiB free. The combined cap is 2 GiB. Keep only hashes and counts for the regional geometries.

```sh
SNOW_NEIGHBOUR_WORK="$SNOW_NEIGHBOUR_WORK/ctrl" python scripts/snowrecon_retry90.py controls
python scripts/snowrecon_retry90.py retry state tnm clip plan
python scripts/snowrecon_retry90.py native measure publish
python scripts/snowrecon_union90_idwa.py
python scripts/snowrecon_union90_idwa.py wa
python scripts/snowrecon_union90_idwa.py ID
python scripts/snowrecon_union90_idwa.py WA
python scripts/snowrecon_union90_idwa.py report
python scripts/snowrecon_retry90.py summary
```

The live services can change. A missing batch must be resolved before reporting that county. No owner or mailing fields are retained.
