/* T3 раунда 3 (пункт C): залитый флаг клика не должен лишать адресный вход доводки к верху.
   Контроль — чистый вход по адресу (без кликов); сценарий — клик, уход в каталог, возврат по адресу. */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const docs = window.STRATA_DOCS || [];
  const body = docs.filter(function (d) { return d.content && d.inline !== false; });
  const pick = body.filter(function (d) { return d.path.indexOf("core-classes.mmd") !== -1; })[0] || body[0];
  const clean = body.filter(function (d) { return d !== pick && d.title !== pick.title; })[0];
  const cardFor = function (title) {
    return Array.prototype.slice.call(document.querySelectorAll(".card-title"))
      .filter(function (b) { return b.textContent === title; })[0];
  };
  const viewer = function () { return document.getElementById("viewer"); };
  const top = function () { const v = viewer(); return v ? Math.round(v.getBoundingClientRect().top) : null; };
  const pin = function () { const v = viewer(); return v ? v.dataset.viewerPin : null; };
  const out = { pick: pick.path, clean: clean.path, steps: [] };
  const reset = async function () {
    location.hash = "#all";
    await until(function () { return !viewer(); }, 160);
    window.scrollTo(0, 0); await wait(100);
  };

  await reset();
  location.hash = "#doc/" + encodeURIComponent(clean.path);
  await until(function () { return Boolean(viewer()); }, 200);
  await wait(700);
  out.control = { pin: pin(), top: top(), scrollY: Math.round(window.scrollY) };
  await reset();

  window.scrollTo(0, 2600); await wait(150);
  const btn = cardFor(pick.title);
  out.cardFound = Boolean(btn);
  if (btn) {
    btn.click();
    await until(function () { return Boolean(viewer()); }, 200);
    await wait(700);
    out.byClick = { pin: pin(), top: top() };
  }
  await reset();
  location.hash = "#doc/" + encodeURIComponent(pick.path);
  await until(function () { return Boolean(viewer()); }, 200);
  await wait(700);
  out.byAddress = { pin: pin(), top: top(), scrollY: Math.round(window.scrollY) };
  await reset();
  return JSON.stringify(out);
})()
