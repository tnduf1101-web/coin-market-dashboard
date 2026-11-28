(() => {
  'use strict';
  let snapshot;
  let chart;
  let stablecoinHistory;
  let stablecoinChart;
  let stablecoinRange = '3';
  const state = { asset: 'btc', period: 'weekly', range: '3' };
  const $ = id => document.getElementById(id);
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const money = value => finite(value) ? new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value) : '—';
  const decimal = value => finite(value) ? value.toFixed(2) : '—';
  const percent = value => finite(value) ? `${(value * 100).toFixed(1)}%` : '—';
  const dateText = value => value ? value.replaceAll('-', '.') : '미제공';
  const text = (id, value) => { $(id).textContent = value; };
  const last = (rows, key) => [...rows].reverse().find(row => finite(row[key]));

  function selectButtons(key, value) {
    document.querySelectorAll(`[data-${key}]`).forEach(button => {
      const selected = button.dataset[key] === value;
      button.setAttribute('aria-pressed', String(selected));
    });
  }

  function recentRows(rows, years) {
    if (years === 'all' || !rows.length) return rows;
    const start = new Date(`${rows.at(-1).date}T00:00:00Z`);
    start.setUTCFullYear(start.getUTCFullYear() - Number(years));
    return rows.filter(row => Date.parse(row.date) >= start.getTime());
  }

  function renderChart(asset) {
    const rows = recentRows(asset[state.period], state.range);
    const symbol = state.asset.toUpperCase();
    const periodName = { daily: '일봉', weekly: '주봉', monthly: '월봉' }[state.period];
    text('asset-name', symbol);
    text('chart-summary', rows.length ? `${dateText(rows[0].date)}–${dateText(rows.at(-1).date)} · ${periodName} ${rows.length}개 · USD 기준가` : '표시할 자료가 없습니다.');
    $('price-chart').setAttribute('aria-label', `${symbol} ${periodName} 가격, ${rows.length}개 관측값`);
    if (typeof Chart === 'undefined') {
      text('chart-summary', '차트 라이브러리를 불러오지 못했습니다. 아래 수치는 확인할 수 있습니다.');
      return;
    }
    if (chart) chart.destroy();
    chart = drawLine('price-chart', rows, 'price', symbol, value => value >= 1000 ? `${(value / 1000).toFixed(0)}k` : value);
  }

  function drawLine(canvas, rows, field, label, axisLabel) {
    const points = rows.map(row => ({ x: Date.parse(row.date), y: finite(row[field]) ? row[field] : null, date: row.date }));
    return new Chart($(canvas), {
      type: 'line',
      data: { datasets: [{ label, data: points, borderColor: '#38dfc6', backgroundColor: 'rgba(56,223,198,0.09)', fill: true, borderWidth: 2.2, pointRadius: 0, pointHoverRadius: 4, tension: 0, spanGaps: false }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, parsing: false,
        interaction: { intersect: false, mode: 'nearest', axis: 'x' },
        plugins: {
          legend: { display: false },
          tooltip: { backgroundColor: '#14263c', titleColor: '#fff', bodyColor: '#e6edf5', callbacks: {
            title: items => dateText(items[0]?.raw.date), label: item => money(item.raw.y)
          } }
        },
        scales: {
          x: { type: 'linear', min: points[0]?.x, max: points.at(-1)?.x, grid: { display: false }, ticks: { color: '#8b9bad', maxTicksLimit: 4, callback: value => new Date(value).getUTCFullYear() }, border: { display: false } },
          y: { min: 0, grace: '6%', grid: { color: 'rgba(164,182,202,0.13)' }, ticks: { color: '#8b9bad', maxTicksLimit: 5, callback: axisLabel }, border: { display: false } }
        }
      }
    });
  }

  function renderStablecoinChart() {
    if (!stablecoinHistory || !$('stablecoin-panel').open || typeof Chart === 'undefined') return;
    const rows = recentRows(stablecoinHistory, stablecoinRange);
    text('stablecoin-chart-summary', `${dateText(rows[0].date)}–${dateText(rows.at(-1).date)} · 일별 · USD`);
    selectButtons('stable-range', stablecoinRange);
    if (stablecoinChart) stablecoinChart.destroy();
    stablecoinChart = drawLine('stablecoin-chart', rows, 'cap', '스테이블코인 시총', value => `$${value / 1e9}B`);
  }

  $('stablecoin-panel').addEventListener('toggle', () => {
    if (!stablecoinChart) renderStablecoinChart();
  });
  document.querySelectorAll('[data-stable-range]').forEach(button => {
    button.addEventListener('click', () => {
      stablecoinRange = button.dataset.stableRange;
      renderStablecoinChart();
    });
  });
  fetch('./stablecoin-data.json').then(response => {
    if (!response.ok) throw new Error('Cannot read stablecoin history');
    return response.json();
  }).then(data => {
    const rows = data.daily.map(([date, cap]) => ({ date, cap }));
    const current = last(rows, 'cap');
    if (!current) throw new Error('No stablecoin data');
    stablecoinHistory = rows;
    const comparison = new Date(Date.parse(current.date) - 30 * 86400000).toISOString().slice(0, 10);
    const prior = rows.find(row => row.date === comparison);
    let note = `${(current.cap / 1e8).toLocaleString('ko-KR', { maximumFractionDigits: 1 })}억 달러 · ${dateText(current.date)}`;
    if (finite(prior?.cap) && prior.cap > 0) {
      const change = current.cap / prior.cap - 1;
      note += ` · 30일 ${change > 0 ? '+' : ''}${percent(change)}`;
    }
    text('stablecoin-note', note);
    text('stablecoin-published', ` · ${dateText(data.publishedAt.slice(0, 10))} 공표`);
    if (typeof Chart !== 'undefined') {
      $('stablecoin-chart-wrap').hidden = false;
      $('stablecoin-range').hidden = false;
      renderStablecoinChart();
    }
  }).catch(() => {
    text('stablecoin-note', '자료를 불러오지 못했습니다');
  });

  function addMetric(label, value, status, note) {
    const row = document.createElement('tr');
    [label, value, status, note].forEach((value, index) => {
      const cell = document.createElement(index === 0 ? 'th' : 'td');
      if (index === 0) cell.scope = 'row';
      cell.textContent = value;
      row.appendChild(cell);
    });
    $('extra-metrics').appendChild(row);
  }

  function render() {
    const asset = snapshot.assets[state.asset];
    const summary = asset.summary;
    text('as-of', dateText(summary.date));
    text('price-value', money(summary.price));
    text('price-note', 'Coin Metrics · 일별 USD 기준가');
    text('drawdown', percent(summary.drawdown));
    selectButtons('asset', state.asset);
    selectButtons('period', state.period);
    selectButtons('range', state.range);
    renderChart(asset);

    text('mvrv-value', decimal(summary.mvrv));
    text('mvrv-state', finite(summary.mvrv) ? summary.mvrv >= 1 ? '실현가격 위' : '실현가격 아래' : '자료 미제공');
    text('mvrv-note', finite(summary.mvrv) ? `온체인 추정 원가 대비 · ${dateText(summary.mvrvDate)}` : state.asset === 'eth' ? 'ETH 원가 자료 미지원' : '원가 자료가 부족합니다.');
    text('rsi-value', finite(summary.rsiWeekly) ? summary.rsiWeekly.toFixed(1) : '—');
    text('rsi-state', finite(summary.rsiWeekly) ? summary.rsiWeekly < 30 ? '과매도 구간' : summary.rsiWeekly > 70 ? '과매수 구간' : '중립 구간' : '자료 부족');
    text('rsi-note', `완료 주봉 RSI(14) · ${dateText(summary.rsiWeeklyDate)}`);
    text('hash-value', { stress: '감소 구간', recovery: '회복 전환', healthy: '상회 중' }[summary.hashState] || (state.asset === 'eth' ? 'BTC 전용' : '자료 부족'));
    text('hash-state', summary.hashState === 'stress' ? '단기 평균 하회' : summary.hashState ? '단기 평균 상회' : '해당 없음');
    text('hash-note', summary.hashState ? `해시레이트 30·60일 평균 · ${dateText(summary.hashDate)}` : state.asset === 'eth' ? 'ETH에는 적용하지 않습니다.' : '해시레이트 자료 부족');

    $('extra-metrics').replaceChildren();
    const daily = last(asset.daily, 'price');
    const valuation = last(asset.daily, 'mvrv');
    const puell = last(asset.daily, 'puell');
    const average = last(asset.daily, 'sma200');
    const period = asset[state.period].at(-1);
    addMetric('실현가격', money(valuation?.realizedPrice), valuation ? dateText(valuation.date) : '미제공', '가격 ÷ MVRV로 계산한 추정 비용 기준');
    addMetric('NUPL', percent(valuation?.nupl), valuation ? dateText(valuation.date) : '미제공', '1 − 1/MVRV. MVRV와 같은 원가 정보');
    addMetric('Puell 계열', decimal(puell?.puell), puell ? dateText(puell.date) : 'BTC 전용', '총발행 USD 가치 ÷ 365일 평균. 수수료 제외');
    addMetric('200일 평균', money(average?.sma200), average ? dateText(average.date) : '자료 부족', '완료된 일별 기준가 200개의 단순평균');
    addMetric('Mayer Multiple', average && average.date === daily.date ? decimal(daily.price / average.sma200) : '—', '200일 평균 대비', '같은 날짜의 일별 기준가 ÷ 200일 평균');
    addMetric(`${{daily:'일봉',weekly:'주봉',monthly:'월봉'}[state.period]} MACD`, decimal(period?.macd), period && finite(period.macd) && finite(period.signal) ? `${period.macd >= period.signal ? '신호선 위' : '신호선 아래'} · ${dateText(period.date)}` : '자료 부족', 'EMA 12·26 / 신호선 9. 선택한 봉 기준');
    text('source-date', `${dateText(snapshot.generatedAt.slice(0, 10))} 수집 · UTC 기준 · 실시간 시세 아님`);
    const daysOld = Math.floor((Date.now() - Date.parse(`${summary.date}T00:00:00Z`)) / 86400000);
    $('data-warning').hidden = daysOld < 4;
    if (daysOld >= 4) text('data-warning', '자료 기준일이 오래됐습니다. 현재 시장 상태로 해석하기 전에 데이터를 갱신하세요.');
  }

  document.querySelectorAll('[data-asset], [data-period], [data-range]').forEach(button => {
    button.addEventListener('click', () => {
      if (!snapshot) return;
      if (button.dataset.asset) state.asset = button.dataset.asset;
      if (button.dataset.period) state.period = button.dataset.period;
      if (button.dataset.range) state.range = button.dataset.range;
      render();
    });
  });
  fetch('./market-data.json').then(response => {
    if (!response.ok) throw new Error('데이터 파일을 읽지 못했습니다.');
    return response.json();
  }).then(data => {
    snapshot = data;
    const sources = [
      ['Coin Metrics Community', 'https://github.com/coinmetrics/data'],
      ['CC BY-NC 4.0 · 비상업 이용', 'https://creativecommons.org/licenses/by-nc/4.0/']
    ];
    sources.forEach(([label, url]) => {
      const li = document.createElement('li');
      const a = document.createElement('a');
      a.href = url; a.textContent = label; a.target = '_blank'; a.rel = 'noopener noreferrer';
      li.appendChild(a); $('source-links').appendChild(li);
    });
    render();
    $('loading').hidden = true;
    $('dashboard').hidden = false;
  }).catch(() => {
    $('loading').hidden = true;
    $('error').hidden = false;
    $('error').textContent = '데이터를 불러오지 못했습니다. 잠시 후 페이지를 다시 열어 주세요.';
  });
})();
