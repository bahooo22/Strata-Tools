/* T2 раунда 3: узел «Исходник» различим от аварийного показа исходного текста.
   Рендер принудительно валится, чтобы появился аварийный узел, затем кликуется кнопка «Исходник».
   ownText снимается в том же снапе, что и узел после клика, — иначе мера считает удалённый узел. */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const docs = window.STRATA_DOCS || [];
  const mmd = docs.filter(function (d) { return d.kind === "mmd" && d.content; });
  const pick = mmd.filter(function (d) { return String(d.content).length === 3598; })[0] || mmd[0];
  const hashOf = function (d) { return "#doc/" + encodeURIComponent(d.path); };
  const out = { doc: pick.path, contentChars: String(pick.content).length, mmdDocs: mmd.length };

  const realRender = window.mermaid && window.mermaid.render;
  window.mermaid.render = function () { return Promise.reject(new Error("probe-broken")); };
  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 80);
  location.hash = hashOf(pick);
  await until(function () { const v = document.getElementById("viewer"); return v && v.querySelector(".viewer-source"); }, 240);
  await until(function () { const v = document.getElementById("viewer"); return v && v.querySelector(".mermaid-error"); }, 240);
  const v = document.getElementById("viewer");
  const srcBtn = v.querySelector(".viewer-source");
  const snap = function () {
    const s = v.querySelector(".mermaid-source"), f = v.querySelector(".mermaid-fallback");
    return {
      sourceNodes: v.querySelectorAll(".mermaid-source").length,
      fallbackNodes: v.querySelectorAll(".mermaid-fallback").length,
      sourceChars: s ? s.textContent.length : 0,
      fallbackChars: f ? f.textContent.length : 0,
      ownText: s ? s.textContent === String(pick.content) : null,
      label: srcBtn ? srcBtn.textContent : null,
      showSource: v.querySelector(".viewer-body").classList.contains("show-source")
    };
  };
  out.before = snap();
  srcBtn.click(); await wait(120);
  out.afterClick = snap();
  srcBtn.click(); await wait(120);
  out.afterSecondClick = snap();
  window.mermaid.render = realRender;
  location.hash = "#all"; await wait(80);
  return JSON.stringify(out);
})()
