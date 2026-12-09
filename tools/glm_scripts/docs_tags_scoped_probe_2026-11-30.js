const projects = require("C:/Projects/Strata-3060Ti/tmp/docs-article-tags/docs/projects.js");
const tagsMeta = {
  "topic:speed": { label: "скорость pp/tg", note: "" },
  "topic:memory": { label: "память, KV и OOM", note: "" }
};
const docs = projects.withProjects([
  { path: "measurements/a.md", title: "Strata CUDA GGUF", summary: "MTP и KV", section: "measurements", topics: ["speed"], tags: ["topic:speed", "topic:memory"], content: "CUDA GGUF MTP KV", bytes: 100 },
  { path: "measurements/b.md", title: "Strata CUDA second", summary: "CUDA", section: "measurements", topics: ["memory"], tags: ["topic:speed"], content: "CUDA", bytes: 50 },
  { path: "archive/tezam.md", title: "Tezam.Parser", summary: "ParserJob", section: "archive", topics: [], tags: [], content: "Tezam ParserJob NextAttemptAt Strata CUDA", bytes: 200 },
  { path: "archive/i18n.md", title: "Qoder i18n", summary: "Локализация", section: "archive", topics: [], tags: [], content: "Qoder i18n локализация", bytes: 300 },
  { path: "imported/other.md", title: "Без проекта", summary: "Импорт", section: "imported", topics: [], tags: ["topic:speed"], content: "обычный текст", bytes: 400 }
]);
const secs = [{ key: "measurements", label: "Замеры" }, { key: "archive", label: "Архив" }, { key: "imported", label: "Импорт" }];
function dump(pool, scopeKey) {
  const sc = projects.scopedTagCounts(pool, docs, tagsMeta, secs, "project", scopeKey);
  console.log("--- scope " + scopeKey + " pool " + pool.length);
  sc.slice(0, 8).forEach(function (t) { console.log("   ", t.key, "count=" + t.count, "spec=" + t.specificity.toFixed(2)); });
}
dump([docs[0]], "strata");
dump([docs[2]], "tezam-parser");
