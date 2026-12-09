/* JS-гейт cloudTags в рантайме страницы (node на машине отсутствует, tests/test_projects.js не исполняется).
   Повторяет оба теста файла на фикстуре того же вида и добавляет проверку удаления scopedTagCounts.
   Возвращает JSON: {pass: N, fail: [сообщения], cases: [...]}. */
(function () {
  var P = window.StrataProjects;
  var out = { pass: 0, fail: [], cases: [] };
  function ok(cond, msg) {
    out.cases.push((cond ? "ok   " : "FAIL ") + msg);
    if (cond) out.pass += 1; else out.fail.push(msg);
  }
  var sections = [
    { key: "measurements", label: "Замеры" },
    { key: "archive", label: "Архив" },
    { key: "imported", label: "Импорт" },
    { key: "meta", label: "Мета" }
  ];
  var tagsMeta = {
    "topic:speed": { label: "скорость pp/tg", note: "Замеры prefill и decode." },
    "topic:memory": { label: "память, KV и OOM", note: "VRAM, KV-кэш, not-enough-memory." },
    "topic:parser": { label: "парсер Tezam", note: "ParserJob и очередь." },
    "topic:i18n": { label: "локализация Qoder", note: "Словарь переводов и сборка строк." }
  };
  function fixture() {
    return [
      { path: "measurements/a.md", title: "Strata CUDA GGUF", summary: "MTP и KV", section: "measurements", topics: ["speed"], tags: ["topic:speed", "topic:memory"], content: "CUDA GGUF MTP KV", bytes: 100 },
      { path: "measurements/b.md", title: "Strata CUDA second", summary: "CUDA", section: "measurements", topics: ["memory"], tags: ["topic:speed"], content: "CUDA", bytes: 50 },
      { path: "archive/tezam.md", title: "Tezam.Parser", summary: "ParserJob", section: "archive", topics: [], tags: ["topic:parser"], content: "Tezam ParserJob NextAttemptAt .NET C#", bytes: 200 },
      { path: "archive/i18n.md", title: "Qoder i18n", summary: "Локализация", section: "archive", topics: [], tags: ["topic:i18n"], content: "Qoder i18n локализация", bytes: 300 },
      { path: "imported/other.md", title: "Без проекта", summary: "Импорт", section: "imported", topics: [], tags: ["topic:speed"], content: "обычный текст", bytes: 400 }
    ];
  }
  ok(typeof P === "object" && P !== null, "StrataProjects не виден в странице");
  if (!P) return JSON.stringify(out);
  ok(typeof P.cloudTags === "function", "cloudTags не экспортирован");
  ok(typeof P.scopedTagCounts === "undefined", "scopedTagCounts осталась в модуле");

  var docs = P.withProjects(fixture());
  var one = P.cloudTags([docs[0]], tagsMeta, 24);
  ok(one.length > 0, "облако по одному документу пустое");
  ok(one.every(function (t) { return t.kind === "topic"; }), "в облако попали служебные ключи");
  var byKey = {};
  one.forEach(function (t) { byKey[t.key] = t; });
  ok(!!byKey["topic:speed"] && !!byKey["topic:memory"], "тема документа выпала из облака");
  ok(byKey["topic:speed"] && byKey["topic:speed"].count === 1, "счётчик не равен числу документов пула с этим тегом");
  ok(byKey["topic:speed"] && byKey["topic:speed"].label === "скорость pp/tg", "подпись взята не из словаря");
  var sorted = true;
  for (var i = 1; i < one.length; i += 1) { if (one[i - 1].count < one[i].count) sorted = false; }
  ok(sorted, "сортировка по частоте сломана");

  var parser = P.cloudTags([docs[2]], tagsMeta, 24);
  ok(parser.map(function (t) { return t.key; }).join(",") === "topic:parser", "тег чужого документа попал в облако");
  ok(!parser.some(function (t) { return t.kind === "section" || t.kind === "project"; }), "служебные ключи раздела/проекта в облаке");
  var all = P.cloudTags(docs, tagsMeta, 2);
  ok(all.length === 2, "limit не применяется");
  ok(all[0].key === "topic:speed", "самая частая тема не возглавила облако");
  ok(all[0].count === 3, "частота topic:speed на фикстуре не равна 3");

  /* Реальный корпус: облако главной = словарь тегов всех документов, счётчик = число документов. */
  var corpus = window.STRATA_DOCS || [], meta = window.STRATA_TAGS || {};
  var home = P.cloudTags(corpus, meta, 100000);
  var expect = {};
  corpus.forEach(function (d) { (d.tags || []).forEach(function (k) { if (meta[k]) expect[k] = (expect[k] || 0) + 1; }); });
  var mism = home.filter(function (t) { return expect[t.key] !== t.count; }).length;
  var missing = Object.keys(expect).filter(function (k) { return !home.some(function (t) { return t.key === k; }); });
  ok(corpus.length > 0, "корпус в странице пуст");
  ok(mism === 0, "счётчики облака не равны числу документов с тегом (расхождений " + mism + ")");
  ok(missing.length === 0, "тегов корпуса нет в облаке (потеряно " + missing.length + ")");
  ok(home.every(function (t) { return t.kind === "topic"; }), "в облаке реального корпуса есть не- topic ключи");
  return JSON.stringify(out);
})()
