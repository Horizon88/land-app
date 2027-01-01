# Run 166 · Hokkaido road currency and native corridor replay

Use the union of Run 158's 227 configurations and Run 160's 246 road
reviews, deduplicated by sorted permitted parcel identities. Reconcile
every subsequent review through Run 165. Keep each qualifying base.
Order by minimum Niseko, Rusutsu, Furano km, clear views first, shorter
experimental_rdcl distance, higher return median and key. Use lift-base
distances. Preserve the old Run 149 station control separately.

## Source audit before measurement

GSI's [Vector documentation](https://github.com/gsi-cyberjapan/gsimaps-vector-experiment)
(raw master/README.md SHA256 2dc4ed3c5ad3bc482b5f26386de03f974eca879e83917eca95e9f1653613db15)
dates experimental_bvmap to 2026-10-01. Free tile template
https://cyberjapandata.gsi.go.jp/xyz/experimental_bvmap/{z}/{x}/{y}.pbf.
Layer road. Pin the Rusutsu sample 14/14605/6039
09e63caf24c09c45df6f986e0427d44729dde6327752a33b6a881d7ac6397cf9.
[Attributes](https://maps.gsi.go.jp/help/pdf/vector/attribute.docx)
afef1b87ce558bf53f5f4f746a7edcb8b49de9c67d8380183c35778e8fb9924b.
[Feature codes](https://maps.gsi.go.jp/help/pdf/vector/dataspec.xlsx)
0f34e2b49bf4a466d915d903eedaec6592ca71f3189b1ab248e272aa4edf4840.

rdCtg 0 matches 国道 and 1 matches 都道府県道. Exclude 3 高速自動車国道等,
5 その他, 6 不明 and all undocumented values. Ordinary road feature codes
2701/2703/2704 distinguish normal, bridge and tunnel. But 2 市区町村道
has no documented split between the required 市町村道 and the excluded
市区町村道等. The sample contains 2 on both 2701 and 2721 (footpath).
Feature type cannot prove dedication. There is no lfSpanTo field either.
The current optimized PMTiles attribute vt_rdctg likewise says 市区町村道
(https://maps.gsi.go.jp/help/pdf/vector/optbv_attribute.docx
fed358e317ba23bd3a553d6afb3f3df50c4c7abd8e55360cf462bbbe2f461e35).
The old optimized XYZ tiles stopped updating in 2023.
Stop Stage 1 as "unresolved: class mapping". No partial nearest distances,
no acceptance of code 2, no road inferred. Preserve "road review with
penalty" and the real experimental distance. A future verified result
would require every native gate replayed before "pass (GSI current road
data; experimental_rdcl lacks this road)" and full free checks.

Replay all 359 corridor holds by 10 km band on pinned Run 165 remainders,
lattice, road proof and DEM1A interpolation. Distinguish absent lattice
points, missing keys, source voids and valid bases. Prioritize uncached
keys by sets completed within band. Never fill a gap. Keep 1,000 m, 3 ha,
five lots and live G02-12. Only a sole vertical miss within 5 m above the
snow floor can receive discretion, with both return statistics in range.
Keep the Run 165 frontier ordering. No promotion or off-corridor inference.
