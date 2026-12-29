# Pacific Northwest R0 recovery

Open `#snowrecon-pnw-recovery` for the audit. The original six decks stay unchanged.

## How the checks work

- The 73 OR/WA cells in #219 were rasterized again from USGS 3DEP and compared bit for bit against the published high masks. The six Douglas County clips in #225 were also compared against the saved query masks. The Douglas clips lie inside the first sweep. Their areas must not be added to it. Pixel counts use the state or county clip at source resolution. The seam flag means multiple source tiles and the border flag means intersection with a state boundary.
- Live spatial count queries were compared with distinct object keys for each batch and the number of downloaded features per cell and service. Washington also allows a direct object-key set comparison. Each short page triggers a retry. Changed source counts require a new snapshot before publication. Counts include repeated records across cells.
- For the ambiguous keys, the scanner queried each source by county and original parcel field using the existing field lists. Douglas permits TAXID, MTLACREAGE and PROPCLASS. The audit lists only county codes, taxlot IDs, cell numbers, outcomes and counts. Matching requires the source to reproduce every original geometry. The duplicate count measures extra coincident records in these lookups, separate from duplicates across grid cells.
- A whole taxlot is excluded on non-private PAD-US fee overlap, tribal intersection, failed geographic checks or prior publication. Remaining taxlots are private proxies. Each connected piece is screened separately so a gap between pieces cannot contribute vertical. Report counts use taxlots for screened and pieces for road, relief and routing. Routing uses the existing shared US gates and the configured 5 m discretion margin.

## Eastern Oregon

[Close-out table](../east-or/closeout.json) groups grid centers by county. The Wallowas include eastern Baker, Steens covers southern Harney through 43.11° N, and the full Harney envelope remains in the cell table. Search areas can overlap. The five-cell Elkhorn neighborhood and the configured crest line are distinct. A neighborhood hit alone does not imply a crest hit.

For each available fit, `private_above` counts unique county-qualified taxlots intersecting positive area of eligible pixels at least 150 m above that cell's floor. Counts include previously seen land and cannot be summed across cells. Null means no supported fit. Zero means a fit was available and no private parcel qualified. This is a high-ground screen, not a measure of continuous skiable vertical.

The #225 shadow tiers use the original centroid fits. Existing cards are assigned to the closest grid center and new sites retain their source cell. The diagnostic rungs cannot promote a card. The one possible R2 addition has its own centroid fit and exact measurements in the table.

## Replay

Use the #219 and #225 source caches under `~/.cache/snowrecon/us/{pnw-sweep,or-gaps}` with the repository Python environment. Fetch the pinned #225 commit if necessary. Only three digest-checked data files are read from that revision.

```sh
git fetch origin bb31e2a49447b99a823003342f8b3a508b998364
python scripts/snowrecon_pnw_recovery.py
```

Start with at least 5 GiB free. The scanner opens one source tile at a time, reads missing tiles by HTTP range, keeps cell arrays in memory and writes only small packed masks, filtered lookups and metadata to a temporary directory capped at 2 GiB. Temporary files are removed on exit. After a disk write error start the entire run again.
