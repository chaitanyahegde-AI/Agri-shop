/* Agri Shop - shared front-end helpers */
const AG = {
  green: '#16A34A', dark: '#14532D', brown: '#8B5E3C', amber: '#D97706', light: '#DCFCE7', muted: '#64705F',
  inr(v, d = 0) {
    if (v === null || v === undefined || isNaN(v)) return '₹0';
    return '₹' + Number(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
  },
  toast(title, msg, link) {
    const box = document.getElementById('toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast align-items-center border-0 shadow';
    el.innerHTML = `<div class="toast-header"><span class="me-2">🔔</span><strong class="me-auto">${title}</strong>
      <button type="button" class="btn-close" data-bs-dismiss="toast"></button></div>
      <div class="toast-body">${msg}${link ? ` <a href="${link}">View</a>` : ''}</div>`;
    box.appendChild(el);
    new bootstrap.Toast(el, { delay: 6000 }).show();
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
  // Chart.js defaults matching the design system
  chartDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
    Chart.defaults.color = '#64705F';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.tooltip.backgroundColor = '#172018';
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.scale.grid.color = '#EFEDE5';
    Chart.defaults.elements.line.tension = .35;
    Chart.defaults.maintainAspectRatio = false;
  },
  priceChart(canvas, labels, hist, predLabels, pred, current) {
    // history + 30 future days; predictions sit at +7, +15 and +30 days
    const future = pred && pred.length ? Array.from({ length: 30 }, (_, i) => `+${i + 1}d`) : [];
    const all = labels.concat(future);
    const histData = hist.concat(future.map(() => null));
    const predData = all.map(() => null);
    if (pred && pred.length) {
      // predictions are made for the farmer's price; scale them onto the market-price line for the chart
      const lastMarket = hist[hist.length - 1];
      const k = current ? lastMarket / current : 1;
      predData[labels.length - 1] = lastMarket;
      [7, 15, 30].forEach((d, i) => { if (pred[i] != null) predData[labels.length - 1 + d] = Math.round(pred[i] * k); });
    }
    return new Chart(canvas, {
      type: 'line',
      data: {
        labels: all, datasets: [
          { label: 'Market price (₹/quintal)', data: histData, borderColor: AG.dark, backgroundColor: 'rgba(22,163,74,.08)',
            fill: true, pointRadius: 0, borderWidth: 2 },
          { label: 'AI predicted trend', data: predData, borderColor: AG.green, borderDash: [6, 5], pointRadius: 4,
            pointBackgroundColor: '#fff', pointBorderWidth: 2, borderWidth: 2.5, spanGaps: true }
        ]
      },
      options: { interaction: { mode: 'index', intersect: false },
        plugins: { tooltip: { callbacks: { label: c => c.raw === null ? null : `${c.dataset.label}: ${AG.inr(c.raw)}` } } },
        scales: { x: { ticks: { maxTicksLimit: 8 }, grid: { display: false } }, y: { ticks: { callback: v => '₹' + v.toLocaleString('en-IN') } } } }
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
