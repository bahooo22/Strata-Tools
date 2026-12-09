/* Страницевый сценарий приёмки плана #80 (docs витрина, file://, без сервера).
   Возвращает JSON-строку. Меряет то, что нельзя доказать статикой:
   1) вход 3D-сферы каждой области (перехват init-скриптом) и его состав kinds;
   2) scope облака = объединение тегов документов этой области;
   3) счётчик тега = число документов области с этим тегом;
   4) клик по тегу облака и по чипу карточки -> видимый список = счётчику;
   5) поиск по подписи тега;
   6) строка тем открытой статьи: порядок, равенство d.tags, переполнение;
   7) клавиатура/focus/ARIA;
   8) движение canvas: при no-preference кадр меняется, при reduce — стоит.
   видимые карточки считаются по offsetParent, потому что в проектном виде в #list
   остаются скрытые узлы другого представления. */
(async function () {
  var OUT = { env: {}, err: [], cloud: {}, click: {}, search: {}, article: {}, keyboard: {}, motion: {}, overflow: {} };
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function until(pred, ms) {
    var t0 = Date.now();
    while (Date.now() - t0 < (ms || 9000)) { if (pred()) return true; await sleep(60); }
    return false;
  }
  function docs() { return window.STRATA_DOCS || []; }
  function TAGS() { return window.STRATA_TAGS || {}; }
  function cards(all) {
    return Array.prototype.slice.call(document.querySelectorAll("#list .card"))
      .filter(function (c) { return all || c.offsetParent !== null; });
  }
  function vis() { return cards(false).length; }
  function setq(v) {
    var q = document.querySelector("#query");
    if (!q) return false;
    q.focus(); q.value = v;
    q.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  }
  function overflowScan() {
    var root = document.documentElement, wide = 0;
    document.querySelectorAll("*").forEach(function (e) {
      if (e.getBoundingClientRect().right > root.clientWidth + 1) wide += 1;
    });
    return { docOverflow: root.scrollWidth - root.clientWidth, innerW: window.innerWidth,
             clientW: root.clientWidth, outsideRight: wide, scrollX: window.scrollX };
  }
  function unionOf(list) {
    var u = {};
    list.forEach(function (d) { (d.tags || []).forEach(function (k) { u[k] = (u[k] || 0) + 1; }); });
    return u;
  }

  window.addEventListener("error", function (e) { OUT.err.push(String(e.message).slice(0, 160)); });

  var cap = window.__SPHERE_CAP__ || {};
  OUT.env.capFromInit = !!window.__SPHERE_CAP__;
  OUT.env.hasProjectField = docs().some(function (d) { return "._project" in d; });
  var allUnion = unionOf(docs());
  OUT.cloud.totalDocs = docs().length;
  OUT.cloud.taggedDocs = docs().filter(function (d) { return (d.tags || []).length; }).length;
  OUT.cloud.unionSize = Object.keys(allUnion).length;

  /* judge: ожидаемый эталон передаётся областью, а не глобальным объединением */
  function judge(id, listSel, exp, scopeDocs) {
    var items = cap[id] || [];
    var kinds = {}, foreign = [], badCount = [], missing = [];
    items.forEach(function (t) {
      kinds[t.kind] = (kinds[t.kind] || 0) + 1;
      if (t.kind !== "topic") foreign.push(t.key + "=" + t.count);
      else if (exp[t.key] !== t.count) badCount.push(t.key + ": sphere " + t.count + " vs docs " + exp[t.key]);
    });
    var shown = items.filter(function (t) { return t.kind === "topic"; }).map(function (t) { return t.key; });
    Object.keys(exp).forEach(function (k) { if (shown.indexOf(k) < 0) missing.push(k + "=" + exp[k]); });
    var counts = items.map(function (t) { return t.count; });
    var minShown = counts.length ? Math.min.apply(null, counts) : 0;
    var maxOmitted = missing.length ? Math.max.apply(null, missing.map(function (s) { return +s.split("=")[1]; })) : 0;
    var labels = listSel ? Array.prototype.slice.call(document.querySelectorAll(listSel + " .sphere-tag"))
      .map(function (b) { return b.textContent.trim(); }) : [];
    var tagLabels = {};
    Object.keys(allUnion).forEach(function (k) { tagLabels[(TAGS()[k] || {}).label || k] = 1; });
    var notTag = labels.filter(function (l) { return !tagLabels[l]; });
    return { items: items.length, scopeDocs: scopeDocs, kinds: kinds, foreignTotal: foreign.length,
             foreignSample: foreign.slice(0, 8), countMismatchTotal: badCount.length, countMismatch: badCount.slice(0, 6),
             expTags: Object.keys(exp).length, omittedTopicTags: missing.length, omittedSample: missing.slice(0, 6),
             truncationConsistent: maxOmitted <= minShown, minShownCount: minShown, maxOmittedCount: maxOmitted,
             domButtons: labels.length, domLabelsNotTagTotal: notTag.length, domLabelsNotTag: notTag.slice(0, 8) };
  }
  function domLabels(sel) {
    return Array.prototype.slice.call(document.querySelectorAll(sel + " .sphere-tag"))
      .map(function (b) { return b.textContent.trim(); });
  }

  /* 1) главная */
  location.hash = "#projects";
  await until(function () { return domLabels("#sphere-tags").length > 0; }, 12000);
  await sleep(400);
  OUT.cloud.home = judge("tag-sphere", "#sphere-tags", allUnion, docs().length);
  OUT.overflow.home = overflowScan();

  /* 2) клик по тегу облака главной: видимый список = счётчику */
  var homeItems = (cap["tag-sphere"] || []).filter(function (t) { return t.kind === "topic"; });
  if (homeItems.length) {
    var pickTag = homeItems.filter(function (t) { return t.count > 3 && t.count < 60; })[0] || homeItems[0];
    var btns = Array.prototype.slice.call(document.querySelectorAll("#sphere-tags .sphere-tag"));
    var target = btns.filter(function (b) { return b.textContent.trim() === String(pickTag.label).trim(); })[0] || btns[0];
    var beforeHash = location.hash, beforeVis = vis();
    var pBefore = document.querySelectorAll("#project-grid .project-card").length;
    target.click();
    await until(function () { return location.hash !== beforeHash || document.querySelectorAll("#sphere-tags .sphere-tag.on").length > 0; }, 9000);
    await sleep(600);
    OUT.click.sphere = { key: pickTag.key, label: pickTag.label, sphereCount: pickTag.count,
                         beforeVis: beforeVis, vis: vis(), cardsTotal: cards(true).length,
                         projectCardsBefore: pBefore,
                         projectCardsAfter: document.querySelectorAll("#project-grid .project-card").length,
                         hash: location.hash.slice(0, 80), active: document.querySelectorAll("#sphere-tags .sphere-tag.on").length,
                         caption: (document.querySelector(".results-caption, .list-caption, .caption") || {}).textContent || null };
    /* карточки этого фильтра: у каждой видимость тега */
    var bad = 0, sampled = 0;
    cards(true).slice(0, 40).forEach(function (c) {
      var t = (c.querySelector(".card-title") || c).textContent.trim().slice(0, 40);
      var d = docs().filter(function (x) { return (x.title || "").trim().slice(0, 40) === t; })[0];
      if (d) { sampled += 1; if ((d.tags || []).indexOf(pickTag.key) < 0) bad += 1; }
    });
    OUT.click.sampled = sampled; OUT.click.cardsWithoutTag = bad;
    OUT.overflow.filtered = overflowScan();
  }

  /* 3) проект */
  location.hash = "#projects";
  await until(function () { return document.querySelector("#project-grid .project-card"); }, 9000);
  var pcard = document.querySelector("#project-grid .project-card");
  if (pcard) {
    (pcard.querySelector("button, a") || pcard).click();
    await until(function () { return domLabels("#project-sphere-tags").length > 0; }, 12000);
    await sleep(500);
    var pid = decodeURIComponent((location.hash.match(/#project\/([^/]+)/) || [])[1] || "");
    var pd = window.StrataProjects && window.StrataProjects.projectDocs ?
             window.StrataProjects.projectDocs(pid, docs()) : [];
    OUT.env.projectId = pid;
    OUT.env.projectApiExposed = !!window.StrataProjects;
    OUT.cloud.project = judge("project-tag-sphere", "#project-sphere-tags",
                              pd.length ? unionOf(pd) : allUnion, pd.length || null);
    OUT.cloud.projectVis = vis();
    OUT.overflow.project = overflowScan();
  }

  /* 4) раздел: маршрут = ключ секции (goCatalog кладёт его в hash), сфера появляется при section !== all */
  location.hash = "#all";
  await until(function () { return vis() > 0; }, 15000);
  await sleep(400);
  OUT.cloud.catalogAll = judge("catalog-tag-sphere", "#catalog-sphere-tags", allUnion, docs().length);
  var byCount = {};
  docs().forEach(function (d) { var k = d.section || "other"; byCount[k] = (byCount[k] || 0) + 1; });
  var skey = Object.keys(byCount).filter(function (k) {
    return byCount[k] > 40 && ["charts", "mmd", "inbox", "all"].indexOf(k) < 0;
  }).sort(function (a, b) { return byCount[b] - byCount[a]; })[0];
  OUT.env.sectionKey = skey;
  OUT.env.sectionDocs = byCount[skey] || 0;
  if (skey) {
    location.hash = "#" + encodeURIComponent(skey);
    await until(function () { return domLabels("#catalog-sphere-tags").length > 0; }, 12000);
    await sleep(600);
    var sd = docs().filter(function (d) { return (d.section || "other") === skey; });
    OUT.cloud.section = judge("catalog-tag-sphere", "#catalog-sphere-tags", unionOf(sd), sd.length);
    OUT.cloud.sectionVis = vis();
    OUT.overflow.section = overflowScan();
    var sItems = (cap["catalog-tag-sphere"] || []).filter(function (t) { return t.kind === "topic"; });
    var spick = sItems.filter(function (t) { return t.count > 3 && t.count < 80; })[0] || sItems[0];
    if (spick) {
      var sbtns = Array.prototype.slice.call(document.querySelectorAll("#catalog-sphere-tags .sphere-tag"));
      var st = sbtns.filter(function (b) { return b.textContent.trim() === String(spick.label).trim(); })[0] || sbtns[0];
      var sBefore = vis();
      st.click();
      await until(function () { return vis() !== sBefore; }, 9000);
      await sleep(600);
      OUT.click.catalogSphere = { key: spick.key, label: spick.label, sphereCount: spick.count,
                                  before: sBefore, vis: vis(), hash: location.hash.slice(0, 80),
                                  active: document.querySelectorAll("#catalog-sphere-tags .sphere-tag.on").length,
                                  equal: vis() === spick.count };
      var bad2 = 0, sampled2 = 0;
      cards(false).forEach(function (c) {
        var tt = ((c.querySelector(".card-title") || c).textContent || "").trim().slice(0, 40);
        var dd = docs().filter(function (x) { return (x.title || "").trim().slice(0, 40) === tt; })[0];
        if (dd) { sampled2 += 1; if ((dd.tags || []).indexOf(spick.key) < 0) bad2 += 1; }
      });
      OUT.click.catalogSampled = sampled2;
      OUT.click.catalogCardsWithoutTag = bad2;
      OUT.overflow.catalogFiltered = overflowScan();
    }
  }

  /* 4c) облако раздела при активном поиске: равно ли объединению тегов видимых карточек (пункт 5 плана) */
  if (skey) {
    location.hash = "#" + encodeURIComponent(skey);
    await until(function () { return domLabels("#catalog-sphere-tags").length > 0; }, 12000);
    await sleep(400);
    var cloudBefore = JSON.stringify(cap["catalog-tag-sphere"] || []);
    var q2 = "qwen";
    setq(q2);
    await until(function () { return vis() > 0 && vis() < byCount[skey]; }, 9000);
    await sleep(900);
    var visDocs = cards(false).map(function (c) {
      var t = ((c.querySelector(".card-title") || c).textContent || "").trim().slice(0, 40);
      return docs().filter(function (x) { return (x.title || "").trim().slice(0, 40) === t; })[0];
    }).filter(Boolean);
    var vUnion = unionOf(visDocs);
    var cloudAfter = (cap["catalog-tag-sphere"] || []).slice();
    /* Независимый эталон пула: раздел + поисковый индекс документа (_hay), тот же фильтр, что у списка.
       Маппинг карточка->документ по 40 знакам заголовка даёт коллизии и занижает объединение тегов,
       поэтому равенство счётчиков меряется именно по пулу, а по карточкам сверяется только их число. */
    var poolExpect = docs().filter(function (d) {
      return (d.section || "other") === skey && String(d._hay || "").toLowerCase().indexOf(q2) !== -1;
    });
    var pUnion = unionOf(poolExpect);
    OUT.cloud.sectionUnderSearch = {
      query: q2, sectionDocs: byCount[skey], vis: vis(), mapped: visDocs.length,
      poolExpect: poolExpect.length,
      cloudItems: cloudAfter.length,
      cloudChanged: cloudBefore !== JSON.stringify(cap["catalog-tag-sphere"] || []),
      cloudVsPoolMismatch: cloudAfter.filter(function (t) { return pUnion[t.key] !== t.count; }).length,
      poolTagsNotInCloud: Object.keys(pUnion).filter(function (k) {
        return !cloudAfter.some(function (t) { return t.key === k; });
      }).length,
      cloudCountNotEqualVisible: cloudAfter.filter(function (t) {
        return t.kind === "topic" && (vUnion[t.key] || 0) !== t.count;
      }).length,
      topCloud: cloudAfter.slice(0, 6).map(function (t) { return t.key + "=" + t.count; }),
      topPool: Object.keys(pUnion).map(function (k) { return { k: k, c: pUnion[k] }; })
        .sort(function (a, b) { return b.c - a.c; }).slice(0, 6)
        .map(function (o) { return o.k + "=" + o.c; }),
      topUnion: Object.keys(vUnion).map(function (k) { return { k: k, c: vUnion[k] }; })
        .sort(function (a, b) { return b.c - a.c; }).slice(0, 6)
        .map(function (o) { return o.k + "=" + o.c; })
    };
    setq("");
    await sleep(500);
  }

  /* 5) чип карточки -> фильтр */
  location.hash = "#all";
  await until(function () { return vis() > 0; }, 15000);
  var chip = cards(false).filter(function (c) { return c.querySelector(".tchip"); })
    .map(function (c) { return c.querySelector(".tchip"); })[0];
  if (chip) {
    var lbl = chip.textContent.trim();
    var key = Object.keys(TAGS()).filter(function (k) { return TAGS()[k].label === lbl; })[0];
    OUT.click.cardChipLabel = lbl;
    OUT.click.cardChipKey = key || null;
    if (key) {
      var b2 = vis();
      chip.click();
      await until(function () { return vis() !== b2; }, 9000);
      await sleep(400);
      OUT.click.afterChipClick = { vis: vis(), before: b2, allDocsCarrying: allUnion[key],
                                   hash: location.hash.slice(0, 80) };
    }
  }

  /* 6) поиск по подписи тега */
  setq("");
  await sleep(300);
  var probeKey = Object.keys(allUnion).filter(function (k) { return allUnion[k] > 20 && ((TAGS()[k] || {}).label || "").length > 3; })[0];
  var probeLabel = probeKey ? TAGS()[probeKey].label : null;
  OUT.env.probeLabel = probeLabel;
  if (probeLabel && setq(probeLabel)) {
    await until(function () { return vis() > 0; }, 9000);
    await sleep(500);
    OUT.search.byTagLabel = { vis: vis(), docsCarryingTag: allUnion[probeKey] };
    setq("");
    await sleep(400);
    OUT.search.afterClear = vis();
  }

  /* 7) открытая статья — вход маршрутом, как это делает goCatalog */
  var targetDoc = docs().filter(function (d) { return (d.tags || []).length >= 4 && d.path; })[0];
  var openedBy = null;
  if (targetDoc) {
    location.hash = "#doc/" + encodeURIComponent(targetDoc.path);
    openedBy = "route";
  }
  var foundRow = await until(function () { return document.querySelector(".viewer-tags"); }, 12000);
  await sleep(500);
  var row = document.querySelector(".viewer-tags");
  var vh1 = document.querySelector("#viewer .viewer-body h1, #viewer h2, .viewer-body h1");
  var vtitle = vh1 ? vh1.textContent.trim() : "";
  var hashPath = location.hash.indexOf("#doc/") === 0 ? decodeURIComponent(location.hash.slice(5)) : "";
  var opened = docs().filter(function (d) { return d.path === hashPath; })[0] || targetDoc || null;
  var vbar = document.querySelector("#viewer .viewer-bar");
  var body = document.querySelector(".viewer-body, #viewer-body, .markdown, .doc-body");
  var chips = row ? Array.prototype.slice.call(row.querySelectorAll(".tchip")) : [];
  var labelByKey = {};
  Object.keys(TAGS()).forEach(function (k) { labelByKey[(TAGS()[k] || {}).label || k] = k; });
  OUT.article = {
    rowFound: !!row, openedBy: openedBy, viewerTitle: vtitle.slice(0, 60),
    targetPath: opened ? String(opened.path).slice(0, 90) : null,
    titleMatchesTarget: opened ? vtitle === String(opened.title || "").trim() : null,
    hashIsRoute: location.hash.indexOf("#doc/") === 0,
    docResolvedFromHash: !!hashPath && docs().some(function (d) { return d.path === hashPath; }),
    docFound: !!opened, chips: chips.length, docTags: opened ? (opened.tags || []).length : null,
    chipsEqualTags: opened ? chips.length === (opened.tags || []).length : null,
    chipKeysUnknown: chips.map(function (c) { return c.textContent.trim(); }).filter(function (l) { return !labelByKey[l]; }),
    label: row ? (row.querySelector(".viewer-tags-label") || {}).textContent : null,
    afterBar: row && vbar ? !!(vbar.compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING) : null,
    titleBelowRow: row && vh1 ? !!(row.compareDocumentPosition(vh1) & Node.DOCUMENT_POSITION_FOLLOWING) : null,
    beforeBody: row && body ? !!(row.compareDocumentPosition(body) & Node.DOCUMENT_POSITION_FOLLOWING) : null,
    overflow: overflowScan(),
    chipMeta: chips.slice(0, 3).map(function (c) {
      return { tag: c.tagName, hasTitle: !!c.title, aria: c.getAttribute("aria-label"), tab: c.tabIndex };
    })
  };
  OUT.overflow.article = OUT.article.overflow;

  /* 8) клавиатура */
  var kc = row ? row.querySelector(".tchip") : null;
  if (kc) {
    kc.focus();
    var focused = document.activeElement === kc;
    var beforeH = location.hash;
    kc.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true }));
    kc.dispatchEvent(new KeyboardEvent("keyup", { key: "Enter", code: "Enter", keyCode: 13, bubbles: true }));
    await sleep(600);
    OUT.keyboard = { focusable: focused, tag: kc.tagName, tabIndex: kc.tabIndex,
                     hashChangedByEnter: location.hash !== beforeH, hash: location.hash.slice(0, 80),
                     ariaLabels: document.querySelectorAll("[aria-label]").length,
                     roles: document.querySelectorAll("[role]").length,
                     listRole: (document.querySelector("#list") || {}).getAttribute ?
                       document.querySelector("#list").getAttribute("role") : null };
  }

  /* 9) движение сферы */
  OUT.motion.matches = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  location.hash = "#projects";
  await until(function () { return document.querySelector("#tag-sphere"); }, 9000);
  await sleep(700);
  var cv = document.querySelector("#tag-sphere");
  if (cv && cv.toDataURL) {
    var a = cv.toDataURL();
    await sleep(700);
    OUT.motion.canvasStatic = a === cv.toDataURL();
    OUT.motion.canvasSize = [cv.width, cv.height];
  }
  OUT.overflow.final = overflowScan();
  return JSON.stringify(OUT);
})()
