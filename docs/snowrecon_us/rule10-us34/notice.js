import cards from './cards.js';

export function rule10Notice(id,escape) {
  const card=cards[id];
  if(!card) return '';
  const rows=Object.entries(card.lots);
  const distance=Math.min(...rows.map(([,r])=>r.ski.distance_m));
  const issues=[...new Set(rows.flatMap(([,r])=>[...r.triggers,...r.unresolved]))];
  const lines=rows.map(([lot,r])=>{
    const {assessor:a,community:c,subdivision:s}=r;
    const values=a.account_assessments_usd??[a.assessed_value_usd];
    const amounts=values.map(v=>v==null?'unknown':'$'+v.toLocaleString('en-US')).join(' and ');
    const zones=c.zone_codes?.join(', ')||'unverified';
    const built=a.built_on==null?'building unknown':a.built_on?'built on':'no building recorded';
    const flag=r.unresolved.includes('high assessed value, review improvements')?' · high assessed value, review improvements':'';
    return '<p>'+escape(lot+flag+' · '+a.owner_class+' · '+built+' · assessed '+amounts+
      ' · zoning '+zones+' · '+s.under_2ha+' of '+s.within_500m+' nearby lots under 2 ha')+'</p>';
  }).join('');
  return `<details class="snow-metrics" data-rule10-us34="${id}">
    <summary>Resort or club check · ${escape(card.outcome)} · ${rows.length} lots</summary>
    <p>${escape(issues.join(' · '))}</p>
    <p>Nearest mapped winter sports boundary across these lots · ${(distance/1000).toFixed(2)} km.
    OpenStreetMap only, ${card.sources.osm_as_of.slice(0,10)}. Direct owner classes exclude affiliate checks.</p>
    ${lines}</details>`;
}
