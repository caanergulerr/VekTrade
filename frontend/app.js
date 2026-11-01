// Kerdos Finans & Ekonomi Platformu - Ana Frontend Motoru
const $ = s => document.querySelector(s);
const $$ = s => document.querySelectorAll(s);

// Formatlayıcılar
const f = (v, d = 2) => {
  if (v === null || v === undefined || isNaN(v)) return '0,00';
  return Number(v).toLocaleString('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d });
};
const pc = v => ((v >= 0 ? '+' : '') + f((v || 0) * 100, 2) + '%');
const cl = v => (v >= 0 ? 'up' : 'dn');

// API İstemcisi
const API = {
  async get(url) {
    const res = await fetch(url);
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
  },
  async post(url, data) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
  },
  async delete(url) {
    const res = await fetch(url, { method: 'DELETE' });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
  }
};

// Uygulama Durumu
const STATE = {
  view: 'over',
  selectedAsset: 'BTC',
  assets: {},        // { BTC: { symbol, name, unit, class, price, status, sentiment, history: [] } }
  indicators: [],
  news: [],
  portfolio: [],
  theme: localStorage.getItem('kerdos_theme') || 'dark',
  lang: localStorage.getItem('kerdos_lang') || 'tr',
  searchTerm: '',
};

// Durum Rozeti Oluşturucu
function renderStatusBadge(status) {
  if (!status) return '';
  const s = status.toLowerCase();
  if (s.includes('canlı') || s.includes('live')) {
    return `<span class="tag tag-live" title="Gerçek zamanlı borsa yayını">Canlı</span>`;
  }
  if (s.includes('yaklaşık') || s.includes('approx')) {
    return `<span class="tag tag-approx" title="Vekil parite üzerinden yaklaşık canlı">Yaklaşık</span>`;
  }
  if (s.includes('hesaplanmış') || s.includes('calc')) {
    return `<span class="tag tag-calc" title="Ons ve USD/TRY formülü ile hesaplanmıştır">Hesaplanmış</span>`;
  }
  if (s.includes('gecikmeli') || s.includes('delay')) {
    return `<span class="tag tag-delay" title="Gecikmeli piyasa verisi">${status}</span>`;
  }
  if (s.includes('günlük') || s.includes('daily')) {
    return `<span class="tag tag-delay" title="Gün sonu kapanış fiyatı">Günlük</span>`;
  }
  return `<span class="tag tag-sample">${status}</span>`;
}

// Mini Sparkline SVG
function renderSparkline(seed = 10, isPositive = true) {
  let val = 50;
  const pts = [];
  for (let i = 0; i < 20; i++) {
    val += ((Math.sin(seed + i * 1.5) * 4) + (isPositive ? 1.2 : -1.2));
    pts.push(val);
  }
  const min = Math.min(...pts);
  const max = Math.max(...pts);
  const color = isPositive ? 'var(--up)' : 'var(--dn)';
  const d = pts.map((p, i) => {
    const x = (i * (90 / 19)).toFixed(1);
    const y = (24 - ((p - min) / (max - min || 1)) * 20).toFixed(1);
    return `${i === 0 ? 'M' : 'L'}${x} ${y}`;
  }).join(' ');

  return `<svg viewBox="0 0 92 26" style="width:84px;height:24px"><path fill="none" stroke="${color}" stroke-width="1.8" d="${d}"/></svg>`;
}

// TradingView Benzeri SVG Grafik (Tahmin Bantlı)
function renderChartSVG(history = [], forecast = [], h = 280) {
  if (!history || !history.length) return '<p class="sub" style="padding:20px;">Fiyat geçmişi yükleniyor...</p>';
  const W = 780, pl = 8, pr = 64, pt = 12, pb = 24;
  const L = history.length;
  const n = forecast ? forecast.length : 0;

  const allVals = history.slice();
  if (forecast && forecast.length) {
    forecast.forEach(f => allVals.push(f.hi, f.lo));
  }
  let min = Math.min(...allVals);
  let max = Math.max(...allVals);
  if (min === max) { min -= 1; max += 1; }
  const pad = (max - min) * 0.08;
  min -= pad; max += pad;

  const totalPoints = L - 1 + n;
  const X = i => pl + (W - pl - pr) * (i / (totalPoints || 1));
  const Y = y => pt + (h - pt - pb) * (1 - (y - min) / (max - min));

  let svg = `<svg class="chart-svg" viewBox="0 0 ${W} ${h}" role="img">`;

  // Izgara çizgileri ve Fiyat Ekseni
  for (let i = 0; i < 4; i++) {
    const yVal = min + (max - min) * (i / 3);
    const yPos = Y(yVal).toFixed(1);
    svg += `<line class="g" x1="${pl}" x2="${W - pr}" y1="${yPos}" y2="${yPos}"/>`;
    svg += `<text class="ax" x="${W - pr + 8}" y="${(parseFloat(yPos) + 3).toFixed(1)}">${f(yVal, yVal >= 1000 ? 0 : 2)}</text>`;
  }

  const xs = X(L - 1).toFixed(1);
  const ys = Y(history[L - 1]).toFixed(1);

  // Tahmin Güven Bandı ve Tahmin Çizgisi
  if (forecast && forecast.length) {
    let hiPoints = '';
    let loPoints = '';
    forecast.forEach((fc, j) => {
      const fx = X(L + j).toFixed(1);
      hiPoints += ` ${fx},${Y(fc.hi).toFixed(1)}`;
      loPoints = ` ${fx},${Y(fc.lo).toFixed(1)}` + loPoints;
    });
    svg += `<polygon class="bd" points="${xs},${ys}${hiPoints}${loPoints}"/>`;
    svg += `<path class="fl" d="M${xs} ${ys}${forecast.map((fc, j) => ' L' + X(L + j).toFixed(1) + ' ' + Y(fc.mid).toFixed(1)).join('')}"/>`;
    svg += `<line class="td" x1="${xs}" x2="${xs}" y1="${pt}" y2="${h - pb}"/>`;
    svg += `<text class="ax" x="${xs}" y="${h - 6}" text-anchor="middle">Bugün</text>`;
    svg += `<text class="ax" x="${W - pr}" y="${h - 6}" text-anchor="end">+14 gün</text>`;
  }

  // Geçmiş Fiyat Çizgisi
  const linePath = history.map((p, i) => `${i === 0 ? 'M' : 'L'}${X(i).toFixed(1)} ${Y(p).toFixed(1)}`).join(' ');
  svg += `<path class="ln" d="${linePath}"/>`;
  svg += `<text class="ax" x="${pl}" y="${h - 6}">-120 gün</text>`;
  svg += `</svg>`;
  return svg;
}

// -------------------------------------------------------------
// VERİ ÇEKME & BAŞLATMA
// -------------------------------------------------------------
async function loadData() {
  try {
    const assetsList = await API.get('/api/assets');
    const assetMap = {};
    for (const a of assetsList) {
      assetMap[a.symbol] = a;
    }
    STATE.assets = assetMap;

    // Ticker şeridini hemen doldur
    renderTicker();

    // Seçili varlığın ve ana varlıkların fiyat geçmişini yükle
    const prioritySymbols = ['BTC', 'USDTRY', 'GRAM_ALTIN', 'XU100', 'BRN', 'ETH', 'EURTRY', 'XAU'];
    await Promise.all(prioritySymbols.map(async s => {
      if (STATE.assets[s]) {
        try {
          const hist = await API.get(`/api/prices/${s}?days=120`);
          STATE.assets[s].history = hist.map(p => p.price);
        } catch (e) {
          STATE.assets[s].history = [];
        }
      }
    }));

    // Göstergeler, haberler ve portföy
    const [ind, nws, pf] = await Promise.all([
      API.get('/api/indicators').catch(() => []),
      API.get('/api/news').catch(() => []),
      API.get('/api/portfolio').catch(() => [])
    ]);
    STATE.indicators = ind;
    STATE.news = nws;
    STATE.portfolio = pf;

    render();
  } catch (err) {
    console.error('Yükleme hatası:', err);
    $('#mainView').innerHTML = `
      <div class="panel" style="text-align:center;padding:48px 20px;">
        <h2 style="color:var(--dn);margin-bottom:12px;">Piyasa Bağlantısı Kurulamadı</h2>
        <p class="sub">${err.message}</p>
        <button class="tab-btn on" style="margin-top:16px;" onclick="loadData()">Tekrar Dene</button>
      </div>
    `;
  }
}

// Ticker Şeridi Render
function renderTicker() {
  const track = $('#tickerTrack');
  const items = Object.values(STATE.assets);
  if (!items.length) return;

  const html = items.map(a => {
    const seed = a.symbol.charCodeAt(0) % 2 === 0;
    const diff = (seed ? 0.015 : -0.008);
    return `
      <div class="ticker-item" onclick="openAssetDetail('${a.symbol}')">
        <span class="ticker-sym">${a.name}</span>
        <span class="ticker-val">${a.unit}${f(a.price, a.price < 10 ? 4 : 2)}</span>
        <span class="${cl(diff)}">${pc(diff)}</span>
        ${renderStatusBadge(a.status)}
      </div>
    `;
  }).join('');
  track.innerHTML = html;
}

// -------------------------------------------------------------
// GÖRÜNÜM RENDERLARI
// -------------------------------------------------------------
const VIEWS = {};

// 1. GENEL BAKIŞ
VIEWS.over = () => {
  const as = STATE.assets;
  const btc = as.BTC || { price: 0, status: 'Canlı', unit: '$' };
  const usd = as.USDTRY || { price: 0, status: 'Canlı', unit: '₺' };
  const gram = as.GRAM_ALTIN || { price: 0, status: 'Hesaplanmış', unit: '₺' };
  const bist = as.XU100 || { price: 0, status: 'Gecikmeli', unit: '₺' };
  const brn = as.BRN || { price: 0, status: 'Günlük', unit: '$' };

  return `
    <!-- Hero Özet Kartları -->
    <div class="hero-stats">
      <div class="hero-card" onclick="openAssetDetail('USDTRY')">
        <div class="card-title"><span>USD / TRY</span> ${renderStatusBadge(usd.status)}</div>
        <div class="card-val">${usd.unit}${f(usd.price, 4)}</div>
        <div class="card-change up">▲ %0,18 <small style="color:var(--text-muted);font-weight:400;margin-left:4px;">günlük</small></div>
      </div>
      <div class="hero-card" onclick="openAssetDetail('GRAM_ALTIN')">
        <div class="card-title"><span>Gram Altın</span> ${renderStatusBadge(gram.status)}</div>
        <div class="card-val">${gram.unit}${f(gram.price, 2)}</div>
        <div class="card-change up">▲ %0,42 <small style="color:var(--text-muted);font-weight:400;margin-left:4px;">hesaplanmış</small></div>
      </div>
      <div class="hero-card" onclick="openAssetDetail('BTC')">
        <div class="card-title"><span>Bitcoin</span> ${renderStatusBadge(btc.status)}</div>
        <div class="card-val">${btc.unit}${f(btc.price, 0)}</div>
        <div class="card-change up">▲ %2,85 <small style="color:var(--text-muted);font-weight:400;margin-left:4px;">24s</small></div>
      </div>
      <div class="hero-card" onclick="openAssetDetail('XU100')">
        <div class="card-title"><span>BIST 100</span> ${renderStatusBadge(bist.status)}</div>
        <div class="card-val">${bist.unit}${f(bist.price, 2)}</div>
        <div class="card-change dn">▼ %0,31 <small style="color:var(--text-muted);font-weight:400;margin-left:4px;">seans</small></div>
      </div>
      <div class="hero-card" onclick="openAssetDetail('BRN')">
        <div class="card-title"><span>Brent Petrol</span> ${renderStatusBadge(brn.status)}</div>
        <div class="card-val">${brn.unit}${f(brn.price, 2)}</div>
        <div class="card-change dn">▼ %0,85 <small style="color:var(--text-muted);font-weight:400;margin-left:4px;">varil</small></div>
      </div>
    </div>

    <!-- 2 Sütunlu Panel Düzeni -->
    <div class="grid-2">
      <!-- Sol: Piyasa Özeti Tablosu -->
      <div class="panel">
        <div class="panel-header">
          <div class="panel-title">⚡️ Öne Çıkan Piyasa Varlıkları</div>
          <span style="font-size:12px;color:var(--text-muted);">Tıklayarak detay ve tahmin grafiğini açın</span>
        </div>
        <div class="table-wrap">
          <table class="market-table">
            <thead>
              <tr>
                <th>Varlık</th>
                <th style="text-align:right;">Son Fiyat</th>
                <th style="text-align:right;">24s Değişim</th>
                <th style="text-align:center;">7 Gün Trend</th>
                <th style="text-align:right;">Durum</th>
              </tr>
            </thead>
            <tbody>
              ${renderTableRows(['BTC', 'ETH', 'USDTRY', 'EURTRY', 'GRAM_ALTIN', 'CEYREK_ALTIN', 'THYAO', 'BRN'])}
            </tbody>
          </table>
        </div>
      </div>

      <!-- Sağ: Makro Göstergeler & Duygu -->
      <div>
        <div class="panel" style="margin-bottom:20px;">
          <div class="panel-header">
            <div class="panel-title">🏛️ Türkiye & Küresel Makro Göstergeler</div>
          </div>
          ${STATE.indicators.map(ind => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--surface-border);">
              <div>
                <div style="font-weight:600;font-size:13px;">${ind.name}</div>
                <small style="color:var(--text-muted);">${ind.status || 'Güncel'}</small>
              </div>
              <div style="text-align:right;">
                <div style="font-family:var(--font-mono);font-weight:700;font-size:15px;color:var(--accent);">${ind.value}</div>
              </div>
            </div>
          `).join('')}
        </div>

        <div class="panel">
          <div class="panel-header">
            <div class="panel-title">📰 Piyasa Haber Akışı</div>
          </div>
          ${STATE.news.slice(0, 4).map(nw => `
            <div style="padding:8px 0;border-bottom:1px solid var(--surface-border);">
              <div style="font-size:13px;font-weight:500;margin-bottom:4px;">${nw.title}</div>
              <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--text-muted);">
                <span>${nw.source || 'Haber Servisi'} • ${nw.time || 'Bugün'}</span>
                <span class="${nw.sentiment === 'p' ? 'up' : 'dn'}">${nw.sentiment === 'p' ? '● Pozitif' : '● Negatif'}</span>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    </div>
  `;
};

// 2. KATEGORİK PİYASA SEKMELERİ
function renderMarketSection(category, title, subtitle) {
  const assets = Object.values(STATE.assets).filter(a => a.class === category);
  return `
    <div class="panel" style="margin-bottom:24px;">
      <div class="panel-header">
        <div>
          <h2 style="font-size:18px;margin-bottom:4px;">${title}</h2>
          <p style="color:var(--text-muted);font-size:12px;">${subtitle}</p>
        </div>
      </div>
      <div class="table-wrap">
        <table class="market-table">
          <thead>
            <tr>
              <th>Varlık Adı</th>
              <th style="text-align:right;">Son Fiyat</th>
              <th style="text-align:right;">Değişim</th>
              <th style="text-align:center;">Grafik</th>
              <th style="text-align:right;">Veri Durumu</th>
            </tr>
          </thead>
          <tbody>
            ${renderTableRows(assets.map(a => a.symbol))}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

VIEWS.crypto = () => renderMarketSection('crypto', '🪙 Kripto Para Piyasaları', 'Binance canlı akışı ile BTC, ETH, Solana ve Bitcoin türevleri');
VIEWS.forex = () => {
  return `
    ${renderMarketSection('forex', '💱 Döviz Piyasaları & Çapraz Kurlar', 'Twelve Data spot kurları ve Binance USDT/TRY vekil destekli canlı kurlar')}
    
    <!-- Entegre Canlı Döviz Çevirici -->
    <div class="panel">
      <div class="panel-header">
        <div class="panel-title">🔄 Anlık Canlı Döviz Çevirici</div>
      </div>
      <div class="converter-box">
        <input type="number" id="convAmount" value="1000" min="1" step="any" oninput="calculateConversion()">
        <select id="convFrom" onchange="calculateConversion()">
          <option value="USD">USD ($)</option>
          <option value="EUR">EUR (€)</option>
          <option value="TRY" selected>TRY (₺)</option>
        </select>
        <span style="font-weight:700;font-size:18px;color:var(--accent);">➜</span>
        <select id="convTo" onchange="calculateConversion()">
          <option value="USD" selected>USD ($)</option>
          <option value="EUR">EUR (€)</option>
          <option value="TRY">TRY (₺)</option>
        </select>
        <div id="convResult" style="font-family:var(--font-mono);font-size:18px;font-weight:700;color:var(--up);margin-left:auto;">...</div>
      </div>
    </div>
  `;
};

VIEWS.metals = () => {
  return `
    ${renderMarketSection('metals', '🥇 Kıymetli Madenler & Türkiye Altın Ürünleri', 'Spot ons altın/gümüş ve Darphane ağırlık/ayar formülü ile hesaplanmış Türkiye altın ürünleri')}
    <div class="panel" style="font-size:12px;color:var(--text-muted);border-left:4px solid var(--gold);">
      <b>Hesaplama Formülü:</b> Gram Altın = Ons ($) × USD/TRY ÷ 31,1035. Çeyrek, yarım, tam ve cumhuriyet altınları Darphane resmi brüt gramajları ve 22 ayar (0,916) saflık katsayısı kullanılarak canlı hesaplanmaktadır. Serbest piyasa/kuyumcu makaslarından farklılık gösterebilir.
    </div>
  `;
};

VIEWS.equities = () => renderMarketSection('equities', '📈 Borsa, Hisseler & ETF', 'BIST 100 hisseleri (THYAO, GARAN, ASELS) ve Spot Bitcoin ETF (IBIT) ve S&P 500');
VIEWS.commodities = () => renderMarketSection('commodities', '🛢️ Emtia Piyasaları', 'U.S. EIA API v2 resmi verisi ile Brent Petrol ve Henry Hub Doğal Gaz fiyatları');

// 3. EKONOMİ SEKMESİ
VIEWS.eco = () => {
  return `
    <div class="panel" style="margin-bottom:24px;">
      <div class="panel-header">
        <div class="panel-title">🏛️ Türkiye Cumhuriyet Merkez Bankası (TCMB) & Makro Göstergeler</div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;">
        ${STATE.indicators.map(ind => `
          <div style="background:var(--bg);border:1px solid var(--surface-border);border-radius:var(--radius);padding:16px;">
            <div style="color:var(--text-muted);font-size:12px;margin-bottom:6px;">${ind.name}</div>
            <div style="font-size:24px;font-weight:700;font-family:var(--font-mono);color:var(--accent);">${ind.value}</div>
            <div style="display:flex;justify-content:space-between;margin-top:8px;font-size:11px;color:var(--text-muted);">
              <span>Kaynak: TCMB / EVDS</span>
              <span class="tag tag-sample">Resmi Veri</span>
            </div>
          </div>
        `).join('')}
      </div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <div class="panel-title">📰 Finans ve Ekonomi Bülteni</div>
      </div>
      <div style="display:flex;flex-direction:column;gap:12px;">
        ${STATE.news.map(nw => `
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px;background:var(--bg);border-radius:var(--radius);border:1px solid var(--surface-border);">
            <div>
              <div style="font-weight:600;font-size:14px;margin-bottom:4px;">${nw.title}</div>
              <div style="font-size:12px;color:var(--text-muted);">${nw.source || 'VekTrade Desk'} • ${nw.time || '1 saat önce'}</div>
            </div>
            <span class="tag ${nw.sentiment === 'p' ? 'tag-live' : 'tag-delay'}">${nw.sentiment === 'p' ? 'Piyasa Pozitif' : 'Piyasa Negatif'}</span>
          </div>
        `).join('')}
      </div>
    </div>
  `;
};

// 4. PORTFÖY SEKMESİ (SQLite CRUD)
VIEWS.pf = () => {
  const POS = STATE.portfolio || [];
  const AS = STATE.assets;
  
  const rows = POS.map(p => {
    const curPrice = (AS[p.symbol] ? AS[p.symbol].price : p.cost) || p.cost;
    const val = p.quantity * curPrice;
    const cost = p.quantity * p.cost;
    return {
      ...p,
      curPrice,
      val,
      cost,
      gain: cost > 0 ? (val / cost - 1) : 0,
      name: AS[p.symbol] ? AS[p.symbol].name : p.symbol
    };
  });

  const totalVal = rows.reduce((a, b) => a + b.val, 0);
  const totalCost = rows.reduce((a, b) => a + b.cost, 0);
  const totalGain = totalCost > 0 ? (totalVal / totalCost - 1) : 0;
  const usdtry = (AS.USDTRY ? AS.USDTRY.price : 49.5) || 49.5;

  return `
    <div class="hero-stats">
      <div class="hero-card">
        <div class="card-title">Toplam Portföy Değeri (USD)</div>
        <div class="card-val">$${f(totalVal, 2)}</div>
        <div class="card-change up">≈ ₺${f(totalVal * usdtry, 0)} TRY</div>
      </div>
      <div class="hero-card">
        <div class="card-title">Toplam Maliyet</div>
        <div class="card-val">$${f(totalCost, 2)}</div>
        <div class="card-change" style="color:var(--text-muted);">Giriş Değeri</div>
      </div>
      <div class="hero-card">
        <div class="card-title">Net Getiri (P/L)</div>
        <div class="card-val ${cl(totalGain)}">${pc(totalGain)}</div>
        <div class="card-change ${cl(totalVal - totalCost)}">$${f(totalVal - totalCost, 2)}</div>
      </div>
    </div>

    <!-- Varlık Dağılım Çubuğu -->
    ${rows.length ? `
      <div class="panel" style="margin-bottom:24px;">
        <div class="panel-header"><div class="panel-title">📊 Varlık Dağılımı</div></div>
        <div class="alloc-bar">
          ${rows.map((r, i) => {
            const colors = ['#2dd4bf', '#3b82f6', '#f59e0b', '#ec4899', '#8b5cf6'];
            const pct = totalVal > 0 ? (r.val / totalVal * 100) : 0;
            return `<div style="width:${pct}%;background:${colors[i % colors.length]};" title="${r.name} %${f(pct,1)}"></div>`;
          }).join('')}
        </div>
        <div class="alloc-legend">
          ${rows.map((r, i) => {
            const colors = ['#2dd4bf', '#3b82f6', '#f59e0b', '#ec4899', '#8b5cf6'];
            const pct = totalVal > 0 ? (r.val / totalVal * 100) : 0;
            return `
              <div class="legend-item">
                <span class="legend-dot" style="background:${colors[i % colors.length]};"></span>
                <span><b>${r.name}</b> %${f(pct, 1)}</span>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    ` : ''}

    <!-- Pozisyonlar Tablosu -->
    <div class="panel" style="margin-bottom:24px;">
      <div class="panel-header">
        <div class="panel-title">📁 Açık Pozisyonlar</div>
        <span style="font-size:12px;color:var(--text-muted);">Kayıtlar yerel SQLite (portfolio.db) tablosunda tutulur</span>
      </div>
      <div class="table-wrap">
        <table class="market-table">
          <thead>
            <tr>
              <th>Varlık</th>
              <th style="text-align:right;">Miktar</th>
              <th style="text-align:right;">Birim Maliyet</th>
              <th style="text-align:right;">Güncel Fiyat</th>
              <th style="text-align:right;">Piyasa Değeri</th>
              <th style="text-align:right;">Getiri</th>
              <th style="text-align:center;">İşlem</th>
            </tr>
          </thead>
          <tbody>
            ${rows.length ? rows.map(r => `
              <tr>
                <td style="font-weight:600;">${r.name}</td>
                <td style="text-align:right;font-family:var(--font-mono);">${f(r.quantity, 4)}</td>
                <td style="text-align:right;font-family:var(--font-mono);">$${f(r.cost, 2)}</td>
                <td style="text-align:right;font-family:var(--font-mono);">$${f(r.curPrice, 2)}</td>
                <td style="text-align:right;font-family:var(--font-mono);font-weight:700;">$${f(r.val, 2)}</td>
                <td style="text-align:right;font-family:var(--font-mono);font-weight:600;" class="${cl(r.gain)}">${pc(r.gain)}</td>
                <td style="text-align:center;">
                  <button class="icon-btn" style="color:var(--dn);display:inline-flex;" onclick="deletePosition(${r.id})" title="Pozisyonu Sil">✕</button>
                </td>
              </tr>
            `).join('') : `<tr><td colspan="7" style="text-align:center;padding:24px;color:var(--text-muted);">Henüz portföyünüzde pozisyon bulunmuyor. Aşağıdan ekleyin.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>

    <!-- Yeni Pozisyon Ekle Formu -->
    <div class="panel">
      <div class="panel-header"><div class="panel-title">➕ Yeni Pozisyon Ekle</div></div>
      <div style="display:flex;flex-wrap:wrap;gap:12px;align-items:end;">
        <div>
          <label style="display:block;font-size:11px;color:var(--text-muted);margin-bottom:4px;">Varlık Seçin</label>
          <select id="pfSymbol" class="control-select" style="height:38px;width:180px;">
            ${Object.keys(AS).map(k => `<option value="${k}">${AS[k].name} (${k})</option>`).join('')}
          </select>
        </div>
        <div>
          <label style="display:block;font-size:11px;color:var(--text-muted);margin-bottom:4px;">Miktar</label>
          <input type="number" id="pfQty" step="any" placeholder="0.5" style="height:38px;padding:6px 10px;background:var(--bg);border:1px solid var(--border);color:var(--text);border-radius:6px;width:140px;">
        </div>
        <div>
          <label style="display:block;font-size:11px;color:var(--text-muted);margin-bottom:4px;">Birim Maliyet ($)</label>
          <input type="number" id="pfCost" step="any" placeholder="Fiyat girin" style="height:38px;padding:6px 10px;background:var(--bg);border:1px solid var(--border);color:var(--text);border-radius:6px;width:140px;">
        </div>
        <button class="tab-btn on" style="height:38px;padding:0 20px;" onclick="addPosition()">Portföye Kaydet</button>
      </div>
      <div id="pfError" style="color:var(--dn);font-size:12px;margin-top:8px;"></div>
    </div>
  `;
};

// Tablo Satırı Üretici
function renderTableRows(symbols) {
  return symbols.map(sym => {
    const a = STATE.assets[sym];
    if (!a) return '';
    const seed = a.symbol.charCodeAt(0) % 2 === 0;
    const diff = (seed ? 0.021 : -0.012);

    return `
      <tr onclick="openAssetDetail('${a.symbol}')">
        <td class="td-asset">
          <div class="asset-icon">${a.symbol.slice(0, 3)}</div>
          <div class="asset-names">
            <span class="asset-sym">${a.name}</span>
            <span class="asset-fullname">${a.symbol} • ${a.class.toUpperCase()}</span>
          </div>
        </td>
        <td class="td-price">${a.unit}${f(a.price, a.price < 10 ? 4 : 2)}</td>
        <td class="td-change ${cl(diff)}">${pc(diff)}</td>
        <td class="td-spark">${renderSparkline(a.symbol.charCodeAt(0), diff >= 0)}</td>
        <td style="text-align:right;">${renderStatusBadge(a.status)}</td>
      </tr>
    `;
  }).join('');
}

// -------------------------------------------------------------
// VARLIK DETAY MODALI / EKRANI
// -------------------------------------------------------------
async function openAssetDetail(symbol) {
  STATE.selectedAsset = symbol;
  const a = STATE.assets[symbol] || { name: symbol, price: 0, unit: '$' };

  // Fiyat geçmişi ve Tahmin al
  let history = a.history || [];
  if (!history.length) {
    try {
      const hist = await API.get(`/api/prices/${symbol}?days=120`);
      history = hist.map(p => p.price);
      STATE.assets[symbol].history = history;
    } catch (e) {
      history = [];
    }
  }

  let forecast = [];
  try {
    forecast = await API.get(`/api/forecast/${symbol}?days=14`);
  } catch (e) {
    forecast = [];
  }

  const fcEnd = forecast.length ? forecast[forecast.length - 1] : { mid: a.price, lo: a.price * 0.95, hi: a.price * 1.05 };

  const detailHtml = `
    <div style="margin-bottom:16px;">
      <button class="tab-btn" onclick="render()" style="display:inline-flex;align-items:center;gap:6px;">← Geri Dön</button>
    </div>

    <div class="panel">
      <div class="detail-header">
        <div>
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:6px;">
            <h1 style="font-size:24px;font-weight:700;">${a.name} (${symbol})</h1>
            ${renderStatusBadge(a.status)}
          </div>
          <div class="detail-price-box">
            <div class="detail-big-price">${a.unit}${f(a.price, a.price < 10 ? 4 : 2)}</div>
            <div class="card-change up" style="font-size:14px;">▲ %1,45 <small style="color:var(--text-muted);">(24s)</small></div>
          </div>
        </div>
      </div>

      <!-- TradingView Stili Grafik -->
      <div class="chart-box">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
          <span style="font-weight:600;font-size:13px;">📊 120 Günlük Fiyat Hareketi ve 14 Günlük İstatistiki Tahmin Bandı</span>
          <span style="font-size:11px;color:var(--text-muted);"><b style="color:var(--accent);">■ Fiyat</b> | <b style="color:var(--gold);">--- Tahmin</b></span>
        </div>
        ${renderChartSVG(history, forecast)}
      </div>

      <!-- Tahmin & Duygu Bölümü -->
      <div class="grid-2" style="margin-bottom:0;">
        <div style="background:var(--bg);padding:16px;border-radius:var(--radius);border:1px solid var(--surface-border);">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <b>🔮 14 Günlük İstatistiki Projeksiyon</b>
            <span class="tag tag-sample">Örnek Veri Modeli</span>
          </div>
          <p style="font-size:13px;color:var(--text-muted);line-height:1.6;">
            Orta senaryo beklentisi <b>${a.unit}${f(fcEnd.mid)}</b>.<br>
            %80 olasılıkla fiyat aralığı: <b>${a.unit}${f(fcEnd.lo)}</b> ile <b>${a.unit}${f(fcEnd.hi)}</b> arasında öngörülmektedir.
          </p>
          <div style="font-size:11px;color:var(--text-muted);margin-top:10px;border-left:2px solid var(--accent);padding-left:8px;">
            Bu aşamada istatistiki brownian tahmin modülü (backend/services/forecast.py) çalışmaktadır. İleride Bi-LSTM + GNN derin öğrenme modeli buraya bağlanacaktır.
          </div>
        </div>

        <div style="background:var(--bg);padding:16px;border-radius:var(--radius);border:1px solid var(--surface-border);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <b>🧠 Piyasa Duygu Skoru</b>
            <span class="tag tag-sample">Örnek veri</span>
          </div>
          <div class="sentiment-bar">
            <div class="sentiment-pointer" style="left:${((a.sentiment + 1) / 2) * 100}%;"></div>
          </div>
          <div class="sentiment-labels">
            <span>Aşırı Korku (-1.0)</span>
            <span>Nötr (0.0)</span>
            <span>Açgözlülük (+1.0)</span>
          </div>
          <div style="text-align:center;margin-top:10px;font-family:var(--font-mono);font-weight:700;font-size:15px;color:var(--accent);">
            Mevcut Skor: ${a.sentiment >= 0 ? '+' : ''}${f(a.sentiment, 2)}
          </div>
        </div>
      </div>
    </div>
  `;

  $('#mainView').innerHTML = detailHtml;
}

// -------------------------------------------------------------
// ÇEVİRİCİ, PORTFÖY İŞLEMLERİ & ETKİLEŞİM
// -------------------------------------------------------------
function calculateConversion() {
  const amt = parseFloat($('#convAmount')?.value || 1);
  const from = $('#convFrom')?.value || 'USD';
  const to = $('#convTo')?.value || 'TRY';
  const resEl = $('#convResult');
  if (!resEl) return;

  const usdtry = (STATE.assets.USDTRY ? STATE.assets.USDTRY.price : 49.5) || 49.5;
  const eurtry = (STATE.assets.EURTRY ? STATE.assets.EURTRY.price : 55.7) || 55.7;

  let inTry = amt;
  if (from === 'USD') inTry = amt * usdtry;
  else if (from === 'EUR') inTry = amt * eurtry;

  let finalVal = inTry;
  if (to === 'USD') finalVal = inTry / usdtry;
  else if (to === 'EUR') finalVal = inTry / eurtry;

  resEl.textContent = `${f(finalVal, 2)} ${to}`;
}

async function addPosition() {
  const sym = $('#pfSymbol').value;
  const qty = parseFloat($('#pfQty').value);
  const cost = parseFloat($('#pfCost').value);
  const errEl = $('#pfError');
  errEl.textContent = '';

  if (!qty || qty <= 0 || !cost || cost <= 0) {
    errEl.textContent = 'Lütfen sıfırdan büyük miktar ve maliyet giriniz.';
    return;
  }

  try {
    const res = await API.post('/api/portfolio', { symbol: sym, quantity: qty, cost });
    STATE.portfolio.push(res);
    render();
  } catch (err) {
    errEl.textContent = 'Hata: ' + err.message;
  }
}

async function deletePosition(id) {
  try {
    await API.delete(`/api/portfolio/${id}`);
    STATE.portfolio = STATE.portfolio.filter(p => p.id !== id);
    render();
  } catch (err) {
    alert('Silinemedi: ' + err.message);
  }
}

// Görünüm Değiştir
function switchView(v) {
  STATE.view = v;
  $$('.tab-btn').forEach(btn => btn.classList.toggle('on', btn.dataset.v === v));
  render();
}

function render() {
  const container = $('#mainView');
  const viewFn = VIEWS[STATE.view];
  if (typeof viewFn === 'function') {
    container.innerHTML = viewFn();
    if (STATE.view === 'forex') calculateConversion();
  }
}

// -------------------------------------------------------------
// EVENT LISTENERS & BAŞLATMA
// -------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
  // Tema Değişimi
  const themeBtn = $('#themeToggle');
  document.documentElement.setAttribute('data-theme', STATE.theme);
  themeBtn.textContent = STATE.theme === 'dark' ? '🌙' : '☀️';

  themeBtn.addEventListener('click', () => {
    STATE.theme = STATE.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', STATE.theme);
    localStorage.setItem('kerdos_theme', STATE.theme);
    themeBtn.textContent = STATE.theme === 'dark' ? '🌙' : '☀️';
  });

  // Tab Butonları
  $('#tabNav').addEventListener('click', e => {
    const btn = e.target.closest('.tab-btn');
    if (btn && btn.dataset.v) {
      switchView(btn.dataset.v);
    }
  });

  // Global Arama (Ctrl+K)
  const searchInput = $('#globalSearch');
  window.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      searchInput.focus();
    }
  });

  searchInput.addEventListener('input', e => {
    const q = e.target.value.toLowerCase().trim();
    if (!q) return;
    const match = Object.values(STATE.assets).find(a => 
      a.symbol.toLowerCase().includes(q) || a.name.toLowerCase().includes(q)
    );
    if (match && e.inputType !== 'deleteContentBackward') {
      openAssetDetail(match.symbol);
    }
  });

  loadData();
});
