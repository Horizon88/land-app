// Extend #461's replay without changing scoring or the source tree.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs']).toString()
  .replace(/^const sha=.*$/m, 'const sha="'+sha+'";').replace('.slice(0,5)', '.slice(0,260)');
const output={
  error:console.error,
  log(text){
    const replay=JSON.parse(text);
    assert.equal(replay.sites.length,260);
    if(process.argv.includes('--verify')){
      const pin=require('../data/snowrecon_us_rank_mt63/ranking.json');
      assert.equal(pin.sha,replay.sha);
      assert.deepEqual(replay.sites.filter(s=>[214,215,216,217,218,223,227,228,229,232,233,234,235,238,241,242,247,248,249,250,254,255,258].includes(s.rank)),pin.sites);
      console.log('Montana ranks match the pinned replay.');
    }else console.log(text);
  }
};
new Function('require','console',src)(require,output);
