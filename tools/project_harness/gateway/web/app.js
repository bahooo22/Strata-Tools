// Фронт gateway: чат со стримом, метриками и profile-панелью. Никаких сборщиков и npm — ES-модули.
import { renderMarkdown } from "./md.js";
import { t, getLang, setLang, applyI18n } from "./i18n.js";

const $ = id => document.getElementById(id);
const state = { session: null, messages: [], busy: false, ctrl: null, dirty: new Set(), profileSlug: null };

// Подсказки к полям. Текст живёт в DOM (span.tip-body), поэтому его можно выделить и скопировать —
// нативный title этого не даёт. Примеры внутри — со значениями, которые реально ходят в запросе.
const TIPS = {
  "model": "Модель запроса: имя берётся из выбранного профиля.\nПример: kat-iq4xs-128k",
  "session": "История диалога. «новый чат» создаёт новую сессию.\nПример: #12",
  "new": "Начать новую сессию: прежняя остаётся в списке.",
  "export": "Скачать диалог в Markdown.",
  "compact": "Сжать историю детерминированно, без модели.",
  "fill": "Заполнение контекста: сколько токенов промпта уже занято.",
  "metrics": "Счётчики последнего ответа: токены, tok/s, время.",
  "theme": "Переключить светлую и тёмную тему.",
  "lang": "Переключить язык интерфейса (RU/EN).",
  "admin": "Админ-панель gateway: модели, профили, логи.",
  "p-temperature": "Случайность генерации. 0 — детерминированно, наш обычный режим.\nПример: 0",
  "p-top_p": "Отсечение хвоста распределения вероятностей.\nПример: 0.95",
  "p-max_tokens": "Длина ответа в токенах.\nПример: 256",
  "p-seed": "Зерно случайности; при temperature 0 не влияет.\nПример: 20261108",
  "p-stream": "Отдавать ответ по мере генерации (SSE-поток).",
  "p-custom": "Дополнительный JSON, вливается в тело запроса.\nПример: {\"chat_template_kwargs\": {\"enable_thinking\": false}}",
  "profile": "Профиль запуска: движок · модель · окно · роль.\nПример: Страта · KAT IQ4_XS · 128k · fast",
  "pro-load": "Прочитать файл профиля и показать аргументы и env.",
  "pro-save": "Записать правки аргументов и env в файл профиля.",
  "pro-launch": "Запустить выбранный профиль (сервер движка).",
  "pro-stop": "Остановить сервер, запущенный gateway.",
  "pro-args": "Аргументы движка, по одному на строку.\nПример:\n--max-context\n131072\n--kv-type\nq4_0",
  "pro-env": "Переменные окружения, KEY=VALUE, по одной на строку.\nПример:\nSTRATA_Q36_FA_LAYER=all\nSTRATA_Q36_SUPER_CHUNK=4",
};

function installTips() {
  for (const [id, text] of Object.entries(TIPS)) {
    const el = $(id);
    if (!el || el.dataset.tipDone) continue;
    const box = document.createElement("span");
    box.className = "tip";
    box.tabIndex = 0;
    const mark = document.createElement("span");
    mark.className = "tip-mark";
    mark.textContent = "?";
    const body = document.createElement("span");
    body.className = "tip-body";
    body.textContent = text;
    box.append(mark, body);
    el.insertAdjacentElement("afterend", box);
    el.dataset.tipDone = "1";
  }
}

// Читаемое имя профиля: по нему видно движок, модель, окно и роль без знания slug.
function profileLabel(p) {
  const s = p.slug || "";
  const n = p.name || s;
  const engine = p.engine === "strata" ? "Страта" : "llama";
  const fam = /heretic/.test(n) ? "heretic Q4_K_M"
    : /llmfan/.test(n) ? "llmfan Q5_K_S"
    : /hauhau/i.test(n) ? "HauhauCS IQ4_XS"
    : /kat-q5|coder/.test(n) ? "KAT Q5_K_S"
    : /kat-iq4xs|fast/.test(n) ? "KAT IQ4_XS"
    : n;
  const win = (n.match(/(\d+)k\b/) || s.match(/(\d+)k\b/) || [])[1];
  const role = /super/.test(s) ? "super"
    : /fast-general|general/.test(s) ? "general"
    : /fast-coder|coder/.test(s) ? "coder"
    : /fast/.test(s) ? "fast"
    : /smart/.test(s) ? "smart"
    : /big/.test(s) ? "big"
    : /chat/.test(s) ? "chat" : "";
  return `${engine} · ${fam}${win ? " · " + win + "k" : ""}${role ? " · " + role : ""}`;
}

const num = (x, d = 1) => (x == null || !isFinite(Number(x)) ? "—" : Number(x).toFixed(d));
const setFoot = (msg, cls = "") => { $("foot").textContent = msg; $("foot").className = cls; };

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const text = await r.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* не JSON — отдаём текст ниже */ }
  if (!r.ok) throw new Error(`HTTP ${r.status}: ${(data && (data.error || data.detail)) || text.slice(0, 200)}`);
  return data;
}
const post = (path, body) => api(path, {method: "POST", headers: {"Content-Type": "application/json"},
                                        body: JSON.stringify(body || {})});
const put = (path, body) => api(path, {method: "PUT", headers: {"Content-Type": "application/json"},
                                       body: JSON.stringify(body)});

// ---------- лента ----------
const ROLE = {user: "log.user", assistant: "log.assistant", system: "log.system", tool: "log.tool"};

function bubble(role, meta = "") {
  const box = document.createElement("div");
  box.className = "msg " + role;
  const who = document.createElement("div");
  who.className = "who";
  const name = document.createElement("b");
  name.textContent = t(ROLE[role] || role);
  const info = document.createElement("span");
  info.textContent = meta;
  who.append(name, info);
  const body = document.createElement("div");
  body.className = "body";
  box.append(who, body);
  $("log").append(box);
  window.scrollTo(0, document.body.scrollHeight);
  return {box, body, info};
}

function fillBody(target, text, reasoning) {
  target.replaceChildren(renderMarkdown(text));
  if (reasoning) {
    const d = document.createElement("details");
    d.className = "reasoning";
    const s = document.createElement("summary");
    s.textContent = t("log.reasoning");
    const inner = document.createElement("div");
    inner.className = "body";
    inner.replaceChildren(renderMarkdown(reasoning));
    d.append(s, inner);
    target.prepend(d);
  }
}

function renderMessages(rows) {
  $("log").replaceChildren();
  for (const m of rows) {
    const {body} = bubble(m.role || "assistant", m.stopped ? t("log.stopped") : "");
    fillBody(body, m.content || "", m.reasoning_content);
  }
}

// ---------- запрос ----------
function requestParams() {
  const out = {};
  for (const key of state.dirty) {
    const el = $("p-" + key);
    if (!el) continue;
    if (el.value === "") continue;
    out[key] = Number(el.value);
  }
  return out;
}

function customJson() {
  const raw = $("p-custom").value.trim();
  if (!raw) return {};
  const parsed = JSON.parse(raw);
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error(t("msg.badjson"));
  return parsed;
}

function markDirty() {
  state.dirty = new Set([...document.querySelectorAll("[data-param]")]
    .filter(el => el.value.trim() !== "").map(el => el.dataset.param));
  $("p-dirty").textContent = state.dirty.size ? [...state.dirty].join(", ") : "";
}

// ---------- стрим ----------
function splitFrame(buf) {
  const i = buf.indexOf("\n\n");
  if (i < 0) return null;
  return [buf.slice(0, i), buf.slice(i + 2)];
}

async function send(text) {
  state.messages.push({role: "user", content: text});
  const extra = requestParams();
  const custom = customJson();
  const body = {model: $("model").value,
                // в запрос уходит только роль и текст: размышление живёт в ленте для чтения,
                // но модель не должна получать собственные мысли как часть истории
                messages: state.messages.map(m => ({role: m.role, content: m.content})),
                stream: $("p-stream").checked, ...extra, ...custom};
  renderMessages(state.messages);
  const live = bubble("assistant", t("log.thinking"));
  let acc = "", think = "", usage = null, timings = null, sessionSeen = null, cut = false;
  const t0 = performance.now();
  let tFirst = null, tLast = null, frames = 0;
  let raf = 0;
  const paint = () => { raf = 0; fillBody(live.body, acc || "…", think); };
  const schedule = () => { if (!raf) raf = requestAnimationFrame(paint); };

  state.busy = true; state.ctrl = new AbortController();
  $("send").disabled = true; $("stop").disabled = false;
  const timer = setInterval(() => {
    const secs = ((performance.now() - t0) / 1000).toFixed(1);
    live.info.textContent = `${t("log.thinking")} ${secs} с · ${frames} чанков`;
  }, 200);
  try {
    const r = await fetch("/v1/chat/completions", {method: "POST", headers: {"Content-Type": "application/json"},
                                                  body: JSON.stringify(body), signal: state.ctrl.signal});
    if (!r.ok) throw new Error(await r.text().then(x => `HTTP ${r.status}: ${x.slice(0, 300)}`));
    if ((r.headers.get("content-type") || "").includes("application/json")) {
      const o = await r.json();
      const m = ((o.choices || [{}])[0].message) || {};
      acc = m.content || "";
      think = m.reasoning_content || "";
      usage = o.usage || null; timings = o.timings || null; sessionSeen = o.gateway_session;
      paint();
    } else {
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = "";
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        buf += dec.decode(value, {stream: true});
        let frame;
        while ((frame = splitFrame(buf))) {
          buf = frame[1];
          for (const line of frame[0].split("\n")) {
            const s = line.trim();
            if (!s.startsWith("data:")) continue;
            const payload = s.slice(5).trim();
            if (!payload || payload === "[DONE]") continue;
            let o;
            try { o = JSON.parse(payload); } catch { continue; }
            if (o.gateway_session != null) { sessionSeen = o.gateway_session; state.session = o.gateway_session; }
            if (o.usage && (o.usage.total_tokens || o.usage.completion_tokens)) usage = o.usage;
            if (o.timings) timings = o.timings;
            if (o.gateway_stopped) cut = true;
            const d = (o.choices && o.choices[0] && o.choices[0].delta) || {};
            if (d.reasoning_content) { think += d.reasoning_content; schedule(); }
            if (typeof d.content === "string" && d.content) {
              if (tFirst === null) tFirst = performance.now();
              tLast = performance.now();
              acc += d.content; frames += 1; schedule();
            }
          }
        }
      }
    }
    if (tFirst !== null) { state.ttft = tFirst - t0; state.gen = tLast - tFirst; }
    state.messages.push({role: "assistant", content: acc, reasoning_content: think, stopped: cut});
    live.info.textContent = cut ? t("log.stopped") : summary(usage, timings);
    if (cut) setFoot(t("log.stopped"), "warn");
    paint();
  } catch (err) {
    if (err.name === "AbortError") { live.info.textContent = t("log.stopped"); setFoot(t("log.stopped"), "warn"); }
    else { live.info.textContent = t("log.error"); setFoot(`${t("log.error")}: ${err.message}`, "warn"); }
    if (acc || think)
      state.messages.push({role: "assistant", content: acc, reasoning_content: think,
                           stopped: cut || err.name === "AbortError"});
  } finally {
    clearInterval(timer);
    if (raf) cancelAnimationFrame(raf);
    state.busy = false; state.ctrl = null;
    $("send").disabled = false; $("stop").disabled = true;
    if (sessionSeen != null) state.session = sessionSeen;
    await stats();
    await loadSessions(state.session);
  }
}

function summary(usage, tm) {
  const parts = [];
  const pt = (usage && usage.prompt_tokens) ?? tm?.prompt_n;
  const ct = (usage && usage.completion_tokens) ?? tm?.predicted_n;
  if (tm) {
    parts.push(`pp ${num(tm.prompt_per_second)} т/с`, `tg ${num(tm.predicted_per_second)} т/с`);
    if (tm.prompt_ms != null) parts.push(`TTFT ${num(tm.prompt_ms / 1000, 2)} с`);
    if (tm.draft_n) parts.push(`драфт ${tm.draft_n_accepted}/${tm.draft_n}`);
  } else if (pt && state.ttft) {
    parts.push(`pp ${num(pt / (state.ttft / 1000))} т/с`);
    if (state.gen && ct) parts.push(`tg ${num((ct - 1) / (state.gen / 1000))} т/с`);
    parts.push(`TTFT ${num(state.ttft / 1000, 2)} с`);
  }
  if (pt != null || ct != null) parts.push(`${pt ?? "?"}→${ct ?? "?"} ток.`);
  return parts.join(" · ");
}

// ---------- статистика и метрики ----------
async function stats() {
  if (state.session == null) return;
  let s;
  try { s = await api("/stats?session=" + state.session); } catch (e) { return setFoot(e.message, "warn"); }
  const pct = s.last_fill == null ? 0 : Math.round(s.last_fill * 100);
  $("fill").style.width = Math.min(100, pct) + "%";
  $("filltext").textContent = `${pct}% · ${s.turns || 0} ${t("stat.turns")}`;
  $("bar").title = `${t("tip.fill")}: ${pct}% из ${s.n_ctx || "?"} токенов, ${s.boundaries || 0} ${t("stat.bound")}`;
}

async function metrics() {
  try {
    const m = await api("/admin/api/metrics");
    const ram = m.ram && m.ram.total_gib ? `${m.ram.avail_gib}/${m.ram.total_gib} ГиБ (${100 - m.ram.load_pct}% св.)` : t("met.no");
    const gpu = (m.gpus || []).map(g => g.error ? "" : `${g.used_mib}/${g.total_mib} МиБ`).filter(Boolean).join(" ");
    $("metrics").textContent = `${t("met.ram")} ${ram} · ${t("met.vram")} ${gpu || t("met.no")}`;
  } catch (e) { $("metrics").textContent = e.message; }
}

// ---------- выбор списков ----------
async function loadModels() {
  const d = await api("/v1/models");
  const cur = $("model").value;
  $("model").replaceChildren();
  for (const m of d.data || []) {
    const o = document.createElement("option");
    o.value = m.id;
    o.textContent = `${m.id} [${m.owned_by}]`;
    $("model").append(o);
  }
  if (cur && [...$("model").options].some(o => o.value === cur)) $("model").value = cur;
}

async function loadSessions(keep) {
  const d = await api("/v1/sessions");
  const sel = $("session");
  sel.replaceChildren();
  const blank = document.createElement("option");
  blank.value = "";
  blank.textContent = "—";
  sel.append(blank);
  for (const s of d.data || []) {
    const o = document.createElement("option");
    o.value = String(s.id);
    o.textContent = `#${s.id} · ${s.messages} репл. · ${(s.title || "").slice(0, 40)}`;
    sel.append(o);
  }
  if (keep != null) sel.value = String(keep);
}

async function openSession(id) {
  if (!id) return;
  const d = await api("/v1/history?session=" + encodeURIComponent(id));
  // клиентский массив = только реплики диалога: строки gateway (сжатие, ошибки) в него не входят,
  // иначе resolve_session не узнает историю и заведёт новую сессию
  state.messages = (d.messages || []).filter(m => ["user", "assistant"].includes(m.role))
    .map(m => ({role: m.role, content: m.content}));
  state.session = Number(id);
  renderMessages(d.messages || []);
  await stats();
  setFoot(`${t("msg.loaded")}: #${id}`);
}

// ---------- профили ----------
async function loadProfiles() {
  const d = await api("/admin/api/models");
  const sel = $("profile");
  sel.replaceChildren();
  const groups = {strata: [], llama: []};
  for (const p of d.profiles || []) (p.engine === "llama" ? groups.llama : groups.strata).push(p);
  for (const [eng, label] of [["strata", "Страта (q36)"], ["llama", "llama.cpp"]]) {
    if (!groups[eng].length) continue;
    const g = document.createElement("optgroup");
    g.label = label;
    for (const p of groups[eng]) {
      const o = document.createElement("option");
      o.value = p.slug;
      const state = p.running ? (p.started_by_gateway ? " · запущен gateway" : " · работает") : "";
      o.textContent = `${profileLabel(p)}${state}`;
      o.title = p.slug;   // slug остаётся виден при наведении и в значении селекта
      g.append(o);
    }
    sel.append(g);
  }
  if (d.profiles && d.profiles.length) {
    if (!state.profileSlug) state.profileSlug = d.profiles[0].slug;
    sel.value = state.profileSlug;
  }
}

function showProfile(p) {
  state.profileSlug = p.slug;
  $("pro-args").value = (p.args || []).join("\n");
  $("pro-env").value = Object.entries(p.env || {}).map(([k, v]) => `${k}=${v}`).join("\n");
  $("pro-file").textContent = p.file || "—";
  $("pro-cmd").textContent = (p.cmd || []).join(" ") || (p.error || "—");
  $("pro-out").textContent = p.error ? `${t("log.error")}: ${p.error}` : `${p.engine} · :${p.port}`;
}

const parseEnv = txt => {
  const out = {};
  for (const line of txt.split("\n")) {
    const s = line.trim();
    if (!s || s.startsWith("#")) continue;
    const i = s.indexOf("=");
    if (i < 1) continue;
    out[s.slice(0, i).trim()] = s.slice(i + 1).trim();
  }
  return out;
};

async function proAction(kind) {
  const slug = $("profile").value;
  try {
    if (kind === "load") return showProfile(await api("/admin/api/profile?slug=" + encodeURIComponent(slug)));
    if (kind === "save") {
      const args = $("pro-args").value.split("\n").map(x => x.trim()).filter(Boolean);
      const saved = await put("/admin/api/profile", {slug, args, env: parseEnv($("pro-env").value)});
      showProfile(saved);
      $("pro-out").textContent = t("msg.saved");
      return await loadProfiles();
    }
    if (kind === "launch") {
      $("pro-out").textContent = `${slug}…`;
      const r = await post("/admin/api/launch", {slug});
      $("pro-out").textContent = `${t("msg.launched")} ${r.slug} :${r.port} ${r.boot_s} с`;
      await loadModels();
      return await loadProfiles();
    }
    if (kind === "stop") {
      const r = await post("/admin/api/stop", {});
      $("pro-out").textContent = r.stopped ? `${t("msg.stoppedp")} ${r.slug}` : t("msg.nothing");
      return await loadProfiles();
    }
  } catch (e) { $("pro-out").textContent = `${t("log.error")}: ${e.message}`; }
}

// ---------- экспорт ----------
function toMarkdown() {
  const head = state.session ? `Сессия #${state.session}\n\n` : "";
  return head + state.messages.map(m => `### ${m.role === "user" ? t("log.user") : t("log.assistant")}\n\n${m.content}`).join("\n\n");
}

function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], {type: "text/markdown;charset=utf-8"}));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ---------- тема и язык ----------
function applyTheme(next) {
  document.documentElement.dataset.theme = next;
  localStorage.setItem("gw.theme", next);
}
function localizeDynamic() {
  // applyI18n видит только атрибуты; подписи, созданные кодом (роли, кнопки копирования),
  // при смене языка иначе остаются на старом языке.
  for (const box of document.querySelectorAll("#log .msg")) {
    const role = [...box.classList].find(c => c !== "msg");
    const name = box.querySelector(".who b");
    if (name && role) name.textContent = t(ROLE[role] || role);
  }
  for (const s of document.querySelectorAll("#log .reasoning > summary")) s.textContent = t("log.reasoning");
  for (const b of document.querySelectorAll("#log .copy")) {
    if (!b.dataset.flash) b.textContent = t("log.copy");
  }
}

function applyLang(next) {
  setLang(next);
  $("lang").textContent = t("hdr.lang");
  applyI18n(document);
  localizeDynamic();
  if (!state.messages.length) setFoot(t("msg.empty"));
  localStorage.setItem("gw.lang", next);
}

// ---------- binding ----------
for (const id of ["temperature", "top_p", "max_tokens", "seed"]) {
  const el = $("p-" + id);
  el.dataset.param = id;
  el.addEventListener("input", markDirty);
}
$("p-reset").addEventListener("click", () => {
  for (const el of document.querySelectorAll("[data-param]")) el.value = "";
  $("p-custom").value = "";
  markDirty();
});
$("f").addEventListener("submit", async e => {
  e.preventDefault();
  if (state.busy) return;
  const text = $("text").value.trim();
  if (!text) return;
  $("text").value = "";
  try { customJson(); } catch (err) { return setFoot(`${t("msg.badjson")}: ${err.message}`, "warn"); }
  state.ttft = null; state.gen = null;
  await send(text);
});
$("stop").addEventListener("click", () => state.ctrl && state.ctrl.abort());
$("text").addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("f").requestSubmit(); }
  if (e.key === "Escape") state.ctrl && state.ctrl.abort();
});
$("new").addEventListener("click", async () => {
  state.session = null; state.messages = [];
  renderMessages([]);
  $("session").value = "";
  $("fill").style.width = "0"; $("filltext").textContent = "—";
  setFoot(t("msg.empty"));
});
$("session").addEventListener("change", e => openSession(e.target.value));
$("export").addEventListener("click", () => {
  const name = `gateway-${state.session || "new"}-${new Date().toISOString().slice(0, 10)}.md`;
  download(name, toMarkdown());
  setFoot(`${t("msg.exported")}: ${name}`);
});
$("compact").addEventListener("click", async () => {
  if (state.session == null) return setFoot(t("msg.empty"), "warn");
  try {
    const r = await post("/admin/api/compact", {session: state.session, model: $("model").value, mode: "deterministic"});
    setFoot(JSON.stringify(r));
    await stats();
  } catch (e) { setFoot(e.message, "warn"); }
});
$("theme").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
$("lang").addEventListener("click", () => applyLang(getLang() === "ru" ? "en" : "ru"));
for (const [id, kind] of [["pro-load", "load"], ["pro-save", "save"], ["pro-launch", "launch"], ["pro-stop", "stop"]])
  $(id).addEventListener("click", () => proAction(kind));
$("profile").addEventListener("change", e => { state.profileSlug = e.target.value; proAction("load"); });

applyTheme(localStorage.getItem("gw.theme") || "dark");
applyLang(localStorage.getItem("gw.lang") || "ru");
installTips();
markDirty();
setInterval(() => { if (!document.hidden) metrics(); }, 5000);
metrics();
for (const fn of [loadModels, loadSessions]) fn().catch(e => setFoot(e.message, "warn"));
// профиль грузим после списка: без select-а значение slug пустое, и gateway ответил бы 400
loadProfiles().then(() => proAction("load")).catch(e => setFoot(e.message, "warn"));
