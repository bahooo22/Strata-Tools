# -*- coding: utf-8 -*-
"""Демо «до/после» для транша 1 переименований (форма карточки В5, раунд r50).

Зачем: витрина собрана на форме В5 (превью тела), а имена карточек транша 1 стали контекстными.
Страница отвечает на один вопрос хозяина - «как выглядят карточки с новыми названиями в той же
форме», и показывает прежнее имя-реплику рядом, чтобы было видно, от чего ушли.

Источник истины - носители, а не память: пары `old -> new` берутся из коммита транша
(`git diff-tree -M -z`), поля карточки - из `data.js`.

Вызов: python -X utf8 card_before_after_r50.py [КОММИТ] [КОЛИЧЕСТВО] [ФАЙЛ_ВЫВОДА]
"""
import html
import json
import subprocess
import sys

DOCS = r"C:/Projects/Strata-3060Ti/docs"
COMMIT = sys.argv[1] if len(sys.argv) > 1 else "35eafd5"
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 12
OUT = sys.argv[3] if len(sys.argv) > 3 else r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/plan94-r50/card-before-after-r50.html"


def rename_pairs(commit):
    """Пары (старый путь, новый путь) из коммита: `-z` даёт NUL-разделители без экранирования."""
    raw = subprocess.run(["git", "-c", "core.quotepath=false", "diff-tree", "-M", "--no-commit-id",
                          "--name-status", "-r", "-z", commit], cwd=DOCS, capture_output=True,
                         check=True).stdout.decode("utf-8")
    fields = raw.split("\0")
    pairs, i = [], 0
    while i < len(fields):
        kind = fields[i]
        if kind.startswith("R"):
            if i + 2 < len(fields) and fields[i + 1] and fields[i + 2]:
                pairs.append((fields[i + 1], fields[i + 2]))
            i += 3
            continue
        i += 2 if kind[:1] in "ACDMT" else 1
    return pairs


def data_rows():
    raw = open(DOCS + r"\data.js", encoding="utf-8").read()
    docs, _ = json.JSONDecoder().raw_decode(raw[raw.index("[", raw.index("STRATA_DOCS")):])
    return {d["path"]: d for d in docs}


CSS = """
:root { --line:#d8d2c8; --ink:#221f1a; --muted:#6b6459; --accent:#7a5c2e; --bg:#f6f3ee; }
* { box-sizing: border-box; }
body { margin:0; padding:28px 20px 60px; background:var(--bg); color:var(--ink);
  font:15px/1.55 "Segoe UI",system-ui,sans-serif; }
h1 { font-size:22px; margin:0 0 6px; }
p.lead { color:var(--muted); margin:0 0 22px; max-width:880px; }
.grid { display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(340px,1fr)); max-width:1180px; }
.card { background:#fff; border:1px solid var(--line); border-radius:10px; padding:16px 18px; }
.sec { font-size:12px; letter-spacing:.04em; text-transform:uppercase; color:var(--accent); }
.title { font-size:17px; font-weight:600; margin:4px 0 8px; }
.meta { font-size:12px; color:var(--muted); margin-bottom:10px; }
.preview { margin:0 0 12px; padding:10px 12px; background:#fbfaf7; border-left:3px solid var(--line);
  font-size:13.5px; white-space:pre-wrap; }
.tags { display:flex; flex-wrap:wrap; gap:6px; margin:0 0 10px; padding:0; list-style:none; }
.tags li { font-size:11.5px; padding:2px 8px; border:1px solid var(--line); border-radius:999px;
  background:#f2efe9; }
.before { font-size:12px; color:var(--muted); border-top:1px dashed var(--line); padding-top:8px; }
.before code { color:#8a3b2f; word-break:break-all; }
.note { margin-top:26px; font-size:13px; color:var(--muted); max-width:880px; }
"""


def card(new_path, old_path, d):
    tags = "".join("<li>%s</li>" % html.escape(t) for t in (d.get("tags") or [])[:6])
    preview = d.get("preview") or (d.get("content") or "")[:360]
    return """<article class="card">
  <div class="sec">%s</div>
  <h2 class="title">%s</h2>
  <div class="meta">%s · %s · строк %s · %s Б</div>
  <p class="preview">%s</p>
  <ul class="tags">%s</ul>
  <div class="before">было: <code>%s</code></div>
</article>""" % (html.escape(d.get("section") or ""), html.escape(d.get("title") or new_path),
                 html.escape(d.get("date") or ""), html.escape(d.get("kind") or ""),
                 d.get("lines", "?"), d.get("bytes", "?"), html.escape(preview.strip()), tags,
                 html.escape(old_path.split("/")[-1]))


def main():
    pairs = rename_pairs(COMMIT)
    rows = data_rows()
    picked, missed = [], 0
    seen = set()
    for old, new in pairs:
        base = new[:-3] if new.endswith(".md") else new
        if base in seen:
            continue
        d = rows.get(new)
        if not d:
            missed += 1
            continue
        seen.add(base)
        picked.append((new, old, d))
        if len(picked) >= LIMIT:
            break
    body = "\n".join(card(n, o, d) for n, o, d in picked)
    doc = """<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<title>Карточки после транша 1 - форма В5</title>
<style>%s</style></head><body>
<h1>Карточки после транша 1 переименований (%d из %d пар)</h1>
<p class="lead">Форма В5: заголовок, мета, превью тела (до 6 строк / 360 знаков), не более шести
тегов, и отдельной строкой - прежнее имя-реплика, от которого ушли. Данные взяты из <code>data.js</code>
канона docs, пары переименований - из коммита <code>%s</code>.</p>
<div class="grid">
%s
</div>
<p class="note">Открыто на <code>file:///</code>: локальные HTTP-серверы для витрины запрещены.
%s</p>
</body></html>""" % (CSS, len(picked), len(pairs), COMMIT[:7], body,
                     "Пар вне канона (не переснято): %d." % missed if missed else "Все показанные пары есть в каноне.")
    open(OUT, "w", encoding="utf-8", newline="\n").write(doc)
    print("пар в коммите %d | показано %d | вне канона %d" % (len(pairs), len(picked), missed))
    print("записано", OUT, len(doc), "байт")


if __name__ == "__main__":
    main()
