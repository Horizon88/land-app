# Former ski hills · lane 9 replay

From the repository root, run `python3 scripts/check_snowrecon_b71_r9.py` for the offline check. It rebuilds all connected combinations from the adjacency lists, hashes their unions against the Run 156 reservations and verifies each rejection. Run `node tests/test_snowrecon_b71_r9.cjs` with Playwright, Chrome and WebKit installed.

## Reading the ledger

Each bounds record uses zero-based indices into its eligible lot hashes. Each test contains the connected indices, the maximum possible straight span after a 10 m inset, and a generous native relief ceiling in metres. A null ceiling cannot reject a set. All connected additions of one or two neighbours through five lots occur in the same enumeration. The fits object uses test positions as keys. A rejected lift has no measured return. Lot distances and line intersections use metres. Layer areas use square metres. Parcel geometries come from the prior hill lots file and the new axiom record.

The capped search retains trials 0–999 in the lane 8 ledger and 1000–2366 in this ledger. The new Axiom window stopped at its first thousand trials after finding qualifying terrain. This cap does not apply to the parcel combinations. A gap polygon marks missing native pixels clipped to remaining land. A dashed window indicates uncertainty without a missing-pixel polygon.

## Measurement order

The measurement modules use the same private cache layout as lane 8 and an empty external SNOWRECON_SCRATCH directory. Keep archive paths outside the checkout. Use the original scope and window files. Rebuilding masks requires the original road snapshot and pinned land layers. Do not substitute current layers for missing pins.

1. In snowrecon_b71_r9_native run capped, baseline and finish_cap. In a new process run fetch9, snow9, run and roads9. Use the frozen window rows as the scratch hills input for fetch9 and snow9. Run replay9, replay_parent and gap_shapes.
2. In snowrecon_b71_r9_cadastre run evidence with the pinned census TopoJSON in scratch as town.topojson. Use only the verified local archive index.
3. In snowrecon_b71_r9_lots run census and subset_bounds. For Axiom run extract9(AX), structures9, screen, ax_census, subset_bounds(True) and alignments. The screen needs the original Niigata land15 pins and source files. Never place arbitrary coordinates.
4. Run snowrecon_b71_r9_report.py. Free disk is logged at measurement time and will differ on a new run. Review changes and scan public files before updating privacy digests.
