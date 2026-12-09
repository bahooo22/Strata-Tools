"use strict";
// Регрессия приоритета каталожного префикса в classify(): узкий (только process/<id>/, без other)
// против широкого (любой pathPrefix, включая other). Меряет реальный classify из носителя;
// корпус читается как JSON, код документа не исполняется.
// Запуск: node classify_scope_regress.js <каталог-docs> [<projects.js-кандидат>]
const fs = require("fs");
const path = require("path");

const DOCS = process.argv[2] || "C:/Projects/Strata-3060Ti/docs";
const CAND = process.argv[3] || null;

function loadCorpus(dir) {
  const src = fs.readFileSync(path.join(dir, "data.js"), "utf8");
  const start = src.indexOf("window.STRATA_DOCS");
  if (start < 0) throw new Error("НЕТ: window.STRATA_DOCS не объявлен в data.js");
  const open = src.indexOf("[", start);
  if (open < 0) throw new Error("НЕТ: массив STRATA_DOCS не начат");
  // Глубина считается вне строковых литералов: скобки в content и summary не закрывают массив.
  let depth = 0, end = -1, inStr = false, esc = false;
  for (let i = open; i < src.length; i += 1) {
    const ch = src[i];
    if (inStr) {
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') inStr = true;
    else if (ch === "[") depth += 1;
    else if (ch === "]") {
      depth -= 1;
      if (depth === 0) { end = i; break; }
    }
  }
  if (end < 0) throw new Error("НЕТ: массив STRATA_DOCS не закрыт");
  return JSON.parse(src.slice(open, end + 1));
}

function axisPrefixes(file) {
  const src = fs.readFileSync(file, "utf8").replace(/\r\n/g, "\n");
  const out = [];
  const re = /id:\s*"([^"]+)"[\s\S]{0,900}?pathPrefixes:\s*\[([^\]]*)\]/g;
  let m;
  while ((m = re.exec(src)) !== null) {
    out.push({
      id: m[1],
      prefixes: (m[2].match(/"([^"]*)"/g) || []).map(function (s) { return s.slice(1, -1); })
    });
  }
  return out;
}

function ownerOf(axes, doc, allow, pmatch) {
  const low = String(doc.path || "").toLowerCase();
  const hit = axes.filter(function (a) {
    return allow(a) && a.prefixes.some(function (p) {
      if (!p || low.indexOf(p) !== 0) return false;
      return pmatch ? pmatch(a, p) : true;
    });
  });
  return hit.length === 1 ? hit[0].id : null;
}

function diffAgainstBase(docs, base, pick) {
  let n = 0, strataToOther = 0;
  const moves = {};
  const detail = [];
  docs.forEach(function (d, i) {
    const now = pick(d) || base[i];
    if (now !== base[i]) {
      n += 1;
      const key = base[i] + " -> " + now;
      moves[key] = (moves[key] || 0) + 1;
      detail.push({ path: d.path, move: key });
      if (base[i] === "strata" && now === "other") strataToOther += 1;
    }
  });
  return { n: n, strataToOther: strataToOther, moves: moves, detail: detail };
}

function main() {
  const canonFile = path.join(DOCS, "projects.js");
  const canon = require(canonFile);
  if (typeof canon.classify !== "function") throw new Error("НЕТ: classify не экспортируется");
  const docs = loadCorpus(DOCS);
  const axes = axisPrefixes(canonFile);
  const base = docs.map(function (d) { return canon.classify(d); });
  const catalogAxes = axes.filter(function (a) {
    return a.id !== "other" && a.prefixes.some(function (p) { return p.indexOf("process/") === 0; });
  });
  const isCatalogPrefix = function (p) { return p.indexOf("process/") === 0; };

  // Свой префикс оси: ровно process/<id>/ (условие scope из письма A).
  const narrow = diffAgainstBase(docs, base, function (d) {
    return ownerOf(axes, d, function (a) {
      return a.id !== "other" && a.prefixes.some(isCatalogPrefix);
    }, function (a, p) { return p === "process/" + a.id + "/"; });
  });
  // Любой process/-префикс оси (без привязки к id) — показывает, кто реально владеет путём.
  const narrowLoose = diffAgainstBase(docs, base, function (d) {
    return ownerOf(axes, d, function (a) {
      return a.id !== "other" && a.prefixes.some(isCatalogPrefix);
    });
  });
  const broad = diffAgainstBase(docs, base, function (d) {
    return ownerOf(axes, d, function () { return true; });
  });
  const catalogAny = diffAgainstBase(docs, base, function (d) {
    return ownerOf(axes, d, function (a) {
      return a.prefixes.some(isCatalogPrefix);
    });
  });

  const uniq = {};
  docs.forEach(function (d) { uniq[d.path] = (uniq[d.path] || 0) + 1; });
  const dupes = Object.keys(uniq).filter(function (p) { return uniq[p] > 1; });
  const underProcess = {};
  docs.forEach(function (d) {
    const low = String(d.path || "").toLowerCase();
    if (low.indexOf("process/") !== 0) return;
    const seg = low.split("/")[1] || "(пусто)";
    underProcess[seg] = (underProcess[seg] || 0) + 1;
  });
  console.log("корпус %d документов | осей %d | осей со своим process/-префиксом %d: %s",
    docs.length, axes.length, catalogAxes.length, catalogAxes.map(function (a) { return a.id; }).join(", "));
  console.log("знаменатель: %d записей, %d уникальных путей, дублей %d, с .md %d, без path %d",
    docs.length, Object.keys(uniq).length, dupes.length,
    docs.filter(function (d) { return /\.md$/.test(d.path || ""); }).length,
    docs.filter(function (d) { return !d.path; }).length);
  console.log("сегменты process/<id>/ в корпусе: %s", JSON.stringify(underProcess));
  console.log("базовые оси: %s", JSON.stringify(base.reduce(function (acc, v) {
    acc[v] = (acc[v] || 0) + 1; return acc;
  }, {})));
  console.log("узкий приоритет (ровно свой process/<id>/, other исключён): %d переходов | %s",
    narrow.n, JSON.stringify(narrow.moves));
  console.log("узкий без привязки к id (любой process/-префикс оси, other исключён): %d переходов | %s",
    narrowLoose.n, JSON.stringify(narrowLoose.moves));
  narrowLoose.detail.forEach(function (row) {
    console.log("  переход без привязки: %s | %s", row.move, row.path);
  });
  broad.detail.slice(0, 5).forEach(function (row) {
    console.log("  пример широкого: %s | %s", row.move, row.path);
  });
  console.log("все process/-префиксы, other тоже: %d переходов | из них strata -> other %d",
    catalogAny.n, catalogAny.strataToOther);
  console.log("широкий приоритет (любой pathPrefix, включая other): %d переходов | из них strata -> other %d | %s",
    broad.n, broad.strataToOther, JSON.stringify(broad.moves));

  if (CAND) {
    const cand = require(path.resolve(CAND));
    if (typeof cand.classify !== "function") throw new Error("НЕТ: кандидат не экспортирует classify");
    const after = docs.map(function (d) { return cand.classify(d); });
    let n = 0;
    const moves = {};
    after.forEach(function (v, i) {
      if (v !== base[i]) { n += 1; const k = base[i] + " -> " + v; moves[k] = (moves[k] || 0) + 1; }
    });
    console.log("кандидат против канона: %d переходов | %s", n, n ? JSON.stringify(moves) : "оси побайтово те же");
    const probes = [
      { path: "process/tezam-parser/x.md", title: "Strata CUDA GGUF", summary: "MTP", section: "process", tags: [], content: "CUDA GGUF MTP KV prefill decode" },
      { path: "process/strata/x.md", title: "Tezam.Parser", summary: "ParserJob", section: "process", tags: [], content: "Tezam ParserJob NextAttemptAt .NET" },
      { path: "process/other/x.md", title: "Strata CUDA GGUF", summary: "MTP", section: "process", tags: [], content: "CUDA GGUF MTP KV prefill decode" },
      { path: "imported/x.md", title: "Strata CUDA GGUF", summary: "MTP", section: "imported", tags: [], content: "CUDA GGUF MTP KV prefill decode" }
    ];
    probes.forEach(function (d) {
      console.log("проба %s | канон %s | кандидат %s", d.path, canon.classify(d), cand.classify(d));
    });
  }
}

main();
