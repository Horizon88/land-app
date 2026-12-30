// Counts for unopened Swipe lists come from node scripts/research_inventory.cjs --tabs.
// Research counts its own deduplicated footprints instead.
const first = ['top-picks','snowrecon-furano','rankoshi','central-mt','clearwater','west-us',
  'swan-bigbelt','utah','east-or','nevada','alaska'];
const names = {'top-picks':'Top picks','west-us':'MT / ID / WY assemblies',rankoshi:'Rankoshi',
  honshu:'All Honshu',japan:'Original list','hokkaido-batch':'Batch review'};

export function regionTabs(nav, totals, group, lists, active, choose) {
  const row = document.createElement('div');
  row.className = 'plot-regions';
  const chips = document.createElement('div');
  chips.className = 'plot-lists';
  function button(parent,key,label,count,on) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    if (count != null) {
      const n = document.createElement('span');
      n.textContent = count.toLocaleString('en-US');
      b.append(' ',n);
    }
    b.setAttribute('aria-pressed', String(on));
    b.onclick = () => choose(key);
    parent.append(b);
  }
  for (const name of ['Hokkaido','Honshu','USA']) button(row,name,name,totals[name],group===name);
  if (totals.All != null) button(row,'All','All',totals.All,active==='All');
  const rank = ([id]) => first.includes(id) ? first.indexOf(id) : first.length;
  for (const [id,label,count] of lists.sort((a,b)=>rank(a)-rank(b)))
    button(chips,id,names[id] || label,count,id===active);
  nav.replaceChildren(row,chips);
  const current = chips.querySelector('[aria-pressed=true]');
  if (current && current.offsetLeft+current.offsetWidth>chips.clientWidth)
    chips.scrollLeft = current.offsetLeft - (chips.clientWidth-current.offsetWidth)/2;
}
