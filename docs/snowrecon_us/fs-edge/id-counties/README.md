# Idaho county forest edges, 30 December 2026

[Open the Benewah card in Plot Swipe](../../../index.html?plot=FSE-291-ID-49468D04D3066FF9#snowrecon-fs-edge). The county search adds ten distinct sites and **zero passes**. None of the earlier forest-edge cards changed.

| County | Parcel IDs | Vertical above R0 floor (m) | 15–25° return (m) | Outcome |
|---|---|---:|---:|---|
| Benewah | RP46N01E044800 | 285.84621307759176 | 149.01953125 | Discretion, 0.98046875 m short |
| Boundary | RP63N03W030001A + RP63N03W100010A | 526.2141941910936 | 150.2996826171875 | Steep terrain review |
| Boundary | RP62N02W270000A | 491.033935546875 | 201.8746337890625 | Steep terrain review |

Each row above has its own 1 m lidar measurement. Both Boundary sites incur the 20-point penalty. Their longest steep runs measure 187.66904755831214 m and 117.85281374238575 m respectively. Both cat routes and both returns avoid steep cells. Benewah reaches a mapped road cell and has 5.060056911870985 days of capacity. A mapped road does not establish legal access or winter service. [Diligence items](handoff_dd.json) remain unknown.

Six more sites fall short on capacity at 10 m. Clearwater's RP37N06E281200 + RP37N06E290001 is pending because its required grid lacks 339,439 cells. All seven overlapping layouts there remain in the [retry list](plan.json).

## Coverage and exclusions

The [report](report.json) ties the 32 empty windows in the [original Idaho ledger](../id.ledger.json.gz) to county services. Of 46 county intersections, 31 could be queried. All 50 batches matched the ID counts. The 24 screened cells include mixed coverage where only some counties had data. The seven wholly restricted cells are 110, 111, 125–127, 161 and 162. Cell 66 lacks an open layer. The county breakdown retains Custer and Lemhi restrictions and the Twin Falls, Butte, Bonneville and Caribou gaps from the prior source inventory. Bear Lake's statewide layer returned zero. No geometry was inferred for missing records.

The [ledger](ledger.json.gz) contains 7,402 parcel appearances with 7,117 distinct usable county and ID combinations. It records 72 missing or unsuitable identifiers, including all 27 Idaho County records. The 98 high-corner appearances represent 97 distinct IDs. Seven of 73 blocks extend outside their starting cell. The search compares recorded names only in memory. A match does not prove title. All high corners had a comparison field. Where only contiguity was available, the shared builder withheld any public overlap pending private-class verification. It removed eligible boundary strips before measuring routes.

The 866 layouts include 320 prior variants, 497 failures, 28 discretion layouts, 12 capacity near misses, seven pending and two steep reviews. Shared lots collapse transitively into sites. A single Benewah site accounts for all 28 discretion layouts. The shared lidar meter recorded 646,454,928 bytes against 2 GiB. It measured 443 layouts on the shared 3 m grid from USGS 1 m products. No missing heights were filled.

## Replay

Use a new empty ID_EDGE_WORK directory, the shared forest-edge dependencies, cached PAD-US Idaho and TIGER boundaries, and pinned travel inputs. From the repository root run the following commands. The two numeric arguments select worker zero of one. Use separate processes for each stage. The second round expands up to five lots where smaller options did not hold on lidar.

```sh
run_id_edge() { python scripts/snowrecon_fs_edge_id_counties.py "$@"; }
for step in inventory fetch land ground rings ground; do run_id_edge "$step" || exit 1; done
for stage in routes expand; do
  run_id_edge "$stage" 0 1 || exit 1
  run_id_edge known && run_id_edge lidar && run_id_edge process 0 1 && run_id_edge gaps || exit 1
done
run_id_edge publish && node scripts/research_inventory.cjs --tabs
```

The county adapter imports the unmodified shared engine. The digest and original Idaho products are pinned by the offline tests. Query URLs and field names are in the report. Public services and coverage can change.
