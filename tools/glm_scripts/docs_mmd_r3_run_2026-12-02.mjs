/* Запуск page-сценария раунда 3 на file://-витрине через существующий CDP-харнесс.
   node docs_mmd_r3_run_2026-12-02.mjs <url> <payload.js> [port] [width] [height] */
import { run } from 'file:///E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/docs_mmd_cdp_probe_2026-12-01.mjs';

const url = process.argv[2] || 'file:///C:/Projects/Strata-3060Ti/docs/index.html';
const payloadPath = process.argv[3] || 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/docs_mmd_r3_page_2026-12-02.js';
const port = Number(process.argv[4] || 9347);
const width = Number(process.argv[5] || 1280);
const height = Number(process.argv[6] || 800);

const r = await run({
  url: url, payloadPath: payloadPath, port: port, width: width, height: height, timeout: 300,
  wheel: process.argv[7] === "wheel" ? { steps: 3, delta: 1200 } : null
});
const err = r.exceptionDetails
  ? String((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text).slice(0, 400)
  : null;
const net = (r.requests || []).map(function (x) { return x.url; });
const bad = net.filter(function (u) { return !/^file:/.test(u); });
console.log(JSON.stringify({
  ok: !err, exception: err, requests: net.length, nonFileRequests: bad.slice(0, 8), metrics: r.metrics,
  wheel: r.wheel || null, value: r.value
}, null, 1));
