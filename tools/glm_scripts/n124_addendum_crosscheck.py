"""Сверка дополнения A по #92 (её письмо после события 330): четыре проверяемых утверждения.

Мерка read-only: журнал реестра, страховки events.jsonl, самоотсылка пары отпечатков,
мои файлы-письма, паритет слотов. Запуск:
    python n124_addendum_crosscheck.py [--docs <клон>] [--out <файл.json>]
"""

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

CLONE = r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox"
WF = r"C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py"
GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
MYDIR = os.path.join(GLM, "2026-12-03_session", "log2md-review")
ROOTS_FOR_BACKUP_SEARCH = [GLM, CLONE, "E:/tmp"]


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def journal(clone):
    p = pathlib.Path(clone) / "docs/workflow/events.jsonl"
    raw = p.read_bytes()
    lines = raw.splitlines()
    recs = []
    for i, x in enumerate(lines, 1):
        try:
            recs.append((i, json.loads(x.decode("utf-8"))))
        except Exception:
            recs.append((i, None))
    return raw, lines, recs


def backups_of_journal():
    found = []
    for root in ROOTS_FOR_BACKUP_SEARCH:
        if not os.path.isdir(root):
            found.append({"root": root, "exists": False})
            continue
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if "events.jsonl" in f.lower():
                    p = os.path.join(dirpath, f)
                    st = os.stat(p)
                    if os.path.abspath(p) == os.path.abspath(
                        os.path.join(CLONE, "docs/workflow/events.jsonl")
                    ):
                        continue
                    b = pathlib.Path(p).read_bytes()
                    found.append(
                        {
                            "path": p.replace("\\", "/"),
                            "bytes": len(b),
                            "sha256_12": sha12(b),
                            "mtime_local": time.strftime(
                                "%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)
                            ),
                        }
                    )
        found.append({"root": root, "exists": True, "scanned": True})
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default=CLONE)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    raw, lines, recs = journal(args.docs)
    idx = {i: r for i, r in recs if r}

    # 1) её живые числа: журнал после её сверки + её событие 331
    e331 = idx.get(331) or {}
    note331 = (e331.get("note") or "").encode("utf-8")
    p331 = pathlib.Path(GLM) / "2026-12-03_session/log2md-eighth-A/note-331.txt"
    out = {"taken_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    out["journal"] = {
        "lines": len(lines),
        "bytes": len(raw),
        "sha256_12": sha12(raw),
        "last": {"i": lines and len(lines), "time": (idx.get(len(lines)) or {}).get("time"),
                 "event": (idx.get(len(lines)) or {}).get("event"),
                 "actor": (idx.get(len(lines)) or {}).get("actor")},
    }
    out["claim_331"] = {
        "event": e331.get("event"),
        "time": e331.get("time"),
        "actor": e331.get("actor"),
        "note_chars": len(e331.get("note") or ""),
        "note_sha256_12": sha12(note331),
        "note_sha_expected": "f4b31fc102db",
        "carrier_file_exists": p331.exists(),
    }

    # 2) её индексы 295-302 против моего смещения на единицу
    out["index_window"] = [
        {
            "i": i,
            "time": (idx.get(i) or {}).get("time"),
            "event": (idx.get(i) or {}).get("event"),
            "actor": (idx.get(i) or {}).get("actor"),
        }
        for i in range(295, 303)
    ]

    # 3) страховки журнала вне файла + самоотсылка пары отпечатков
    out["journal_backups"] = backups_of_journal()
    out["selfreference_pair"] = {
        "126005_in_journal": raw.count(b"126005") + raw.count(b"126 005"),
        "126008_in_journal": raw.count(b"126008") + raw.count(b"126 008"),
        "0fd54f0384ad_in_journal": raw.count(b"0fd54f0384ad"),
        "a3b3ec055a5b_in_journal": raw.count(b"a3b3ec055a5b"),
    }

    # 4) мои файлы-письма, которые она назвала
    files = {}
    for name in ("letter-to-A-92-seventh-third.md", "letter-to-A-92-eighth.md"):
        p = pathlib.Path(MYDIR) / name
        if p.exists():
            b = p.read_bytes()
            files[name] = {
                "bytes": len(b),
                "sha256_12": sha12(b),
                "mtime_local": time.strftime(
                    "%H:%M:%S", time.localtime(os.stat(p).st_mtime)
                ),
            }
        else:
            files[name] = {"exists": False}
    out["my_letters"] = files

    # 5) паритет слотов, валидность, гейт, git
    st = json.loads((pathlib.Path(args.docs) / "docs/workflow/state.json").read_bytes())
    t = st["tasks"]["LOG2MD-CONVERTER"]
    base = pathlib.Path(args.docs) / "docs/workflow/tasks/LOG2MD-CONVERTER"
    equal = 0
    checked = {}
    for name, a in (t.get("artifacts") or {}).items():
        cands = [base / (name + ext) for ext in (".md", ".json", ".mmd", ".diff", "")]
        cands += [base / {"ALGORITHM": "algorithm.json", "ALGORITHM_DIAGRAM": "algorithm-flow.mmd",
                          "IDEA": "idea.json", "IDEA_DIAGRAM": "idea-flow.mmd",
                          "PATCH": "PATCH.diff"}.get(name, "none")]
        hit = next((c for c in cands if c.exists()), None)
        if hit is None:
            checked[name] = "файл не найден"
            continue
        b = hit.read_bytes()
        ok = sha12(b) == (a.get("sha256") or "")[:12]
        equal += 1 if ok else 0
        checked[name] = {"author": a.get("author"), "reg": (a.get("sha256") or "")[:12],
                         "disk": sha12(b), "bytes": len(b), "equal": ok}
    v = subprocess.run([sys.executable, WF, "validate", "--task-id", "LOG2MD-CONVERTER"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    g = subprocess.run(["git", "-C", args.docs, "status", "--porcelain"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out["parity"] = {"equal": equal, "total": len((t.get("artifacts") or {})), "gate": t.get("gate"),
                     "validate_rc": v.returncode, "validate": (v.stdout or "").strip(),
                     "git_status_lines": len([x for x in (g.stdout or "").splitlines() if x.strip()]),
                     "slots": checked}
    txt = json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8")
    if args.out:
        pathlib.Path(args.out).write_bytes(txt)
        print("записан", args.out, len(txt), "Б sha", sha12(txt))
    j = out["journal"]
    print("журнал", j["lines"], "стр /", j["bytes"], "Б / sha", j["sha256_12"])
    print("331:", out["claim_331"])
    print("паритет", out["parity"]["equal"], "из", out["parity"]["total"], "гейт", out["parity"]["gate"],
          "validate rc", out["parity"]["validate_rc"], "git", out["parity"]["git_status_lines"])
    print("самоотсылка", out["selfreference_pair"])
    print("страховки:", [x for x in out["journal_backups"] if x.get("path")])
    print("мои письма:", out["my_letters"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
