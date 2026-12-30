import {landLabel} from '../snowrecon_us/land-status.js';
// Temporary adapter for the Western pilot until the shared deck registry lands.
// Reuse its listing, planner, map and saved-plot paths. Only the tab is separate.
export function register(load, base, catalog, metrics, land, context) {
  const isNV = row => row.nevada != null;
  async function loadDecks() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const nevada = Promise.all([
      readJSON('nevada/index.json'),
      readJSON('nevada/terrain_shadow.json').catch(() => ({rows:[]}))
    ]).then(([baseDeck, shadow]) => {
      for (const {geometry, ...v} of [...baseDeck.rows, ...shadow.rows]) {
        if (v.shadow_only) {
          if (!v.terrain_ready || v.passed || v.tier !== 'unverified' || v.lot_count >= 10) continue;
          Object.assign(v, {floor_verdict:'unverified', floor_m:null, se_m:null, private_days:null,
            vert_above_snowline_m:null, osm_road_m:v.road_m, osm_road_class:'TIGER road'});
        }
        const calibration = {
          tier:v.tier, n:v.floor_stations, floor_m:v.floor_m, se_m:v.se_m,
          gates:{
            capacity:{value:v.private_days, threshold:3, pass:v.gates.capacity},
            floor:{value:v.vert_above_snowline_m, threshold:150,
              margin:v.vert_above_snowline_m==null?null:v.vert_above_snowline_m-150}
          }
        };
        const data = {...v, calibration, deck:'west-us'};
        snowValues.set(v.snowrecon_id, data);
        westRows.push({...westernListing(data), westGeometry:geometry, nevada:data});
      }
    });
    await Promise.allSettled([load(), nevada]);
  }
  function plots(tab) {
    if (tab === 'nevada') return base('west-us').filter(isNV);
    if (tab === 'west-us') return base(tab).filter(r => !isNV(r));
    return base(tab);
  }
  function tabs() {
    const result = catalog();
    result.splice(result.findIndex(t => t.id === 'west-us'), 0,
      {id:'nevada', label:'Nevada mountains', rows:plots('nevada')});
    return result;
  }
  function shortfallNote(v) {
    if (!['discretion','unverified'].includes(v.tier)) return '';
    const missed = Object.keys(v.gates).find(k => v.gates[k] === false);
    if (!missed) return '';
    const [label, value] = {
      intermediate:['return',v.return_15_25_m],
      vertical:['relief',v.drop],
      floor:['above-floor vertical',v.vert_above_snowline_m]
    }[missed];
    const digits = (String(value).split('.')[1] || '').length;
    const shortfall = (150-value).toFixed(digits);
    const reason = v.tier === 'discretion' ? 'included by discretion' : 'still unverified';
    return `<div>${label} ${value} m — ${shortfall} m under 150 m, ${reason}</div>`;
  }
  function evidence(row) {
    const v = row.nevada;
    if (!v) return metrics(row);
    if (v.shadow_only) {
      const label = v.shadow ? 'R2 shadow only · '+v.shadow_tier+' · floor '+v.shadow.floor_m+
        ' m · supported vertical '+v.shadow.vert_above_floor_m+' m · capacity '+
        v.shadow.days_without_refill+' days' : 'No qualified R2 fit';
      return `<section class="snow-metrics nv-terrain"><strong class="snow-flag">UNVERIFIED</strong>
        <div>terrain passes; no R0 snow floor</div>
        <div>${v.lot_count} ${v.lot_count === 1 ? 'lot' : 'lots'} · ${v.parcel}</div>
        <div>Relief ${v.drop} m · 15–25° return ${v.return_15_25_m} m</div>
        <div>TIGER road ${v.road_m.toFixed(1)} m · snowcat route ${v.cat.km} km</div>
        <div>R0 capacity unknown · ${label}</div>
        <small>Title, winter access and permits remain unverified.</small></section>`;
    }
    const lots = v.parcel_shapes.length;
    const days = v.private_days == null ? 'unverified' : v.private_days.toFixed(2)+' days';
    const edge = [v.usfs_adjacent && 'USFS', v.blm_adjacent && 'BLM'].filter(Boolean).join(' + ');
    const badge = text => `<strong class="snow-flag">${text}</strong>`;
    const header = `<div class="snow-metrics">${badge(landLabel(row.land_status,v.passed ? 'TERRAIN PASS' : v.tier.toUpperCase()))}
      ${v.binding_gate ? ' · Binding gate '+v.binding_gate : ''}
      <div>${lots} ${lots === 1 ? 'lot' : 'lots'} · ${v.parcel}</div>
      ${shortfallNote(v)}
      <div>4 riders above snow line · ${days} · 3-day minimum</div>
      <div>${edge ? edge+' within 50 m · ' : ''}Storm station ${v.station_km} km away</div>
      <div>Tracked SxS ${v.tracked.feasible?'✓':'✗'} · T-bar ${v.lift?'✓':'✗'} · top 150 m snow test</div>
      <small>The planner also checks T-bar feasibility and land restrictions. Title, access and permits remain unverified.</small></div>`;
    return header + metrics(row).replace('Pilot estimates','Pilot estimates · '+v.pilot_capacity_days+' days for 12 riders, whole site');
  }
  function publicLand(v) {
    if (v.deck === 'west-us' && v.snowrecon_id?.startsWith('NV-'))
      return 'PAD-US fee overlap ≤1%. Private status, restrictions, winter access and permits unverified.';
    return land(v);
  }
  return [loadDecks, plots, tabs, evidence, publicLand];
}
