// Цена добавления проектных осей в docs/projects.js (план #94, п. 3 и п. 6).
// Мера запускает оригинальный classify() из репозитория, а не порт: файл data.js
// и projects.js выполняются в vm с подставным window, поэтому семантика витрины не дублируется.
// Прогон: node plan94_axis_flip_measure.js [docsDir]
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const DOCS = process.argv[2] || "C:/Projects/Strata-3060Ti/docs";
const CJK = /[\u3040-\u30ff\u3400-\u4dbf\uf900-\ufaff]/;

function loadGlobals(file) {
  const sandbox = { window: {}, globalThis: null, module: undefined, console: console };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(file, "utf8"), sandbox, { filename: file });
  return sandbox;
}

function dist(list) {
  const out = {};
  for (const x of list) out[x] = (out[x] || 0) + 1;
  return out;
}

const sp = loadGlobals(path.join(DOCS, "projects.js"));
const data = loadGlobals(path.join(DOCS, "data.js"));
const SP = sp.window.StrataProjects;
const projects = sp.window.STRATA_PROJECTS;
const docs = data.window.STRATA_DOCS;
if (!SP || !Array.isArray(projects) || !Array.isArray(docs)) {
  console.log("MERA FAILED: globals not found", { sp: !!SP, projects: !!projects, docs: !!docs });
  process.exit(2);
}
const n = projects.length;
const base = docs.map((d) => SP.classify(d));

const CAND = {
  letter: [
    { id: "llama-cpp", name: "llama.cpp", short: "c", description: "d", color: "#111111", pathPrefixes: ["process/llama-cpp/"], keywords: [["llama.cpp", 5], ["ggml", 5]], categoryOrder: ["process"] },
    { id: "gpu-unlock", name: "gpu-unlock", short: "c", description: "d", color: "#111111", pathPrefixes: ["process/gpu-unlock/"], keywords: [["gpu-unlock", 5], ["nvapi", 4], ["dxvk", 4]], categoryOrder: ["process"] },
  ],
  prefixesOnly: [
    { id: "llama-cpp", name: "llama.cpp", short: "c", description: "d", color: "#111111", pathPrefixes: ["process/llama-cpp/"], keywords: [], categoryOrder: ["process"] },
    { id: "gpu-unlock", name: "gpu-unlock", short: "c", description: "d", color: "#111111", pathPrefixes: ["process/gpu-unlock/"], keywords: [], categoryOrder: ["process"] },
  ],
};

function run(add) {
  projects.length = n;
  for (const p of add) projects.push(p);
  const after = docs.map((d) => SP.classify(d));
  const transitions = {};
  const bySection = {};
  for (let i = 0; i < docs.length; i++) {
    if (after[i] === base[i]) continue;
    const k = base[i] + " -> " + after[i];
    transitions[k] = (transitions[k] || 0) + 1;
    const s = docs[i].section || "?";
    bySection[s] = (bySection[s] || 0) + 1;
  }
  const changed = Object.values(transitions).reduce((a, b) => a + b, 0);
  return { changed, transitions, bySection, newDist: dist(after) };
}

// Симуляция пути волны 2: та же запись, но лежит в process/<id>/.
function simulateMove(prefix, token) {
  const res = {};
  const stuck = {};
  let candidates = 0;
  for (let i = 0; i < docs.length; i++) {
    if (base[i] !== "strata" && base[i] !== "other") continue;
    const d = docs[i];
    const text = [d.title || "", d.summary || "", d.path || "", d.content || ""].join(" ").toLowerCase();
    if (text.indexOf(token) === -1) continue;
    candidates++;
    const clone = { path: prefix + "01-0000000000000000.md", title: d.title, summary: d.summary, content: d.content, section: "process" };
    const after = SP.classify(clone);
    res[after] = (res[after] || 0) + 1;
    if (after !== prefix.replace("process/", "").replace("/", "-")) {
      const why = text.indexOf("strata") !== -1 ? "derzhit slovo strata" : "drugaya prichina";
      stuck[why] = (stuck[why] || 0) + 1;
    }
  }
  return { token, candidates, afterMove: res, stayed: stuck };
}

const letter = run(CAND.letter);
const prefixes = run(CAND.prefixesOnly);
projects.length = n;
const rollbackOk = docs.every((d, i) => SP.classify(d) === base[i]);
const leaks = base.filter((x, i) => CJK.test(String(docs[i].path || ""))).length;

console.log(JSON.stringify({
  docsDir: DOCS,
  records: docs.length,
  projectsBefore: n,
  projectsAfterRollback: projects.length,
  rollbackOk: rollbackOk,
  cjkInPaths: leaks,
  baseDist: dist(base),
  variantLetter: { changed: letter.changed, transitions: letter.transitions, bySection: letter.bySection, newDist: letter.newDist },
  variantPrefixesOnly: { changed: prefixes.changed, transitions: prefixes.transitions },
  wave2Move: { llama: simulateMove("process/llama-cpp/", "llama.cpp"), gpu: simulateMove("process/gpu-unlock/", "gpu-unlock") },
}, null, 1));
