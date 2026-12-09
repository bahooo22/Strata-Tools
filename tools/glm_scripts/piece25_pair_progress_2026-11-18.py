#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""piece25_pair_progress: живость и происхождение замера пары `ssd-cw` без нового прогона.

Пара идёт с 06:55, журнал `E:/tmp/ssd-cw-1.jsonl` пуст (Python буферизует stdout редиректом -
пустой журнал НЕ значит «нет данных»), поэтому прогресс меряю по трём независимым носителям:
журнал сервера `E:/tmp/dialog-llama.log` (его пишет `bench_dialog.py:122`), GPU (`nvidia-smi`)
и время жизни процессов. Вторым блоком - происхождение измеряемого exe: `bench_dialog.py:26`
берёт `engine/third_party/llama.cpp/build/bin/llama-server.exe`, а это gitignored-дерево
(0 tracked-файлов), тогда как поле `llama_commit` считается от `ROOT/llama.cpp`. Для честной
сводки нужно знать, какой бинарник на самом деле отвечает за числа.

Коды: 0 - проверка состоялась, 2 - проверка не состоялась.
"""
import datetime
import hashlib
import os
import subprocess
import sys
import time

TMP = r"E:\tmp"
ROOT = r"C:\Projects\Strata-3060Ti"
EXE = os.path.join(ROOT, "engine", "third_party", "llama.cpp", "build", "bin", "llama-server.exe")
LOG = os.path.join(TMP, "dialog-llama.log")
MINUTES = 120


def sh(args):
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def hm(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m %H:%M:%S")


def main():
    print("== 1. E:/tmp: всё свежее %d мин (mtime, байты) ==" % MINUTES)
    now = time.time()
    fresh = []
    for name in os.listdir(TMP):
        p = os.path.join(TMP, name)
        try:
            st = os.stat(p)
        except OSError:
            continue
        if os.path.isfile(p) and now - st.st_mtime < MINUTES * 60:
            fresh.append((st.st_mtime, name, st.st_size))
    for ts, name, size in sorted(fresh, reverse=True):
        print("  %s  %10d Б  %s" % (hm(ts), size, name))
    if not fresh:
        print("  НЕТ свежих файлов - прогон, вероятно, уже завершился или не начинался")

    print()
    print("== 2. Журнал сервера, который пишет носитель замера ==")
    if not os.path.isfile(LOG):
        print("  НЕТ файла %s - проверка не состоялась" % LOG)
        return 2
    st = os.stat(LOG)
    print("  %s: %d Б, изменён %s (%.0f с назад)" % (LOG, st.st_size, hm(st.st_mtime), now - st.st_mtime))
    text = open(LOG, encoding="utf-8", errors="replace").read().splitlines()
    print("  строк: %d; последние 18:" % len(text))
    for ln in text[-18:]:
        print("    | %s" % ln[:190])
    marks = ("model loaded", "listening", "slot debug", "prompt processing", "eval time",
             "print_internal", "error", "failed")
    hits = [(i + 1, ln) for i, ln in enumerate(text) if any(m in ln.lower() for m in ("error", "fail"))]
    print("  строк с error/fail: %d%s" % (len(hits),
          (" (первые три: %s)" % "; ".join(h[1][:90] for h in hits[:3])) if hits else ""))

    print()
    print("== 3. GPU ==")
    rc, out = sh(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total",
                  "--format=csv,noheader"])
    print("  rc=%d %s" % (rc, out.strip() or "нет вывода"))
    rc2, out2 = sh(["nvidia-smi", "--query-compute-apps=pid,used_memory,process_name",
                    "--format=csv,noheader"])
    print("  compute-apps rc=%d" % rc2)
    for ln in out2.strip().splitlines():
        print("    | %s" % ln[:160])

    print()
    print("== 4. Происхождение измеряемого exe ==")
    if not os.path.isfile(EXE):
        print("  НЕТ файла %s" % EXE)
    else:
        es = os.stat(EXE)
        h = hashlib.sha256(open(EXE, "rb").read()).hexdigest()
        print("  %s" % EXE)
        print("  размер %d Б, изменён %s, sha256(16)=%s" % (es.st_size, hm(es.st_mtime), h[:16]))
        rc3, vout = sh([EXE, "--version"])
        print("  `--version`: rc=%d %s" % (rc3, vout.strip().splitlines()[0][:150] if vout.strip() else "пусто"))
        for probe_dir in (os.path.dirname(EXE),):
            dlls = [f for f in os.listdir(probe_dir) if f.endswith(".dll")]
            newmost = max((os.path.getmtime(os.path.join(probe_dir, f)) for f in dlls), default=0)
            print("  dll рядом: %d шт., самый свежий %s" % (len(dlls), hm(newmost) if newmost else "?"))
    print()
    print("  Альтернативные носители llama-server в стенде (свежие build-деревья):")
    for base in (os.path.join(ROOT, "llama.cpp"), os.path.join(ROOT, "engine", "third_party", "strata-llama")):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            cand = os.path.join(base, name, "bin", "llama-server.exe")
            if name.startswith("build") and os.path.isfile(cand):
                cs = os.stat(cand)
                print("    %-34s %12d Б  %s" % (os.path.join(os.path.basename(base), name),
                                                cs.st_size, hm(cs.st_mtime)))
    bdt = os.path.join(ROOT, "artifacts", "build-dir.txt")
    if os.path.isfile(bdt):
        print("  носитель штатного пути сборки (`artifacts/build-dir.txt`): %s"
              % open(bdt, encoding="utf-8", errors="replace").read().strip()[:200])
    else:
        found = []
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, "artifacts")):
            for f in filenames:
                if f == "build-dir.txt":
                    found.append(os.path.join(dirpath, f))
            if len(found) > 5:
                break
        print("  `artifacts/build-dir.txt`: %s" % ("; ".join(found[:5]) if found else "не найден"))

    print()
    print("== 5. Реестры git для полей носителя ==")
    for label, repo in (("engine", os.path.join(ROOT, "engine")), ("llama.cpp", os.path.join(ROOT, "llama.cpp")),
                        ("engine/third_party/llama.cpp (откуда exe)", os.path.join(ROOT, "engine", "third_party", "llama.cpp"))):
        rc4, out4 = sh(["git", "-C", repo, "log", "-1", "--format=%h %ad %s", "--date=format:%d.%m %H:%M"])
        rc5, out5 = sh(["git", "-C", repo, "ls-files", "ggml/src/ggml-cuda/mmq.cuh"])
        print("  %-42s HEAD=%s" % (label, (out4.strip() or "rc=%d" % rc4)[:110]))
        print("  %-42s tracked mmq.cuh: %s" % ("", out5.strip() or "нет (дерево не версионируется здесь)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
