const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname,'../docs',name),'utf8');
const bind = new Function(read('decision_buttons.js')+';return bindDecision')();

test('touch drift, compatibility click, cancellation, drag and keyboard',()=>{
  let count=0;
  const button={isConnected:true,style:{},addEventListener(type,fn){this[type]=fn;},
    getBoundingClientRect:()=>({left:0,right:100,top:0,bottom:56})};
  bind(button,()=>count++);
  const point=(x,y)=>({clientX:x,clientY:y,identifier:1});
  const start=()=>button.touchstart({preventDefault(){},touches:[point(50,25)]});
  const end=(x,y)=>button.touchend({touches:[],changedTouches:[point(x,y)]});
  start(); end(70,25);
  button.onclick({pointerType:'touch'});
  button.onclick({sourceCapabilities:{firesTouchEvents:true}});
  assert.equal(count,1);
  start(); button.touchcancel(); end(50,25);
  start(); button.touchmove({touches:[point(50,80)]}); end(50,25);
  start(); end(80,25);
  assert.equal(count,1);
  start(); end(62,35);
  button.onclick({pointerType:'mouse'});
  button.onclick({detail:0});
  assert.equal(count,4);
  button.touchstart({cancelable:false,preventDefault(){assert.fail('noncancelable touch');},touches:[point(50,25)]});
  end(50,25);
  button.onclick({pointerType:'touch'});
  assert.equal(count,5);
});

const html=read('index.html');
function section(a,b){
  const start=html.indexOf(a), end=html.indexOf(b,start);
  assert.ok(start>=0 && end>start);
  return html.slice(start,end);
}
// Run the real queue against controllable conditional transaction receipts.
const setup=new Function('transactWithBaseline',`
  const bookScope='room', bookKey=k=>k, dealKey=u=>u;
  let syncGeneration=1;
  const bookWrites=new Set(), pickRef={}, archRef={}, roomPicks={}, roomArchives={};
  const shortlist={}, archives={}, triaged={}, unstarred=new Set(), unarchOverrides=new Set();
  const DECISIONS={}, canEditBook=()=>true, snowHist=[], snowIdx=0, snowTab='japan';
  const saveDecision=()=>{}, render=()=>{}, reconcilePick=()=>{}, reconcileArchive=()=>{};
  const warning={}, document={getElementById:()=>warning}, setSyncStatus=()=>{};
  const store=new Map(), localStorage={getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v),
    removeItem:k=>store.delete(k),get length(){return store.size},key:i=>[...store.keys()][i]};
  let swipes={};
  ${section('  function sameRecord(', '  // Room caches')}
  ${section('  function pendingBook(', '  function savePendingBook(')}
  ${section('  function isSwipeSkip(', '  function pickSyncPush(')}
  ${section('  function restoreDecision(', '  function snowBack(')}
  return {vote:keep=>snowDecide({u:'plot'},keep), warning, store, archives, shortlist,
          reconnect(){syncGeneration++; swipes=loadSwipes('room'); sendSwipe('plot',swipes.plot);},
          pending:()=>loadSwipes('room').plot};
`);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(){
  const writes=[];
  const api=setup((ref,update)=>new Promise(resolve=>writes.push(room=>{
    const next=update(room);
    resolve({committed:!!next,snapshot:{val:()=>next||room}});
    return next;
  })));
  return {...api,writes};
}
test('a stalled Keep allows local Pass and persists the guarded handoff',async()=>{
  const api=fixture();
  api.vote(true); api.vote(false);
  await tick();
  assert.match(api.warning.textContent,/pending/);
  assert.ok(api.archives.plot);
  assert.equal(api.shortlist.plot,undefined);
  const first=api.pending();
  assert.equal(first.following.length,1);
  assert.equal(api.writes.length,1);
  const room=api.writes.shift()({});
  await tick();
  assert.equal(api.pending().token,first.following[0].token);
  const result=api.writes.shift()(room);
  assert.equal(result.picks.plot,undefined);
  assert.deepEqual(result.archives.plot.tags,['triage-skip']);
  await tick();
  assert.equal(api.store.size,0);
});
test('peer edits block queued changes before or after the first receipt',async()=>{
  for(const early of [true,false]){
    const api=fixture();
    api.vote(false); api.vote(true);
    let room={};
    if(!early){ room=api.writes.shift()(room); await tick(); }
    room.archives={plot:{u:'plot',tags:['peer']}};
    assert.equal(api.writes.shift()(room),undefined);
    await tick();
    assert.match(api.warning.textContent,/another device/);
    assert.equal(api.writes.length,0);
    assert.equal(api.store.size,0);
  }
});
test('reconnect retries a hung write and a late receipt cannot retire the next vote',async()=>{
  const api=fixture();
  api.vote(true); api.vote(false);
  const stale=api.writes.shift();
  api.reconnect();
  const room=api.writes.shift()({});
  await tick();
  const token=api.pending().token;
  stale(room);
  await tick();
  assert.equal(api.pending().token,token);
  assert.deepEqual(api.writes.shift()(room).archives.plot.tags,['triage-skip']);
  await tick();
  assert.equal(api.store.size,0);
});
