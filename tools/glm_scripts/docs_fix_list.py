#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Список правок битых относительных ссылок в docs/archive/**/*.md + перечень чужих документов.

Только чтение: ничего не пишет и не меняет в scanned дереве, результат — JSON в stdout/файл.
Для каждой ссылки, не находящейся на диске, подбирает живую цель по имени файла и печатает
готовую замену (относительный путь от файла-источника). Цель проверяется os.path.isfile.
"""

import argparse
import collections
import json
import os
import re
import sys

LINK = re.compile(r"(?<!!)\[(?P<text>[^\]\n]{0,400}?)\]\((?P<url>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
FOREIGN = [
    ("Tezam.Parser", re.compile(r"tezam", re.I)),
    ("aidemy", re.compile(r"aidemy", re.I)),
    ("Qoder i18n", re.compile(r"i18n|перевод интерфейс|локализ", re.I)),
    ("scan_internet", re.compile(r"scan_internet", re.I)),
    ("Microservice-Template", re.compile(r"microservice", re.I)),
    ("cloudflare/Workers", re.compile(r"cloudflare|wrangler", re.I)),
    ("Hugging Face", re.compile(r"huggingface|hf-cli", re.I)),
]
OWN = re.compile(r"strata|q36|qwen3|3060\s?ti|llama|ggml|engine|mtp|gdn|super-chunk", re.I)


def md_files(root):
    out = []
    for dirpath, dirnames, names in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git")]
        for n in names:
            if n.lower().endswith(".md"):
                out.append(os.path.join(dirpath, n))
    return sorted(out)


def read(path):
    for enc in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            with open(path, encoding=enc) as fh:
                return fh.read()
        except UnicodeDecodeError:
            continue
        except OSError:
            return ""
    return ""


def rel(p):
    return p.replace(os.sep, "/")


def all_md(root, repo):
    """md вне docs/archive и вне artifacts/ (дубли) — «живая» часть репозитория."""
    out = []
    for f in md_files(repo):
        r = rel(os.path.relpath(f, repo))
        if r.startswith("docs/archive/") or r.startswith("artifacts/"):
            continue
        out.append(f)
    return out


def candidates(root, repo, name):
    """Живые файлы репозитория с именем `name` (без копий в docs/archive и artifacts/)."""
    return sorted(f for f in all_md(root, repo) if os.path.basename(f).lower() == name.lower())


def fix_links(root, repo):
    rows = []
    for path in md_files(os.path.join(root, "archive")):
        text = read(path)
        for num, line in enumerate(text.splitlines(), 1):
            for m in LINK.finditer(line):
                url = m.group("url")
                if "\u2026" in url or url.lower().startswith(("http://", "https://", "file://", "mailto:", "#")):
                    continue
                frag = url.split("#", 1)[0]
                if not frag:
                    continue
                if not (frag.startswith((".", "/", "?")) or "/" in frag or frag.lower().endswith((".md", ".html", ".png", ".jpg", ".json", ".csv", ".txt"))):
                    continue
                base = os.path.dirname(path) if not frag.startswith("/") else root
                target = os.path.normpath(os.path.join(base, frag.lstrip("/") or frag))
                if os.path.exists(target):
                    continue
                name = os.path.basename(frag)
                live = candidates(root, repo, name)
                # приоритет: файл в том же каталоге archive (соседняя копия) -> живая цель репозитория
                neighbours = [f for f in md_files(os.path.dirname(path)) if os.path.basename(f).lower() == name.lower()]
                if neighbours:
                    repl = rel(os.path.relpath(neighbours[0], os.path.dirname(path)))
                    status, pool = "archive-neighbour", neighbours
                elif len(live) == 1:
                    repl = rel(os.path.relpath(live[0], os.path.dirname(path)))
                    status, pool = "repo-unique", live
                elif live:
                    repl = rel(os.path.relpath(live[0], os.path.dirname(path)))
                    status, pool = "repo-ambiguous", live
                else:
                    repl, status, pool = "", "no-target", []
                rows.append({
                    "file": rel(os.path.relpath(path, root)),
                    "line": num,
                    "link": url,
                    "resolved_was": rel(target),
                    "exists_now": False,
                    "suggestion": repl,
                    "status": status,
                    "verified": bool(repl) and os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(path), repl))),
                    "alternatives": [rel(os.path.relpath(f, repo)) for f in pool],
                })
    return rows


def foreign_docs(root):
    """Тот же критерий, что в docs_security_audit.py (score >= 3 и score > own), плюс строгие ярусы.

    tier-A — чужой проект в первой строке и своя тема почти не звучит: удаление очевидно.
    tier-B — чужая тема преобладает по тексту, но заголовок нейтрален: решать поштучно.
    tier-C — упоминания вскользь (свое больше): не удалять.
    """
    rows = []
    for path in md_files(os.path.join(root, "archive")):
        text = read(path)
        if not text:
            continue
        own = len(OWN.findall(text))
        marks = {label: len(rx.findall(text)) for label, rx in FOREIGN}
        marks = {k: v for k, v in marks.items() if v}
        if not marks:
            continue
        score = sum(marks.values())
        top = max(marks.items(), key=lambda kv: kv[1])[0]
        first = text.splitlines()[0][:120]
        in_title = any(rx.search(first) for _label, rx in FOREIGN)
        main = score >= 3 and score > own
        if not main:
            tier = "C"
        elif in_title and own <= 5:
            tier = "A"
        else:
            tier = "B"
        rows.append({
            "file": rel(os.path.relpath(path, root)),
            "tier": tier,
            "main_topic": main,
            "marker_in_first_line": in_title,
            "own_hits": own,
            "foreign_total": score,
            "top": top,
            "foreign": marks,
            "title": first,
            "bytes": os.path.getsize(path),
        })
    return rows


def selftest():
    import tempfile

    root = tempfile.mkdtemp(prefix="fixlist-")
    a = os.path.join(root, "archive", "2026-01-01_session")
    os.makedirs(os.path.join(root, "harness", "docs"))
    os.makedirs(os.path.join(root, "artifacts"))
    os.makedirs(a)
    with open(os.path.join(root, "harness", "docs", "measurements.md"), "w", encoding="utf-8") as fh:
        fh.write("# measurements\n")
    with open(os.path.join(root, "artifacts", "measurements.md"), "w", encoding="utf-8") as fh:
        fh.write("# duplicate copy, must be ignored\n")
    with open(os.path.join(a, "measurements.md"), "w", encoding="utf-8") as fh:
        fh.write("# соседняя копия\n")
    with open(os.path.join(a, "readme.md"), "w", encoding="utf-8") as fh:
        fh.write("x\n[м](docs/measurements.md) [нет](docs/gone.md) [сосед](docs/measurements.md)\n"
                 "[ok](../../harness/docs/measurements.md) [псевдо](…/blob/main/docs/index.html)\n")
    with open(os.path.join(a, "foreign-tezam.md"), "w", encoding="utf-8") as fh:
        fh.write("# Tezam.Parser план\n\ntezam tezam tezam\n")
    with open(os.path.join(a, "own-strata.md"), "w", encoding="utf-8") as fh:
        fh.write("# Замер strata q36 llama ggml engine mtp gdn strata q36 llama\n\nупомянут tezam один раз\n")
    rows = fix_links(root, root)
    links = [r["link"] for r in rows]
    assert links == ["docs/measurements.md", "docs/gone.md", "docs/measurements.md"], links
    assert rows[0]["status"] == "archive-neighbour" and rows[0]["verified"] is True, rows[0]
    assert rows[1]["status"] == "no-target" and rows[1]["verified"] is False, rows[1]
    # саботаж-контроль 1: живая ссылка не должна попадать в список
    assert all(r["link"] != "../../harness/docs/measurements.md" for r in rows)
    # саботаж-контроль 2: псевдоссылка с «…» отсекается, а не чинится выдуманным путём
    assert all("\u2026" not in r["link"] for r in rows), rows
    # саботаж-контроль 3: копия из artifacts/ не должна становиться целью
    assert "artifacts" not in json.dumps(rows, ensure_ascii=False), rows
    fo = {r["file"]: r for r in foreign_docs(root)}
    with open(os.path.join(root, "manifest.js"), "w", encoding="utf-8") as fh:
        fh.write('{ path: "archive/2026-01-01_session/foreign-tezam.md", kind: "md" }\n'
                 '{ path: "archive/2026-01-01_session/zzz-не-сканирован.md", kind: "md" }\n')
        # ложная приманка: имя файла как подстрока в содержимом data.js не должно считаться включением
    with open(os.path.join(root, "data.js"), "w", encoding="utf-8") as fh:
        fh.write("foreign-tezam.md упоминается в тексте другой записи\n")
    n_idx = manifest_refs(root, list(fo.values()))
    assert n_idx == 2, n_idx
    assert fo["archive/2026-01-01_session/foreign-tezam.md"]["in_manifest"] == [
        "archive/2026-01-01_session/foreign-tezam.md"], fo
    # саботаж-контроль 5: файла нет в path:-полях, несмотря на подстроку в data.js
    assert fo["archive/2026-01-01_session/own-strata.md"]["in_manifest"] == [], fo
    assert fo["archive/2026-01-01_session/foreign-tezam.md"]["tier"] == "A", fo
    os.makedirs(os.path.join(root, "artifacts", "glm", "2026-01-01_session"))
    with open(os.path.join(root, "artifacts", "glm", "2026-01-01_session", "foreign-tezam.md"), "w",
              encoding="utf-8") as fh:
        fh.write("# копия в artifacts/glm\n")
    n_twin = artifact_twins(root, list(fo.values()), "")
    assert n_twin == 1, n_twin
    assert fo["archive/2026-01-01_session/foreign-tezam.md"]["twin_in_artifacts"] is True
    assert fo["archive/2026-01-01_session/own-strata.md"]["twin_in_artifacts"] is False
    assert fo["archive/2026-01-01_session/own-strata.md"]["twin_in_store"] is False
    # саботаж-контроль 6: копия в glm-хранилище ищется по тому же хвосту пути
    store = os.path.join(root, "store")
    os.makedirs(os.path.join(store, "2026-01-01_session"))
    with open(os.path.join(store, "2026-01-01_session", "own-strata.md"), "w", encoding="utf-8") as fh:
        fh.write("# оригинал в хранилище\n")
    artifact_twins(root, list(fo.values()), store)
    assert fo["archive/2026-01-01_session/own-strata.md"]["twin_in_store"] is True, fo
    # саботаж-контроль 4: свой документ с единичным упоминанием чужого — не кандидат на удаление
    assert fo["archive/2026-01-01_session/own-strata.md"]["tier"] == "C", fo
    assert "archive/2026-01-01_session/readme.md" not in fo, fo
    print(json.dumps({"selftest": "ok", "rows": len(rows), "status": [r["status"] for r in rows],
                      "tiers": {k: v["tier"] for k, v in fo.items()}}, ensure_ascii=False))
    return 0


def manifest_refs(root, foreign):
    """Точное вхождение пути в поле path: у docs/manifest.js.

    data.js не используем: там содержимое документов, подстрока имени дала бы ложные «да».
    """
    listed = set()
    blob = read(os.path.join(root, "manifest.js"))
    for m in re.finditer(r'path:\s*"([^"]+)"', blob):
        listed.add(rel(os.path.normpath(m.group(1))))
    for r in foreign:
        rel_to_docs = "archive/" + r["file"].split("archive/", 1)[1]
        r["in_manifest"] = [p for p in (rel_to_docs,) if p in listed]
    return len(listed)


def artifact_twins(repo, foreign, store):
    """Есть ли у документа вторая копия: в artifacts/glm репозитория и в glm-хранилище на E:.

    Без копии удаление из docs/archive уничтожает единственную версию файла.
    """
    for r in foreign:
        tail = r["file"].split("archive/", 1)[1] if "archive/" in r["file"] else r["file"]
        r["twin_in_artifacts"] = os.path.isfile(os.path.join(repo, "artifacts", "glm", tail))
        r["twin_in_store"] = bool(store) and os.path.isfile(os.path.join(store, tail))
    return sum(1 for r in foreign if r["twin_in_artifacts"] or r["twin_in_store"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/Projects/Strata-3060Ti/docs")
    ap.add_argument("--repo", default="C:/Projects/Strata-3060Ti")
    ap.add_argument("--out", default="")
    ap.add_argument("--store", default="E:/eXample/Documents/Source/Github/_work_with_llm/glm")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    root = args.root.replace(os.sep, "/")
    repo = args.repo.replace(os.sep, "/")
    store = args.store.replace(os.sep, "/")
    assert os.path.isdir(root), root
    assert os.path.isdir(repo), repo
    rows = fix_links(root, repo)
    foreign = foreign_docs(root)
    n_idx = manifest_refs(root, foreign)
    twins_all = artifact_twins(repo, foreign, store)
    twins_main = sum(1 for r in foreign if r["main_topic"] and (r["twin_in_artifacts"] or r["twin_in_store"]))
    payload = {
        "root": root,
        "repo": repo,
        "broken_links": len(rows),
        "by_status": dict(collections.Counter(r["status"] for r in rows)),
        "unverified": sum(1 for r in rows if not r["verified"]),
        "link_rows": rows,
        "foreign_files": len(foreign),
        "foreign_main": sum(1 for r in foreign if r["main_topic"]),
        "foreign_tiers": dict(collections.Counter(r["tier"] for r in foreign)),
        "foreign_tiers_kb": {
            t: round(sum(r["bytes"] for r in foreign if r["tier"] == t) / 1024.0, 1)
            for t in ("A", "B", "C")},
        "manifest_indexes": n_idx,
        "artifact_twins_all": twins_all,
        "artifact_twins_main": twins_main,
        "foreign_main_in_manifest": sum(1 for r in foreign if r["main_topic"] and r["in_manifest"]),
        "foreign_by_project": dict(collections.Counter(
            r["top"] for r in foreign if r["main_topic"])),
        "foreign_rows": foreign,
    }
    blob = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(blob + "\n")
    lines = ["BROKEN %d verified %d unverified %d status %s" % (
        len(rows), sum(1 for r in rows if r["verified"]), sum(1 for r in rows if not r["verified"]),
        dict(collections.Counter(r["status"] for r in rows)))]
    for r in rows:
        lines.append("%s:%d | %s -> %s | %s | verified=%s" % (
            r["file"], r["line"], r["link"], r["suggestion"] or "-", r["status"], r["verified"]))
        if r["alternatives"]:
            lines.append("    alt: %s" % "; ".join(r["alternatives"]))
    lines.append("FOREIGN files %d main %d tiers %s kb %s by %s | manifest paths %d twins %d/%d" % (
        len(foreign), payload["foreign_main"], payload["foreign_tiers"],
        payload["foreign_tiers_kb"], payload["foreign_by_project"],
        n_idx, twins_main, payload["foreign_main"]))
    for r in foreign:
        if r["tier"] == "C":
            continue
        lines.append("%s [%s] | own=%d foreign=%d kb=%s top=%s twin=%s manifest=%s title=%s" % (
            r["file"], r["tier"], r["own_hits"], r["foreign_total"],
            round(r["bytes"] / 1024.0, 1), r["top"],
            "art" if r["twin_in_artifacts"] else ("store" if r["twin_in_store"] else "NONE"),
            ",".join(r["in_manifest"]) or "-", r["title"][:52]))
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
