/* T1 раунда 3: блокировка фона живёт ровно столько, сколько открыт оверлей.
   Последовательность: вход -> протёкшее закрытие (маршрут) -> повторный вход -> выход кнопкой ->
   уход на #all. Страница остаётся без читалки, поэтому колесо CDP крутит список. */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const docs = window.STRATA_DOCS || [];
  const mmd = docs.filter(function (d) { return d.kind === "mmd" && d.content; });
  const pick = mmd[0];
  const hashOf = function (d) { return "#doc/" + encodeURIComponent(d.path); };
  const fullBtn = function () { const v = document.getElementById("viewer"); return v && v.querySelector(".viewer-full"); };
  const out = { doc: pick.path, steps: [] };
  const say = function (k, v) { out.steps.push(k + "=" + JSON.stringify(v)); out[k] = v; };

  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 80);
  say("overflow0", document.body.style.overflow);
  location.hash = hashOf(pick); await until(fullBtn, 200);
  fullBtn().click(); await wait(80);
  say("overflowAfterEnter", document.body.style.overflow);
  say("isFullAfterEnter", document.getElementById("viewer").classList.contains("is-full"));
  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 80);
  say("overflowAfterLeakyClose", document.body.style.overflow);
  location.hash = hashOf(pick); await until(fullBtn, 200);
  fullBtn().click(); await wait(80);
  say("overflowOnReenter", document.body.style.overflow);
  fullBtn().click(); await wait(80);
  say("overflowAfterExit", document.body.style.overflow);
  say("isFullAfterExit", document.getElementById("viewer").classList.contains("is-full"));
  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 80);
  say("overflowOnList", document.body.style.overflow);
  say("viewerCount", document.querySelectorAll(".viewer").length);
  window.scrollTo(0, 0); await wait(40);
  return JSON.stringify(out);
})()
