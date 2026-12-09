// Моя (N) независимая мерка к «Цене осей» (план #94, п. 3 и п. 6). Не повторяет classify():
// оригинальные docs/projects.js и docs/data.js исполняются в vm, а я добавляю ось в массив
// НА ВРЕМЯ прогона и отдельно считаю пофайловую маржу strata против новой оси.
// Ответ на вопрос исходной меры: уходят ли карточки волны 2 в свою ось, если ось существует.
// Прогон: node n_axis_margin.js [docsDir]
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const DOCS = process.argv[2] || "C:/Projects/Strata-3060Ti/docs";
const AXES = {
  "llama-cpp": { prefix: "process/llama-cpp/", keywords: [["llama.cpp", 5], ["ggml", 5]] },
  "gpu-unlock": { prefix: "process/gpu-unlock/", keywords: [["gpu-unlock", 5], ["nvapi", 4], ["dxvk", 4]] },
};

function loadGlobals(file) {
  const sandbox = { window: {}, globalThis: null, module: undefined, console: console };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(file, "utf8"), sandbox, { filename: file });
  return sandbox;
}

const sp = loadGlobals(path.join(DOCS, "projects.js"));
const data = loadGlobals(path.join(DOCS, "data.js"));
const projects = sp.window.STRATA_PROJECTS;
const docs = data.window.STRATA_DOCS;
const N = projects.length;
const SAVED = projects.slice();
function restore() { projects.length = 0; for (const p of SAVED) projects.push(p); }
const byId = {};
projects.forEach((p) => { byId[p.id] = p; });

function textOf(d) {
  return [d.title || "", d.summary || "", d.path || "", d.content || ""].join(" ").toLowerCase();
}
function scoreOf(p, text, lowerPath) {
  let s = 0;
  for (const pre of p.pathPrefixes || []) if (lowerPath.indexOf(pre) === 0) s += 4;
  for (const e of p.keywords || []) if (text.indexOf(e[0]) !== -1) s += e[1];
  return s;
}

// Шаг 1: базовая ось и набор кандидатов считаются на исходном массиве (N проектов).
const base = docs.map((d) => sp.window.StrataProjects.classify(d));
const cands = {};
for (const id of Object.keys(AXES)) cands[id] = [];
docs.forEach((d, i) => {
  if (base[i] !== "strata" && base[i] !== "other") return;
  const text = textOf(d);
  for (const id of Object.keys(AXES)) {
    if (text.indexOf(AXES[id].keywords[0][0]) !== -1) cands[id].push(i);
  }
});

// Шаг 2: маржа 1-на-1 (новая ось против strata) без вызова classify().
const margin = {};
for (const id of Object.keys(AXES)) {
  const hist = {};
  let wins = 0, ties = 0, loses = 0;
  for (const i of cands[id]) {
    const d = docs[i];
    const text = textOf(d);
    const lp = (AXES[id].prefix + "01-0000000000000000.md").toLowerCase();
    let ns = 4;
    for (const e of AXES[id].keywords) if (text.indexOf(e[0]) !== -1) ns += e[1];
    const ss = scoreOf(byId.strata, text, lp);
    const m = ns - ss;
    hist[m] = (hist[m] || 0) + 1;
    if (m > 0) wins++; else if (m === 0) ties++; else loses++;
  }
  margin[id] = { candidates: cands[id].length, wins, ties, loses, hist };
}

// Шаг 3: честная симуляция волны 2 — ось добавлена в массив на время прогона.
const withAxis = {};
const axisFirst = {};
for (const id of Object.keys(AXES)) {
  const mk = () => ({ id: id, name: id, short: "c", description: "d", color: "#111111",
    pathPrefixes: [AXES[id].prefix], keywords: AXES[id].keywords, categoryOrder: ["process"] });
  for (const mode of ["push", "unshift"]) {
    restore();
    if (mode === "push") projects.push(mk()); else projects.unshift(mk());
    const dest = {};
    for (const i of cands[id]) {
      const d = docs[i];
      const clone = { path: AXES[id].prefix + "01-0000000000000000.md", title: d.title,
        summary: d.summary, content: d.content, section: "process" };
      const after = sp.window.StrataProjects.classify(clone);
      dest[after] = (dest[after] || 0) + 1;
    }
    if (mode === "push") withAxis[id] = { candidates: cands[id].length, afterMove: dest };
    else axisFirst[id] = { candidates: cands[id].length, afterMove: dest, order: projects.slice(0, 3).map((p) => p.id) };
  }
}
restore();
const rollbackOk = docs.every((d, i) => sp.window.StrataProjects.classify(d) === base[i]);

// Шаг 4: контроль «только префиксы» на существующем корпусе — почему там всегда ноль.
const pathsUnderNewPrefix = docs.filter((d) => Object.keys(AXES).some((id) =>
  String(d.path || "").toLowerCase().indexOf(AXES[id].prefix) === 0)).length;

console.log(JSON.stringify({
  docsDir: DOCS, records: docs.length, projectsOrder: SAVED.map((p) => p.id),
  baseDist: base.reduce((a, x) => { a[x] = (a[x] || 0) + 1; return a; }, {}),
  rollbackOk: rollbackOk,
  marginHeadToHead: margin,
  simulateWithAxisAdded: withAxis,
  simulateAxisBeforeStrata: axisFirst,
  existingDocsUnderNewPrefix: pathsUnderNewPrefix,
}, null, 1));
