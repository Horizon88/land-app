# Pacific Northwest high ground

Open `#snowrecon-pnw-sweep`. The sweep returned 11 passing configurations at 10 distinct sites. Cowlitz EV3301004 appears alone and with EV3301001. King 0126089001 is a discretion row with 149.40883903180202 m of intermediate return, 0.59116096819798 m below 150 m. The deck also shows two capacity near misses, five unverified rows and one failed example per cell with rejections. All passes are in Washington.

## Method

Run `python scripts/snowrecon_pnw_sweep.py` from the repository root. The 22 × 19 grid gives 418 fits, of which 73 qualify inside Oregon or Washington. Only the 60 km R0 fit gates a cell. The sweep screens Eastern Oregon first. Each packed mask is a zlib-compressed NumPy packbits array of in-state 3DEP pixels at least 150 m above the fitted floor. The manifest records dimensions, transform and digest. Source tiles can be read by HTTP ranges. Raster processing stays in memory.

Parcel requests use the remaining high ground after masking PAD-US 4.0 non-private fee polygons and TIGER AIANNH. A two-pixel boundary allowance limits raster edge losses. The vector check excludes tribal intersections and any non-private area overlap. Remaining land is a private-land proxy. Neither availability nor winter access has been confirmed. TIGER proximity does not establish a usable road.

The source manifest records county field lists and count probes. Washington uses a bounded probe and a single statewide service. Douglas County, Oregon challenged access, leaving 13,026 query pixels in six cells uncovered. Jackson and Josephine responded but had no candidate pixels. County hits are reconciled across cells by county and parcel ID. Ambiguous shapes are excluded. Six prior parcels are recorded in the report, including ORID-033. Union’s earlier scan lost 664 candidates at the local vertical prefilter and 14 on intermediate return.

The candidate centroid gets a fresh fit. The shared gates test snow-supported vertical, intermediate return, road distance, sustained steep terrain, transport and three days of private tracked capacity. Assemblies use up to three adjoining parcels within a county and processing cell. Counts cover this search space only. The report includes binding gates and the reason for each qualified cell. Keep the packed cache for repeat runs. For a new source vintage use a fresh pnw-sweep working cache.
