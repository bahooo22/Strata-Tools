// Цена выхода (3) из плана #94: приоритет каталожного префикса process/<id>/ в classify().
// Производная от glm/scripts/plan94_axis_margin_measure.js (носитель N, 5 167 Б / 54e58281e481):
// тот же способ исполнения (оригинальные docs/projects.js и docs/data.js в vm, ось добавляется
// на время прогона, откат с контролем), но отвечает на вопрос, которого в той мере нет, - что
// происходит, когда ось определяется НЕ очками, а порядком укладки файла.
// Прежняя мера (plan94_axis_flip_measure.js) этот вопрос не меряла: в ней simulateMove вызывался
// ПОСЛЕ отката массива, поэтому «не уходит ни одна» следовало из порядка строк, а не из кода витрины.
// Эмуляция правки без записи в общее дерево: предикат приоритета читает тот же path, что и
// pathPrefixes, и возвращает ось до сравнения очков; при пустом префиксе поведение = classify().
// Прогон: node plan94_axis_prefix_priority_measure.js [docsDir]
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
const SP = sp.window.StrataProjects;
const projects = sp.window.STRATA_PROJECTS;
const docs = data.window.STRATA_DOCS;
const N = projects.length;
const SAVED = projects.slice();
function restore() { projects.length = 0; for (const p of SAVED) projects.push(p); }

function mkAxis(id) {
  return { id: id, name: id, short: "c", description: "d", color: "#111111",
    pathPrefixes: [AXES[id].prefix], keywords: AXES[id].keywords, categoryOrder: ["process"] };
}
function lowerPath(d) { return String(d.path || "").toLowerCase().replace(/^\.\//, ""); }
function priorityHit(d) {
  const lp = lowerPath(d);
  for (const id of Object.keys(AXES)) if (lp.indexOf(AXES[id].prefix) === 0) return id;
  return null;
}
function classifyPriority(d) {
  const hit = priorityHit(d);
  return hit === null ? SP.classify(d) : hit;
}

const base = docs.map((d) => SP.classify(d));
const candidates = {};
for (const id of Object.keys(AXES)) candidates[id] = [];
docs.forEach((d, i) => {
  if (base[i] !== "strata" && base[i] !== "other") return;
  const text = [d.title || "", d.summary || "", d.path || "", d.content || ""].join(" ").toLowerCase();
  for (const id of Object.keys(AXES)) if (text.indexOf(AXES[id].keywords[0][0]) !== -1) candidates[id].push(i);
});

function transitions(axesInArray, usePriority) {
  restore();
  for (const id of axesInArray) projects.push(mkAxis(id));
  const cls = usePriority ? classifyPriority : (d) => SP.classify(d);
  const after = docs.map((d) => cls(d));
  const t = {};
  let changed = 0;
  for (let i = 0; i < docs.length; i++) {
    if (after[i] === base[i]) continue;
    changed++;
    const k = base[i] + " -> " + after[i];
    t[k] = (t[k] || 0) + 1;
  }
  restore();
  return { changed, transitions: t, rollbackOk: docs.every((d, i) => SP.classify(d) === base[i]) };
}

// Существующий корпус: ни одна статья под новыми префиксами не лежит, поэтому предикат
// приоритета обязан давать ноль переходов САМ ПО СЕБЕ; проверка отделяет это от keywords-цены.
const P0 = transitions([], true);
const P1 = transitions(Object.keys(AXES), true);
const L0 = transitions(Object.keys(AXES), false);

// Годные кандидаты кладутся под свой префикс (как делает --adopt).
const moved = {};
restore();
for (const id of Object.keys(AXES)) projects.push(mkAxis(id));
for (const id of Object.keys(AXES)) {
  const destPlain = {};
  const destPriority = {};
  for (const i of candidates[id]) {
    const d = docs[i];
    const clone = { path: AXES[id].prefix + "01-0000000000000000.md", title: d.title,
      summary: d.summary, content: d.content, section: "process" };
    const a = SP.classify(clone);
    const b = classifyPriority(clone);
    destPlain[a] = (destPlain[a] || 0) + 1;
    destPriority[b] = (destPriority[b] || 0) + 1;
  }
  moved[id] = { candidates: candidates[id].length, withoutPriority: destPlain, withPriority: destPriority };
}
restore();

// Хрупкость, обратная стороне детерминизма: ось теперь зависит от пути, поэтому перенос статьи
// между префиксами меняет её ось. Меряется на той же симуляции: тот же контент, другой каталог.
const flip = {};
for (const id of Object.keys(AXES)) {
  const other = id === "llama-cpp" ? "gpu-unlock" : "llama-cpp";
  let flips = 0;
  for (const i of candidates[id].slice(0, 50)) {
    const d = docs[i];
    const clone = { path: AXES[other].prefix + "01-0000000000000000.md", title: d.title,
      summary: d.summary, content: d.content, section: "process" };
    if (classifyPriority(clone) === other) flips++;
  }
  flip[id] = { sampled: Math.min(50, candidates[id].length), followPath: flips };
}

console.log(JSON.stringify({
  docsDir: DOCS, records: docs.length, projectsOrder: SAVED.map((p) => p.id),
  candidates: { llama: candidates["llama-cpp"].length, gpu: candidates["gpu-unlock"].length },
  existingCorpus: { priorityOnlyNoKeywords: P0, priorityWithKeywords: P1, keywordsOnlyNoPriority: L0 },
  simulateMoveOfCandidates: moved,
  moveFollowsPath: flip,
}, null, 1));
