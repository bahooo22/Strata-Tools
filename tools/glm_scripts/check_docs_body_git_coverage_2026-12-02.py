# -*- coding: utf-8 -*-
"""Покрытие тел статей канона docs git-репозиториями: риск единственного экземпляра.

Снимает главный вопрос вердикта о сохранности: для каждой записи data.js её тело либо
встроено (inline), либо живёт файлом; файл обязан быть закоммичен хотя бы в один git,
иначе единственный экземпляр лежит в рабочем дереве и теряется при чистке.
Читает только docs, engine и harness; Z:/P:/L: не трогает.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
DOCS = ROOT / "docs"
REPOS = [DOCS, ROOT / "engine", ROOT / "harness", ROOT / "glm"]
DOCS_RE = re.compile(r"window\.STRATA_DOCS = (\[.*?\]);\n", re.S)


def tracked_set(repo: pathlib.Path) -> set[str]:
    if not (repo / ".git").exists():
        return set()
    out = subprocess.run(["git", "-C", str(repo), "ls-files", "-z"],
                         capture_output=True).stdout
    base = repo.resolve()
    result: set[str] = set()
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", "replace").replace("\\", "/")
        try:
            result.add(str((base / rel).resolve()).lower())
        except OSError:
            result.add(rel.lower())
    return result


def resolve(entry_path: str) -> pathlib.Path:
    p = pathlib.Path(str(entry_path).replace("\\", "/"))
    return (DOCS / p).resolve() if not p.is_absolute() else p.resolve()


def measure(data_js: pathlib.Path, repos_list: list[pathlib.Path] | None = None) -> dict:
    docs = json.loads(DOCS_RE.search(data_js.read_text(encoding="utf-8")).group(1))
    repos = {str(r): tracked_set(r) for r in (repos_list or REPOS)}
    tally = {"records": len(docs), "inline": 0, "non_inline": 0, "missing_on_disk": 0,
             "non_inline_tracked": 0, "non_inline_untracked": 0, "untracked_bytes": 0,
             "inline_untracked": 0, "inline_untracked_bytes": 0, "outside_docs": 0,
             "repos": {k: len(v) for k, v in repos.items()}}
    untracked: list[dict] = []
    for d in docs:
        full = resolve(d["path"])
        key = str(full).lower()
        hit = next((r for r, s in repos.items() if key in s), "")
        if key not in repos[str(DOCS)]:
            tally["outside_docs"] += 1
        if not full.exists():
            tally["missing_on_disk"] += 1
            continue
        if d.get("inline"):
            tally["inline"] += 1
        else:
            tally["non_inline"] += 1
            tally["non_inline_tracked" if hit else "non_inline_untracked"] += 1
        if not hit and d.get("inline"):
            tally["inline_untracked"] += 1
            tally["inline_untracked_bytes"] += full.stat().st_size
        if not hit and not d.get("inline"):
            tally["untracked_bytes"] += full.stat().st_size
            untracked.append({"path": d["path"], "bytes": full.stat().st_size})
    tally["single_copy_risk"] = tally["non_inline_untracked"]
    return {"tally": tally, "untrackedNonInline": untracked}


def render_md(res: dict) -> str:
    t = res["tally"]
    return "\n".join([
        "# Покрытие тел статей git-репозиториями (02.12, 23:15)", "",
        "| метрика | значение |", "|---|---|",
        f"| записей в data.js | {t['records']} |",
        f"| с телом внутри data.js (inline) | {t['inline']} |",
        f"| тело только файлом (не-inline) | {t['non_inline']} |",
        f"| файлов статей нет на диске | {t['missing_on_disk']} |",
        f"| не-inline тел закоммичено | {t['non_inline_tracked']} |",
        f"| не-inline тел вне git (риск единственного экземпляра) | "
        f"{t['non_inline_untracked']} ({t['untracked_bytes']} Б) |",
        f"| путей вне дерева docs | {t['outside_docs']} |",
        f"| inline-файлов вне git (тело всё равно в закоммиченном data.js) | "
        f"{t['inline_untracked']} ({t['inline_untracked_bytes']} Б) |",
        "", "Файлы в git по репозиториям: " + json.dumps(t["repos"], ensure_ascii=False), "",
    ]) + "\n"


def selftest() -> int:
    rc = 0
    with tempfile.TemporaryDirectory() as td:
        repo = pathlib.Path(td) / "repo"
        (repo / "meta").mkdir(parents=True)
        (repo / "data.js").write_text(
            "window.STRATA_DOCS = "
            + json.dumps([{"path": "meta/a.md", "inline": False},
                          {"path": "meta/b.md", "inline": False},
                          {"path": "meta/c.md", "inline": True}])
            + ";\n", encoding="utf-8")
        for name in ("a.md", "b.md", "c.md"):
            (repo / "meta" / name).write_bytes(b"x" * 10)
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(repo), "add", "meta/a.md", "meta/c.md"], check=True)
        global DOCS
        saved = DOCS
        try:
            DOCS = repo
            t = measure(repo / "data.js", [repo])["tally"]
        finally:
            DOCS = saved
        if t["non_inline_tracked"] != 1 or t["non_inline_untracked"] != 1:
            print(f"SELFTEST FAIL классы не-inline: {t}")
            return 1
        if t["untracked_bytes"] != 10 or t["single_copy_risk"] != 1:
            print(f"SELFTEST FAIL байты риска: {t}")
            return 1
        if t["inline_untracked"] != 0:
            print(f"SELFTEST FAIL inline ложно помечен: {t}")
            return 1
    print("SELFTEST OK")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-js", type=pathlib.Path, default=DOCS / "data.js")
    ap.add_argument("--out-dir", type=pathlib.Path,
                    default=pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
                                         "/2026-12-02_session/docs-git-coverage"))
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    res = measure(args.data_js)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "body-git-coverage.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (args.out_dir / "body-git-coverage.md").write_text(render_md(res), encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(res["tally"], ensure_ascii=False))
    if res["tally"]["records"] == 0:
        print("rc=4: ноль записей — пустое покрытие")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
