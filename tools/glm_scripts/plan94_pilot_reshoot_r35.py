# -*- coding: utf-8 -*-
"""Пересъём пилота формы карточки #94 на живом каноне (после раундов 31–35).

Мера переиспользует носитель `docs/distill_jsonl.py` и те же три публикуемых эпизода, что и
раунд 29b: `before` снимается без сайдекара пересказа, `after` — с ним. Пути логов наружу не
печатаются, печатаются только размеры, коды выхода и CR.

Вызов: python -X utf8 plan94_pilot_reshoot_r35.py [КАТАЛОГ_ПАЧКИ]
Каталог пачки обязан содержать trio-logs.json и retell.json.
"""
import json
import os
import subprocess
import sys

HERE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
DOCS = "C:/Projects/Strata-3060Ti/docs"
CARRIER = os.path.join(DOCS, "distill_jsonl.py")
GROUPS = [("A", ["5ec6e4d4369879ee", "f02f8c04089ee130"], 170000),
          ("B", ["a6b5cdda1c5006c0"], 30000)]
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")


def sh(*args):
    p = subprocess.run(args, cwd=DOCS, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def write_norm(path, raw):
    """Носитель хранится в LF: CR в съёмке меры — это дефект носителя, а не свойство вывода."""
    open(path, "wb").write(raw.replace(b"\r\n", b"\n").replace(b"\r", b""))


def main():
    logs = json.load(open(os.path.join(HERE, "trio-logs.json"), encoding="utf-8"))
    side = os.path.join(HERE, "retell.json")
    for sub in ("before", "after"):
        d = os.path.join(HERE, sub)
        if not os.path.isdir(d):
            os.makedirs(d)
    rc_all = 0
    for tag, ids, limit in GROUPS:
        path = logs[ids[0]]["path"]
        for mode in ("before", "after"):
            args = [sys.executable, "-X", "utf8", CARRIER, "--card", "--path", path,
                    "--limit", str(limit), "--chunk", ",".join(ids)]
            if mode == "after":
                args += ["--retell", side]
            out = os.path.join(HERE, mode, "cards-%s.md" % tag)
            p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV, cwd=DOCS)
            raw = p.stdout or b""
            cr = raw.count(b"\r")
            write_norm(out, raw)
            size = os.path.getsize(out)
            rc_all |= p.returncode
            print("%s/%s: rc=%d | %d Б | CR в потоке %d" % (mode, tag, p.returncode, size, cr))
            if p.returncode:
                print("  stderr: " + (p.stderr or b"").decode("utf-8", "replace")[:300])
    rc, txt = sh(sys.executable, "-X", "utf8", CARRIER, "--selftest")
    tail = [l for l in txt.splitlines() if l.strip()][-2:]
    print("selftest: rc=%d | %s" % (rc, " / ".join(tail)))
    rc_all |= rc
    b = open(CARRIER, "rb").read()
    import hashlib
    print("носитель: %d Б | sha256 %s | строк %d | CR %d"
          % (len(b), hashlib.sha256(b).hexdigest()[:12], len(b.decode("utf-8").splitlines()),
             b.count(b"\r")))
    rc, head = sh("git", "rev-parse", "--short", "HEAD")
    print("пин канона: %s | статус строк %s"
          % (head.strip(), sh("git", "status", "--porcelain")[1].count("\n")))
    print("ИТОГ rc=%d" % rc_all)
    return rc_all


if __name__ == "__main__":
    sys.exit(main())
