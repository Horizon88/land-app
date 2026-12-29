const test = require('node:test');
const assert = require('node:assert/strict');
const {rows} = require('../docs/nevada/index.json');

test('Nevada uses the western map without adding to the original deck', async () => {
  const {register} = await import('../docs/nevada/deck.js');
  const westRows = [{snowrecon_id:'WEST-existing'}], snowValues = new Map();
  const [load, plots, tabs, evidence] = register(
    async () => {}, () => westRows, () => [{id:'west-us'}],
    () => 'Pilot estimates', () => '', () => ({
      readJSON:async path => {
        assert.equal(path,'nevada/index.json');
        return {rows};
      },
      westernListing:v=>v, westRows, snowValues
    })
  );
  await load();
  assert.deepEqual(plots('west-us'),[{snowrecon_id:'WEST-existing'}]);
  assert.equal(plots('nevada').length,rows.length);
  assert.deepEqual(tabs().map(t=>t.id),['nevada','west-us']);
  for(const row of plots('nevada')){
    assert.equal(row.deck,'west-us');
    assert.equal(row.westGeometry.type,'Polygon');
    const v=snowValues.get(row.snowrecon_id);
    assert.ok(evidence(row).includes(v.tier.toUpperCase()));
    if(v.binding_gate) assert.ok(evidence(row).includes('Binding gate '+v.binding_gate));
    if(v.passed) assert.match(evidence(row),/TERRAIN PASS/);
    if(v.snowrecon_id==='NV-HUMBOLDT-4014113') {
      assert.match(evidence(row),/return 145\.63569963221198 m — 4\.36430036778802 m under 150 m, still unverified/);
      assert.doesNotMatch(evidence(row),/included by discretion/);
    }
  }
});
