// Keep the Western map, decisions and pin storage. Show measured precision on this tab.
export function register(load, base, catalog, planner, discretion, context) {
  const id = 'nvca-assemblies';
  let summary, request;
  async function readAssemblies() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows, ...report} = await readJSON('snowrecon_us/nvca-assemblies/index.json');
    summary = report;
    rows.forEach(({geometry, neighbors, ...v}, i) => {
      v.deck_rank = i + 1;
      snowValues.set(v.snowrecon_id, v);
      westRows.push({...westernListing(v), westGeometry:geometry, westNeighbors:neighbors, nvAssembly:true});
    });
  }
  function plots(tab) {
    if (tab === id) return base('west-us').filter(r => r.nvAssembly);
    if (tab === 'west-us') return base(tab).filter(r => !r.nvAssembly);
    return base(tab);
  }
  function tabs() {
    return [...catalog(), {id, label:'Nevada assemblies', rows:plots(id)}];
  }
  function note(v) {
    if (!v.snowrecon_id?.startsWith('NVA-') || !v.calibration?.shortfall) return discretion(v);
    const {gate, value, threshold, margin} = v.calibration.shortfall;
    const metric = {floor:'Vertical above floor', vertical:'Relief', intermediate:'Return'}[gate];
    const status = v.tier === 'discretion' ? 'included by discretion' : 'unverified';
    return metric+' '+value+' m — '+(-margin)+' m under '+threshold+' m, '+status;
  }
  function panel(deck, row) {
    const html = planner(deck, row);
    if (context().tab() !== id || !summary) return html;
    const v = row && context().snowValues.get(row.snowrecon_id);
    const measured = v ? '<div>Vertical above floor '+(v.vert_above_snowline_m == null ? 'unverified' :
      v.vert_above_snowline_m+' m')+' · Return '+v.return_15_25_m+' m</div>' : '';
    return html + '<section class="snow-planner" id="nvAssemblyResults">'+measured+
      summary.screened+' assemblies screened · '+summary.passes+' pass rows · '+
      summary.distinct_pass_sites+' distinct pass sites · '+summary.tiers.discretion+' discretion · '+
      '<a href="snowrecon_us/nvca-assemblies/report.json">Assembly evidence</a></section>';
  }
  return [() => Promise.allSettled([load(), request ||= readAssemblies()]), plots, tabs, panel, note];
}
