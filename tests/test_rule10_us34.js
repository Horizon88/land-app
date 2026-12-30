const test=require('node:test');
const assert=require('node:assert/strict');

test('Rule 10 leaves existing screens intact and sorts a triggered site last',async()=>{
  const {default:cards}=await import('../docs/snowrecon_us/rule10-us34/cards.js');
  const deck=await import('../docs/snowrecon_decks.js');
  const national=await import('../docs/snowrecon_us/land-status.js');
  for (const id of Object.keys(cards)) {
    const tab=id.startsWith('NV-')?'nevada':'warners-east-cascades';
    const row={id,tier:'unverified'};
    const expected=national.screenLand(tab,{...row});
    assert.deepEqual(deck.screenLand(tab,{...row}),expected);
    assert.equal(expected.land_status,cards[id].land_status);
    const original=cards[id].land_status;
    try {
      cards[id].land_status=national.resort;
      const screened=deck.screenLand(tab,{...row});
      assert.equal(screened.land_status,national.resort);
      assert.equal([screened,expected].sort(deck.resortLast)[1],screened);
    } finally {cards[id].land_status=original;}
  }
});
