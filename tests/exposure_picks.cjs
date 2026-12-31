const assert = require('node:assert/strict');
const picks = require('../data/snowrecon_us_picks.json');
const blocks = require('../docs/snowrecon_us/owner-blocks/layouts.json').rows;
(async () => {
  const {screenLand, resortLast, resort, landLabel} = await import('../docs/snowrecon_us/land-status.js');
  const {default: evidence} = await import('../docs/snowrecon_us/land-screen.js');
  const rows = picks.map(p => {
    const row = blocks.find(b => b.parcel.split(/\s*\+\s*/).sort().join('+') === [...p.lots].sort().join('+'));
    assert.ok(row && row.same_owner);
    return screenLand('owner-blocks', structuredClone(row));
  });
  const rejected = rows[1];
  assert.ok(evidence['owner-blocks'].some(([id, status]) => id===rejected.snowrecon_id && status===resort));
  assert.equal(landLabel(rejected.land_status, 'pass').toLowerCase() + ': resort or club land', picks[1].expected);
  assert.equal(rejected.passed, false);
  assert.notEqual(rows[0].land_status, resort);
  assert.equal(rows.reverse().sort(resortLast).at(-1), rejected);
})();
