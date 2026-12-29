// Keep the existing Western renderer and filters. Separate the Truckee inventory.
export function register(load, base, catalog, context) {
  async function loadTruckee() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows} = await globalThis.SnowReconMap.westernDeck(readJSON, {
      '#snowrecon-west-us':['snowrecon_us/truckee/plots.json']
    });
    for (const {geometry, ...v} of rows) {
      snowValues.set(v.snowrecon_id,v);
      westRows.push({...westernListing(v),westGeometry:geometry,truckee:true});
    }
  }
  function plots(tab) {
    if (tab === 'truckee') return base('west-us').filter(r=>r.truckee);
    if (tab === 'west-us') return base(tab).filter(r=>!r.truckee);
    return base(tab);
  }
  function tabs() {
    const list = catalog();
    list.splice(list.findIndex(t=>t.id==='west-us'),0,
      {id:'truckee',label:'Truckee · North Tahoe',rows:plots('truckee')});
    return list;
  }
  return [()=>Promise.allSettled([load(), loadTruckee()]), plots, tabs];
}
