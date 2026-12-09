# -*- coding: utf-8 -*-
# Инвентарь CJK и смешанных слов по дереву docs/ (08.11).
# Живые иероглифы и латинская буква внутри кириллического слова ловятся раздельно:
# у них разные причины (чужая вставка в архиве против собственной опечатки).
import os
import re

DOCS = r"C:/Projects/Strata-3060Ti/docs"
CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff00-\uffef]")
MIXED = re.compile(r'[а-яА-Я][a-zA-Z]{1,4}(?=[\s.,;:!)»"\'\-]|$)|[a-zA-Z]{1,4}[а-яА-Я]')
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__"}
EXTS = (".md", ".js", ".py", ".json", ".html", ".txt", ".bat", ".ps1")


def main():
    n_cjk_lines, cjk_files, mixed_hits = 0, {}, []
    for root, dirs, files in os.walk(DOCS):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for fn in sorted(files):
            if not fn.endswith(EXTS):
                continue
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, DOCS).replace("\\", "/")
            try:
                text = open(path, encoding="utf-8", errors="strict").read()
            except Exception as exc:
                print("НЕ ЧИТАЕТСЯ %s: %s" % (rel, exc))
                continue
            for num, line in enumerate(text.splitlines(), 1):
                if CJK.search(line):
                    n_cjk_lines += 1
                    cjk_files[rel] = cjk_files.get(rel, 0) + 1
                    print("CJK    %s:%d  %s" % (rel, num, line.strip()[:120]))
                for m in MIXED.finditer(line):
                    word = m.group(0)
                    if re.search(r"[а-я][a-zA-Z]", word) or re.search(r"[a-zA-Z][а-я]", word):
                        mixed_hits.append((rel, num, word, line.strip()[:90]))
    print()
    print("строк с CJK: %d в файлах: %d" % (n_cjk_lines, len(cjk_files)))
    for rel, cnt in sorted(cjk_files.items()):
        print("  файл %s — строк с CJK %d" % (rel, cnt))
    print("кандидатов смешанных слов: %d" % len(mixed_hits))
    seen = set()
    for rel, num, word, snippet in mixed_hits:
        if (rel, word) in seen:
            continue
        seen.add((rel, word))
        print("  смешанное: %s:%d «%s» | %s" % (rel, num, word, snippet))
    return 0 if n_cjk_lines == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
