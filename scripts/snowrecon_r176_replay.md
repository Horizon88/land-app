# Replaying Run 176

Run the portable evidence check with
`PYTHONPATH=scripts python scripts/check_snowrecon_r176.py --graph`.
The checker regenerates Run 174's exact tuple stream and joins its two
unresolved categories to the Run 176 ledger. No local tile cache is needed.

## Scope and outcomes

Use the zero-based tuple index to join bounds and gap trials. Tuple values
are one-based lot indices, zero padded. Subtract one to look up each lot
in the Run 174 census IDs and Run 176 plan keys. Union the key lists to
obtain the set's dependencies. The pre-request inventory records a null
history entry for a reference without a tile digest. A previous digest is
evidence of a previous request even if a local cache file has disappeared.
The first-request queue therefore contains just 45 of 411 keys. It completed
no sets. Run 163 had classified 41 of the other keys as complete and two
as partial. The remaining 323 had prior pins but unknown pixel coverage.
Earlier data and the 45 receipts are never replaced by a later response.

Each bounds row contains tuple index, outcome, measured value and shortfall.
For missing pins, the value is the inset span in metres and there is no
shortfall. The other rows use metres for inset and square metres for union
area. All such roles default to none. The entire permitted union is an
optimistic bound. Removing a lot cannot increase its area or the maximum
span inside its setback. No positive eligibility or capacity is awarded.
The pending table counts unresolved sets requiring each key and those
missing that key alone. These overlapping counts cannot be summed as sites.

Gap trials retain their native outcomes separately from the final status.
Only independent geometry failures close a set. Route means positive
intersection length with an attempted line. No line survived all gates.
The first twenty cards minimize the largest angular excess among sampled
lines. The second twenty minimize conclusive inset shortfall, with road
and snow measured at the nearest permitted footprint point. Both break
ties by tuple index. Neither group is a ranked list of leads.

## Native replay

Use a private scratch directory ending in sr174 for the inherited loader.
Copy the frozen Run 174 files graph167, keys167, snow167, sets.bin, roads,
files, state and native167 there. See the Run 174 reproduction notes.
Use the project environment with PYTHONPATH including scripts and set
SNOWRECON_SCRATCH to this directory. The plan was built before the requests
at #790, with lane 24 at the commit recorded in the plan. Keep the published
plan frozen. Do not rerun acquisition for replay.

Run snowrecon_r176_gap.py, snowrecon_r176_bounds.py and snowrecon_r176.py
in order. The last step checks the shared r176 receipts and bytes, replays
the first ten attempts and recomputes the twenty selected span bounds.
Missing historical pins remain unresolved. No archive request was made.
