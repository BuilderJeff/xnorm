// Draws the x_norm-by-lifetime chart as inline SVG from window.XNORM_RESULTS.
(function () {
  var data = window.XNORM_RESULTS;
  if (!data) return;
  var NS = "http://www.w3.org/2000/svg";
  var rows = data.rows;
  var buckets = ["<1h", "1h-1d", "1d-7d", "7d-30d", "30d-90d", ">=90d"];
  var pools = ["hourly", "3-hourly"];
  var color = { "hourly": "#3b5b7a", "3-hourly": "#b0793a" };

  function el(name, attrs, text) {
    var node = document.createElementNS(NS, name);
    for (var k in attrs) node.setAttribute(k, attrs[k]);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function find(pool, bucket) {
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].pool === pool && rows[i].bucket === bucket) return rows[i];
    }
    return null;
  }

  // log2 scale, so a doubling has the same height everywhere
  var maxVal = 1;
  rows.forEach(function (r) { maxVal = Math.max(maxVal, r.ci_high); });
  var top = Math.pow(2, Math.ceil(Math.log(maxVal) / Math.LN2));
  var bottom = 0.5;
  var W = 720, H = 360, L = 52, R = 16, T = 18, B = 56;
  var plotW = W - L - R, plotH = H - T - B;
  function y(v) {
    var t = (Math.log(v) - Math.log(bottom)) / (Math.log(top) - Math.log(bottom));
    return T + plotH * (1 - Math.max(0, Math.min(1, t)));
  }

  var svg = el("svg", { viewBox: "0 0 " + W + " " + H, role: "img",
    "aria-label": "x_norm by market lifetime, with 95 percent confidence intervals" });

  for (var v = bottom; v <= top + 1e-9; v *= 2) {
    svg.appendChild(el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), "class": "axis" }));
    svg.appendChild(el("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end", "class": "muted" }, String(v)));
  }
  svg.appendChild(el("line", { x1: L, x2: W - R, y1: y(1), y2: y(1),
    stroke: "#8a2d2d", "stroke-width": 1.5, "stroke-dasharray": "5 4" }));
  svg.appendChild(el("text", { x: L + 4, y: y(1) + 14, fill: "#8a2d2d",
    style: "fill:#8a2d2d" }, "martingale benchmark = 1"));

  var slot = plotW / buckets.length;
  var barW = Math.min(34, slot / 2 - 6);
  buckets.forEach(function (b, i) {
    var cx = L + slot * (i + 0.5);
    svg.appendChild(el("text", { x: cx, y: H - B + 18, "text-anchor": "middle" }, b));
    var present = pools.map(function (p) { return find(p, b); }).filter(Boolean);
    present.forEach(function (r, j) {
      var off = present.length === 1 ? 0 : (j === 0 ? -barW / 2 - 2 : barW / 2 + 2);
      var x = cx + off - barW / 2;
      var base = y(1);
      var yv = y(r.x_norm);
      svg.appendChild(el("rect", { x: x, width: barW, y: Math.min(base, yv),
        height: Math.max(1, Math.abs(base - yv)), fill: color[r.pool], opacity: 0.88 }));
      var mid = x + barW / 2;
      svg.appendChild(el("line", { x1: mid, x2: mid, y1: y(r.ci_low), y2: y(r.ci_high), stroke: "#1d1d1b", "stroke-width": 1.4 }));
      [r.ci_low, r.ci_high].forEach(function (c) {
        svg.appendChild(el("line", { x1: mid - 4, x2: mid + 4, y1: y(c), y2: y(c), stroke: "#1d1d1b", "stroke-width": 1.4 }));
      });
      svg.appendChild(el("text", { x: mid, y: y(r.ci_high) - 5, "text-anchor": "middle" }, r.x_norm.toFixed(2)));
      svg.appendChild(el("text", { x: mid, y: H - B + 33, "text-anchor": "middle", "class": "muted" }, "n=" + r.markets));
    });
  });
  svg.appendChild(el("text", { x: 12, y: T + plotH / 2, "text-anchor": "middle", "class": "muted",
    transform: "rotate(-90 12 " + (T + plotH / 2) + ")" }, "x_norm (log scale)"));

  // legend
  var lx = L + 4;
  pools.forEach(function (p) {
    svg.appendChild(el("rect", { x: lx, y: T + 2, width: 10, height: 10, fill: color[p], opacity: 0.88 }));
    svg.appendChild(el("text", { x: lx + 15, y: T + 11 }, p + " prices"));
    lx += 110;
  });
  document.getElementById("chart").appendChild(svg);

  var tbody = document.querySelector("#results tbody");
  rows.forEach(function (r) {
    var tr = document.createElement("tr");
    [r.pool, r.bucket, r.markets, r.price_changes, r.x_norm.toFixed(3),
      "[" + r.ci_low.toFixed(3) + ", " + r.ci_high.toFixed(3) + "]"].forEach(function (c) {
      var td = document.createElement("td");
      td.textContent = c;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  var meta = data.meta;
  document.getElementById("asof").textContent = meta.as_of;
  document.getElementById("nmarkets").textContent = data.total_markets;
  document.getElementById("nboot").textContent = data.n_boot;
})();
