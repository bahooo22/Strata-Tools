/* #87: замер фактической палитры и контраста отрендеренного mermaid svg на file://.
   Выполняется ВНУТРИ страницы docs/index.html через docs_accept8_cdp_2026-12-01.py --page.
   Возвращает JSON: отпечатки цветов в светлой и тёмной темах + контраст подписей. */
(async function () {
  var OUT = { init: {}, samples: [], equal: {}, err: [] };

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function until(pred, ms) {
    var t0 = Date.now();
    while (Date.now() - t0 < ms) { var v = pred(); if (v) return v; await sleep(60); }
    return null;
  }

  /* --- цвет --- */
  function parse(str) {
    if (!str) return null;
    var m = String(str).match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    var p = m[1].split(/[,\s/]+/).filter(function (x) { return x.length; }).map(parseFloat);
    if (p.length < 3 || p.some(isNaN)) return null;
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  }
  function blend(fg, bg) {
    if (!fg) return bg;
    if (fg.a >= 1) return fg;
    var b = bg || { r: 255, g: 255, b: 255, a: 1 };
    var k = fg.a;
    return { r: fg.r * k + b.r * (1 - k), g: fg.g * k + b.g * (1 - k), b: fg.b * k + b.b * (1 - k), a: 1 };
  }
  function chan(c) { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  function lum(c) { return 0.2126 * chan(c.r) + 0.7152 * chan(c.g) + 0.0722 * chan(c.b); }
  function ratio(a, b) {
    if (!a || !b) return null;
    var l1 = lum(a), l2 = lum(b);
    return Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100;
  }
  function hex(c) {
    if (!c) return null;
    function h(v) { var s = Math.round(v).toString(16); return s.length < 2 ? "0" + s : s; }
    return "#" + h(c.r) + h(c.g) + h(c.b);
  }
  function backdrop(el) {
    var chain = [], node = el;
    while (node && node !== document.documentElement) {
      var b = parse(getComputedStyle(node).backgroundColor);
      if (b && b.a > 0) chain.push(b);
      node = node.parentElement;
    }
    var rootb = parse(getComputedStyle(document.documentElement).backgroundColor);
    if (rootb && rootb.a > 0) chain.push(rootb);
    var out = { r: 255, g: 255, b: 255, a: 1 };
    for (var i = chain.length - 1; i >= 0; i--) out = blend(chain[i], out);
    return out;
  }
  function first(sel, prop, root) {
    var hit = Array.prototype.slice.call((root || document).querySelectorAll(sel));
    for (var i = 0; i < hit.length; i++) {
      var v = parse(getComputedStyle(hit[i])[prop]);
      if (v && v.a > 0) return { raw: getComputedStyle(hit[i])[prop], sel: sel, n: hit.length, i: i };
    }
    return hit.length ? { raw: getComputedStyle(hit[0])[prop], sel: sel, n: hit.length, i: -1 } : null;
  }

  /* --- витрина --- */
  function theme() { return document.documentElement.dataset.theme || "(none)"; }
  function setTheme(want) {
    var guard = 0;
    while (theme() !== want && guard++ < 3) {
      var b = document.querySelector("#theme");
      if (!b) return "no-button";
      b.click();
    }
    return theme();
  }
  async function openMmd() {
    location.hash = "#kind/mmd";
    var title = await until(function () {
      var hs = Array.prototype.slice.call(document.querySelectorAll("#list .card .card-title"));
      return hs.filter(function (h) { return /core-interactions/i.test(h.textContent); })[0] || hs[0];
    }, 15000);
    if (!title) return null;
    title.click();
    var body = await until(function () {
      var b = document.querySelector(".viewer-body.is-mmd");
      return b && b.querySelector("svg") ? b : null;
    }, 40000);
    return body;
  }
  function closeViewer() {
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    var v = document.querySelector(".viewer");
    if (v && !v.hidden) { var b = document.querySelector(".viewer .btn-close") || document.querySelector(".viewer button"); if (b) b.click(); }
  }

  /* --- отпечаток svg --- */
  function sample(tag, body) {
    var svg = body.querySelector("svg");
    if (!svg) return { tag: tag, svg: false };
    var bg = backdrop(svg);
    var pick = {
      nodeRect: first(".node rect", "fill", svg),
      nodePath: first(".node path", "fill", svg),
      nodeStroke: first(".node rect", "stroke", svg),
      cluster: first(".cluster rect", "fill", svg),
      edgeLabelBox: first(".edgeLabel rect", "fill", svg) || first(".edgeLabel path", "fill", svg),
      edgePath: first(".edgePath path", "stroke", svg)
    };
    var labels = Array.prototype.slice.call(svg.querySelectorAll(".nodeLabel, .edgeLabel, .label, span"));
    var seen = {}, rows = [];
    labels.forEach(function (n) {
      var cs = getComputedStyle(n);
      var col = parse(cs.color);
      if (!col) return;
      var text = (n.textContent || "").trim();
      if (!text) return;
      var own = parse(cs.backgroundColor);
      var under = blend(own, backdrop(n.parentElement || n));
      var eff = blend(col, under);
      var k = hex(eff) + "/" + hex(under) + "/" + (n.className.baseVal !== undefined ? n.className.baseVal : n.className);
      if (seen[k]) { seen[k].n++; return; }
      seen[k] = { n: 1 };
      rows.push({
        cls: n.className.baseVal !== undefined ? n.className.baseVal : String(n.className),
        text: text.slice(0, 18),
        color: cs.color,
        colorHex: hex(eff),
        onHex: hex(under),
        onPageHex: hex(blend(col, bg)),
        contrastVsOwnBox: ratio(eff, under),
        contrastVsSvgBackdrop: ratio(blend(col, bg), bg)
      });
    });
    function c(p) { return p ? { raw: p.raw, n: p.n, hit: p.i >= 0 } : null; }
    return {
      tag: tag, theme: theme(), svg: true, svgClass: (svg.getAttribute("class") || ""),
      svgBg: getComputedStyle(svg).backgroundColor, pageBackdropHex: hex(bg),
      counts: { nodes: svg.querySelectorAll(".node").length, edges: svg.querySelectorAll(".edgePath, .edgeLabel").length, labels: rows.length },
      fills: { nodeRect: c(pick.nodeRect), nodePath: c(pick.nodePath), nodeStroke: c(pick.nodeStroke), cluster: c(pick.cluster), edgeLabelBox: c(pick.edgeLabelBox), edgePath: c(pick.edgePath) },
      labelRows: rows.slice(0, 12)
    };
  }

  var stored = null;
  try { stored = localStorage.getItem("strata-docs-theme"); } catch (e) { OUT.err.push("localStorage: " + e.name); }
  OUT.init = { themeAtLoad: theme(), stored: stored, hasMermaid: !!window.mermaid, initSource: null };
  if (window.mermaid && typeof window.mermaid.initialize === "function") {
    OUT.init.initializeFn = String(window.mermaid.initialize).slice(0, 160);
  }

  setTheme("light");
  OUT.init.themeAfterSetLight = theme();
  var body = await openMmd();
  if (!body) { OUT.err.push("svg не появился в light"); return JSON.stringify(OUT); }
  OUT.samples.push(sample("light-open", body));

  setTheme("dark");
  await sleep(400);
  var bodyAfter = document.querySelector(".viewer-body.is-mmd");
  OUT.samples.push(sample("dark-after-toggle", bodyAfter || body));
  OUT.sameNodeAfterToggle = !!(bodyAfter && bodyAfter.querySelector("svg") === OUT.samples[0].svg);

  setTheme("light");
  await sleep(200);
  OUT.samples.push(sample("light-back", document.querySelector(".viewer-body.is-mmd") || body));

  closeViewer();
  await sleep(300);
  setTheme("dark");
  var body2 = await openMmd();
  OUT.samples.push(sample("dark-fresh", body2 || body));
  closeViewer();
  setTheme("light");

  function fp(s) {
    var f = s.fills || {};
    return [s.pageBackdropHex, (f.nodeRect || {}).raw, (f.nodePath || {}).raw, (f.nodeStroke || {}).raw,
      (f.cluster || {}).raw, (f.edgeLabelBox || {}).raw, (f.edgePath || {}).raw,
      (s.labelRows || []).map(function (r) { return r.colorHex + "@" + r.onHex; }).join(",")].join("|");
  }
  var fps = OUT.samples.map(fp);
  OUT.equal = {
    lightOpen_vs_darkAfterToggle: fps[0] === fps[1],
    lightOpen_vs_lightBack: fps[0] === fps[2],
    lightOpen_vs_darkFresh: fps[0] === fps[3],
    darkAfterToggle_vs_darkFresh: fps[1] === fps[3],
    fingerprints: fps.map(function (x) { return x.length; })
  };
  OUT.palette = fps;
  return JSON.stringify(OUT);
})();
