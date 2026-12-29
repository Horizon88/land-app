'use strict';
const choose = document.getElementById('plot');
const detail = document.getElementById('detail');
const fmt = (v, digits = 1) => v == null ? '—' : v.toFixed(digits);
const route = v => v == null ? 'no connection found' : fmt(v) + ' m';

function renderEvidence(id, card) {
  const {floor_evidence, base_usfs: base} = card;
  const rows = Object.entries({...floor_evidence, East: card.east_100}).map(([name, fit]) =>
    `<tr><th scope="row">${name}</th><td>${fit.n}</td><td>${fmt(fit.r2, 2)}</td>
    <td>${fit.floor_m == null ? '—' : fmt(fit.floor_m, 0) + ' ± ' + fmt(fit.se_m, 0)}</td></tr>`
  ).join('');
  detail.innerHTML = `<p><a href="../index.html?plot=${id}#snowrecon-bitterroot">View parcel on map</a></p>
    <small>Diagnostic only · private grade unchanged</small>
    <table><thead><tr><th>Fit</th><th>Sites</th><th>R²</th><th>Floor (m)</th></tr></thead>
    <tbody>${rows}</tbody></table>`;
  if (!base) {
    detail.insertAdjacentHTML('beforeend', '<p>No adjoining USFS land within 1 m.</p>');
    return;
  }
  detail.insertAdjacentHTML('beforeend', `<h3>base-usfs · permit required</h3>
    <p>Terrain on Bitterroot NF; commercial use needs a USFS outfitter-guide special-use permit; over-snow designation ${base.osv_status}.</p>
    <p>Above East · ${fmt(base.public_vert_above_floor_m)} m vertical · ${fmt(base.public_ski_ac_above_floor)} skiable acres</p>
    <p>Longest steep run · ${fmt(base.public_steep_max_run_m)} m<br>
    Return to base · ${fmt(base.public_return_m)} m drop<br>
    Starting above East · ${fmt(base.public_return_from_above_floor_m)} m drop</p>
    <p>Cat ≤25° · ${route(base.cat_m)}<br>Tracked ≤15° · ${route(base.tracked_m)}</p>
    <small>Wilderness boundary · ${fmt(base.wilderness_m)} m away</small>`);
}

fetch('evidence/index.json').then(response => response.json()).then(({cards, counts}) => {
  document.getElementById('summary').textContent =
    counts.adjoining + ' cards adjoin USFS land. ' + counts.vertical +
    ' have at least 150 m of public vertical above the East estimate. Of those, ' +
    counts.return_to_base + ' have a return of at least 150 m and ' + counts.corridor +
    ' also have a potential corridor. Only ' + counts.corridor_with_return_from_above +
    ' have both a corridor and a return starting above the estimate. Cards may share parcels.';
  choose.replaceChildren(...Object.keys(cards).map(id => new Option(id.slice(3).replace('-', ' + '), id)));
  const referring = document.referrer && new URL(document.referrer);
  const plot = referring && referring.origin === location.origin && referring.searchParams.get('plot');
  const requested = location.hash.slice(1) || plot;
  choose.value = Object.hasOwn(cards, requested) ? requested : 'BR-13136604101030000';
  choose.disabled = false;
  choose.onchange = () => {
    history.replaceState(null, '', '#' + choose.value);
    renderEvidence(choose.value, cards[choose.value]);
  };
  renderEvidence(choose.value, cards[choose.value]);
}).catch(() => { choose.replaceChildren(new Option('Evidence unavailable')); });
