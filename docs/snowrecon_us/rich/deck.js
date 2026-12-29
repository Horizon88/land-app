// Keep the existing Western renderer and filters. Separate the Rich inventory.
export function register(load, base, catalog, context) {
  async function loadRich() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows} = await globalThis.SnowReconMap.westernDeck(readJSON, {
      '#snowrecon-west-us':['snowrecon_us/rich/plots.json']
    });
    for (const {geometry, ...v} of rows) {
      snowValues.set(v.snowrecon_id,v);
      westRows.push({...westernListing(v),westGeometry:geometry,rich:true});
    }
  }
  function plots(tab) {
    if (tab === 'rich') return base('west-us').filter(r=>r.rich);
    if (tab === 'west-us') return base(tab).filter(r=>!r.rich);
    return base(tab);
  }
  function tabs() {
    const list = catalog();
    list.splice(list.findIndex(t=>t.id==='west-us'),0,
      {id:'rich',label:'Rich County · Monte Cristo',rows:plots('rich')});
    return list;
  }
  return [()=>Promise.allSettled([load(), loadRich()]), plots, tabs];
}
