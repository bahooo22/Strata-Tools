/* Сценарий приёмки листа #83 (8 точек), выполняется ВНУТРИ страницы docs/index.html (file://).
   Возвращает JSON; геометрия — в реальном вьюпорте CDP Emulation.setDeviceMetricsOverride. */
(async function () {
  var OUT = { env: {}, overflow: {}, projects: {}, search: {}, tags: {}, mmd: {}, err: [] };

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function until(pred, ms) {
    var t0 = Date.now();
    while (Date.now() - t0 < ms) { if (pred()) return true; await sleep(60); }
    return false;
  }
  function setq(v) {
    var q = document.querySelector("#query");
    q.focus(); q.value = v;
    q.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function docCards() { return document.querySelectorAll("#list .card").length; }
  function projCards() { return document.querySelectorAll("#project-grid .project-card").length; }
  function projHomeVisible() { var h = document.querySelector("#project-home"); return h ? !h.hidden : null; }
  function emptyText() {
    var e = document.querySelector("#empty");
    return (e && !e.hidden && e.textContent.trim()) || null;
  }
  function pick(sel) {
    var worst = { px: 0, sel: null };
    document.querySelectorAll(sel).forEach(function (e) {
      var d = e.scrollWidth - e.clientWidth;
      if (d > worst.px) worst = { px: d, sel: e.tagName.toLowerCase() + "." + (e.className || "-") };
    });
    return worst;
  }
  function overflowScan() {
    var root = document.documentElement;
    var blocks = pick("section, div, ul, p, header, aside, main, table, h1, h2, h3, span");
    var wide = [];
    document.querySelectorAll("*").forEach(function (e) {
      var r = e.getBoundingClientRect();
      if (r.right > root.clientWidth + 1) wide.push({
        sel: e.tagName.toLowerCase() + "." + (typeof e.className === "string" ? e.className : "-"),
        right: Math.round(r.right)
      });
    });
    return {
      docOverflow: root.scrollWidth - root.clientWidth,
      innerW: window.innerWidth, clientW: root.clientWidth,
      worstBlock: blocks, outsideRight: wide.length,
      outsideSample: wide.slice(0, 5),
      scrollX: window.scrollX
    };
  }
  async function waitList(min) { return until(function () { return docCards() >= min; }, 12000); }

  window.addEventListener("error", function (e) { OUT.err.push(String(e.message)); });

  /* Точка 1-2: вид «Проекты» */
  location.hash = "#projects";
  await until(function () { return projCards() > 0; }, 8000);
  await sleep(200);
  OUT.projects = {
    hash: location.hash, projCards: projCards(), docCardsInProjectsView: docCards(),
    placeholder: (document.querySelector("#query") || {}).placeholder,
    overflow: overflowScan()
  };

  /* Точки 2-3: поиск */
  var cases = ["FDEC", "tezam", "квита", "prefill"];
  for (var i = 0; i < cases.length; i++) {
    setq("");
    location.hash = "#projects";
    await until(function () { return projCards() > 0 && projHomeVisible(); }, 8000);
    await sleep(250);
    var before = { projCards: projCards(), hash: location.hash };
    setq(cases[i]);
    await sleep(800);
    OUT.search[cases[i]] = {
      before: before,
      projCards: projCards(), projHome: projHomeVisible(), docCards: docCards(), hash: location.hash,
      catalogEmpty: emptyText(),
      projEmpty: ((document.querySelector("#project-grid .empty") || {}).textContent || "").trim() || null,
      firstTitles: Array.prototype.slice.call(document.querySelectorAll("#list .card .card-title"), 0, 3)
        .map(function (h) { return h.textContent.trim(); })
    };
  }
  setq("");
  await sleep(500);

  /* Точки 4-6: теги и карточка в каталоге */
  location.hash = "#all";
  await waitList(500);
  await sleep(400);
  var docs = window.STRATA_DOCS || [];
  var inbox = docs.filter(function (d) { return (d.tags || []).indexOf("topic:inbox") >= 0; }).length;
  var withTags = docs.filter(function (d) { return (d.tags || []).length > 0; }).length;
  var noBody = docs.filter(function (d) { return d.inline === false || d.content === null; }).length;
  var cardWithChips = 0, secChips = 0, firstCard = null;
  document.querySelectorAll("#list .card").forEach(function (c) {
    var chips = c.querySelectorAll(".tchip").length;
    if (chips > 0) cardWithChips++;
    if (c.querySelector(".sec-chip")) secChips++;
  });
  var c0 = document.querySelector("#list .card");
  if (c0) {
    firstCard = {
      title: (c0.querySelector("h3, .card-title") || {}).textContent,
      secChip: (c0.querySelector(".sec-chip") || {}).textContent || null,
      secTitle: (c0.querySelector(".sec-chip") || {}).title || null,
      chips: Array.prototype.slice.call(c0.querySelectorAll(".tchip")).map(function (t) { return t.textContent.trim(); }),
      noBody: !!c0.querySelector(".no-body")
    };
  }
  var navTexts = Array.prototype.slice.call(document.querySelectorAll("nav a, aside a, .side-item, .sec-item")).map(function (a) { return a.textContent.trim(); });
  var inboxInNav = navTexts.filter(function (t) { return /inbox/i.test(t); });
  OUT.tags = {
    docs: docs.length, withTags: withTags, topicInbox: inbox, noBodyMarked: noBody,
    cardsWithChips: cardWithChips, cardsWithSecChip: secChips, listCards: docCards(),
    firstCard: firstCard, navInbox: inboxInNav, tagKeys: Object.keys(window.STRATA_TAGS || {}).length,
    overflow: overflowScan()
  };

  /* Точки 7-8: диаграммы */
  location.hash = "#kind/mmd";
  var gotMmd = await until(function () { return docCards() > 0; }, 10000);
  await sleep(300);
  var mmd = { reached: gotMmd, cards: docCards(), overflow: overflowScan(),
    titles: Array.prototype.slice.call(document.querySelectorAll("#list .card .card-title")).map(function (h) { return h.textContent.trim(); }) };
  if (mmd.cards > 0) {
    var title = document.querySelector("#list .card .card-title");
    var cardTitle = title.textContent.trim();
    title.click();
    var svgOk = await until(function () { return !!document.querySelector(".viewer svg[aria-label]"); }, 25000);
    await sleep(400);
    var svg = document.querySelector(".viewer svg[aria-label]");
    var v = document.querySelector(".viewer"), b = document.querySelector(".viewer-body");
    mmd.opened = {
      cardTitle: cardTitle, svg: svgOk, aria: svg ? svg.getAttribute("aria-label") : null,
      hashAfter: location.hash,
      svgW: svg ? Math.round(svg.getBoundingClientRect().width) : null,
      svgH: svg ? Math.round(svg.getBoundingClientRect().height) : null,
      viewerTop: v ? Math.round(v.getBoundingClientRect().top) : null,
      scrollY: Math.round(window.scrollY),
      bodyDeltaV: b ? b.scrollHeight - b.clientHeight : null,
      bodyDeltaH: b ? b.scrollWidth - b.clientWidth : null,
      bodyMaxH: b ? getComputedStyle(b).maxHeight : null,
      bodyCls: b ? b.className : null,
      renderStatusLeft: !!document.querySelector(".viewer .render-status"),
      buttons: Array.prototype.slice.call(document.querySelectorAll(".viewer button")).map(function (x) { return x.textContent.trim(); }),
      overflow: overflowScan()
    };
  }
  OUT.mmd = mmd;
  OUT.env = { innerW: window.innerWidth, innerH: window.innerHeight, ua: navigator.userAgent.slice(0, 40) };
  return JSON.stringify(OUT);
})();
