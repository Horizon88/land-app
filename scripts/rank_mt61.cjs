// Extend #461's replay without changing scoring or the source tree.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs']).toString()
  .replace(/^const sha=.*$/m, 'const sha="'+sha+'";').replace('.slice(0,5)', '.slice(0,210)');
const output={
  error:console.error,
  log(text){
    const replay=JSON.parse(text);
    assert.equal(replay.sites.length,210);
    if(process.argv.includes('--verify')){
      const pin=require('../data/snowrecon_us_rank_mt61/ranking.json');
      assert.equal(pin.sha,replay.sha);
      assert.deepEqual(replay.sites.filter(s=>[174,175,176,177,179,181,182,185,186,189,191,193,194,203,204,205,206,207].includes(s.rank)),pin.sites);
      console.log('Montana ranks match the pinned replay.');
    }else console.log(text);
  }
};
new Function('require','console',src)(require,output);
