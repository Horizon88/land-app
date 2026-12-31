import cards from './land-screen.js';

export const resort = 'operating resort or private club land';
export const unchecked = 'owner not checked';
const weberMatches = new Set(['230440010','230120211','230120138','231280034','231530001']);
const clubLots = new Set(['25033610101010000','25033611101010000','25033614101010000']);
const confirmedBlock = 'MB-25033613101010000-25033624101010000';
const index = new Map(Object.entries(cards).map(([tab,rows]) =>
  [tab,new Map(rows.map(([id,land_status,built_on]) => [id,{land_status,built_on}]))]));

// The Western renderer is also used by separate regional tabs.
const westernTabs = {NV:'nevada',RICH:'rich',TRK:'truckee',HG:'wy-sweep',D2:'base-usfs',NVA:'nvca-assemblies',R2:'r2-shadow'};

export function resortLast(a,b) {
  return Number(a.land_status===resort) - Number(b.land_status===resort);
}

// Keep the source shards and individual terrain gates intact. A partial overlap
// does not establish resort use, and a layout finding need not cover every lot.
export function screenLand(tab,v) {
  const id = v.snowrecon_id || v.id;
  if (tab==='west-us') tab = westernTabs[id?.split('-')[0]] || tab;
  const record = index.get(tab)?.get(id);
  const lots = typeof v.parcel==='string' ? v.parcel.split(/\s*\+\s*/) :
    (v.ids || v.parcels || []).filter(lot => typeof lot==='string');
  const excluded = lot => clubLots.has(lot) || (id?.startsWith('UT-WEBER-') && weberMatches.has(lot));
  const status = v.tier==='not a lead: resort or club land' || lots.some(excluded) ? resort : record?.land_status ?? unchecked;
  v.land_status = status;
  if (record) v.built_on = record.built_on;
  if (lots.length) {
    v.parcel_land_status = Object.fromEntries(lots.map(lot => [lot,
      excluded(lot) || (tab==='owner-windows' && id===confirmedBlock) ? resort : status===resort && lots.length>1 ? unchecked : status]));
  }
  if (status===resort || status===unchecked) {
    const label = status===resort ? 'Not a lead' : 'Owner not checked';
    if (status===resort || v.tier==='pass' || (!v.tier && (v.calibration?.tier==='pass' || v.passed)))
      v.tier = label;
    v.passed = false;
    if (v.calibration && (status===resort || v.calibration.tier==='pass'))
      v.calibration = {...v.calibration,tier:label};
  }
  return v;
}

// Keep negative or inconclusive terrain evidence visible beside the ownership note.
export function landLabel(status, terrain) {
  if (status===resort) return 'Not a lead';
  if (status!==unchecked) return terrain;
  if (!terrain || /^(pass|terrain pass|6 gates verified|owner not checked)$/i.test(terrain))
    return 'Owner not checked';
  return terrain+' · Owner not checked';
}

export function landNotice(status) {
  if (status===resort) return '<div class="snow-metrics" style="color:#b00020;background:#ffffff;font-weight:700">Not a lead: this is already private ski-club or resort land</div>';
  if (status===unchecked) return '<div class="snow-metrics">Owner not checked</div>';
  return '';
}
