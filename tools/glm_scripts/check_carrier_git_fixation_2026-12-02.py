# -*- coding: utf-8 -*-
"""Фиксация доказательственных носителей в git: рабочее дерево против HEAD-блоба против копии glm.

Носитель раунда 3 уже терялся (PATCH-tags-r3.diff был перезаписан поверх ушедшего HEAD), поэтому
для каждого файла-доказательства сверяются три независимых снимка одного содержимого. Мера только
читает: git-объекты canon docs и копии в хранилище работ; Z:/P:/L: не открываются.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
CARRIERS = [
    {"rel": "meta/qoder-logs-all-2026-11-30.files.json", "role": "пофайловые SHA снимка 30.11",
     "witness": GLM / "2026-11-30_session/qoder-all-logs/summaries.json", "expectSha": ""},
    {"rel": "meta/qoder-logs-reshoot-2026-12-02.files.json", "role": "пересъёмка 02.12",
     "witness": GLM / "2026-12-02_session/qoder-logs-reshoot/reshoot-2026-12-02.files.json",
     "expectSha": "98216d788e0cde34108a019dc49c2f6e331b7ee97fa3de03e949b64a5d770584"},
    {"rel": "data.js", "role": "тела статей (764 инлайновых)", "witness": None, "expectSha": ""},
    {"rel": "charts-data.js", "role": "ряды графиков с дословным raw", "witness": None,
     "expectSha": ""},
    {"rel": "manifest.js", "role": "справочные числа", "witness": None, "expectSha": ""},
    {"rel": "article-tags.json", "role": "реестр тегов", "witness": None,
     "expectSha": "93242320"},
    {"rel": "article-tags.manual.json", "role": "ручной слой тегов", "witness": None,
     "expectSha": ""},
    {"rel": "tag-catalog.json", "role": "словарь тегов", "witness": None, "expectSha": ""},
]


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_tree(path: pathlib.Path) -> str:
    return sha_bytes(path.read_bytes())


def head_blob(rel: str, repo: pathlib.Path) -> bytes | None:
    out = subprocess.run(["git", "-C", str(repo), "show", f"HEAD:{rel}"], capture_output=True)
    return out.stdout if out.returncode == 0 else None


def git_status_dirty(rel: str, repo: pathlib.Path) -> bool:
    out = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", rel],
                         capture_output=True)
    return bool(out.stdout.strip())


def autocrlf(repo: pathlib.Path) -> str:
    out = subprocess.run(["git", "-C", str(repo), "config", "--get", "core.autocrlf"],
                         capture_output=True)
    return out.stdout.decode("utf-8", "replace").strip() or "unset"


def canon(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def json_equal(a: bytes, b: bytes) -> bool:
    try:
        return json.loads(a.decode("utf-8")) == json.loads(b.decode("utf-8"))
    except Exception:
        return False


def measure_one(spec: dict, repo: pathlib.Path) -> dict:
    rel = spec["rel"]
    tree_path = repo / rel
    row = {"rel": rel, "role": spec["role"], "inTree": tree_path.exists(),
           "inHead": False, "treeSha": "", "headSha": "", "witnessSha": "",
           "witnessPath": str(spec["witness"]) if spec.get("witness") else "",
           "treeEqHead": False, "treeCanonEqHead": False, "witnessEqHead": None,
           "witnessCanonEqHead": None, "jsonEqHead": None, "witnessJsonEqHead": None,
           "crlfInTree": 0, "crlfInHead": 0, "crlfInWitness": 0, "crlfOnly": None,
           "dirty": False, "expectOk": None, "expectOkTree": None, "bytes": 0}
    blob = head_blob(rel, repo)
    if blob is None:
        row["error"] = "нет в HEAD"
        return row
    row["inHead"] = True
    row["headSha"] = sha_bytes(blob)
    row["bytes"] = len(blob)
    row["crlfInHead"] = blob.count(b"\r\n")
    if row["inTree"]:
        tree = tree_path.read_bytes()
        row["treeSha"] = sha_bytes(tree)
        row["crlfInTree"] = tree.count(b"\r\n")
        row["treeEqHead"] = row["treeSha"] == row["headSha"]
        row["treeCanonEqHead"] = canon(tree) == canon(blob)
        row["crlfOnly"] = (not row["treeEqHead"]) and row["treeCanonEqHead"]
        if rel.endswith(".json"):
            row["jsonEqHead"] = json_equal(tree, blob)
        row["dirty"] = git_status_dirty(rel, repo)
    if spec.get("witness") and pathlib.Path(spec["witness"]).exists():
        wit = pathlib.Path(spec["witness"]).read_bytes()
        row["witnessSha"] = sha_bytes(wit)
        row["crlfInWitness"] = wit.count(b"\r\n")
        row["witnessEqHead"] = row["witnessSha"] == row["headSha"]
        row["witnessCanonEqHead"] = canon(wit) == canon(blob)
        if rel.endswith(".json"):
            row["witnessJsonEqHead"] = json_equal(wit, blob)
    if spec.get("expectSha"):
        row["expectOk"] = row["headSha"].startswith(spec["expectSha"])
        row["expectOkTree"] = bool(row["treeSha"]) and row["treeSha"].startswith(spec["expectSha"])
    return row


def run(repo: pathlib.Path) -> dict:
    rows = [measure_one(s, repo) for s in CARRIERS]
    counts = {
        "carriers": len(rows),
        "in_head": sum(1 for r in rows if r["inHead"]),
        "tree_eq_head": sum(1 for r in rows if r["treeEqHead"]),
        "tree_canon_eq_head": sum(1 for r in rows if r["treeCanonEqHead"]),
        "crlf_only": sum(1 for r in rows if r["crlfOnly"]),
        "tree_ne_head_real": sum(1 for r in rows
                                 if r["inHead"] and not r["treeCanonEqHead"]),
        "witness_pairs": sum(1 for r in rows if r["witnessPath"]),
        "witness_eq_head": sum(1 for r in rows if r["witnessEqHead"] is True),
        "witness_canon_eq_head": sum(1 for r in rows if r["witnessCanonEqHead"] is True),
        "witness_ne_head_real": sum(1 for r in rows if r["witnessCanonEqHead"] is False),
        "json_checks": sum(1 for r in rows if r["jsonEqHead"] is not None
                           or r["witnessJsonEqHead"] is not None),
        "json_fail": sum(1 for r in rows if r["jsonEqHead"] is False
                         or r["witnessJsonEqHead"] is False),
        "dirty": sum(1 for r in rows if r["dirty"]),
        "expect_checks": sum(1 for r in rows if r["expectOk"] is not None),
        "expect_fail_head": sum(1 for r in rows if r["expectOk"] is False
                                and r["expectOkTree"] is not True),
        "missing_in_head": sum(1 for r in rows if not r["inHead"]),
    }
    return {"schemaVersion": 2, "repo": str(repo), "autocrlf": autocrlf(repo),
            "counts": counts, "rows": rows}


def render_md(doc: dict) -> str:
    c = doc["counts"]
    lines = ["# Фиксация носителей в git (02.12, 23:22 UTC)", "",
             f"Репозиторий: `{doc['repo']}`, `core.autocrlf = {doc['autocrlf']}`; чтение через "
             "`git show HEAD:путь`, записи нет.", "",
             "Совпадение считается по канонической форме байтов (LF), потому что при "
             "`autocrlf=true` блоб хранится с LF, а рабочее дерево и копии в glm — с CRLF.", "",
             "| метрика | значение |", "|---|---|",
             f"| проверено носителей | {c['carriers']} |",
             f"| есть в HEAD | {c['in_head']} |",
             f"| побайтово равны блобу | {c['tree_eq_head']} |",
             f"| равны блобу канонически (LF) | {c['tree_canon_eq_head']} |",
             f"| расхождение объясняется только переводами строк | {c['crlf_only']} |",
             f"| реальные расхождения дерева | {c['tree_ne_head_real']} |",
             f"| пар «канон — копия в glm» | {c['witness_pairs']} |",
             f"| копия равна блобу побайтово | {c['witness_eq_head']} |",
             f"| копия равна блобу канонически | {c['witness_canon_eq_head']} |",
             f"| реальные расхождения копии | {c['witness_ne_head_real']} |",
             f"| сверок разобранного JSON | {c['json_checks']} |",
             f"| несовпадений разобранных JSON | {c['json_fail']} |",
             f"| помечено git status как изменённые | {c['dirty']} |",
             f"| сверок с записанным SHA | {c['expect_checks']} |",
             f"| несовпадений с записанным SHA (ни HEAD, ни дерево) | "
             f"{c['expect_fail_head']} |", "",
             "| носитель | роль | байт HEAD | sha HEAD | sha дерева | CRLF дер./HEAD | "
             "канон==HEAD | копия==HEAD | JSON== |", "|---|---|---|---|---|---|---|---|---|"]
    for r in doc["rows"]:
        lines.append(
            f"| `{r['rel']}` | {r['role']} | {r['bytes']} | `{r['headSha'][:12]}…` | "
            f"`{(r['treeSha'] or '—')[:12]}…` | {r['crlfInTree']}/{r['crlfInHead']} | "
            f"{r['treeCanonEqHead']} | "
            f"{r['witnessCanonEqHead'] if r['witnessCanonEqHead'] is not None else '—'} | "
            f"{r['jsonEqHead'] if r['jsonEqHead'] is not None else '—'} |")
    return "\n".join(lines) + "\n"


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        repo = pathlib.Path(td)
        (repo / "meta").mkdir()
        (repo / "meta" / "a.json").write_bytes(b'{"v": 1}\r\n')
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "core.autocrlf", "false"], check=True)
        subprocess.run(["git", "-C", str(repo), "add", "meta/a.json"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qm", "x"], check=True)
        blob = subprocess.run(["git", "-C", str(repo), "show", "HEAD:meta/a.json"],
                              capture_output=True).stdout
        spec = {"rel": "meta/a.json", "role": "x", "witness": None,
                "expectSha": sha_bytes(blob)[:8]}
        good = measure_one(spec, repo)
        if not (good["treeCanonEqHead"] and good["expectOk"] and not good["dirty"]):
            print(f"SELFTEST FAIL канон-равенство не зелёное: {good}")
            return 1
        (repo / "meta" / "a.json").write_bytes(b'{"v": 2}\r\n')
        bad = measure_one(spec, repo)
        if bad["treeCanonEqHead"] or not bad["dirty"]:
            print(f"SELFTEST FAIL содержательная правка не поймана: {bad}")
            return 1
        (repo / "meta" / "a.json").write_bytes(b'{"v": 1}\n')
        crlf_only = measure_one(spec, repo)
        if not crlf_only["treeCanonEqHead"] or crlf_only["jsonEqHead"] is not True:
            print(f"SELFTEST FAIL канон-сравнение не различает переводы строк: {crlf_only}")
            return 1
        missing = measure_one({"rel": "meta/nope.json", "role": "x", "witness": None,
                              "expectSha": ""}, repo)
        if missing["inHead"]:
            print(f"SELFTEST FAIL отсутствующий файл не помечен: {missing}")
            return 1
    print("SELFTEST OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=pathlib.Path, default=DOCS)
    ap.add_argument("--out-dir", type=pathlib.Path,
                    default=GLM / "2026-12-02_session/carrier-git-fixation")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    doc = run(args.repo)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "carrier-git-fixation.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (args.out_dir / "carrier-git-fixation.md").write_text(render_md(doc), encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(doc["counts"], ensure_ascii=False))
    c = doc["counts"]
    if c["carriers"] == 0 or c["in_head"] == 0:
        print("rc=4: ноль носителей в HEAD — пустое покрытие")
        return 4
    if (c["tree_ne_head_real"] or c["witness_ne_head_real"] or c["json_fail"]
            or c["expect_fail_head"] or c["missing_in_head"]):
        print("rc=3: носитель разошёлся с HEAD по содержимому")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
