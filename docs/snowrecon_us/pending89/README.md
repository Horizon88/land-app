# Madison County recovery and Montana coverage · 2027-01-01

[Phone cards](index.html) · [Native measurements](review.json) · [Window ledger](windows.json) · [Acquisition samples](disk.json)

The generated verdict for the four-lot parent uses the exact #618 row. The previously published supported height was rounded differently in the older report. Both comparison figures now come from the same #618 calculation. Floor rose from 1946.9524480597918 to 2013.8242580406386 m. Supported vertical fell from 206.07782537770822 to 139.2060153968614 m. The 175.6771240234375 m return is a separate measure. This leaves a 10.793984603138597 m deficit. No other verdict or underlying terrain tier changes.

## Five independent five-lot layouts

[Rule 10](screen.json) preceded native replay. All nine parcels supplied complete tuples and one normalized recorded group. The checks covered four operating areas within 100 km, the Yellowstone Club controls, 39 mapped winter polygons from the Sweet Grass snapshot, IRS classification, DNRC survey and subdivision flags and county subdivision geometry. No exclusion, built-on or high-value hit surfaced. Only 2,188 of 2,416 winter-polygon parcels supplied complete tuples. Indirect control remains unknown. The county ArcGIS catalog and PublicMap did not establish parcel zoning. The [manual packet](manual.md) remains unsent.

Each layout uses the union of its own clipped private lots. Each lot meets the 5 m limit in all three layers. Recomputed station selections and floors agree with #616 despite small centroid shifts. All four USGS 1 m products passed pixel identity on the parent grid with no missing cells. The standard 3 m analysis yields 190.1518161781114 m above floor for addition 25059905101010000 and 206.01996404958322 m for each of the other four. The former increases upper terrain, the others change the station fit. The [previous comparisons](../site87/recovery.json) used 190.2433689124864 and 206.07782537770822 m respectively.

Every layout misses the raw steep gate at 150 m sustained. Both mapped routes avoid it, so the shared module returns steep terrain review. No raw passes, promotions or new claims. See each card for slope share, exposure, capacity, road and all seven distances. Near-total easement coverage is a title question. The [title record](title.json) contains the public layer checks and dated listing sample. GLO reservations remain unknown, including the additions. The [road graph](roads.json) leaves 14,042.030817297686 m without verified winter service.

## Coverage

The Census 2025 Montana county union intersects 2,787 EPSG 5070 cores of 12 km each. Prior full scans comprise 894 from gate74, 238 from audit82 and 509 from review84. Another 1,072 have upper-terrain exclusions. All 62 earlier omissions received 3 km buffered scans, including 21 whose core was over 5 m from PAD-US federal land. This accounts for 2,775 windows, including 1,703 full scans. All 12 remaining cores include Montana land. The TNM index listed no replacement for n50w111 and a repeat GET returned 404.

The [source ladder](gaps.json) retains ten incomplete attempts across nine lot sets. Phase 5 is the only indexed native DEM at the gaps. Phase 6 and state alternatives lack the two controls needed for substitution. Missing counts are 1,343,195, 496,108, 335,722 and 3,243,830 cells, the last shared by seven attempts.

The 10 m scan retained by p90 and ranked by median. Of [11,954 corridors](paths.jsonl.gz), 11,058 had a public base, 515 missed the 1 km endpoint shortlist, and 257 ranked below another endpoint in the same kilometre cell. [124 parcel checks](intersections.json) identified 42 unique private parcels within 5 m of a federal edge. These limits describe a screen, not an exhaustive parcel census.

[Neighbour and block evidence](regional.json) covers 71 lots and 127 distinct layouts. Of these, 119 lack a qualifying snow floor and three are floor near misses. All five qualified fits include a lot over the 5 m overlap limit on at least one source. The single-lot state-layer widths alone are 7.51993, 38.83611 and 20.09664 m rounded to five places. The pair and trio include the first of those lots. The ledger preserves full precision, including the pair's other lot at 5.006301368594343 m on PAD-US. No layout advanced to the ten-slot lidar queue. Four lots have built flags. No high-value flags surfaced.

## Reproduction

Use the shared caches from #609 and #616 and module commit 0105f964. Run from the repository root. Each line invoking the live script uses free public sources or local evidence. Each run directory retains a cumulative 2 GiB meter across invocations. The acquisition guard stops below 6 GiB. An initial low-disk pause ended before the live checks began.

```sh
python scripts/snowrecon_lead_verdicts.py
python scripts/snowrecon_pending89.py
python scripts/snowrecon_live89.py screen county zoning winter_areas
python scripts/snowrecon_live89.py boundaries native
python scripts/snowrecon_live89.py title roads publish
python scripts/snowrecon_live89.py gaps retry
python scripts/snowrecon_live89.py terrain run_scan
python scripts/snowrecon_live89.py regional stats
python scripts/snowrecon_pending89.py
```

The first inventory creates the scan targets. The last incorporates the screened windows. Offline checks use the committed outputs. Do not regenerate a partial inventory over the final ledger without the scan results.
