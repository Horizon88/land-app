// Register a separate Plot Swipe tab while sharing Western filters, notes and decisions.
export function register(load, base, catalog, context) {
  let request;
  async function loadSweep() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const [baseDeck, delta] = await Promise.all([
      readJSON('snowrecon_us/wy-sweep/index.json'),
      readJSON('snowrecon_us/wy-sweep/rescreen.json').catch(()=>null),
    ]);
    const rows = baseDeck.rows.concat(delta?.rows || []);
    rows.forEach(({geometry, neighbors, ...v}, index) => {
      v.deck_rank = index + 1;
      v.wySweep = true;
      snowValues.set(v.snowrecon_id, v);
      westRows.push({...westernListing(v), westGeometry:geometry, westNeighbors:neighbors, wySweep:true});
    });
  }
  function plots(tab) {
    if (tab === 'wy-sweep') return base('west-us').filter(r => r.wySweep);
    if (tab === 'west-us') return base(tab).filter(r => !r.wySweep);
    return base(tab);
  }
  function tabs() {
    const list = catalog();
    list.splice(list.findIndex(t => t.id === 'west-us'), 0,
      {id:'wy-sweep', label:'Wyoming high ground', rows:plots('wy-sweep')});
    return list;
  }
  return [() => Promise.allSettled([load(), request ||= loadSweep()]), plots, tabs];
}
