# -*- coding: utf-8 -*-
"""[4] Ревью FA-q4_0: мерка съезда ханков fa-q40.patch / fa-q40-engine.patch.

Read-only: читает патчи, базу 27101229 (git show) и текущее дерево. Ничего не пишет в дерево движка.
Для каждого ханка печатает: заявленный old-start, фактический old-start в базе, фактический в дереве,
дельту, число совпадений первой якорной строки (уникальность якоря) и итог поиска блока целиком.
Плюс сверяет кумулятивные смещения new-start в заголовках @@ с фактическими размерами ханков.
"""
import os
import re
import subprocess
import sys

ENGINE = "E:/eXample/Documents/Source/Github/Strata-3060Ti/engine"
PR = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-fixes"
BASE = "27101229"
PATCHES = ["fa-q40.patch", "fa-q40-engine.patch"]

HUNK_RX = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def run(args, cwd=None):
    res = subprocess.run(args, cwd=cwd, capture_output=True)
    return res.returncode, res.stdout.decode("utf-8", "replace"), res.stderr.decode("utf-8", "replace")


def split(patch_path):
    """[(path, [hunk]), ...]; hunk = dict(old_start, old_len, new_start, new_len, pre[list], old[list])."""
    out, cur_path, hunks = [], None, []
    with open(patch_path, "r", encoding="utf-8", newline="") as fh:
        lines = fh.read().splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("--- a/"):
            cur_path = ln[6:].strip()
        elif ln.startswith("@@"):
            m = HUNK_RX.match(ln)
            old_start, old_len, new_start, new_len = (int(m.group(1)), int(m.group(2) or 1),
                                                       int(m.group(3)), int(m.group(4) or 1))
            i += 1
            body = []
            while i < len(lines) and lines[i].startswith((" ", "-", "+", "\\")):
                body.append(lines[i])
                i += 1
            old = [b[1:] for b in body if b[0] in " -"]
            pre = [b[1:] for b in body[:3] if b[0] == " "]
            hunks.append(dict(old_start=old_start, old_len=old_len, new_start=new_start, new_len=new_len,
                               pre=pre, old=old, n_del=sum(1 for b in body if b[0] == "-"),
                               n_add=sum(1 for b in body if b[0] == "+"), n_ctx=sum(1 for b in body if b[0] == " ")))
            continue
        i += 1
    if hunks:
        out.append((cur_path, hunks))
        hunks = []
    return out


def find_block(lines, block, start_hint):
    """Первое точное совпадение блока строк; приоритет - самое близкое к start_hint."""
    if not block:
        return None, 0
    hits = []
    n = len(lines)
    for k in range(n - len(block) + 1):
        if lines[k:k + len(block)] == block:
            hits.append(k + 1)
    if not hits:
        return None, 0
    best = min(hits, key=lambda s: abs(s - start_hint))
    return best, len(hits)


def count_line(lines, needle):
    return sum(1 for s in lines if s == needle)


def main():
    rc, head, _ = run(["git", "-C", ENGINE, "rev-parse", "--short", "HEAD"])
    rc2, tip, _ = run(["git", "-C", ENGINE, "rev-parse", "--short", BASE])
    print("== контекст ==")
    print("HEAD = %s, база патчей = %s (rc %d/%d)" % (head.strip(), tip.strip(), rc, rc2))
    for p in PATCHES:
        path = os.path.join(PR, p)
        print("\n== %s ==" % p)
        if not os.path.exists(path):
            print("  нет файла патча")
            continue
        for fpath, hunks in split(path):
            print("  файл: %s (%d ханка)" % (fpath, len(hunks)))
            rcw, wt, errw = run(["git", "-C", ENGINE, "show", "%s:%s" % (BASE, fpath)])
            if rcw:
                print("    git show базы не удался: %s" % errw.strip()[:200])
                continue
            live_path = os.path.join(ENGINE, fpath.replace("/", os.sep))
            with open(live_path, "r", encoding="utf-8", newline="") as fh:
                live = fh.read().splitlines()
            base = wt.splitlines()
            delta = [len(live) - len(base)]
            print("    строк: база %d, дерево %d (дельта %+d)" % (len(base), len(live), len(live) - len(base)))
            cum = 0
            for hn, h in enumerate(hunks, 1):
                sb, nb = find_block(base, h["old"], h["old_start"])
                sl, nl = find_block(live, h["old"], h["old_start"])
                first = h["old"][0] if h["old"] else ""
                uniq_live = count_line(live, first)
                print("    ханк %d: заявлено @@ -%d,%d +%d,%d | old-строк %d (ctx %d, - %d, + %d)"
                      % (hn, h["old_start"], h["old_len"], h["new_start"], h["new_len"],
                         len(h["old"]), h["n_ctx"], h["n_del"], h["n_add"]))
                print("      база:   %s (совпадений блока %d)" % (("строка %d, съезд %+d" % (sb, sb - h["old_start"]))
                                                                  if sb else "БЛОК НЕ НАЙДЕН", nb))
                print("      дерево: %s (совпадений блока %d)" % (("строка %d, съезд %+d" % (sl, sl - h["old_start"]))
                                                                  if sl else "БЛОК НЕ НАЙДЕН", nl))
                print("      якорь '%s' в дереве встречается %d раз" % (first.strip()[:70], uniq_live))
                if h["old_len"] != len(h["old"]):
                    print("      РАСХОЖДЕНИЕ: old_len=%d, фактических old-строк %d" % (h["old_len"], len(h["old"])))
                if h["new_len"] != len(h["old"]) + h["n_add"] - h["n_del"]:
                    print("      РАСХОЖДЕНИЕ: new_len=%d, фактический new %d"
                          % (h["new_len"], len(h["old"]) + h["n_add"] - h["n_del"]))
                exp_new = h["old_start"] + cum
                mark = "OK" if exp_new == h["new_start"] else "ВРАНЬЁ в заголовке (ожидалось %+d)" % exp_new
                cum += h["n_add"] - h["n_del"]
                print("      кумулятивное смещение new_start: %+d -> %s" % (cum, mark))
    print("\n== применимость (read-only git apply --check в дереве движка) ==")
    for p in PATCHES:
        path = os.path.join(PR, p)
        if not os.path.exists(path):
            continue
        rco, _, erro = run(["git", "-C", ENGINE, "apply", "--check", "-p1", path.replace("\\", "/")])
        print("  %-24s rc=%d %s" % (p, rco, erro.strip()[:200]))
    print("\n== состояние дерева по затронутым файлам (должно быть чисто) ==")
    for f in ("src/qwen35/q36_fa.cuh", "src/qwen35/q36_engine.cu"):
        rcs, st, _ = run(["git", "-C", ENGINE, "status", "--porcelain", f])
        print("  %s -> '%s' (rc=%d)" % (f, st.strip(), rcs))
    rcn, num, _ = run(["git", "-C", ENGINE, "diff", "--numstat", BASE, "HEAD", "--", "src/qwen35"])
    print("  numstat база->HEAD по src/qwen35:\n    " + (num.strip().replace("\n", "\n    ") or "(пусто)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
