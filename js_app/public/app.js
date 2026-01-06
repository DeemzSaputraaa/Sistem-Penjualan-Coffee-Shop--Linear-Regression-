const metaRange = document.getElementById('meta-range');
const metaDays = document.getElementById('meta-days');

const targetDate = document.getElementById('target-date');
const horizon = document.getElementById('horizon');
const horizonValue = document.getElementById('horizon-value');
const runForecast = document.getElementById('run-forecast');
const forecastLoader = document.getElementById('forecast-loader');
const forecastResult = document.getElementById('forecast-result');
const forecastError = document.getElementById('forecast-error');
const forecastAmount = document.getElementById('forecast-amount');
const forecastDate = document.getElementById('forecast-date');
const forecastTable = document.getElementById('forecast-table');
const forecastChart = document.getElementById('forecast-chart');

const hourSelect = document.getElementById('hour-select');
const top3Loader = document.getElementById('top3-loader');
const top3Result = document.getElementById('top3-result');
const top3Table = document.getElementById('top3-table');
const top3Empty = document.getElementById('top3-empty');
const top3Error = document.getElementById('top3-error');

const restockStart = document.getElementById('restock-start');
const restockEnd = document.getElementById('restock-end');
const safety = document.getElementById('safety');
const safetyValue = document.getElementById('safety-value');
const runRestock = document.getElementById('run-restock');
const restockLoader = document.getElementById('restock-loader');
const restockResult = document.getElementById('restock-result');
const restockError = document.getElementById('restock-error');
const restockQty = document.getElementById('restock-qty');
const restockRange = document.getElementById('restock-range');
const restockSuggestion = document.getElementById('restock-suggestion');

const formatUsd = (value) => new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1
}).format(value);

const formatHour = (hour) => `${String(hour).padStart(2, '0')}:00`;

const toggle = (el, show) => {
  if (!el) return;
  el.classList.toggle('hidden', !show);
};

const drawChart = (canvas, items) => {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const padding = 30;
  const width = canvas.width;
  const height = canvas.height;

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = '#fdf8f2';
  ctx.fillRect(0, 0, width, height);

  if (!items.length) return;

  const values = items.map((item) => item.predicted_revenue);
  const minVal = Math.min(...values);
  const maxVal = Math.max(...values);
  const range = maxVal - minVal || 1;

  ctx.strokeStyle = '#c76b3b';
  ctx.lineWidth = 2.5;
  ctx.beginPath();

  items.forEach((item, idx) => {
    const x = padding + (idx / (items.length - 1 || 1)) * (width - padding * 2);
    const y = height - padding - ((item.predicted_revenue - minVal) / range) * (height - padding * 2);
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });

  ctx.stroke();
};

const fetchJson = async (url, options = {}) => {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(data.error || 'Gagal mengambil data.');
  }
  return data;
};

const loadMeta = async () => {
  const data = await fetchJson('/api/meta');

  metaRange.textContent = `${data.date_start} s/d ${data.date_end}`;

  targetDate.min = data.min_date;
  targetDate.max = data.max_date;
  targetDate.value = data.min_date;

  restockStart.min = data.min_date;
  restockStart.max = data.max_date;
  restockStart.value = data.min_date;

  const defaultEnd = new Date(data.min_date);
  defaultEnd.setDate(defaultEnd.getDate() + 6);
  restockEnd.min = data.min_date;
  restockEnd.max = data.max_date;
  restockEnd.value = defaultEnd.toISOString().slice(0, 10);

  hourSelect.innerHTML = '';
  data.hours.forEach((hour) => {
    const option = document.createElement('option');
    option.value = hour;
    option.textContent = formatHour(hour);
    hourSelect.appendChild(option);
  });

  metaDays.textContent = data.total_days ? `${data.total_days} hari` : '-';
};

const renderForecast = async () => {
  toggle(forecastError, false);
  toggle(forecastResult, false);
  toggle(forecastLoader, true);

  try {
    const data = await fetchJson('/api/forecast', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        target_date: targetDate.value,
        horizon: Number(horizon.value)
      })
    });

    forecastAmount.textContent = formatUsd(data.target.predicted_revenue);
    forecastDate.textContent = `Tanggal: ${data.target.date}`;

    forecastTable.innerHTML = '';
    data.horizon.forEach((row) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${row.date}</td>
        <td>${formatUsd(row.predicted_revenue)}</td>
      `;
      forecastTable.appendChild(tr);
    });

    drawChart(forecastChart, data.horizon);
    toggle(forecastResult, true);
  } catch (err) {
    forecastError.textContent = err.message;
    toggle(forecastError, true);
  } finally {
    toggle(forecastLoader, false);
  }
};

const renderTop3 = async () => {
  toggle(top3Error, false);
  toggle(top3Result, false);
  toggle(top3Empty, false);
  toggle(top3Loader, true);

  try {
    const data = await fetchJson('/api/top3', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hour: Number(hourSelect.value) })
    });

    if (!data.top3 || !data.top3.length) {
      toggle(top3Empty, true);
      return;
    }

    top3Table.innerHTML = '';
    data.top3.forEach((row) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${row.nama_minuman}</td>
        <td>${formatUsd(row.total_pendapatan)}</td>
        <td>${row.total_jumlah}</td>
      `;
      top3Table.appendChild(tr);
    });

    toggle(top3Result, true);
  } catch (err) {
    top3Error.textContent = err.message;
    toggle(top3Error, true);
  } finally {
    toggle(top3Loader, false);
  }
};

const renderRestock = async () => {
  toggle(restockError, false);
  toggle(restockResult, false);
  toggle(restockLoader, true);

  try {
    const data = await fetchJson('/api/restock', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        start_date: restockStart.value,
        end_date: restockEnd.value,
        safety_pct: Number(safety.value)
      })
    });

    restockQty.textContent = `${Math.round(data.qty_sum)} item`;
    restockRange.textContent = `${restockStart.value} s/d ${restockEnd.value}`;
    restockSuggestion.textContent = `${data.restock_recommendation} item`;

    toggle(restockResult, true);
  } catch (err) {
    restockError.textContent = err.message;
    toggle(restockError, true);
  } finally {
    toggle(restockLoader, false);
  }
};

horizon.addEventListener('input', () => {
  horizonValue.textContent = horizon.value;
});

safety.addEventListener('input', () => {
  safetyValue.textContent = safety.value;
});

runForecast.addEventListener('click', renderForecast);
runRestock.addEventListener('click', renderRestock);
hourSelect.addEventListener('change', renderTop3);

document.querySelectorAll('[data-scroll]')
  .forEach((btn) => btn.addEventListener('click', () => {
    const target = document.querySelector(btn.dataset.scroll);
    if (target) target.scrollIntoView({ behavior: 'smooth' });
  }));

(async () => {
  try {
    await loadMeta();
    horizonValue.textContent = horizon.value;
    safetyValue.textContent = safety.value;
    renderTop3();
  } catch (err) {
    metaRange.textContent = 'Gagal memuat data.';
    metaDays.textContent = '-';
  }
})();
