/* T5 раунда 3: штатный Escape из оверлея обязан снять блокировку фона и вернуть позицию.
   Колесо CDP крутится ПОСЛЕ сценария, поэтому финальный scrollY-дельта — доказательство
   скроллируемости без Page.reload. Второй вход-выход проверяет, что флаг не залип. */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const docs = window.STRATA_DOCS || [];
  const pick = docs.filter(function (d) { return d.kind === "mmd" && d.content; })[0];
  const hashOf = function (d) { return "#doc/" + encodeURIComponent(d.path); };
  const fullBtn = function () { const v = document.getElementById("viewer"); return v && v.querySelector(".viewer-full"); };
  const isFull = function () { const v = document.getElementById("viewer"); return !!v && v.classList.contains("is-full"); };
  const esc = function () {
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true, cancelable: true }));
  };
  const out = { doc: pick.path, steps: [] };
  const say = function (k, v) { out.steps.push(k + "=" + JSON.stringify(v)); out[k] = v; };

  location.hash = "#all"; await until(function () { return !document.getElementById("viewer"); }, 80);
  window.scrollTo(0, 40000); await wait(120);
  say("scrollBeforeEnter", Math.round(window.scrollY));
  say("overflowBeforeEnter", document.body.style.overflow);
  location.hash = hashOf(pick); await until(fullBtn, 200);
  await wait(120);
  window.scrollTo(0, 60000); await wait(80);
  say("scrollWhileListOpen", Math.round(window.scrollY));
  fullBtn().click(); await wait(120);
  say("enterOverflow", document.body.style.overflow);
  say("enterIsFull", isFull());
  esc(); await wait(150);
  say("afterEscOverflow", document.body.style.overflow);
  say("afterEscIsFull", isFull());
  say("afterEscScrollY", Math.round(window.scrollY));
  window.scrollTo(0, 60000); await wait(120);
  say("scrollAfterEsc", Math.round(window.scrollY));
  fullBtn().click(); await wait(120);
  esc(); await wait(150);
  say("round2Overflow", document.body.style.overflow);
  say("round2IsFull", isFull());
  return JSON.stringify(out);
})()
