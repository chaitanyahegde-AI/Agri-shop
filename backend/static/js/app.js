/* Agri Shop - shared front-end helpers */
const AG = {
  green: '#2E7D32', dark: '#1B5E20', leaf: '#43A047', brown: '#795548', gold: '#B7791F', sky: '#0B6BA8',
  light: '#E3F2DF', muted: '#56624F',
  inr(v, d = 0) {
    if (v === null || v === undefined || isNaN(v)) return '₹0';
    return '₹' + Number(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
  },
  esc(s) { const d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML; },
  toast(title, msg, link) {
    const box = document.getElementById('toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast align-items-center border-0 shadow';
    el.setAttribute('role', 'status');
    el.innerHTML = `<div class="toast-header"><i class="bi bi-bell me-2 text-success"></i><strong class="me-auto">${AG.esc(title)}</strong>
      <button type="button" class="btn-close" data-bs-dismiss="toast" aria-label="Close"></button></div>
      <div class="toast-body">${AG.esc(msg)}${link ? ` <a href="${AG.esc(link)}">Open</a>` : ''}</div>`;
    box.appendChild(el);
    new bootstrap.Toast(el, { delay: 7000 }).show();
  },
  async api(url, opts = {}) {
    const res = await fetch(url, Object.assign({ credentials: 'same-origin' }, opts));
    let data = {};
    try { data = await res.json(); } catch (e) { data = { error: 'Unexpected server response' }; }
    if (!res.ok) throw new Error(data.error || ('Request failed: ' + res.status));
    return data;
  },
  postJSON(url, body) {
    return AG.api(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  },
  chartDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif';
    Chart.defaults.font.size = 13;
    Chart.defaults.color = '#3F4A3B';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
    Chart.defaults.plugins.tooltip.backgroundColor = '#FFFFFF';
    Chart.defaults.plugins.tooltip.titleColor = '#1F2A1F';
    Chart.defaults.plugins.tooltip.bodyColor = '#1F2A1F';
    Chart.defaults.plugins.tooltip.borderColor = '#C8E6C9';
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.scale.grid.color = '#EDF0E6';
    Chart.defaults.elements.line.tension = .25;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.animation = false;
  },
  // Weekly mandi price + forecast with the likely range (shaded).  d = {labels, prices, forecast?, low?, high?}
  forecastChart(canvas, d) {
    if (!canvas || !d || !d.labels || !d.labels.length) return null;
    const sets = [{ label: 'Mandi price (₹/quintal)', data: d.prices, borderColor: AG.dark, backgroundColor: AG.dark,
      pointRadius: 0, pointHoverRadius: 4, borderWidth: 2.5, spanGaps: true, order: 1 }];
    if (d.forecast) {
      sets.push({ label: 'Likely range', data: d.high, borderColor: 'transparent', backgroundColor: 'rgba(67,160,71,.16)',
        pointRadius: 0, fill: '+1', order: 3 });
      sets.push({ label: '_low', data: d.low, borderColor: 'transparent', pointRadius: 0, fill: false, order: 4 });
      sets.push({ label: 'Forecast', data: d.forecast, borderColor: AG.leaf, backgroundColor: '#fff', borderDash: [7, 5],
        pointRadius: 5, pointBorderWidth: 2.5, borderWidth: 2.5, order: 2 });
    }
    return new Chart(canvas, {
      type: 'line', data: { labels: d.labels, datasets: sets },
      options: { interaction: { mode: 'index', intersect: false },
        plugins: { legend: { labels: { filter: i => !i.text.startsWith('_') } },
          tooltip: { callbacks: { label: c => (c.raw === null || c.dataset.label.startsWith('_')) ? null :
            (c.dataset.label === 'Likely range' ? `Likely range: ${AG.inr(d.low[c.dataIndex])} – ${AG.inr(c.raw)}` : `${c.dataset.label}: ${AG.inr(c.raw)}`) } } },
        scales: { x: { ticks: { maxTicksLimit: 8, autoSkip: true }, grid: { display: false } },
          y: { ticks: { callback: v => '₹' + Number(v).toLocaleString('en-IN') } } } }
    });
  },
  // Weekly mandi arrivals (tonnes) as bars. d = {labels, arrivals}
  arrivalsChart(canvas, d) {
    if (!canvas || !d || !d.labels || !d.labels.length) return null;
    return new Chart(canvas, {
      type: 'bar', data: { labels: d.labels, datasets: [{ label: 'Produce reaching the mandis (tonnes per week)',
        data: d.arrivals, backgroundColor: 'rgba(121,85,72,.55)', borderRadius: 3 }] },
      options: { plugins: { legend: { display: true } }, scales: { x: { ticks: { maxTicksLimit: 8 }, grid: { display: false } },
        y: { ticks: { callback: v => Number(v).toLocaleString('en-IN') + ' t' } } } }
    });
  }
};
AG.chartDefaults();

// real-time notifications (Socket.IO)
if (window.io) {
  try {
    AG.socket = io();
    AG.socket.on('notification', n => {
      AG.toast(n.title, n.message, n.link);
      const pip = document.getElementById('notif-pip');
      if (pip) pip.textContent = (parseInt(pip.textContent || '0') + 1);
    });
  } catch (e) { console.warn('Socket.IO unavailable', e); }
}

// confirm dialogs for destructive buttons:  <button data-confirm="Are you sure?">
document.addEventListener('submit', e => {
  const btn = e.submitter;
  const msg = (btn && btn.dataset.confirm) || e.target.dataset.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
});
