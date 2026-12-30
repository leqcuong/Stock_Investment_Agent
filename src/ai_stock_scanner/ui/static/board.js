/* The watch desk's keys (spec v7 F22.6) and chart (spec v2 F1.4, v3 S12). The only script: everything else is server-rendered.
   Draws the selected stock with TradingView Lightweight Charts from /api/bars on this computer; nothing is fetched from
   anywhere else. The data are in VND (the dashed lines are exactly the stored plan, stop and cost); shown in thousand VND.
   Colours come from the page's CSS tokens; the legend shows the bar under the cursor (or the last one). */
(function () {
  "use strict";
  // Keys: / finds a ticker, up and down walk the list on the left, 1 2 3 change the page. Never while typing.
  var PAGES = {"1": "/board", "2": "/signals", "3": "/market"};
  var current = document.querySelector(".names tr.sel");
  if (current) { current.scrollIntoView({block: "nearest"}); }
  document.addEventListener("keydown", function (e) {
    var tag = (e.target.tagName || "").toLowerCase();
    if (e.ctrlKey || e.altKey || e.metaKey || tag === "input" || tag === "select" || tag === "textarea") { return; }
    if (e.key === "/") {
      e.preventDefault();
      document.getElementById("find").focus();
    } else if (PAGES[e.key]) {
      location.href = PAGES[e.key];
    } else if (current && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      var row = e.key === "ArrowDown" ? current.nextElementSibling : current.previousElementSibling;
      if (row) { location.href = row.querySelector("a").href; }
    }
  });

  function stored(key, fallback) {                    // the owner's choices, kept in this browser only
    try { return JSON.parse(localStorage.getItem(key)) || fallback; } catch (e) { return fallback; }
  }
  function store(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* it lasts until the page is left */ }
  }
  var fold = document.getElementById("fold");         // the right panel can be folded away
  var desk = document.querySelector(".desk");
  if (fold && desk) {
    fold.hidden = false;
    desk.classList.toggle("wide", stored("desk:fold", false));
    fold.addEventListener("click", function () { store("desk:fold", desk.classList.toggle("wide")); });
  }
  document.addEventListener("click", function (e) {   // an open menu closes when the owner clicks elsewhere
    document.querySelectorAll("details.menu[open]").forEach(function (m) { if (!m.contains(e.target)) { m.open = false; } });
  });

  var box = document.getElementById("chart");
  var LC = window.LightweightCharts;
  if (!box || !LC) { return; }
  var css = getComputedStyle(document.documentElement);
  function token(name, fallback) { return (css.getPropertyValue("--" + name) || "").trim() || fallback; }
  var COLORS = {up: token("up", "#2EC58D"), down: token("down", "#F85A6A"), text: token("mut", "#8F97A6"), grid: "#1A1D25", bg: token("bg", "#0E1014"),
                fg: token("fg", "#E8EAED"), info: token("info", "#93A2FF"), gold: token("ref", "#F2B84B"),
                ema10: "#F2A65A", ema20: "#93A2FF", sma20: "#4DD0E1", sma50: "#E57BD0", sma200: "#B0B6C3", rsi: "#B0B6C3", macd: "#93A2FF", signal: "#F2A65A",
                entry: "#93A2FF", stop: token("down", "#F85A6A"), target: token("up", "#2EC58D"), cost: "#B0B6C3", ceiling: token("ceil", "#D47CFF"),
                floor: token("floor", "#3CC8E6"), draw: "#4DD0E1", back: token("ref", "#F2B84B"), wrong: token("down", "#F85A6A")};
  // tone of a signal -> colour, below the bar or above it, filled box or outline
  var TONES = {up: [COLORS.up, true, true], up2: [COLORS.up, true, false], mut: [COLORS.info, true, true],
               dn: [COLORS.down, false, true], dn2: [COLORS.down, false, false], ref: [COLORS.gold, false, false]};
  var MONTHS = {"3M": 3, "6M": 6, "1Y": 12, "3Y": 36};
  var state = Object.assign({range: "3M", tf: "D", rsi: false, macd: false, limits: false, level: "L"}, stored("desk:view", {}));
  state.ma = Object.assign({ema10: true, ema20: true, sma20: false, sma50: false, sma200: false}, state.ma);
  var cache = {};
  var data = null;
  var chart = null;
  var candles = null;
  var whole = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 0});
  var two = new Intl.NumberFormat("vi-VN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  function price(p) { return two.format(p / 1000); }  // VND -> thousand VND
  var THOUSAND = {type: "custom", minMove: 1, formatter: price};
  var legend = document.getElementById("legend");
  // Drawings of this stock (spec v7 S35), kept in this browser only: {k: "h", p: price}, {k: "v", d: date} or, for a trend line
  // and a ray, {k: "t" | "r", a: [date, price], b: [date, price]}.
  var KEY = "draw:" + box.getAttribute("data-t");
  var REPEAT = 5;                  // bars within which a repeated signal is not named again
  var HIT = 10;                    // pixels around a drawing that count as "on it"
  var mode = null;                 // the pressed drawing button, or null for the plain cursor
  var firstPoint = null;           // the first point of a trend line or ray
  var drawings = readDrawings();

  function readDrawings() {
    var d = stored(KEY, []);
    return Array.isArray(d) ? d.filter(function (x) {
      return x && (x.k === "h" ? x.p > 0 : x.k === "v" ? x.d : (x.k === "t" || x.k === "r") && x.a && x.b);
    }) : [];
  }

  function saveDrawings() {
    store(KEY, drawings);
    overlay.update();
  }

  function xOf(d) {                // the pixel of the bar that holds date d, or null
    var b = barOn(d);
    return b ? chart.timeScale().timeToCoordinate(b.d) : null;
  }

  function shape(d, w, h) {        // the drawing as a segment [x1, y1, x2, y2] on a pane of w x h pixels, or null
    if (d.k === "h") { var y = candles.priceToCoordinate(d.p); return y === null ? null : [0, y, w, y]; }
    if (d.k === "v") { var x = xOf(d.d); return x === null ? null : [x, 0, x, h]; }
    var s = [xOf(d.a[0]), candles.priceToCoordinate(d.a[1]), xOf(d.b[0]), candles.priceToCoordinate(d.b[1])];
    if (s.indexOf(null) >= 0 || s[0] >= s[2]) { return null; }
    if (d.k === "r") { s[3] += (s[3] - s[1]) * (w - s[2]) / (s[2] - s[0]); s[2] = Math.max(w, s[2]); }
    return s;
  }

  function distance(d, point) {    // pixels from the clicked point to the drawing
    var s = shape(d, chart.timeScale().width(), box.clientHeight);
    if (!s) { return Infinity; }
    var dx = s[2] - s[0];
    var dy = s[3] - s[1];
    var t = Math.max(0, Math.min(1, ((point.x - s[0]) * dx + (point.y - s[1]) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(s[0] + t * dx - point.x, s[1] + t * dy - point.y);
  }

  function setMode(m) {
    mode = m;
    firstPoint = null;
    press("[data-draw]", function (x) { return x.getAttribute("data-draw") === (mode || "c"); });
    box.style.cursor = mode ? "crosshair" : "";
  }

  function clicked(p) {
    if (!mode || !p.point || !p.time || p.paneIndex) { return; }
    var at = [day(p.time), Math.round(candles.coordinateToPrice(p.point.y))];
    if (mode === "x") {
      var near = drawings.map(function (d) { return distance(d, p.point); });
      var best = Math.min.apply(null, near);
      if (best > HIT) { return; }
      drawings.splice(near.indexOf(best), 1);
    } else if (mode === "h") {
      drawings.push({k: "h", p: at[1]});
    } else if (mode === "v") {
      drawings.push({k: "v", d: at[0]});
    } else if (firstPoint === null || firstPoint[0] === at[0]) {
      firstPoint = at;
      return;
    } else {
      drawings.push(firstPoint[0] < at[0] ? {k: mode, a: firstPoint, b: at} : {k: mode, a: at, b: firstPoint});
    }
    setMode(null);
    saveDrawings();
  }

  // Everything drawn over the candles: the strip of the trend, the drawings and the names of the signals.
  var overlay = {
    attached: function (p) { this.request = p.requestUpdate; },
    detached: function () { this.request = null; },
    update: function () { if (this.request) { this.request(); } },
    updateAllViews: function () {},
    paneViews: function () {
      return [{zOrder: function () { return "top"; }, renderer: function () {
        return {draw: function (target) { target.useMediaCoordinateSpace(function (s) { paint(s.context, s.mediaSize.width, s.mediaSize.height); }); }};
      }}];
    }
  };

  function paint(ctx, w, h) {
    var step = chart.timeScale().options().barSpacing;
    var xs = data.bars.map(function (b) { return chart.timeScale().timeToCoordinate(b.d); });
    xs.forEach(function (x, i) {
      if (x === null || x < -step || x > w + step || data.trend[i] === null) { return; }
      ctx.fillStyle = data.trend[i] > 0 ? COLORS.up : COLORS.down;
      ctx.fillRect(Math.floor(x - step / 2), h - 4, Math.ceil(step) + 1, 4);
    });
    ctx.strokeStyle = COLORS.draw;
    ctx.lineWidth = 1.5;
    drawings.forEach(function (d) {
      var s = shape(d, w, h);
      if (!s) { return; }
      ctx.beginPath();
      ctx.moveTo(s[0], s[1]);
      ctx.lineTo(s[2], s[3]);
      ctx.stroke();
    });
    names(ctx, w, h);
  }

  function names(ctx, w, h) {      // an arrow at every signal; its name in a box where there is room, the newest first
    var taken = legend ? [[0, 0, legend.offsetLeft + legend.offsetWidth, legend.offsetTop + legend.offsetHeight]] : [];
    var boxes = [];
    var font = "600 12px " + getComputedStyle(document.body).fontFamily;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = font;
    data.marks.forEach(function (m) {
      if (m.level && m.level.indexOf(state.level) < 0) { return; }
      var x = chart.timeScale().timeToCoordinate(m.bar.d);
      var y = x === null ? null : candles.priceToCoordinate(m.below ? m.bar.l : m.bar.h);
      if (y === null || x < 0 || x > w) { return; }
      var way = m.below ? 1 : -1;
      var tip = y + way * 5;
      ctx.fillStyle = m.color;
      ctx.beginPath();
      ctx.moveTo(x, tip);
      ctx.lineTo(x - 5, tip + way * 8);
      ctx.lineTo(x + 5, tip + way * 8);
      ctx.fill();
      if (!m.text) { return; }
      var bw = ctx.measureText(m.text).width + 14;
      var left = Math.max(2, Math.min(w - bw - 2, x - bw / 2));
      for (var k = 0; k < 3; k += 1) {
        var top = m.below ? tip + 11 + k * 23 : tip - 11 - 20 - k * 23;
        var hit = taken.some(function (q) { return left < q[0] + q[2] + 3 && q[0] < left + bw + 3 && top < q[1] + q[3] + 2 && q[1] < top + 22; });
        if (hit || top < 0 || top + 20 > h - 6) { continue; }
        taken.push([left, top, bw, 20]);
        boxes.push([m, left, top, bw]);
        if (k) {                   // moved away from its arrow: a thin line joins them
          ctx.strokeStyle = m.color;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(x, tip + way * 8);
          ctx.lineTo(x, m.below ? top : top + 20);
          ctx.stroke();
        }
        break;
      }
    });
    boxes.forEach(function (b) {
      ctx.beginPath();
      ctx.roundRect(b[1], b[2], b[3], 20, 4);
      ctx.fillStyle = b[0].solid ? b[0].color : COLORS.bg;
      ctx.fill();
      ctx.strokeStyle = b[0].color;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = b[0].solid ? (b[0].color === COLORS.down ? "#FFFFFF" : COLORS.bg) : b[0].color;
      ctx.fillText(b[0].text, b[1] + b[3] / 2, b[2] + 10.5);
    });
  }

  function marks() {               // the owner's trades and the signals, the newest first
    var trades = data.fills.map(function (f) {
      var buy = f.side === "BUY";
      return {bar: barOn(f.d), below: buy, solid: true, color: COLORS.fg, text: (buy ? "Mua " : "Bán ") + price(f.price)};
    });
    var seen = {};                 // the same signal again within a few bars gets an arrow only, unless it is the latest bar's
    var last = data.bars.length - 1;
    var found = data.signals.map(function (s) {
      var at = data.bars.findIndex(function (b) { return b.d === s.d; });
      var again = seen[s.code] !== undefined && at - seen[s.code] <= REPEAT && at !== last;
      seen[s.code] = at;
      return {s: s, name: again ? "" : s.name};
    });
    return trades.concat(found.reverse().map(function (x) {
      var s = x.s;
      var tone = TONES[s.tone];
      return {bar: barOn(s.d), below: tone[1], solid: tone[2], color: tone[0], text: x.name, level: s.levels};
    })).filter(function (m) { return m.bar; });
  }

  function points(values) {        // a missing value is whitespace, so every series stays aligned with the bars
    return data.bars.map(function (b, i) {
      return values[i] === null ? {time: b.d} : {time: b.d, value: values[i]};
    });
  }

  function line(pane, values, color, format) {
    var s = chart.addSeries(LC.LineSeries, {color: color, priceFormat: format || THOUSAND, lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
                                            crosshairMarkerVisible: false}, pane);
    s.setData(points(values));
    return s;
  }

  function setRange() {
    var bars = data.bars;
    if (!bars.length) { return; }
    if (state.range === "ALL") { chart.timeScale().fitContent(); return; }
    var last = bars[bars.length - 1].d;
    var from = new Date(last + "T00:00:00Z");
    from.setUTCMonth(from.getUTCMonth() - MONTHS[state.range]);
    var start = from.toISOString().slice(0, 10);
    if (start < bars[0].d) { chart.timeScale().fitContent(); return; }
    var first = bars.findIndex(function (b) { return b.d >= start; });
    chart.timeScale().setVisibleLogicalRange({from: first, to: bars.length + 2});            // room for the last date
  }

  function day(t) {                // the crosshair's time: "YYYY-MM-DD", a business day object or a UTC timestamp
    function pad(n) { return (n < 10 ? "0" : "") + n; }
    if (typeof t === "string") { return t; }
    if (typeof t === "number") { return new Date(t * 1000).toISOString().slice(0, 10); }
    return t.year + "-" + pad(t.month) + "-" + pad(t.day);
  }

  function barOn(d) {              // the bar that holds date d (a weekly bar is dated by its first session)
    var hit = null;
    data.bars.forEach(function (b) { if (b.d <= d) { hit = b; } });
    return hit;
  }

  function showLegend(b) {         // the lines on the chart by colour, then the bar under the cursor
    if (!legend || !b) { return; }
    legend.textContent = "";
    function add(text, color, dash) {
      var s = document.createElement("span");
      if (dash) { var i = document.createElement("i"); i.style.background = color; s.appendChild(i); } else { s.style.color = color; }
      s.appendChild(document.createTextNode(text));
      legend.appendChild(s);
    }
    Object.keys(state.ma).forEach(function (k) { if (state.ma[k]) { add(k.toUpperCase(), COLORS[k], true); } });
    lines().forEach(function (l) { add(l.label + " " + price(l.price), COLORS[l.kind] || COLORS.text); });
    legend.appendChild(document.createElement("br"));
    var i = data.bars.indexOf(b);
    var prev = i > 0 ? data.bars[i - 1].c : null;
    var chg = prev ? (b.c / prev - 1) * 100 : null;
    add(b.d.slice(8) + "/" + b.d.slice(5, 7) + "/" + b.d.slice(0, 4) + (state.tf === "W" ? " (tuần)" : ""), COLORS.text);
    add("Mở " + price(b.o) + "  Cao " + price(b.h) + "  Thấp " + price(b.l) + "  Đóng " + price(b.c) +
        (chg === null ? "" : "  " + (chg >= 0 ? "+" : "") + two.format(chg) + "%"), chg === null ? COLORS.text : chg >= 0 ? COLORS.up : COLORS.down);
    add("KL " + whole.format(b.v || 0), COLORS.text);
  }

  function lines() {               // next session's limits only on request: they crowd the prices
    return data.lines.filter(function (l) { return state.limits || (l.kind !== "ceiling" && l.kind !== "floor"); });
  }

  function tick(t, type) {         // 0 a new year, 1 a new month, otherwise a day
    var d = day(t);
    return type === 0 ? d.slice(0, 4) : type === 1 ? "Th " + Number(d.slice(5, 7)) : d.slice(8) + "/" + d.slice(5, 7);
  }

  function draw() {
    if (chart) { chart.remove(); }
    chart = LC.createChart(box, {
      autoSize: true,
      layout: {attributionLogo: true, fontSize: 12, background: {color: COLORS.bg}, textColor: COLORS.text},
      grid: {vertLines: {color: COLORS.grid}, horzLines: {color: COLORS.grid}},
      localization: {locale: "vi-VN"},
      rightPriceScale: {borderVisible: false, scaleMargins: {top: 0.14, bottom: 0.2}, tickMarkDensity: 4},
      timeScale: {borderVisible: false, rightOffset: 3, tickMarkFormatter: tick}
    });
    candles = chart.addSeries(LC.CandlestickSeries, {priceFormat: THOUSAND, upColor: COLORS.up, downColor: COLORS.down, borderVisible: false,
                                                    wickUpColor: COLORS.up, wickDownColor: COLORS.down});
    candles.setData(data.bars.map(function (b) { return {time: b.d, open: b.o, high: b.h, low: b.l, close: b.c}; }));
    Object.keys(state.ma).forEach(function (k) {
      var values = data[k.slice(0, 3)][k.slice(3)];
      if (state.ma[k] && values.some(function (v) { return v !== null; })) { line(0, values, COLORS[k]); }
    });
    var vol = chart.addSeries(LC.HistogramSeries, {priceScaleId: "vol", priceFormat: {type: "volume"}, priceLineVisible: false, lastValueVisible: false});
    vol.priceScale().applyOptions({scaleMargins: {top: 0.84, bottom: 0.015}});
    vol.setData(data.bars.map(function (b) { return {time: b.d, value: b.v || 0, color: (b.c >= b.o ? COLORS.up : COLORS.down) + "66"}; }));
    lines().forEach(function (l) {
      candles.createPriceLine({price: l.price, color: COLORS[l.kind] || COLORS.text, lineWidth: 1, lineStyle: LC.LineStyle.Dotted,
                               axisLabelVisible: true, title: ""});
    });
    data.marks = marks();
    candles.attachPrimitive(overlay);
    var pane = 1;
    if (state.rsi) {
      var r = line(pane, data.rsi14, COLORS.rsi, {type: "price", precision: 0, minMove: 1});
      r.createPriceLine({price: 70, color: COLORS.text, lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false});
      r.createPriceLine({price: 30, color: COLORS.text, lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false});
      pane += 1;
    }
    if (state.macd) {
      var h = chart.addSeries(LC.HistogramSeries, {priceFormat: THOUSAND, priceLineVisible: false, lastValueVisible: false}, pane);
      h.setData(data.bars.map(function (b, i) {
        var v = data.macd.hist[i];
        return v === null ? {time: b.d} : {time: b.d, value: v, color: v >= 0 ? COLORS.up : COLORS.down};
      }));
      line(pane, data.macd.line, COLORS.macd);
      line(pane, data.macd.signal, COLORS.signal);
    }
    chart.subscribeClick(clicked);
    chart.subscribeCrosshairMove(function (p) {
      var b = p && p.time ? barOn(day(p.time)) : null;
      showLegend(b || data.bars[data.bars.length - 1]);
    });
    showLegend(data.bars[data.bars.length - 1]);
    setRange();
  }

  function press(selector, isOn) {
    document.querySelectorAll(selector).forEach(function (b) { b.setAttribute("aria-pressed", isOn(b) ? "true" : "false"); });
  }

  function pressAll() {
    press("[data-range]", function (x) { return x.getAttribute("data-range") === state.range; });
    press("[data-tf]", function (x) { return x.getAttribute("data-tf") === state.tf; });
    press("[data-ma]", function (x) { return state.ma[x.getAttribute("data-ma")]; });
    press("[data-lv]", function (x) { return x.getAttribute("data-lv") === state.level; });
    press("[data-pane]", function (x) { return state[x.getAttribute("data-pane")]; });
    store("desk:view", state);
  }

  function load() {
    var key = state.tf;
    if (cache[key]) { data = cache[key]; draw(); return; }
    var q = "/api/bars?t=" + encodeURIComponent(box.getAttribute("data-t")) + (key === "W" ? "&w=1" : "");
    fetch(q, {credentials: "same-origin"})
      .then(function (r) { if (!r.ok) { throw new Error(String(r.status)); } return r.json(); })
      .then(function (d) {
        cache[key] = data = d;
        document.getElementById("chart-notes").textContent = d.notes.join(" ");
        if (!d.bars.length) { box.textContent = "Không có dữ liệu giá cho mã này."; return; }
        draw();
      })
      .catch(function () { box.textContent = "Không tải được dữ liệu biểu đồ."; });
  }

  document.querySelectorAll("[data-range]").forEach(function (b) {
    b.addEventListener("click", function () {
      state.range = b.getAttribute("data-range");
      pressAll();
      if (data) { setRange(); }
    });
  });
  document.querySelectorAll("[data-tf]").forEach(function (b) {
    b.addEventListener("click", function () {
      if (state.tf === b.getAttribute("data-tf")) { return; }
      state.tf = b.getAttribute("data-tf");
      pressAll();
      load();
    });
  });
  document.querySelectorAll("[data-lv]").forEach(function (b) {
    b.addEventListener("click", function () {
      state.level = b.getAttribute("data-lv");
      pressAll();
      if (data) { draw(); }
    });
  });
  document.querySelectorAll("[data-ma]").forEach(function (b) {
    b.addEventListener("click", function () {
      var p = b.getAttribute("data-ma");
      state.ma[p] = !state.ma[p];
      pressAll();
      if (data) { draw(); }
    });
  });
  document.querySelectorAll("[data-pane]").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.getAttribute("data-pane");
      state[k] = !state[k];
      pressAll();
      if (data) { draw(); }
    });
  });
  document.querySelectorAll("[data-draw]").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.getAttribute("data-draw");
      if (!data) { return; }
      if (k !== "all") { setMode(k === "c" || mode === k ? null : k); return; }
      setMode(null);
      if (drawings.length && window.confirm("Xóa mọi hình vẽ của mã " + box.getAttribute("data-t") + "?")) {
        drawings = [];
        saveDrawings();
      }
    });
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { setMode(null); } });
  pressAll();
  setMode(null);
  load();
}());
