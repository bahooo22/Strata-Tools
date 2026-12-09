# -*- coding: utf-8 -*-
"""Приёмка A: live-drift носителя раунда 23 (план #94).

Один прогон печатает:
  1) отпечатки и время четырёх носителей (снимок r22, артефакт r23, живой worktree, патч);
  2) мою построчную разницу «артефакт r23 -> живой» и «снимок r22 -> живой»;
  3) Reconstruction: снимок r22 + PATCH (без EOL-артефакта) и против кого она совпадает;
  4) приватный скан (leakcheck) по артефакту и по живому, с rc;
  5) тождество склейки литералов (правка меняет исходник, а не печатаемые байты).

Вызов:  python -X utf8 plan94_r23_carrier_drift.py [--selftest]
Код возврата: 0 - расхождений нет, 1 - есть находки, 2 - проверка не состоялась.
"""
import difflib
import hashlib
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SESS = os.path.join(os.path.dirname(HERE), "2026-12-04_session", "log-distill-94", "r23-signal5-form")
SNAP = os.path.join(SESS.replace("r23-signal5-form", "r22-numeric-basis"), "distill_jsonl.after-r22.py")
ART = os.path.join(SESS, "distill_jsonl.after-r23.py")
PATCH = os.path.join(SESS, "PATCH-signal5-form-r23.diff")
LIVE = "C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py"
LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
RECON = "E:/tmp/r23reconB"
PY = sys.executable

FAIL = []
NOTRUN = []


def note(tag, text):
    print("%-14s %s" % (tag, text))


def sha(path):
    raw = open(path, "rb").read()
    return len(raw), hashlib.sha256(raw).hexdigest(), raw.count(b"\r"), raw.count(b"\n")


def stamp(path):
    st = os.stat(path)
    return time.strftime("%Y-%m-%d %H:%M:%S %z", time.localtime(st.st_mtime))


def lines(path):
    return open(path, "rb").read().split(b"\n")


def line_diff(a_path, b_path, label):
    """Моя построчная разница по байтовым строкам (без EOL-нормализации)."""
    a, b = lines(a_path), lines(b_path)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    adds = dels = hunks = 0
    first = None
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        hunks += 1
        adds += j2 - j1
        dels += i2 - i1
        if first is None:
            first = (i1 + 1, j1 + 1)
    verdict = "равны" if not adds and not dels else "различаются"
    note("DIFF " + label, "%d хунка(ов) | +%d | -%d | %s | первая разница: снимок-строка %s, живой-строка %s"
         % (hunks, adds, dels, verdict, first[0] if first else "-", first[1] if first else "-"))
    if first:
        n = first[1]
        raw = open(b_path, "rb").read().split(b"\n")
        snippet = raw[n - 1][:70]
        note("DIFF-CONTENT", "живой :%d = %s" % (n, snippet.decode("utf-8", "replace")))
    return hunks, adds, dels, first


def run(cmd, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def parse_patch(path):
    """Разбор unified diff носителя H: секции открываются на «+++ », хунки на «@@ »."""
    files, cur, escaped = [], None, 0
    adds = dels = hunks = 0
    for ln in open(path, "rb").read().split(b"\n"):
        try:
            s = ln.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if s.startswith("+++ "):
            cur = {"file": s[4:].split("\t")[0]}
            files.append(cur)
        elif s.startswith("@@") and cur is not None:
            hunks += 1
        elif s.startswith("\\"):
            escaped += 1
        elif s.startswith("+") and cur is not None:
            adds += 1
        elif s.startswith("-") and cur is not None:
            dels += 1
    return files, hunks, adds, dels, escaped


def check_recon():
    """Снимок r22 + PATCH -> reconstruction; с каким из двух носителей она побайтово равна."""
    os.makedirs(RECON, exist_ok=True)
    target = os.path.join(RECON, "distill_jsonl.py")
    with open(target, "wb") as fh:
        fh.write(open(SNAP, "rb").read())
    rc, out = run(["git", "-c", "core.autocrlf=false", "apply", "--unsafe-paths", "-p1",
                   os.path.abspath(PATCH)], cwd=RECON)
    if rc != 0:
        note("RECON", "git apply rc=%d | %s" % (rc, out.strip()[:220]))
        NOTRUN.append("реконструкция не снята (git apply rc=%d)" % rc)
        return None
    size, digest, cr, nl = sha(target)
    note("RECON", "размер %d Б | sha256 %s | CR %d | терминаторов %d" % (size, digest[:12], cr, nl))
    art = open(ART, "rb").read()
    live = open(LIVE, "rb").read()
    rec = open(target, "rb").read()
    hit_art = "совпадает с артефактом r23" if rec == art else "отличается от артефакта r23"
    hit_live = "совпадает с живым" if rec == live else "отличается от живого"
    note("RECON-TARGET", "%s | %s" % (hit_art, hit_live))
    if "отличается от живого" in hit_live:
        FAIL.append("патч раунда 23 не воспроизводит живой носитель")
    return target


def leak(path, label):
    rc, out = run([PY, "-X", "utf8", LEAK, "--prose", path])
    hits = len(re.findall(r":\d+:", out))
    tail = [l for l in out.splitlines() if "НАХОДОК" in l or "ЧИСТО" in l]
    note("LEAK " + label, "rc=%d | строк-находок %d | %s" % (rc, hits, " / ".join(tail) if tail else "-"))
    return rc, out


def selftest():
    """Мера обязана краснеть на подставном drift'е: копия артефакта с одной удалённой строкой."""
    os.makedirs(RECON, exist_ok=True)
    bad = os.path.join(RECON, "canary-drift.py")
    raw = open(ART, "rb").read().split(b"\n")
    out = raw[:100] + raw[101:]
    with open(bad, "wb") as fh:
        fh.write(b"\n".join(out))
    h, a, d, f = line_diff(ART, bad, "canary")
    ok = a == 0 and d == 1 and f is not None
    note("SELFTEST", "подставный drift: +%d -%d хунка %d -> %s" % (a, d, h, "OK" if ok else "ЛОЖЬ"))
    ident = b'glued = "ab%s" "cd"\nsplit = ("ab%s"\n         "cd")\nprint(glued % ("X",) == split % ("X",))\n'
    py = os.path.join(RECON, "canary-literal.py")
    with open(py, "wb") as fh:
        fh.write(ident)
    rc, o = run([PY, py])
    same = "True" in o
    note("SELFTEST-LIT", "rc=%d | вывод %r | склейка литералов тождественна раздельной записи: %s"
         % (rc, o.strip(), "да" if same else "нет"))
    if not same:
        note("SELFTEST-LIT", "ЛОЖЬ: тождество не подтверждено")
    return 1 if not ok else 0


def main():
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return selftest()
    for name, path in (("снимок r22", SNAP), ("артефакт r23", ART), ("живой WT", LIVE), ("патч r23", PATCH)):
        if not os.path.exists(path):
            NOTRUN.append("нет файла %s" % path)
            note("FP " + name, "ПУТЬ НЕ НАЙДЕН: %s" % path)
            continue
        size, digest, cr, nl = sha(path)
        note("FP " + name, "%d Б | sha256 %s | CR %d | терминаторов %d | mtime %s"
             % (size, digest[:12], cr, nl, stamp(path)))
    if NOTRUN:
        for x in NOTRUN:
            note("NOTRUN", x)
        return 2
    files, hunks, adds, dels, esc = parse_patch(PATCH)
    note("PATCH", "секций %d | хунков %d | +%d | -%d | no-newline %d" % (len(files), hunks, adds, dels, esc))
    glue = ("%s" + "См.").encode("utf-8")
    for name, path in (("снимок r22", SNAP), ("артефакт r23", ART), ("живой WT", LIVE), ("патч r23", PATCH)):
        raw = open(path, "rb").read().split(b"\n")
        hits = [i + 1 for i, ln in enumerate(raw) if glue in ln]
        note("GLUE-SCAN", "%-13s склеенная форма «%s + См.» на строках: %s"
             % (name, "%s", ", ".join(str(h) for h in hits) if hits else "нет"))
    line_diff(ART, LIVE, "r23-artifact -> live")
    line_diff(SNAP, LIVE, "r22-snapshot -> live")
    check_recon()
    rc_art, _ = leak(ART, "артефакт r23")
    rc_live, out_live = leak(LIVE, "живой WT")
    if rc_live == 0 and rc_art != 0:
        FAIL.append("живой носитель чище заявленного: правка после выпуска пакета (leak rc %d -> %d)"
                    % (rc_art, rc_live))
    m = re.search(r":(\d+):", out_live)
    note("LEAK-LINE", "строка находки в живом: %s" % (m.group(1) if m else "нет находок"))
    if not FAIL and not NOTRUN:
        note("VERDICT", "РАСХОЖДЕНИЙ НЕТ")
        return 0
    for x in FAIL:
        note("FAIL", x)
    for x in NOTRUN:
        note("NOTRUN", x)
    return 1 if FAIL else 2


if __name__ == "__main__":
    sys.exit(main())
