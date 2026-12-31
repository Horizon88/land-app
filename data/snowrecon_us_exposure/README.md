# US terrain exposure and picks

This display layer covers the 132 comparisons pinned to #411, the alternatives shown inside the #430, #431, #435 and #441 cards, the #436 Nevada layout inventory and the Sweet Grass comparison. The terrain figures have no effect on eligibility, rankings, published tiers or lidar claims. A disconnected combination is never a combined route. No parcel has been promoted.

## Reading the figures

- **Steep share** is the exact number of footprint cells on sustained runs divided by all footprint cells. The replay uses the existing 3 m analysis lattice, bilinear sampling of 1 m elevation, slope strictly above 35° and the shared 100 m sustained-run code. The longest run is the published measurement. Reacquiring a different tile vintage or resampling across a seam can change the replay. Cards show both lengths when they differ.
- **Slopes above return** counts 1 m cells inside the lot union with slope from 30° through 50° inclusive. Each cell drains to the strictly downhill neighbour with the largest fall per horizontal metre, including diagonal distance. A flat or sink stops the path. Cells reaching the 50 m return buffer count only when they are higher than the return at the nearest point to first entry. Flow can cross a parcel edge within the acquired window. Paths leaving that window or ending in a void cannot establish exposure. The denominator is all footprint cells. Drop is measured from the highest qualifying cell to its corresponding return location. An empty contributing area has no maximum angle or drop.
- The target is the mapped return, without assuming an entire parcel is the base. Where an earlier packet omitted the line, the shared descent search replays it. The card distinguishes the measured and replayed return. For #436 the 257 measured Elko layouts have two recorded return height and length pairs. The two single-lot replays match length within 0.000001 m and vertical within 0.001 m. Each layout includes its corresponding return lot. The return line must fit the union, and the contributing cells and sustained mask are evaluated for that union. The 30 repeated Elko entries are displayed under both parents. The 16 layouts without an R0 floor have no measured return.
- These are exposure figures, not a hazard rating. They do not model snowpack stability, runout or mitigation. No owner or title inference follows from a terrain comparison.

## Reproduction

Run scripts/snowrecon_exposure.py from a checkout with #411's pinned commit available. Use stages prepare, fetch, parcels, expand, extra, nevada, remaining, compute and publish. Run compute between batches to reclaim completed scratch grids. The single locked byte meter includes retries. Do not reset it between stages. The four source types are the pinned decision table, published parcel and route geometries, public ID-only cadastral geometry with PAD-US clipping for Nevada, and windowed USGS 1 m GeoTIFFs. The grid inventory records URLs, windows, checksums, free bytes and the meter.

The budget fallback prioritizes the 15 aligned cases and 12 additional leads, then in-card alternatives. Missing evidence is explicit. Pending rows retain any recorded steep-run length. A missing measurement is never a measured zero. The disk guard stopped acquisitions when shared free space fell below 5 GiB. Retries after recovery kept the same meter. No shared tiles were removed.

The two class-only picks exercise connected-lot enumeration and the live land verdict and resort sorting functions. The rejection fixture consumes the existing land screen. No ownership lookup or screen refresh is part of that test.

## This run

Of 132 parent rows, 57 have computed figures including all 27 priority cases, 64 are pending under the budget and 11 lack a complete measurement or matched replay inputs. Of 361 alternative entries, 342 have figures, 16 lack an R0 floor and three hit the limit. The meter reserved 2,146,829,979 bytes of 2,147,483,648. An external disk drop to 4.6 GiB interrupted the run. The restart at 8.2 GiB kept the same meter.

The Weber three-lot comparison lacked 13,030,101 of 13,030,101 required cells at cutoff. The Montana FSE-19 alternative lacked 9,855,365 of 12,759,952 and FSE-13 lacked 10,248,134 of 10,248,134. Those counts describe the acquired windows, not gaps in the source collection.
