"""Мерка якорей gateway для ui-compare.md.

Только чтение дерева. Печатает для каждого файла число строк и байт, затем по списку
регулярных выражений — номера строк с совпадениями и усечённый текст строки.
Всё выводятся ASCII-безопасно? нет: дерево русское, поэтому stdout переключается в utf-8.

Запуск: PYTHONIOENCODING=utf-8 python.exe verify_gateway_map.py [--raw]
"""

import os
import re
import sys

ROOT = r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness"
GW = os.path.join(ROOT, "gateway")

MAX_HITS_PER_PATTERN = 40
TEXT_WIDTH = 118


def scan(rel, patterns):
    path = os.path.join(ROOT, rel) if not rel.startswith("gateway") else os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        print(f"### {rel}: НЕТ ФАЙЛА")
        return
    with open(path, "rb") as fh:
        raw = fh.read()
    text = raw.decode("utf-8", "replace")
    lines = text.splitlines()
    print(f"### {rel} — {len(lines)} строк / {len(raw)} Б")
    for label, rx in patterns:
        cre = re.compile(rx)
        hits = [(i, s) for i, s in enumerate(lines, 1) if cre.search(s)]
        if not hits:
            print(f"  {label!r} rx={rx!r}: 0 совпадений")
            continue
        shown = hits[:MAX_HITS_PER_PATTERN]
        nums = ", ".join(str(i) for i, _ in shown)
        more = f" (+{len(hits) - len(shown)} ещё)" if len(hits) > len(shown) else ""
        print(f"  {label!r} rx={rx!r}: {len(hits)} совпадений → {nums}{more}")
        for i, s in shown[:6]:
            t = s.strip()
            if len(t) > TEXT_WIDTH:
                t = t[: TEXT_WIDTH - 1] + "…"
            print(f"      {i}: {t}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    scan(
        os.path.join("gateway", "server.py"),
        [
            ("def", r"^\s*def \w+"),
            ("классы", r"^class \w+"),
            ("маршруты GET", r"path ==|startswith\(|self\.path"),
            ("404", r"404"),
            ("mime/статика", r"mimetypes|content-type|Content-Type|is_relative_to"),
            ("SSE", r"event-stream|Transfer-Encoding|Cache-Control|\[DONE\]|0\\r\\n"),
            ("первый кадр", r"gateway_session|gateway_backend|gateway_stopped"),
            ("payload", r"payload|dict\(body\)"),
            ("запись", r"record_answer|record_usage|after_turn|all_messages"),
            ("timings", r"timings"),
            ("stats", r"last_fill|def stats|/stats"),
            ("bind", r"127\.0\.0\.1|HTTPServer|serve_forever|--port|--config"),
            ("admin api", r"/admin/api/\w+"),
            ("ретрансляция", r"iter\(|for chunk|read\(|yield"),
        ],
    )

    scan(
        os.path.join("gateway", "store.py"),
        [
            ("таблицы", r"CREATE TABLE|CREATE VIRTUAL TABLE|USING fts5|CREATE TRIGGER"),
            ("timings", r"timings"),
            ("def", r"^\s*def \w+"),
            ("fts поиск", r"MATCH|part_fts"),
        ],
    )

    scan(
        os.path.join("gateway", "launcher.py"),
        [
            ("def", r"^\s*def \w+"),
            ("стоп", r"taskkill|Popen|terminate|kill"),
            ("порт", r"port|RuntimeError"),
            ("профиль", r"slug|profiles|detail|save|env|args"),
        ],
    )

    scan(
        os.path.join("gateway", os.path.join("web", "index.html")),
        [
            ("шапка", r"<!doctype|<html|<head|color-scheme|data-theme|viewport|lang="),
            ("тага script/style", r"<script|<style|link rel"),
            ("поля", r"<select|<input|<textarea|temperature|top_p|top_k|min_p|repeat_penalty|max_tokens|seed|n_ctx"),
            ("кнопки", r"<button"),
            ("id", r'id="[a-zA-Z-]+"'),
            ("media", r"@media"),
        ],
    )

    for f in ("app.js", "md.js", "i18n.js", "style.css"):
        scan(os.path.join("gateway", os.path.join("web", f)),
             [("функции", r"^(async )?function \w+|^\s*\w+: \("),
              ("render", r"render|innerHTML|textContent|replaceChildren|escape"),
              ("сеть", r"fetch\(|getReader|AbortController|EventSource|data:|DONE"),
              ("метрики", r"tok|ttft|TTFT|timings|vram|ram|VRAM|last_fill|performance"),
              ("история", r"sessions|history|localStorage|indexedDB|IDB"),
              ("параметры", r"temperature|top_p|top_k|min_p|repeat_penalty|max_tokens|seed|touch"),
              ("тема/язык", r"theme|lang|data-i18n|i18n"),
              ("экспорт", r"Blob|download|markdown"),
              ("media", r"@media"),
              ] if f != "style.css" else [("media", r"@media"), ("тема", r"data-theme|color-scheme"),
                                          ("префикс", r"^\s*--"), ("правила", r"^\S.*\{")])

    scan(os.path.join("gateway", os.path.join("web", "admin.html")),
         [("шапка", r"<!doctype|<html|lang=|viewport|color-scheme"),
          ("script", r"<script|</script"),
          ("дом", r"innerHTML|textContent|createElement"),
          ("маршруты", r"/admin/api/\w+|/stats|/health|/v1/\w+"),
          ("фичи", r"profile|launch|stop|checkpoint|rollback|compact|metrics"),
          ("id", r'id="[a-zA-Z-]+"'),
          ("i18n", r"data-i18n"),
          ("media", r"@media")])

    for t in ("test_gateway.py", "test_server_e2e.py", "test_launcher.py"):
        scan(os.path.join("gateway", os.path.join("tests", t)),
             [("тесты", r"^\s*def test_\w+"),
              ("маршруты в тестах", r"/v1/\w+|/admin/api/\w+|/stats|/health|/compact|/web/")])

    scan("README.md", [("число тестов", r"[0-9]+ \S*тест|тест"),
                       ("команда", r"unittest|discover")])

    scan(os.path.join("gateway", "config.json"),
         [("ключи", r'"(backends|profiles|default_backend|db|memory_dir|port|slug|engine|model|args|env)"')])


if __name__ == "__main__":
    main()
