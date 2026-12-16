"""Completeness rules shared by the Thai scrapers that feed th_daily's replace-all merges.

A province with an "error" in its scrape health is not merged, because the merge replaces every row of
the source and a partial snapshot would read as delistings. That guard exists to stop wipes, so it
must still catch a page that did not load, an empty answer or a big gap. It must not catch the few
rows that pagination drift and duplicates cost on a portal with a thousand listings: on 2026-12-15
DotProperty was refused for 523 of 526 in Krabi and PropertyHub had been refused for 8 days running.
"""

# a gap this small is drift (a listing added or removed mid-scrape, a duplicate across pages), not a broken scrape
SHORT_PCT = 0.02
SHORT_ROWS = 5

def allowed_gap(listed, pct=SHORT_PCT, rows=SHORT_ROWS):
    # a few rows, but on a small province (Ranong lists 4) at most about a tenth of it, and at least one
    return max(int(listed * pct), min(rows, max(1, listed // 10)))

def shortfall(listed, found, what="unique listings", pct=SHORT_PCT, rows=SHORT_ROWS):
    """An error string when `found` falls short of `listed` by more than drift explains, else None.
    Finding more than listed (a listing added mid-scrape) is fine."""
    if not listed:
        return None
    if found <= 0:
        return f"expected {listed} {what}, found none"
    if found < listed - allowed_gap(listed, pct, rows):
        return f"expected {listed} {what}, found {found}"
    return None

def gap_note(listed, found):
    """The tolerated gap, for the health record (None when there is none)."""
    if listed and found < listed:
        return f"{listed - found} of {listed} listed not found (within drift)"
    return None
