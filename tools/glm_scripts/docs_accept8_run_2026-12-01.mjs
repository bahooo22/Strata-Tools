/* Прогон сценария docs_accept8_page_2026-12-01.js на трёх ширинах через свой CDP-харнесс.
   Вызов: node docs_accept8_run_2026-12-01.mjs [порт] */
import { run } from './docs_mmd_cdp_probe_2026-12-01.mjs';
import { readFileSync, writeFileSync } from 'node:fs';

const URL = 'file:///C:/Projects/Strata-3060Ti/docs/index.html';
const PAGE = 'E:\\e\\Xample\\Documents\\Source\\Github\\_work_with_llm\\glm\\scripts\\docs_accept8_page_2026-12-01.js';
const OUT = 'E:\\e\\Xample\\Documents\\Source\\Github\\_work_with_llm\\glm\\2026-12-01_session\\docs-acceptance\\s5-browser-8points.json';
const base = Number(process.argv[2] || 9341);
const widths = [[375, 740], [768, 900], [1440, 900]];
const res = {};

for (let i = 0; i < widths.length; i++) {
  const w = widths[i][0], h = widths[i][1];
  const r = await run({ url: URL, payloadPath: PAGE, width: w, height: h, port: base + i, timeout: 200 });
  const ext = (r.requests || []).filter(function (q) { return !/^file:/i.test(q.url); });
  const v = r.value ? JSON.parse(r.value) : null;
  res[w] = {
    exception: r.exceptionDetails ? String(r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text).slice(0, 300) : null,
    requestsTotal: (r.requests || []).length,
    nonFileRequests: ext.map(function (q) { return q.url; }).slice(0, 8),
    value: v
  };
  console.log('--- ширина ' + w + ' --- docOverflow: projects=' + (v && v.projects.overflow.docOverflow) +
    ', catalog=' + (v && v.tags.overflow.docOverflow) + ', mmd=' + (v && v.mmd.overflow.docOverflow) +
    ' | исключений: ' + (res[w].exception ? 'ЕСТЬ' : 'нет'));
}

writeFileSync(OUT, JSON.stringify(res, null, 1), 'utf8');
console.log('записано: ' + OUT);
