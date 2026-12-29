// Register in Plot Swipe so any eligible rows use the existing Western cards.
export function register(load, base, catalog, planner, context) {
  const id = 'sierra-west';
  let report;
  async function loadWest() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows} = await globalThis.SnowReconMap.westernDeck(readJSON, {
      '#snowrecon-west-us': ['snowrecon_us/sierra-west/plots.json']
    });
    for (const {geometry, ...v} of rows) {
      snowValues.set(v.snowrecon_id, v);
      westRows.push({...westernListing(v), westGeometry: geometry, sierraWest: true});
    }
    report = await readJSON('snowrecon_us/sierra-west/report.json');
  }
  function plots(tab) {
    if (tab === id) return base('west-us').filter(r => r.sierraWest);
    if (tab === 'west-us') return base(tab).filter(r => !r.sierraWest);
    return base(tab);
  }
  function tabs() {
    return [...catalog(), {id, label: 'Sierra West', rows: plots(id)}];
  }
  function summary(deck, row) {
    const panel = planner(deck, row);
    if (context().tab() !== id || !report || plots(id).length) return panel;
    return panel + `<section id="sierraResult"><h3>Sierra West · No qualifying plots</h3>
      <p>${Number(report.screened)} records screened. Neither private candidate reached 150 m above the snow floor.</p>
      <a href="snowrecon_us/sierra-west/report.json">Screening results</a></section>`;
  }
  return [() => Promise.allSettled([load(), loadWest()]), plots, tabs, summary];
}
