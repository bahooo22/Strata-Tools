// Контроль N к носителю A `plan94_axis_prefix_priority_measure.js` (запрос A, пункт 5 письма от 04.12).
// Вопрос один: какие строки вывода меры A следуют из конструкции самой меры, а не из кода витрины.
// Три проверки:
//  T1 - достижимость ветки приоритета на живом корпусе (сколько статей реально лежит под новыми префиксами);
//  T2 - возвращает ли предикат приоритета идентификатор, которого нет в массиве projects (мерка A вызывает
//       его после restore, поэтому ось может быть фантомной - значит ветка не проходит через classify());
//  T3 - честная цена: приоритет каталожного префикса внедряется в исходный текст docs/projects.js
//       (подстрочная вставка, запись только во временный каталог) и считается на всём корпусе 1233,
//       то есть там, где знаменатель нетривиален.
// Прогон: node n94_ack4_control.js
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const DOCS = "C:/Projects/Strata-3060Ti/docs";
const TMP = "E:/tmp/plan94-n-control";
const NEW_AXES = {
  "llama-cpp": "process/llama-cpp/",
  "gpu-unlock": "process/gpu-unlock/",
};

// Нормализация только переводов строк: в docs/projects.js 233 CR, якоря меряются по LF.
const SRC = fs.readFileSync(path.join(DOCS, "projects.js"), "utf8").replace(/\r\n/g, "\n");
const srcCR = (fs.readFileSync(path.join(DOCS, "projects.js"), "utf8").match(/\r/g) || []).length;
const dataSandbox = loadModule(path.join(DOCS, "data.js"));
const docs = dataSandbox.window.STRATA_DOCS;

function loadModule(file, source) {
  const sandbox = { window: {}, globalThis: null, module: undefined, console: console };
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(source === undefined ? fs.readFileSync(file, "utf8") : source, sandbox, { filename: file });
  return sandbox;
}

function patched(mode) {
  const anchor = "    const text = textOf(doc);\n";
  const hits = SRC.split(anchor).length - 1;
  if (hits !== 1) throw new Error("anchor not unique: " + hits);
  if (mode === "orig") return SRC;
  const skipOther = (mode === "prioAll" || mode === "prioProcess") ? "if (project.id === \"other\") return false;\n      " : "";
  const onlyNew = mode === "prioNewOnly"
    ? "if ([\"process/llama-cpp/\", \"process/gpu-unlock/\"].indexOf(prefix) === -1) return false;\n      "
    : mode === "prioProcess"
      ? "if (prefix.indexOf(\"process/\") !== 0) return false;\n      "
      : "";
  const block = anchor +
    "    const winner = projects.filter(function (project) {\n" +
    "      " + skipOther +
    "      return (project.pathPrefixes || []).some(function (prefix) {\n" +
    "        " + onlyNew +
    "        return path.indexOf(prefix) === 0;\n" +
    "      });\n" +
    "    });\n" +
    "    if (winner.length) return winner[0].id;\n";
  return SRC.replace(anchor, block);
}

function sandboxFor(mode, withNewAxes) {
  const sp = loadModule(path.join(DOCS, "projects.js"), patched(mode));
  const projects = sp.window.STRATA_PROJECTS;
  if (withNewAxes) {
    for (const id of Object.keys(NEW_AXES)) {
      projects.push({ id: id, name: id, short: "c", description: "d", color: "#111111",
        pathPrefixes: [NEW_AXES[id]], keywords: [], categoryOrder: ["process"] });
    }
  }
  return sp;
}

function distribution(sp) {
  return docs.map((d) => sp.window.StrataProjects.classify(d));
}

function diffCount(base, after, ids) {
  const t = {};
  let changed = 0;
  for (let i = 0; i < docs.length; i++) {
    if (after[i] === base[i]) continue;
    changed++;
    const key = base[i] + " -> " + after[i];
    t[key] = (t[key] || 0) + 1;
  }
  const phantom = after.filter((x) => ids.indexOf(x) === -1).length;
  return { changed, transitions: t, phantomIds: phantom };
}

// T1: достижимость ветки приоритета на живом корпусе.
const underNewPrefix = docs.filter((d) => Object.keys(NEW_AXES).some((id) =>
  String(d.path || "").toLowerCase().replace(/^\.\//, "").indexOf(NEW_AXES[id]) === 0)).length;
const nonEmptyCorpus = docs.length;

// T2: предикат меры A вызывается на восстановленном массиве (N проектов, без новых осей).
const spA = sandboxFor("orig", false);
const idsA = spA.window.STRATA_PROJECTS.map((p) => p.id);
const probeClone = { path: "process/llama-cpp/01-0000000000000000.md", title: "llama.cpp ggml",
  summary: "", content: "", section: "process" };
const viaClassify = spA.window.StrataProjects.classify(probeClone);
const viaAEmu = Object.keys(NEW_AXES).find((id) =>
  String(probeClone.path).indexOf(NEW_AXES[id]) === 0) || viaClassify;
const tautology = {
  idsInArray: idsA,
  classifyReturns: viaClassify,
  emulatorReturns: viaAEmu,
  emulatorResultIsMember: idsA.indexOf(viaAEmu) !== -1,
  emulatorCallsStoreCode: viaAEmu === viaClassify,
};

// T3: цена приоритета на живом корпусе - три варианта, знаменатель = 1233.
const baseSp = sandboxFor("orig", false);
const base = distribution(baseSp);
const variants = {};
for (const mode of ["orig", "prioAll", "prioAllInclOther", "prioNewOnly", "prioProcess"]) {
  for (const withNewAxes of [false, true]) {
    const sp = sandboxFor(mode, withNewAxes);
    const ids = sp.window.STRATA_PROJECTS.map((p) => p.id);
    const key = mode + (withNewAxes ? " +новыеоси" : " безновыхосей");
    variants[key] = diffCount(base, distribution(sp), ids);
  }
}

// Точность: где именно живёт цена - по префиксам, которые начинают побеждать.
function breakdown(mode) {
  const sp = sandboxFor(mode, false);
  const after = distribution(sp);
  const out = {};
  for (let i = 0; i < docs.length; i++) {
    if (after[i] === base[i]) continue;
    const p = String(docs[i].path || "");
    const seg = p.indexOf("/", 0) === -1 ? p : p.split("/").slice(0, 2).join("/");
    const key = base[i] + " -> " + after[i] + " @ " + seg;
    out[key] = (out[key] || 0) + 1;
  }
  return out;
}
const pricePaths = breakdown("prioAll");
const pricePathsProcess = breakdown("prioProcess");

// Симуляция переноса кандидатов под свою ось - для варианта, где приоритет внедрён в код витрины.
const textOf = (d) => [d.title || "", d.summary || "", d.path || "", d.content || ""].join(" ").toLowerCase();
const cand = { "llama-cpp": [], "gpu-unlock": [] };
docs.forEach((d, i) => {
  if (base[i] !== "strata" && base[i] !== "other") return;
  const tx = textOf(d);
  if (tx.indexOf("llama.cpp") !== -1) cand["llama-cpp"].push(i);
  if (tx.indexOf("gpu-unlock") !== -1) cand["gpu-unlock"].push(i);
});
const moveSim = {};
for (const mode of ["orig", "prioAll", "prioProcess", "prioNewOnly"]) {
  const sp = sandboxFor(mode, true);
  const dest = {};
  for (const id of Object.keys(NEW_AXES)) {
    dest[id] = {};
    for (const i of cand[id]) {
      const d = docs[i];
      const clone = { path: NEW_AXES[id] + "01-0000000000000000.md", title: d.title,
        summary: d.summary, content: d.content, section: "process" };
      const after = sp.window.StrataProjects.classify(clone);
      dest[id][after] = (dest[id][after] || 0) + 1;
    }
  }
  moveSim[mode] = { candidates: { "llama-cpp": cand["llama-cpp"].length, "gpu-unlock": cand["gpu-unlock"].length }, dest: dest };
}

// Census: сколько записей корпуса лежит под уже объявленными pathPrefixes. Строка нужна,
// потому что «под новыми префиксами 0 статей» не означает «префиксов в реестре почти нет»:
// без неё вывод читается как «механизм спит у всех осей», хотя спит он только у новых.
const censusPer = {};
let censusTotal = 0, censusPrefixes = 0;
for (const p of baseSp.window.STRATA_PROJECTS) {
  const pp = p.pathPrefixes || [];
  censusPrefixes += pp.length;
  let c = 0;
  for (const d of docs) {
    const lp = String(d.path || "").toLowerCase().replace(/^\.\//, "");
    if (pp.some((x) => lp.indexOf(x) === 0)) c++;
  }
  censusPer[p.id] = c;
  censusTotal += c;
}

console.log(JSON.stringify({
  docsDir: DOCS, records: nonEmptyCorpus, projectsFileCR: srcCR,
  t1_reachability: { docsUnderNewPrefixes: underNewPrefix, branchIsLiveCorpusNoop: underNewPrefix === 0 },
  t2_premiseOfMoveFollowsPath: tautology,
  t3_priceOnLiveCorpus: variants,
  t3_priceBreakdown: pricePaths,
  t3_priceBreakdownProcessOnly: pricePathsProcess,
  moveSimViaStoreCode: moveSim,
  existingPrefixCensus: { axes: baseSp.window.STRATA_PROJECTS.length, prefixes: censusPrefixes,
    per: censusPer, total: censusTotal },
}, null, 1));
