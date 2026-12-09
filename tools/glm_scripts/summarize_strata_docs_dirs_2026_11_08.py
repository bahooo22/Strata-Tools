"""Структура docs/ в апстриме Niko1221/Strata main - куда класть документ FA.

    python summarize_strata_docs_dirs_2026_11_08.py

Зачем. PR #5467 добавляет docs/research/fa-attention.md и .ru.md. Мера strata-bilingual-docs
показала, что пар .ru.md/.en.md в main нет ни у одного файла, но это ещё не ответ про каталог:
в main 152 файла под docs/ и только 80 на верхнем уровне, значит подкаталоги есть. Прежде чем
требовать перенос документа, надо знать фактические имена подкаталогов и стиль имён файлов в них.

Источник - уже скачанный git/trees main (E:\\tmp\\tree-main.json), сеть не трогаем; если файла нет
или он обрезан, скрипт это печатает и выходит с rc=2, а не выдаёт ложный ноль.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import subprocess

TMP = pathlib.Path(r"E:\tmp")
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
OUT = SESS / "strata-docs-dirs-2026-11-08.md"
SRC = TMP / "tree-main.json"


def main() -> int:
    if not SRC.exists():
        print(f"нет исходника {SRC} - мерку снять нечем", file=__import__("sys").stderr)
        return 2
    data = json.loads(SRC.read_text(encoding="utf-8", errors="replace"))
    if data.get("truncated"):
        print("дерево обрезано: вывод будет неполным", file=__import__("sys").stderr)
        return 2
    paths = [t["path"] for t in data.get("tree", []) if t.get("type") == "blob"]
    docs = [p for p in paths if p.startswith("docs/")]
    md = [p for p in docs if p.endswith(".md")]
    top = [p for p in docs if p.count("/") == 1]
    top_md = [p for p in md if p.count("/") == 1]

    dirs: dict[str, int] = {}
    for p in docs:
        if p.count("/") > 1:
            seg = p.split("/")[1]
            dirs[seg] = dirs.get(seg, 0) + 1

    def style(name: str) -> str:
        base = name.rsplit("/", 1)[-1]
        stem = base[:-3] if base.endswith(".md") else base
        if stem.upper() == stem:
            return "UPPER_SNAKE"
        if stem.lower() == stem and re.fullmatch(r"[a-z0-9._-]+", stem):
            return "lowercase"
        return "иное"

    styles: dict[str, int] = {}
    for p in md:
        k = style(p)
        styles[k] = styles.get(k, 0) + 1

    lines = [f"# Каталоги и стиль имён в docs/ апстрима Strata (исходник {dt.datetime.now():%Y-%m-%d %H:%M}, снимок файла {dt.datetime.fromtimestamp(SRC.stat().st_mtime):%Y-%m-%d %H:%M})", ""]
    lines.append(f"- blob-ов в дереве: {len(paths)}, под docs/: {len(docs)}, из них .md: {len(md)}")
    lines.append(f"- на верхнем уровне docs/: {len(top)} файлов, из них .md: {len(top_md)}")
    lines.append(f"- стиль имён всех .md под docs/: " + ", ".join(f"{k} {v}" for k, v in sorted(styles.items())))
    lines.append("")
    lines.append("## Подкаталоги docs/ в main")
    for seg, n in sorted(dirs.items(), key=lambda kv: (-kv[1], kv[0])):
        seg_md = [p for p in md if p.startswith(f"docs/{seg}/")]
        seg_styles = {}
        for p in seg_md:
            k = style(p)
            seg_styles[k] = seg_styles.get(k, 0) + 1
        sample = seg_md[:4]
        lines.append(f"- `docs/{seg}/`: файлов {n}, .md {len(seg_md)}, стили {seg_styles}, примеры: {sample}")
    lines.append("")
    lines.append("## Файлы с UPPER_SNAKE вне верхнего уровня")
    upper_nested = [p for p in md if p.count("/") > 1 and style(p) == "UPPER_SNAKE"]
    lines.append(f"- число: {len(upper_nested)}; первые 10: {upper_nested[:10]}")
    lines.append("")
    lines.append("## Наш PR")
    for p in ("docs/research/fa-attention.md", "docs/research/fa-attention.ru.md", "docs/Q36_FA.md"):
        lines.append(f"- `{p}` в main: {'есть' if p in paths else 'нет (добавляет наш PR)'}")
    lines.append("")
    lines.append("## Есть ли в main каталог-двойник по стилю и прецедент пары переводов")
    twins = [p for p in md if p.endswith((".ru.md", ".en.md"))]
    lines.append(f"- .ru.md/.en.md в main: {len(twins)}")
    snake_upper = [p for p in md if style(p) == "UPPER_SNAKE"]
    lines.append(f"- всех .md с именем в UPPER_SNAKE: {len(snake_upper)} из {len(md)}")
    lines.append("")
    lines.append("## Реальное имя ветки (документ пишет Branch `fa-mma`)")
    for ref in ("fa-mma", "pr-fa-mma"):
        rc = subprocess.run(["curl", "-fsS", "--max-time", "60", "-H", "User-Agent: strata-pr-review",
                             "-o", os.devnull, f"https://raw.githubusercontent.com/bahooo22/Strata/{ref}/README.md"],
                            capture_output=True, text=True).returncode
        lines.append(f"- ref `{ref}`: curl rc={rc} ({'отдаёт файл' if rc == 0 else 'нет такого ref'})")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote", str(OUT))
    print("top_md", len(top_md), "nested", len(docs) - len(top), "md_total", len(md),
          "UPPER", len(snake_upper), "twins", len(twins))
    print("refs fa-mma/pr-fa-mma rc:", [l for l in lines if "curl rc=" in l])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
