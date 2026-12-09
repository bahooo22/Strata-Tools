// #94, T4: честная цена «ось следует за каталогом» (followPath) на настоящем коде витрины.
// Пробел: в каноническом носителе plan94_prefix_priority_control_measure.js нет замера, который
// брал бы СУЩЕСТВУЮЩУЮ статью, клонировал её путь под чужой каталожный префикс и считал, у скольких
// ось поменялась. Прежняя формулировка «50 из 50 и 20 из 20» была тождеством дефектного эмулятора и
// выведена из оборота. Этот файл её не воспроизводит: он переиспольует код витрины.
// Главный страж (канарейка K2): тексты функций loadModule / patched / sandboxFor / distribution /
// textOf обязаны ПОБайТОВО быть подстроками канонического носителя. Если страж красный - значит
// замер идёт на моей копии механизма, и вывод недействителен.
// Прогон: node plan94_followpath_price_measure.js [--selftest]
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const DOCS = "C:/Projects/Strata-3060Ti/docs";
const CARRIER = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/plan94_prefix_priority_control_measure.js";
const NEW_AXES = {
  "llama-cpp": "process/llama-cpp/",
  "gpu-unlock": "process/gpu-unlock/",
};

const CARRIER_SRC = fs.readFileSync(CARRIER, "utf8");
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

const textOf = (d) => [d.title || "", d.summary || "", d.path || "", d.content || ""].join(" ").toLowerCase();

// Все префиксы волны 1 в виде process/<id>/ (буква п. 6 плана), чтобы ветка приоритета была
// достижима для любой оси, а не только для двух новых.
function sandboxWithCatalog(mode) {
  const sp = sandboxFor(mode, true);
  for (const p of sp.window.STRATA_PROJECTS) {
    const prefix = "process/" + p.id + "/";
    p.pathPrefixes = (p.pathPrefixes || []).concat([prefix]);
  }
  return sp;
}

const cloneUnder = (d, prefix) => ({
  path: prefix + "01-0000000000000000.md", title: d.title, summary: d.summary,
  content: d.content, section: "process",
});

// Разложение: сколько статей сменили ось при переносе под свой и под чужой каталожный префикс.
// foreign для позиции берётся первой осью из ids, отличной от её собственной, поэтому в выводе
// печатается tally: под какой именно чужой префикс реально клали статью.
function priceFor(mode, ids) {
  const sp = sandboxWithCatalog(mode);
  const classify = sp.window.StrataProjects.classify;
  let ownKept = 0;
  let ownChanged = 0;
  let follows = 0;
  let stayed = 0;
  let unlisted = 0;
  const ownChanges = {};
  const stayedDetail = {};
  const foreignTally = {};
  for (let i = 0; i < docs.length; i++) {
    const base = baseAxis[i];
    if (ids.indexOf(base) === -1) { unlisted++; continue; }
    const own = classify(cloneUnder(docs[i], "process/" + base + "/"));
    if (own === base) ownKept++;
    else {
      ownChanged++;
      const key = base + " -> " + own;
      ownChanges[key] = (ownChanges[key] || 0) + 1;
    }
    const foreign = ids.find((x) => x !== base);
    if (!foreign) continue;
    foreignTally[base + " -> " + foreign] = (foreignTally[base + " -> " + foreign] || 0) + 1;
    const moved = classify(cloneUnder(docs[i], "process/" + foreign + "/"));
    if (moved === foreign) follows++;
    else {
      stayed++;
      const key = base + " stayed " + moved;
      stayedDetail[key] = (stayedDetail[key] || 0) + 1;
    }
  }
  return {
    axisSet: ids.length,
    ownPrefixKept: ownKept,
    ownPrefixChanged: ownChanged,
    ownChangeDetail: ownChanges,
    foreignPrefixFollows: follows,
    foreignPrefixResisted: stayed,
    foreignTargetTally: foreignTally,
    resistanceDetail: stayedDetail,
    unlistedAxis: unlisted,
  };
}

const baseSp = sandboxFor("orig", false);
const baseAxis = distribution(baseSp);
const baseIds = baseSp.window.STRATA_PROJECTS.map((p) => p.id);
const distinctAxes = baseAxis.filter((x, i) => baseAxis.indexOf(x) === i);

// Страж K2: мои функции обязаны быть байт-в-байт подстроками канонического носителя.
function extractFn(src, name) {
  const start = src.indexOf("function " + name + "(");
  if (start === -1) return null;
  let depth = 0, seen = false;
  for (let i = start; i < src.length; i++) {
    if (src[i] === "{") { depth++; seen = true; }
    else if (src[i] === "}") { depth--; if (seen && depth === 0) return src.slice(start, i + 1); }
  }
  return null;
}
const SELF = fs.readFileSync(__filename, "utf8");
const shared = ["loadModule", "patched", "sandboxFor", "distribution"];
const sharedCheck = {};
for (const fn of shared) {
  const a = extractFn(CARRIER_SRC, fn);
  const b = extractFn(SELF, fn);
  sharedCheck[fn] = a !== null && b !== null && a === b && CARRIER_SRC.indexOf(b) !== -1;
}
const textOfLine = SELF.split("\n").find((l) => l.indexOf("const textOf = ") === 0) || "";
const textOfCheck = textOfLine !== "" && CARRIER_SRC.indexOf(textOfLine) !== -1;

// K1: якорь вставки единственный (иначе patched() бросает, и прогон невозможен).
let k1 = false;
try { patched("prioProcess"); k1 = true; } catch (e) { k1 = false; }
// K3: префикс, не зарегистрированный ни в одной оси, не должен ни изобретать новую ось, ни
// менять ось клона. Фолбэк classify() возвращает other, и other - легитимная ось списка, поэтому
// прежняя формулировка «результат не входит в список» была дефектом канарейки, а не дефектом замера.
const spCat = sandboxWithCatalog("prioProcess");
const classifyCat = spCat.window.StrataProjects.classify;
const k3Bare = classifyCat(cloneUnder(docs[0], ""));
const k3Probe = classifyCat(cloneUnder(docs[0], "process/no-such-axis/"));
const k3 = k3Probe !== "no-such-axis" && k3Probe === k3Bare;
// Цена на всех осях и только на реальных (без other): приоритет по (3b) other не цензует, и это
// видно как собственное число, а не теряется в агрегате.
const realIds = baseIds.filter((x) => x !== "other");
const pricePrio = priceFor("prioProcess", baseIds);
const priceNoPrio = priceFor("orig", baseIds);
const pricePrioReal = priceFor("prioProcess", realIds);
const priceNoPrioReal = priceFor("orig", realIds);
// K4: без приоритета ветка обязана следовать реже, чем с ним (иначе цена - тождество, а не замер).
const k4 = pricePrio.foreignPrefixFollows > priceNoPrio.foreignPrefixFollows;
// K5: на реальных осях приоритет обязан держать собственную ось (иначе механизм (3b) не работает,
// и «ось следует за каталогом» была бы правдой только в сторону чужой оси).
const k5 = pricePrioReal.ownPrefixChanged === 0;

if (process.argv.indexOf("--selftest") !== -1) {
  const allShared = shared.every((fn) => sharedCheck[fn]);
  const lines = [
    "K1 anchor unique: " + k1,
    "K2 shared byte-subset of carrier: " + allShared + " (" + shared.map((f) => f + "=" + sharedCheck[f]).join(", ") + ")",
    "K2 textOf byte-subset of carrier: " + textOfCheck,
    "K3 unregistered prefix keeps the bare-clone axis: " + k3 + " (bare=" + k3Bare + ", probe=" + k3Probe + ")",
    "K4 priority raises follow count: " + k4 + " (" + pricePrio.foreignPrefixFollows + " против " + priceNoPrio.foreignPrefixFollows + ")",
    "K5 priority keeps own axis on real axes: " + k5 + " (kept=" + pricePrioReal.ownPrefixKept + ", changed=" + pricePrioReal.ownPrefixChanged + ")",
  ];
  lines.forEach((l) => console.log(l));
  const pass = k1 && allShared && textOfCheck && k3 && k4 && k5;
  console.log("SELFTEST: " + (pass ? "PASS" : "FAIL"));
  process.exit(pass ? 0 : 1);
}

console.log(JSON.stringify({
  docsDir: DOCS, records: docs.length, projectsFileCR: srcCR,
  carrier: path.basename(CARRIER),
  sharedWithCarrier: sharedCheck, sharedTextOf: textOfCheck,
  canaries: {
    k1_anchorUnique: k1, k3_unregisteredPrefixKeepsBareAxis: k3,
    k4_priorityAddsFollows: k4, k5_priorityKeepsOwnAxis: k5,
  },
  distinctAxesOnBase: distinctAxes,
  axesAll: baseIds, axesReal: realIds,
  priceAllAxes_priority: pricePrio,
  priceAllAxes_noPriority: priceNoPrio,
  priceRealAxes_priority: pricePrioReal,
  priceRealAxes_noPriority: priceNoPrioReal,
}, null, 1));
