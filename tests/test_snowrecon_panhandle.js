const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function westernMap() {
  const window = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../docs/snowrecon_map.js'),'utf8'),{window});
  return window.SnowReconMap;
}

const sources = {'#snowrecon-west-us':'snowrecon_us/panhandle/index.json'};

test('Western ranks combine tiers and leave other tabs alone', async () => {
  const rows = ['a','b','c'].map(snowrecon_id => ({snowrecon_id,deck:'west-us'}));
  const facts = new Map([['a',{passed:true}],['b',{calibration:{tier:'near'}}],['c',{passed:false}]]);
  const other = {deck:'ruby',deck_rank:1};
  rows.push(other);
  let request;
  const read = async name => {
    request = name;
    return {rows:['pass','near','unverified'].map(tier => ({snowrecon_id:tier,tier,deck:'west-us'}))};
  };
  await westernMap().appendNorthwest(read,sources,rows,facts,v=>({...v}));
  assert.equal(request,sources['#snowrecon-west-us']);
  const ranked = rows.filter(r=>r.deck==='west-us').sort((a,b)=>a.deck_rank-b.deck_rank);
  assert.deepEqual(ranked.map(r=>r.snowrecon_id),['pass','a','near','b','unverified','c']);
  ranked.forEach((r,i)=>assert.equal(facts.get(r.snowrecon_id).deck_rank,i+1));
  assert.equal(other.deck_rank,1);
});

test('Missing Northwest shard preserves the Western deck', async () => {
  const rows = [{snowrecon_id:'existing'}];
  await westernMap().appendNorthwest(async()=>{throw Error('offline')},sources,rows);
  assert.deepEqual(rows,[{snowrecon_id:'existing'}]);
});
