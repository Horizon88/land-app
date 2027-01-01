# Former ski areas · lane 7 replay

Run `python3 scripts/check_snowrecon_b71_r7.py` from the repository root
for the offline audit. It checks the frozen windows, parcel hashes against
Run 153, input digests, gate outcomes and the return gaps. The browser test
is `node tests/test_snowrecon_b71_r7.cjs`.

The field build needs the local SnowRecon caches, the two commits named in
the scope, the Chubu OSM extract and a private scratch directory. Its disk
inventory is machine-specific. The public inventory records each path by
digest. An inaccessible path stays unknown. Never download cadastral data
for this build. Leave the frozen scope untouched.

With scripts on PYTHONPATH, run the following stages in order. The source
and tile stages can request public data on cache misses. Check free space
first and run one stage at a time. Compare source hashes to the ledger
before accepting a replay. A new inventory or a changed cache can alter
the archive and budget counts.

```sh
set -e
export PYTHONPATH="scripts:${PYTHONPATH}"
for stage in archives land tiles snow measure road controls cover
do
    python3 "scripts/snowrecon_b71_r7_${stage}.py"
done
python3 -c 'from snowrecon_b71_r7_cover import structures, forest, cover; structures(); forest(); cover()'
python3 -c 'from snowrecon_b71_r7_measure import repeat; repeat()'
python3 scripts/snowrecon_b71_r7_report.py
```

The native replay compares full result fingerprints for the terrain
survivor and ten closest measured misses. Parcel coverage is tested on
the reference return of each qualifying alignment. A gap in the union
of all intersecting lots also rules out every smaller combination of
those lots. This conclusion applies to the tested routes only.
