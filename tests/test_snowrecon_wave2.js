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
