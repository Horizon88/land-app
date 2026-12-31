# 1 m follow-up for adjacent layouts and two Montana leads

Of 318 pending layouts in #425, **61 in Utah are measured and 257 in Nevada remain pending**. The two Montana leads are additional to that count. No new site, tier, claim or resort clearance. The existing site records retain the diligence and travel evidence. Each alternative includes the parent's travel distances, not a new access survey.

## Rich County, Utah

At OBW-UT-320BEED9961412A3, 18 layouts clear R0 terrain gates, 26 require steep terrain review, 17 fail and none qualify for discretion. These overlap at one site. The seven lots had no mapped non-private PAD-US overlap. Multi-lot options are contiguous only. Common ownership, legal winter access and the feasibility of a transaction remain unknown.

* The original pair 12-21-000-0002 + 12-21-000-0003 has 339.809326171875 m above floor, 157.63671875 m return, 602.2676521313884 m to a mapped road and 4.523880134553584 days.
* Pairing 12-21-000-0003 with 12-22-000-0001 instead reaches a mapped road at 0 m, with 283.14111328125 m above floor, the same return and 6.210211949885324 days. Both pairs have zero steep cells touched on both modeled routes. The single 12-21-000-0003 falls 0.513790671642898 days short of three days.

[Layouts](layouts.json) records every lot set, raw gates, margins, capacity, cat and descent tests. A steep warning requires both routes inside the layout with zero sustained hits. Isolated >35° cells touched are reported separately. Only the shared single-miss 5 m rule can grant discretion.

## Source decisions

[Sources](sources.json) lists search windows, project URLs, response digests, state coverage, archived inputs and paired checks. A rejected source with missing coverage or controls has no usable comparison. No missing metric is treated as zero.

* Flaming Gorge 2020, 3DEP. The public Hobu footprint index located the AWS EPT. PDAL 2.10.2 read bounded hierarchy nodes from the public bucket for the Monte Cristo and Bear River Plateau COG windows, including their routes and a 5 m halo. Class 2 only, 1 m IDW with a 2 m radius. **Rejected** before scoring because 292 and 258 required analysis cells respectively lacked coverage. No interpolation across those holes.
* [UGRC](https://gis.utah.gov/products/sgid/elevation/lidar/) FEMA HQ QL2 DEM tiles in the same Flaming Gorge project. Using the original 3 m bilinear analysis grid, vertical deltas were +0.000732421875 and +0.001708984375 m, return deltas +0.461181640625 and −0.00146484375 m. Both stayed within 0.5 m and kept their steep classifications. This is the sole accepted source for the 61 layouts. No fallback to the rejected ImageServer.
* Elko, Nevada. East Central and Upper Humboldt EPT manifests responded. No two independent same-project COG controls could be identified. The prior Elko control mixes East Central and USFS R4. The two indexed USFS R4 EPT footprints miss this window. TNM returned 504 on the retry. NBMG supplied no verified alternate DEM. Availability remains unresolved.
* Jefferson and Powell. TNM lists DNRC phase 1 LPC, but the indexed MT_DNRC_1_2018 EPT footprint is elsewhere. The Montana State Library Jefferson collection covers FSE-28. At FSE-32 the Jefferson and Powell projects each intersect only part of the lot. Phase 6 is in progress. The state HFDEM archives respond to range probes but exceed the budget for full extraction and lack paired project COG controls. No new Montana measurement.
* Benewah is closed by [#405](../snowrecon_us_benewah_lidar.json) at 149.01953125 m, 0.98046875 m under 150 m. The Idaho Lidar Consortium was reachable. The single Washington DNR recheck returned HTTP 403. Neither adds a target.

## Replay

Use the repository geospatial environment, PDAL with readers.ept, the TIGER county index and the pinned #425 commit. Use fresh private scratch. No credentials required.

```sh
export EPT_WORK="$(mktemp -d)"
git show 071690aa33323e965c52dae73ae310289f3aa0b9:scripts/snowrecon_lidar_complete.py > "$EPT_WORK/snowrecon_lidar_complete.py"
export PYTHONPATH="$EPT_WORK:scripts"
for stage in sources controls measure publish; do
    python scripts/snowrecon_lidar_ept_path.py "$stage" || exit 1
done
```

[Meter](meter.json) counts transferred bytes and reservations including a 400 MB environment allowance. Minimum is the low reading at transfer charges. After measurement the disk guard halted publication at 4.9 GiB free. Local point data and tools were removed before resuming. Shared tiles were preserved.
