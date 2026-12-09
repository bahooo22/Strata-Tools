/* CDP-харнесс для приёмки docs-витрины на file:// без локального HTTP-сервера.
   Поднимает headless Edge, задаёт реальный вьюпорт через Emulation.setDeviceMetricsOverride,
   грузит file://-страницу, выполняет page-сценарий (awaitPromise) и печатает JSON + список
   сетевых запросов. Запуск из Qoder Node REPL:
     var h = await import('file:///E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/docs_mmd_cdp_probe_2026-12-01.mjs');
     var r = await h.run({ url: 'file:///C:/Projects/Strata-3060Ti/docs/index.html',
                           payloadPath: 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/docs_mmd_probe_page_2026-12-01.js',
                           width: 778, height: 778, port: 9333 });
   Либо из командной строки: node docs_mmd_cdp_probe_2026-12-01.mjs <width> <height> <port> */
import { spawn } from 'node:child_process';
import { readFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PAGE = 'E:\\eXample\\Documents\\Source\\Github\\_work_with_llm\\glm\\scripts\\docs_mmd_probe_page_2026-12-01.js';
const URL = 'file:///C:/Projects/Strata-3060Ti/docs/index.html';

class Cdp {
  constructor(ws) {
    this.ws = ws; this.seq = 0; this.pending = new Map(); this.handlers = new Map();
  }
  static async connect(url) {
    const ws = new WebSocket(url);
    await new Promise(function (res, rej) { ws.onopen = res; ws.onerror = rej; });
    const cdp = new Cdp(ws);
    ws.onmessage = function (ev) {
      const msg = JSON.parse(ev.data);
      if (msg.id && cdp.pending.has(msg.id)) {
        const p = cdp.pending.get(msg.id);
        cdp.pending.delete(msg.id);
        if (msg.error) p.rej(new Error(JSON.stringify(msg.error))); else p.res(msg.result);
      } else if (msg.method) {
        (cdp.handlers.get(msg.method) || []).forEach(function (h) { h(msg.params); });
      }
    };
    return cdp;
  }
  send(method, params) {
    const self = this;
    const id = ++this.seq;
    this.ws.send(JSON.stringify({ id: id, method: method, params: params || {} }));
    return new Promise(function (res, rej) { self.pending.set(id, { res: res, rej: rej }); });
  }
  on(method, h) {
    if (!this.handlers.has(method)) this.handlers.set(method, []);
    this.handlers.get(method).push(h);
  }
  once(method) { const self = this; return new Promise(function (res) { self.on(method, res); }); }
}

async function httpJson(port, path) {
  const res = await fetch('http://127.0.0.1:' + port + path);
  return await res.json();
}

export async function run(opts) {
  const port = opts.port || 9333;
  const profile = mkdtempSync(join(tmpdir(), 's37edge'));
  const child = spawn(EDGE, [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--mute-audio',
    '--remote-debugging-port=' + port, '--remote-allow-origins=*',
    '--user-data-dir=' + profile, 'about:blank'
  ], { stdio: 'ignore' });
  const requests = [];
  try {
    let list = null;
    for (let i = 0; i < 80; i++) {
      await new Promise(function (r) { setTimeout(r, 400); });
      try { list = await httpJson(port, '/json/list'); } catch (e) { continue; }
      if (list && list.some(function (t) { return t.type === 'page' && t.webSocketDebuggerUrl; })) break;
    }
    const target = (list || []).filter(function (t) { return t.type === 'page' && t.webSocketDebuggerUrl; })[0];
    if (!target) throw new Error('no page target on port ' + port);
    const cdp = await Cdp.connect(target.webSocketDebuggerUrl);
    cdp.on('Network.requestWillBeSent', function (p) {
      requests.push({ url: p.request.url.slice(0, 100), type: p.type, initiator: p.initiator && p.initiator.type });
    });
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await cdp.send('Network.enable');
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: opts.width, height: opts.height, deviceScaleFactor: 1, mobile: false
    });
    const loaded = cdp.once('Page.loadEventFired');
    await cdp.send('Page.navigate', { url: opts.url || URL });
    await loaded;
    const payload = opts.payload || readFileSync(opts.payloadPath || PAGE, 'utf8');
    const ev = await cdp.send('Runtime.evaluate', {
      expression: payload, awaitPromise: true, returnByValue: true,
      timeout: (opts.timeout || 240) * 1000
    });
    /* Опциональный шаг: настоящий mouseWheel через Input.dispatchMouseEvent — синтетическое
       событие в странице дефолт-скролл не вызывает, поэтому мерить блокировку фона им нельзя. */
    let wheel = null;
    if (opts.wheel) {
      const steps = opts.wheel.steps || 3;
      const delta = opts.wheel.delta || 1200;
      const x = Math.round((opts.width || 778) / 2);
      const y = Math.round((opts.height || 778) / 2);
      const read = async function () {
        const r = await cdp.send('Runtime.evaluate', { expression: 'window.scrollY', returnByValue: true });
        return r.result ? r.result.value : null;
      };
      const before = await read();
      for (let i = 0; i < steps; i++) {
        await cdp.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: x, y: y, deltaX: 0, deltaY: delta });
        await new Promise(function (r) { setTimeout(r, 150); });
      }
      wheel = { before: before, after: await read(), steps: steps, delta: delta };
    }
    await cdp.send('Browser.close').catch(function () {});
    return {
      value: ev.result ? ev.result.value : null,
      exceptionDetails: ev.exceptionDetails || null,
      wheel: wheel,
      requests: requests,
      metrics: { width: opts.width, height: opts.height }
    };
  } finally {
    child.kill();
    try { rmSync(profile, { recursive: true, force: true }); } catch (e) {}
  }
}

export async function probeCli(width, height, port) {
  return run({ width: Number(width) || 778, height: Number(height) || 778, port: Number(port) || 9333 });
}
