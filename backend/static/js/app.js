/* Agri Shop - shared front-end helpers */
const AG = {
  green: '#14532D', dark: '#0E3F22', leaf: '#16A34A', brown: '#A16207', gold: '#B45309', sky: '#2563EB',
  light: '#DCFCE7', muted: '#64748B',
  inr(v, d = 0) {
    if (v === null || v === undefined || isNaN(v)) return '₹0';
    return '₹' + Number(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
  },
  esc(s) { const d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML; },
  toast(title, msg, link) {
    const box = document.getElementById('toasts');
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'toast align-items-center';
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
  // vertical gradient fill for area/bar charts
  fade(hex, a1 = .35, a2 = 0) {
    const rgb = hex.match(/\w\w/g).map(x => parseInt(x, 16)).join(',');
    return ctx => {
      const { chart } = ctx, area = chart.chartArea;
      if (!area) return `rgba(${rgb},${a1})`;
      const g = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
      g.addColorStop(0, `rgba(${rgb},${a1})`); g.addColorStop(1, `rgba(${rgb},${a2})`);
      return g;
    };
  },
  // text in the middle of a doughnut: options.plugins.centerText = {value, label}
  centerPlugin: {
    id: 'centerText',
    afterDraw(chart, _a, o) {
      if (!o || o.value === undefined) return;
      const m = chart.getDatasetMeta(0).data[0]; if (!m) return;
      const { ctx } = chart; ctx.save(); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillStyle = '#0F172A'; ctx.font = '700 22px Inter, system-ui, sans-serif'; ctx.fillText(o.value, m.x, m.y - 8);
      ctx.fillStyle = '#64748B'; ctx.font = '500 11px Inter, system-ui, sans-serif'; ctx.fillText(o.label || '', m.x, m.y + 12);
      ctx.restore();
    }
  },
  pct(ctx) { const t = ctx.dataset.data.reduce((a, b) => a + Number(b || 0), 0); return t ? Math.round(ctx.raw * 100 / t) + '%' : ''; },
  chartDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = '"Inter", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    Chart.defaults.font.size = 12;
    Chart.defaults.color = '#64748B';
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 10;
    Chart.defaults.plugins.tooltip.backgroundColor = '#FFFFFF';
    Chart.defaults.plugins.tooltip.titleColor = '#0F172A';
    Chart.defaults.plugins.tooltip.bodyColor = '#334155';
    Chart.defaults.plugins.tooltip.borderColor = '#E5E7EB';
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.scale.grid.color = '#F1F5F9';
    Chart.defaults.elements.line.tension = .25;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.animation.duration = 700;
    Chart.defaults.animation.easing = 'easeOutQuart';
    Chart.defaults.plugins.tooltip.cornerRadius = 10;
    Chart.defaults.plugins.tooltip.titleFont = { weight: '600' };
    Chart.defaults.plugins.legend.labels.padding = 14;
    Chart.defaults.elements.bar.borderRadius = 6;
    Chart.defaults.elements.arc.borderWidth = 2;
    Chart.defaults.elements.arc.borderColor = '#fff';
    Chart.defaults.elements.point.hoverRadius = 5;
    Chart.register(AG.centerPlugin);
  },
  // Weekly mandi price + forecast with the likely range (shaded).  d = {labels, prices, forecast?, low?, high?}
  forecastChart(canvas, d) {
    if (!canvas || !d || !d.labels || !d.labels.length) return null;
    const sets = [{ label: 'Mandi price (₹/quintal)', data: d.prices, borderColor: AG.dark, backgroundColor: AG.fade('#14532D', .18, 0), fill: 'start',
      pointRadius: 0, pointHoverRadius: 4, borderWidth: 2.5, spanGaps: true, order: 1 }];
    if (d.forecast) {
      sets.push({ label: 'Likely range', data: d.high, borderColor: 'transparent', backgroundColor: 'rgba(22,163,74,.12)',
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
        data: d.arrivals, backgroundColor: AG.fade('#A16207', .7, .25), borderRadius: 3 }] },
      options: { plugins: { legend: { display: true } }, scales: { x: { ticks: { maxTicksLimit: 8 }, grid: { display: false } },
        y: { ticks: { callback: v => Number(v).toLocaleString('en-IN') + ' t' } } } }
    });
  }
};
AG.chartDefaults();

// About-style motion on app pages: cards fade up as they scroll in, numbers count up
(function () {
  // welcome headline: each word pops in after the other (keeps inner spans such as the gradient name)
  document.querySelectorAll('.pop-words').forEach(h => {
    let i = 0;
    const wrap = node => Array.from(node.childNodes).forEach(n => {
      if (n.nodeType === 3) {
        const frag = document.createDocumentFragment();
        n.textContent.split(/(\s+)/).forEach(t => {
          if (!t) return;
          if (/^\s+$/.test(t)) { frag.appendChild(document.createTextNode(t)); return; }
          const w = document.createElement('span'); w.className = 'w'; w.textContent = t; w.style.animationDelay = (0.12 + i++ * 0.07) + 's'; frag.appendChild(w);
        });
        n.replaceWith(frag);
      } else if (n.nodeType === 1 && n.classList.contains('grad-text')) {
        n.classList.add('w'); n.style.animationDelay = (0.12 + i++ * 0.07) + 's';
      } else if (n.nodeType === 1) wrap(n);
    });
    wrap(h);
  });
  const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('[data-count]').forEach(el => {
    const to = parseFloat(el.dataset.count) || 0, money = el.dataset.money !== undefined;
    const fmt = v => money ? AG.inr(v) : Math.round(v).toLocaleString('en-IN');
    if (reduce || !to) { el.textContent = fmt(to); return; }
    const t0 = performance.now(), dur = 1100;
    (function step(t) { const k = Math.min(1, (t - t0) / dur); el.textContent = fmt(to * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); })(t0);
  });
  if (reduce || !('IntersectionObserver' in window)) return;
  const items = document.querySelectorAll('main.content .card, main.content .card-soft, main.content .ai-card');
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { rootMargin: '0px 0px -40px 0px' });
  items.forEach((el, i) => { el.classList.add('reveal-on'); el.style.transitionDelay = (i % 4) * 60 + 'ms'; io.observe(el); });
})();

// home page: slide-ins on scroll, reading bar, and the "how it works" line that draws as you scroll
(function () {
  const sr = document.querySelectorAll('.sr');
  if (sr.length) {
    if (!('IntersectionObserver' in window) || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) sr.forEach(e => e.classList.add('in'));
    else { const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } }), { rootMargin: '0px 0px -60px 0px' }); sr.forEach(e => io.observe(e)); }
  }
  const bar = document.getElementById('readbar'), flow = document.getElementById('flow');
  if (!bar && !flow) return;
  const steps = flow ? flow.querySelectorAll('.lp-step') : [], fill = flow && flow.querySelector('.lp-line .fill');
  const tick = () => {
    const h = document.documentElement;
    if (bar) bar.style.width = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight) * 100) + '%';
    if (flow && fill) {
      const r = flow.getBoundingClientRect(), vh = innerHeight;
      const k = Math.max(0, Math.min(1, (vh * 0.75 - r.top) / (r.height * 0.9)));
      if (innerWidth < 992) flow.style.setProperty('--h', (k * 100) + '%'); else fill.style.width = (k * 100) + '%';
      steps.forEach((st, i) => st.classList.toggle('lit', k >= (steps.length > 1 ? i / (steps.length - 1) : 0) - 0.02));
    }
  };
  addEventListener('scroll', tick, { passive: true }); addEventListener('resize', tick); tick();
})();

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
