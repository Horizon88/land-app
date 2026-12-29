const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

test('Western shards preserve ranks within tiers and survive either missing file', async () => {
  const window = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_map.js'), 'utf8'), {window});
  const files = {'#snowrecon-west-us':['first','second']};
  const input = {first:[{passed:false},{passed:true}],second:[{wave:2,tier:'pass'},{wave:2,tier:'near'}]};
  for (const missing of [null,'first','second']) {
    const {rows} = await window.SnowReconMap.westernDeck(async name => {
      if (name === missing) throw Error('missing');
      return {rows:input[name]};
    },files);
    const expected = [input.first[1],...input.second,input.first[0]].filter(v =>
      !missing || !input[missing].includes(v));
    assert.deepEqual(Array.from(rows),expected);
    rows.forEach((v,i) => assert.equal(v.deck_rank,i+1));
  }
});

test('A first-screen adjustment preserves the original link and parcel exactly once', async () => {
  const window = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../docs/snowrecon_map.js'), 'utf8'), {window});
  const geometry = {type:'Polygon'};
  const first = {rows:[{snowrecon_id:'legacy',area:'test',geometry,passed:false}]};
  const second = {rows:[{tier:'near'},{tier:'pass'}],adjustments:{legacy:{tier:'discretion'}}};
  const {rows} = await window.SnowReconMap.westernDeck(async key => ({first,second})[key],
    {'#snowrecon-west-us':['first','second']});
  assert.deepEqual(Array.from(rows,v=>v.tier),['pass','discretion','near']);
  assert.equal(rows[1].snowrecon_id,'legacy');
  assert.equal(rows[1].parcels[0],geometry);
  assert.equal(rows[1].passed,false);
});


test('calibrated Valley County data supersedes the original Wave 2 adjustment',async ()=>{
  const window={};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../docs/snowrecon_map.js'),'utf8'),{window});
  const {rows}=await window.SnowReconMap.westernDeck(async key=>JSON.parse(fs.readFileSync(path.join(__dirname,'../docs',key))),
    {'#snowrecon-west-us':['snowrecon_inholdings.json','snowrecon_us/wave2/plots.json']});
  const matches=rows.filter(r=>r.parcel==='RP17N02E150005');
  assert.equal(matches.length,1);
  const v=matches[0];
  assert.equal(v.calibration.shortfall.value,v.return_15_25_m);
  assert.equal(v.calibration.tier,'discretion');
  assert.equal(v.discretion,undefined);
  assert.equal(v.passed,false);
});
