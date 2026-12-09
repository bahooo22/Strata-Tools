/* Page-сценарий приёмки раунда 3 (DOC-MMD-VIEW) для file://-витрины.
   T1: «вход в оверлей -> протёкшее закрытие (маршрут) -> повторный вход -> выход» и прокрутка после выхода.
   T2: аварийный рендер + клик «Исходник»: узел исходника обязан быть своим, а аварийный — целым. */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const out = { hash0: location.hash, t1: {}, t2: {} };
  const docs = window.STRATA_DOCS || [];
  const mmd = docs.filter(function (d) { return d.kind === "mmd" && d.content; });
  const pick = mmd.filter(function (d) { return String(d.content).length === 3598; })[0] || mmd[0];
  out.doc = { path: pick.path, contentChars: String(pick.content).length, mmdDocs: mmd.length };
  const hashOf = function (d) { return "#doc/" + encodeURIComponent(d.path); };
  const fullBtn = function () { const v = document.getElementById("viewer"); return v && v.querySelector(".viewer-full"); };

  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 60);
  out.t1.enterOverflow0 = document.body.style.overflow;
  location.hash = hashOf(pick); await until(fullBtn, 200);
  fullBtn().click(); await wait(80);
  out.t1.afterEnter = { overflow: document.body.style.overflow, isFull: document.getElementById("viewer").classList.contains("is-full") };
  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 60);
  out.t1.afterLeakyClose = document.body.style.overflow;
  location.hash = hashOf(pick); await until(fullBtn, 200);
  fullBtn().click(); await wait(80);
  out.t1.reenterIsFull = document.getElementById("viewer").classList.contains("is-full");
  out.t1.reenterOverflow = document.body.style.overflow;
  fullBtn().click(); await wait(80);
  out.t1.afterExit = { overflow: document.body.style.overflow, isFull: document.getElementById("viewer").classList.contains("is-full") };
  window.scrollTo(0, 0); await wait(30);
  window.scrollTo(0, 2500); await wait(60);
  out.t1.wheelProbeScrollY = window.scrollY;
  out.t1.scrollHeight = document.documentElement.scrollHeight;

  const realRender = window.mermaid && window.mermaid.render;
  window.mermaid.render = function () { return Promise.reject(new Error("probe-broken")); };
  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 60);
  location.hash = hashOf(pick);
  await until(function () { const v = document.getElementById("viewer"); return v && v.querySelector(".mermaid-error"); }, 200);
  location.hash = "#all"; await wait(60);
  location.hash = hashOf(pick); await until(function () { const v = document.getElementById("viewer"); return v && v.querySelector(".viewer-source"); }, 200);
  const v3 = document.getElementById("viewer");
  const srcBtn = v3.querySelector(".viewer-source");
  const snap = function () {
    const s = v3.querySelector(".mermaid-source"), f = v3.querySelector(".mermaid-fallback");
    return {
      sourceNodes: v3.querySelectorAll(".mermaid-source").length,
      fallbackNodes: v3.querySelectorAll(".mermaid-fallback").length,
      sourceChars: s ? s.textContent.length : 0,
      fallbackChars: f ? f.textContent.length : 0,
      label: srcBtn ? srcBtn.textContent : null,
      showSource: v3.querySelector(".viewer-body").classList.contains("show-source")
    };
  };
  out.t2.before = snap();
  srcBtn.click(); await wait(80);
  out.t2.afterClick = snap();
  out.t2.contentChars = String(pick.content).length;
  window.mermaid.render = realRender;
  location.hash = "#all"; await wait(80);
  out.finalOverflow = document.body.style.overflow;
  return JSON.stringify(out);
})()
