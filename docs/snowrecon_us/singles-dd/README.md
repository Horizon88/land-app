# Rich, Cache and Elko comparison records

Five alternatives remain `lead_with_open_items` under the unchanged #411 comparison. None moves to a different verdict. No new lead, search, tier, floor, neighbour graph or lidar claim is published. The default map still shows the original layout. Each comparison uses its own lots and centroid.

| Option | Mapped easement | Approach with unverified winter service (m) | Open questions |
|---|---|---:|---|
| Rich 12-04-000-0001 | 0% across the three checked sources | 10848.64071455303 | Includes 393.24563971923607 m off the mapped network. Federal mineral overlap is 99.99982143843879%. |
| Cache 17-009-0002 | 2.7550349979823876% PAD-US 4.0, edge | 9236.961612238576 | One ranch entity. Only the terminal segment has a UDOT winter priority. |
| Rich 12-21-000-0003 + 12-22-000-0001 | 0% across the three checked sources | See [existing chain](../handoff-dd/OBW-UT-320BEED9961412A3.json) | Common ownership unverified. County search failed TLS verification. |
| Elko 7070007 + 7080091 + 7080092 | 0% NCED and PAD-US, statewide coverage unverified | 4628.376923065914 | Mapped road gap closes. Title, access rights and winter service remain unknown. |
| Elko 7070007 + 7080091 + 7080117 | 0% NCED and PAD-US, statewide coverage unverified | 4463.503666664079 | Same return as the other Elko option. Higher steep ground within 100 m of the descent needs avalanche review. |

The 2026-12-30 search found no matching listing within 250 m in the checked sources. The inventory is incomplete, so sale status remains unknown. The GLO search returned HTTP 401 for the four new lots. Survey sections alone cannot establish a patent or reservation. Public deeds were unavailable. Recorder links, MLRS, exchange screens, Utah trust checks, separate layer percentages and crossing intervals are in the option records. The largest single measured layer determines the share. The [inputs](inputs.json) retain the seven checks and seven travel fields. County identity values stay in memory. Rich and Elko viewers need retries. The external resort screen still says owner not checked. No alternative is cleared for promotion.

## Reproduction

The builder reads #435 at c77b827c4171866870232ee3d5cb6d3e12da88e3 and #436 at ba90998453acf7dbf787cf3d04aa3e8459677bc8. The exact Rich pair comes from #433 at 5ffbf2f8fa13bb0a8df6190c56a3d53c41dccfcd. Labels follow #432 at c74845401bb102c5230d96699a67d87d4005f02b. Six earlier Utah handoffs already have exact #433 records. No additional singles appeared before close-out.

With the SnowRecon environment, openpyxl, shared Nevada PAD-US, county boundaries and travel sources available, run from the repository root. Use a fresh scratch directory for the pinned comparison modules and queries.

```sh
work=$(mktemp -d)
rev=cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9
git show "$rev:scripts/snowrecon_rule6.py" > "$work/rule6.py"
git show "$rev:scripts/snowrecon_lead_verdicts.py" > "$work/snowrecon_lead_verdicts.py"
PYTHONPATH="$work" python scripts/snowrecon_singles_dd.py "$work"
python scripts/snowrecon_singles_dd.py --draft rich_roads.md
```

The draft command composes one unsent packet per county, retaining earlier intervals. It also accepts cache_roads.md and elko_roads.md. No requests were sent.

Disk log for this run was 8.5 GiB free at start and 6.4 GiB free before cleanup. Scratch occupied 92 MiB including local dependencies. The query meter recorded 45,611,789 bytes. The 5 GiB guard stayed in place.
