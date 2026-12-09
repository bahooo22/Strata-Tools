// Вычисляет выражение из файла на странице стенда.
// usage: node eval_stage.js <port> <url-подстрока> <файл-с-выражением>
const fs = require("fs");
// Синхронная запись в fd 1: при pipe-выводе буферизованный console.log теряется
// на process.exit, и мера печатает пустоту вместо результата.
const say = (s) => fs.writeSync(1, s + "\n");
const port = process.argv[2] || "9333";
const urlMatch = process.argv[3] || "workbenchScope=primary";
const expr = fs.readFileSync(process.argv[4], "utf8");

(async () => {
  const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const target = list.find(t => t.type === "page" && (t.url || "").includes(urlMatch));
  if (!target) { say("TARGET-NOT-FOUND"); process.exit(2); }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const send = (method, params) => new Promise((resolve, reject) => {
    const mid = ++id;
    pending.set(mid, { resolve, reject });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
    }
  };
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  const r = await send("Runtime.evaluate",
    { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) {
    say("EXCEPTION: " + JSON.stringify(r.exceptionDetails).slice(0, 900));
  } else {
    say(JSON.stringify(r.result.value, null, 1));
  }
  ws.close();
  process.exit(0);
})().catch(e => { say("EVAL-ERR: " + e.message); process.exit(1); });
