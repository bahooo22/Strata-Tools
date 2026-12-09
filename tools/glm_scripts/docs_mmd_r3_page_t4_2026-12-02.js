/* T4 раунда 3: блокировка фона живёт ровно столько, сколько открыт оверлей.
   Проверяются четыре момента: вход в full, клик по чипу темы (оверлей не закрывается),
   клик по тег-чипу внутри читалки (render закрывает оверлей), кнопка «Свернуть». */
(async function () {
  const wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  const until = async function (fn, tries) {
    for (let i = 0; i < (tries || 200); i += 1) { if (fn()) return true; await wait(50); }
    return false;
  };
  const docs = window.STRATA_DOCS || [];
  const mmd = docs.filter(function (d) { return d.kind === "mmd" && d.content; });
  const pick = mmd.filter(function (d) { return String(d.content).length === 3598; })[0] || mmd[0];
  const ov = function () { return document.body.style.overflow; };
  const v = function () { return document.getElementById("viewer"); };
  const full = function () { const n = v(); return n ? n.classList.contains("is-full") : null; };
  const snap = function (tag) {
    const n = v();
    return { overflow: ov(), isFull: full(), viewers: document.querySelectorAll(".viewer").length,
             btn: n && n.querySelector(".viewer-full") ? n.querySelector(".viewer-full").textContent : null };
  };
  const out = { doc: pick.path, themeBefore: null };

  location.hash = "#all"; await until(function () { return !v(); }, 120);
  location.hash = "#doc/" + encodeURIComponent(pick.path);
  await until(function () { return v() && v().querySelector(".viewer-full"); }, 240);
  await wait(400);
  out.closed = snap("closed");

  v().querySelector(".viewer-full").click(); await wait(400);
  out.afterEnter = snap("enter");

  document.getElementById("theme").click(); await wait(300);
  out.afterThemeChip = snap("theme");

  const tag = v() ? v().querySelector(".viewer-tag") : null;
  out.tagChipFound = Boolean(tag);
  if (tag) { tag.click(); await wait(500); }
  out.afterTagChip = snap("tag");

  location.hash = "#all"; await until(function () { return !v(); }, 120);
  location.hash = "#doc/" + encodeURIComponent(pick.path);
  await until(function () { return v() && v().querySelector(".viewer-full"); }, 240);
  await wait(400);
  v().querySelector(".viewer-full").click(); await wait(400);
  out.reentered = snap("reentered");
  const back = v() ? v().querySelector(".viewer-full") : null;
  if (back) { back.click(); await wait(400); }
  out.afterCollapse = snap("collapse");

  const side = document.querySelector(".topics button");
  out.sideChipFound = Boolean(side);
  if (side) { side.click(); await wait(500); }
  out.afterSideChip = snap("side");
  document.querySelectorAll(".topics button[aria-pressed='true']").forEach(function (b) { b.click(); });
  await wait(300);
  out.finalOverflow = ov();
  location.hash = "#all"; await wait(200);
  out.overflowOnList = ov();
  return JSON.stringify(out);
})()
