"""Дозамер пробелов плана #80 после статического аудита (только чтение + in-memory probe).

Покрывает шесть вопросов, на которые план80-audit.txt ответа не дал:
1. controlled probe гейта --check: испортить реестр не копией файла (build_manifest берёт
   DOCS по фиксированному пути), а вызовом validate_tags() на испорченном словаре;
2. откуда 1078 документов с тегами при 1013 строках реестра (точный путь / base / variant / мимо);
3. tag-sphere.js: prefers-reduced-motion, fetch/XHR/import, aria/tabIndex/role;
4. веса источников в tag_migrate.py: есть ли числовая схема «заголовок > описание > заголовки > путь > текст»;
5. --suggest: печатает кандидатов или пишет реестр;
6. три ключа словаря без статей и причины exempt у .md-файлов.

Вызов: python -X utf8 docs_plan80_gaps_2026-12-01.py
Лог: glm/2026-12-01_session/docs-tags-taxonomy/plan80-gaps.txt
"""
import importlib.util
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

DOCS = r"C:/Projects/Strata-3060Ti/docs"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "2026-12-01_session", "docs-tags-taxonomy", "plan80-gaps.txt")
lines = []


def say(*a):
    line = " ".join(str(x) for x in a)
    lines.append(line)
    print(line, flush=True)


def read(rel):
    with open(os.path.join(DOCS, rel), encoding="utf-8") as f:
        return f.read()


def load_module(name, rel):
    if DOCS not in sys.path:
        sys.path.insert(0, DOCS)
    spec = importlib.util.spec_from_file_location(name, os.path.join(DOCS, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def array_at(text, marker):
    """Массив window.NAME = [...]; скобочный скан с учётом строк и экранирования."""
    i = text.find(marker)
    if i < 0:
        return None
    j = text.find("[", i)
    depth = 0
    in_s = None
    k = j
    while k < len(text):
        c = text[k]
        if in_s:
            if c == "\\":
                k += 2
                continue
            if c == in_s:
                in_s = None
        elif c in "\"'`":
            in_s = c
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return json.loads(text[j:k + 1])
        k += 1
    return None


def main():
    say("## 1. controlled probe гейта --check (in-memory)")
    bm = load_module("bm_probe", "build_manifest.py")
    cat = json.loads(read("tag-catalog.json"))["tags"]
    reg = json.loads(read("article-tags.json"))
    docs = array_at(read("data.js"), "window.STRATA_DOCS = ")
    doc_paths = [d["path"] for d in docs]
    base_errs = bm.validate_tags(reg, cat, set(doc_paths))
    say("чистый реестр -> ошибок validate_tags:", len(base_errs), base_errs[:3])
    cases = ["неизвестный ключ", "пустой список", "семь тегов", "путь и в tags и в exempt",
             "пустая причина exempt", "пустой label словаря", "документ вне реестра"]
    for name in cases:
        r = json.loads(json.dumps(reg))
        c = json.loads(json.dumps(cat))
        if name == "неизвестный ключ":
            k = sorted(r["tags"])[0]
            r["tags"][k] = ["topic:no-such-key-probe"]
        elif name == "пустой список":
            r["tags"][sorted(r["tags"])[0]] = []
        elif name == "семь тегов":
            r["tags"][sorted(r["tags"])[0]] = ["topic:q35"] * 7
        elif name == "путь и в tags и в exempt":
            r["exempt"][sorted(r["tags"])[0]] = "двойной"
        elif name == "пустая причина exempt":
            r["exempt"]["probe/technical.md"] = ""
        elif name == "пустой label словаря":
            c[sorted(c)[0]]["label"] = ""
        elif name == "документ вне реестра":
            doc_paths_probe = sorted(set(doc_paths))
            dp = set(doc_paths_probe) | {"probe/not-in-registry.md"}
            errs = bm.validate_tags(r, c, dp)
            say(f"  {name}: rc-ожидаемо=падение | ошибок={len(errs)} | первая={errs[:1]}")
            continue
        errs = bm.validate_tags(r, c, set(doc_paths))
        say(f"  {name}: ошибок={len(errs)} | первая={errs[:1]}")

    say("## 2. 1078 против 1013: как реестр накрывает документы")
    tally = {"exact": 0, "base": 0, "variant": 0, "miss": 0, "empty": 0}
    with_tags = 0
    for d in docs:
        p = d["path"]
        tl = d.get("tags") or []
        if tl:
            with_tags += 1
        t = bm.tags_for_path(reg, p)
        if p in reg["tags"]:
            tally["exact"] += 1
        elif os.path.basename(p) in reg["tags"]:
            tally["base"] += 1
        elif t:
            tally["variant"] += 1
        elif p in reg.get("exempt", {}):
            tally["empty"] += 1
        else:
            tally["miss"] += 1
    say("документов", len(docs), "| с непустым tags в data.js", with_tags, "| строк реестра", len(reg["tags"]),
        "| exact", tally["exact"], "base", tally["base"], "variant", tally["variant"],
        "exempt", tally["empty"], "мимо", tally["miss"])
    seen = {}
    for d in docs:
        for t in (d.get("tags") or []):
            seen[t] = seen.get(t, 0) + 1
    say("уникальных тегов в data.js", len(seen), "| топ", sorted(seen.items(), key=lambda x: -x[1])[:5])

    say("## 3. tag-sphere.js")
    ts = read("tag-sphere.js")
    for pat in ("prefers-reduced-motion", "matchMedia", "fetch(", "XMLHttpRequest", "import(",
                "aria-label", "tabIndex", "role", "requestAnimationFrame"):
        say("  tag-sphere.js", pat, "=", len(re.findall(re.escape(pat), ts)))
    say("  строк", ts.count("\n"))
    ay = read("app.js")
    for pat in ("prefers-reduced-motion", "matchMedia", "keydown", "Enter", "focus(",
                "aria-label", "tabIndex", "setAttribute('role'", "sphere-tag"):
        say("  app.js", pat, "=", len(re.findall(re.escape(pat), ay)))

    say("## 4. веса источников в tag_migrate.py")
    tm = read("tag_migrate.py")
    say("  пары число-вес", re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*[:=]\s*(\d{1,3})\b", tm)[:12])
    say("  маркеры весов", sorted({m for m in re.findall(r"\b(?:WEIGHT|weight|score)\w*", tm)})[:10])
    for pat in ("title", "summary", "headings", "path", "body"):
        hits = re.findall(rf"[^\n]*\b{pat}\b[^\n]*(?:\*|score|weight|\+)[^\n]*", tm)
        say(f"  источник {pat}: строк со скорингом {len(hits)}", hits[:1])

    say("## 5. --suggest: печать или запись")
    m = re.search(r"--suggest\b", tm)
    say("  упоминание --suggest:", bool(m))
    for ln in [l for l in tm.splitlines() if "suggest" in l][:12]:
        say("   ", ln.strip()[:150])

    say("## 6. ключи без статей и exempt .md")
    used = set(seen)
    unused = sorted(set(cat) - used)
    say("  ключей словаря", len(cat), "| использовано", len(used), "| без статей", len(unused), unused)
    md_exempt = {p: r for p, r in reg.get("exempt", {}).items() if p.endswith(".md")}
    say("  exempt .md записей", len(md_exempt))
    for p, r in list(md_exempt.items())[:8]:
        say("   ", p, "->", (r or "")[:90])

    with open(os.path.abspath(OUT), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    say("записано:", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
