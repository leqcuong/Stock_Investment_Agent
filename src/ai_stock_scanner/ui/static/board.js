/* The decision board's chart (spec v2 F1.4, spec v3 S12). The only script on the board: everything else is server-rendered.
   Draws the selected stock with TradingView Lightweight Charts from /api/bars on this computer; nothing is fetched from
   anywhere else. Prices are VND, so the dashed lines are exactly the stored plan, stop, cost and price-limit values.
   Colours come from the page's CSS tokens; the legend shows the bar under the cursor (or the last one). */
(function () {
  "use strict";
  var box = document.getElementById("chart");
  var LC = window.LightweightCharts;
  if (!box || !LC) { return; }
  var css = getComputedStyle(document.documentElement);
  function token(name, fallback) { return (css.getPropertyValue("--" + name) || "").trim() || fallback; }
  var COLORS = {up: token("up", "#2EBD85"), down: token("down", "#F85A6A"), text: token("mut", "#848E9C"),
                grid: token("line", "#2A2E39"), bg: token("surface", "#131722"),
                sma20: "#F29900", sma50: "#4C8DFF", sma200: "#B57BFF", vol: "rgba(132,142,156,0.35)", rsi: "#B0B6C3",
                macd: "#4C8DFF", signal: "#F29900", entry: "#4C8DFF", stop: token("down", "#F85A6A"),
                target: token("up", "#2EBD85"), cost: "#B0B6C3", ceiling: token("ceil", "#D47CFF"), floor: token("floor", "#3CC8E6")};
  var MONTHS = {"3M": 3, "6M": 6, "1Y": 12, "3Y": 36};
  var state = {range: "6M", tf: "D", rsi: false, macd: false, sma: {"20": true, "50": true, "200": true}};
  var cache = {};
  var data = null;
  var chart = null;
  var candles = null;
  var fmt = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 0});
  var legend = document.getElementById("legend");

  function points(values) {        // a missing value is whitespace, so every series stays aligned with the bars
    return data.bars.map(function (b, i) {
      return values[i] === null ? {time: b.d} : {time: b.d, value: values[i]};
    });
  }

  function line(pane, values, color) {
    var s = chart.addSeries(LC.LineSeries, {color: color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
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
    chart.timeScale().setVisibleRange({from: start, to: last});
  }

  function day(t) {                // the crosshair's time: "YYYY-MM-DD", a business day object or a UTC timestamp
    function two(n) { return (n < 10 ? "0" : "") + n; }
    if (typeof t === "string") { return t; }
    if (typeof t === "number") { return new Date(t * 1000).toISOString().slice(0, 10); }
    return t.year + "-" + two(t.month) + "-" + two(t.day);
  }

  function barOn(d) {              // the bar that holds date d (a weekly bar is dated by its first session)
    var hit = null;
    data.bars.forEach(function (b) { if (b.d <= d) { hit = b; } });
    return hit;
  }

  function showLegend(b) {
    if (!legend || !b) { return; }
    var i = data.bars.indexOf(b);
    var prev = i > 0 ? data.bars[i - 1].c : null;
    var chg = prev ? (b.c / prev - 1) * 100 : null;
    legend.textContent = b.d + (state.tf === "W" ? " (tuần)" : "") + "  O " + fmt.format(b.o) + "  H " + fmt.format(b.h) +
      "  L " + fmt.format(b.l) + "  C " + fmt.format(b.c) +
      (chg === null ? "" : "  " + (chg >= 0 ? "+" : "") + chg.toFixed(2).replace(".", ",") + "%") +
      "  KL " + fmt.format(b.v || 0);
    legend.style.color = chg === null ? COLORS.text : chg >= 0 ? COLORS.up : COLORS.down;
  }

  function draw() {
    if (chart) { chart.remove(); }
    chart = LC.createChart(box, {
      autoSize: true,
      layout: {attributionLogo: true, fontSize: 11, background: {color: COLORS.bg}, textColor: COLORS.text},
      grid: {vertLines: {color: COLORS.grid}, horzLines: {color: COLORS.grid}},
      localization: {locale: "vi-VN", priceFormatter: function (p) { return fmt.format(p); }},
      rightPriceScale: {borderVisible: false},
      timeScale: {borderVisible: false}
    });
    candles = chart.addSeries(LC.CandlestickSeries, {upColor: COLORS.up, downColor: COLORS.down, borderVisible: false,
                                                    wickUpColor: COLORS.up, wickDownColor: COLORS.down});
    candles.setData(data.bars.map(function (b) { return {time: b.d, open: b.o, high: b.h, low: b.l, close: b.c}; }));
    ["20", "50", "200"].forEach(function (p) {
      if (state.sma[p] && data.sma[p].some(function (v) { return v !== null; })) { line(0, data.sma[p], COLORS["sma" + p]); }
    });
    var vol = chart.addSeries(LC.HistogramSeries, {priceScaleId: "vol", priceFormat: {type: "volume"}, color: COLORS.vol,
                                                  priceLineVisible: false, lastValueVisible: false});
    vol.priceScale().applyOptions({scaleMargins: {top: 0.82, bottom: 0}});
    vol.setData(data.bars.map(function (b) { return {time: b.d, value: b.v || 0}; }));
    data.lines.forEach(function (l) {
      candles.createPriceLine({price: l.price, color: COLORS[l.kind] || COLORS.text, lineWidth: 1, lineStyle: LC.LineStyle.Dashed,
                               axisLabelVisible: true, title: l.label});
    });
    var marks = data.fills.map(function (f) {
      var b = barOn(f.d);
      if (!b) { return null; }
      var buy = f.side === "BUY";
      return {time: b.d, position: buy ? "belowBar" : "aboveBar", color: buy ? COLORS.up : COLORS.down,
              shape: buy ? "arrowUp" : "arrowDown", text: (buy ? "Mua " : "Bán ") + fmt.format(f.price)};
    }).filter(function (x) { return x; });
    if (marks.length) { LC.createSeriesMarkers(candles, marks); }
    var pane = 1;
    if (state.rsi) {
      var r = line(pane, data.rsi14, COLORS.rsi);
      r.createPriceLine({price: 70, color: COLORS.grid, lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false});
      r.createPriceLine({price: 30, color: COLORS.grid, lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false});
      pane += 1;
    }
    if (state.macd) {
      var h = chart.addSeries(LC.HistogramSeries, {priceLineVisible: false, lastValueVisible: false}, pane);
      h.setData(data.bars.map(function (b, i) {
        var v = data.macd.hist[i];
        return v === null ? {time: b.d} : {time: b.d, value: v, color: v >= 0 ? COLORS.up : COLORS.down};
      }));
      line(pane, data.macd.line, COLORS.macd);
      line(pane, data.macd.signal, COLORS.signal);
    }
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
    press("[data-sma]", function (x) { return state.sma[x.getAttribute("data-sma")]; });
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
  document.querySelectorAll("[data-sma]").forEach(function (b) {
    b.addEventListener("click", function () {
      var p = b.getAttribute("data-sma");
      state.sma[p] = !state.sma[p];
      pressAll();
      if (data) { draw(); }
    });
  });
  document.querySelectorAll("[data-pane]").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.getAttribute("data-pane");
      state[k] = !state[k];
      b.setAttribute("aria-pressed", state[k] ? "true" : "false");
      if (data) { draw(); }
    });
  });
  pressAll();
  load();
}());
