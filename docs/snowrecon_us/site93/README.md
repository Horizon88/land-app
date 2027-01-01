# Montana site checks · 2027-01-01

[Phone cards](index.html) · [Disk and transfer log](disk.json)

## Park County

The [six-lot group](park.json) starts at the pair in #639 and follows every shared boundary or qualifying overlap to closure. Each ring was checked against the current cadastral record in memory. All six belong to one recorded group. Of 62 nonempty subsets with at most five lots, 36 lack a connected chain. The other 26 have a connected clipped footprint and qualified snow fit. No extra lot closes the return gap.

Four USGS native products supply the aligned grid. The SHA-256 of the original subwindow matches #639. The standard 3 m analysis surface is resampled from this 1 m grid. The shared downhill search considers all connected alternatives by propagating the lowest reachable endpoint through every qualifying edge. It checks both slope and edge grade in the 15–25° band. Each candidate line stays within its footprint. The result retains the maximum drop and the shortest path for ties. There are six distinct winning lines. The maximum across all footprints is below 150 m, so no other line can clear the threshold. No snow floor restriction is placed on the bottom.

The original pair meets the eleven review criteria. Six larger variants repeat its return and steep warning. Nineteen other layouts miss independent gates. The pair alone has a [handoff](handoff.json). A route warning does not erase an existing result. No tier, score or claim changes.

[Routes](routes.json) · [Land](park-land.json) · [Control](park-control.json) · [Zoning](zoning.json) · [Title](park-title.json) · [Road chain](roads.json) · [County draft](park-packet.md)

## Other checks

[Madison land](screen.json) · [Indirect control](indirect.json) · [NCED and notice](instruments.json) · [Public portals](sources.json) · [Static MVUM](static.json) · [Sweet Grass](../sweetgrass-rule7/refresh.md) · [Missing product](missing.json)

The Madison comparisons retain same-day #626 survey, county subdivision and winter polygons. The fresh identity, IRS and NCED checks use the original reference footprint. No applicable conservation program template was established. The four northern footprints remain sensitivity comparisons only. The six-station layout with additional upper terrain is evaluated separately in the [dossier](../discretion-mt/FSE-19-recovery.md).

The four US listing samples are local dated snapshots. A negative radius check cannot establish availability. The Sweet Grass patent is cited as a section match from #404 because the current search returned HTTP 401. No registry search, contact or paid service was used.

## Reproduction

Use the same local road, resort, public land and station caches as #639. Run sequentially from the repository root with the SnowRecon Python environment.

```sh
python scripts/snowrecon_site93.py madison lots land plans native replay
python scripts/snowrecon_refresh93.py missing sources sweet park_title access zoning static reference extra
python scripts/snowrecon_site93.py publish stats
```

Source availability and records can change. Tests operate on the published evidence. Only the lane scratch under `.west/site93` may be removed after verification.
