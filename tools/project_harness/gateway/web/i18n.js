// Переводы фронтенда gateway: словарь + applied-к ключам, без внешних библиотек.
// Разметка помечается data-i18n / data-i18n-title; динамические строки берутся из t() в app.js.

const DICT = {
  ru: {
    "app.title": "gateway · чат",
    "hdr.model": "модель", "hdr.session": "сессия", "hdr.new": "новый чат", "hdr.export": "экспорт md",
    "hdr.compact": "сжать", "hdr.admin": "админ", "hdr.theme": "тема", "hdr.lang": "en",
    "tab.params": "Параметры запроса", "tab.profile": "Профиль запуска", "tab.metrics": "Стенд",
    "par.temperature": "temperature", "par.top_p": "top_p", "par.max_tokens": "макс. токенов",
    "par.seed": "seed", "par.stream": "стрим",
    "par.custom": "Custom JSON (дописывается в запрос)", "par.reset": "сбросить изменения",
    "par.hint": "в запрос уходят только тронутые поля — остальное решает профиль",
    "pro.profile": "профиль", "pro.load": "загрузить", "pro.save": "сохранить", "pro.launch": "запустить",
    "pro.stop": "остановить", "pro.args": "аргументы (по одному на строку)", "pro.env": "env (KEY=VALUE)",
    "pro.cmd": "фактическая команда", "pro.file": "файл конфига",
    "met.ram": "RAM", "met.vram": "VRAM", "met.no": "нет данных",
    "log.user": "вы", "log.assistant": "модель", "log.system": "система", "log.tool": "gateway",
    "log.reasoning": "размышление", "log.copy": "копировать", "log.copied": "скопировано",
    "log.copyfail": "не удалось",
    "log.thinking": "генерирую", "log.stopped": "остановлено", "log.error": "ошибка",
    "stat.fill": "заполнение", "stat.turns": "реплик", "stat.bound": "границ",
    "tip.fill": "заполнение окна после последнего ответа",
    "msg.empty": "сессия пуста", "msg.loaded": "загружено из сервера", "msg.saved": "профиль сохранён",
    "msg.launched": "запущен", "msg.stoppedp": "остановлен", "msg.nothing": "нечего останавливать",
    "msg.badjson": "Custom JSON не разобран", "msg.exported": "экспортировано",
    "foot.keys": "Enter — отправить, Ctrl+Enter тоже, Esc — остановить генерацию",
  },
  en: {
    "app.title": "gateway · chat",
    "hdr.model": "model", "hdr.session": "session", "hdr.new": "new chat", "hdr.export": "export md",
    "hdr.compact": "compact", "hdr.admin": "admin", "hdr.theme": "theme", "hdr.lang": "ru",
    "tab.params": "Request parameters", "tab.profile": "Launch profile", "tab.metrics": "Rig",
    "par.temperature": "temperature", "par.top_p": "top_p", "par.max_tokens": "max tokens",
    "par.seed": "seed", "par.stream": "stream",
    "par.custom": "Custom JSON (merged into the request)", "par.reset": "reset changes",
    "par.hint": "only touched fields go into the request — the profile decides the rest",
    "pro.profile": "profile", "pro.load": "load", "pro.save": "save", "pro.launch": "launch",
    "pro.stop": "stop", "pro.args": "arguments (one per line)", "pro.env": "env (KEY=VALUE)",
    "pro.cmd": "actual command line", "pro.file": "config file",
    "met.ram": "RAM", "met.vram": "VRAM", "met.no": "no data",
    "log.user": "you", "log.assistant": "model", "log.system": "system", "log.tool": "gateway",
    "log.reasoning": "reasoning", "log.copy": "copy", "log.copied": "copied",
    "log.copyfail": "failed",
    "log.thinking": "generating", "log.stopped": "stopped", "log.error": "error",
    "stat.fill": "fill", "stat.turns": "turns", "stat.bound": "boundaries",
    "tip.fill": "context fill after the last answer",
    "msg.empty": "session is empty", "msg.loaded": "loaded from server", "msg.saved": "profile saved",
    "msg.launched": "launched", "msg.stoppedp": "stopped", "msg.nothing": "nothing to stop",
    "msg.badjson": "Custom JSON failed to parse", "msg.exported": "exported",
    "foot.keys": "Enter sends, Ctrl+Enter too, Esc stops generation",
  },
};

let lang = localStorage.getItem("gw.lang") || "ru";

export const getLang = () => lang;

export function setLang(next) {
  lang = next === "en" ? "en" : "ru";
  localStorage.setItem("gw.lang", lang);
  document.documentElement.lang = lang;
}

export const t = key => DICT[lang][key] || DICT.ru[key] || key;

export function applyI18n(root = document) {
  for (const el of root.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll("[data-i18n-title]")) el.title = t(el.dataset.i18nTitle);
  for (const el of root.querySelectorAll("[data-i18n-ph]")) el.placeholder = t(el.dataset.i18nPh);
}
