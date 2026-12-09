#!/usr/bin/env python3
r"""Патч к черновикам bat-скриптов llama: укладка пути и --n-cpu-moe по первичнику.

Что за правила (первичники — живые файлы дерева, не моя оценка):
  R1 all     : SERVER задаётся через ROOT=%~dp0.., как в run_llama_fast_*.bat и в принятых
               harness/scripts/run_llama_heretic-q4km_*.bat. Абсолютный путь в черновике
               привязывает запуск к одному носителю.
  R2 heretic : --n-cpu-moe по лесенке живых heretic-скриптов того же окна и той же модели
               (64k 26->28, 96k 28->30, 160k 32->30). Черновик на 64k противоречил
               собственному комментарию: optimum heretic Q4_K_M = 28
               (glm/2026-11-08_session/second-grid-sources.md:156).
  R3 hauhaucs: IQ4_XS 17.44 ГиБ - тот же размер, что и модель эталона, поэтому окно берётся
               по лесенке run_llama_fast_* (64k 26->28, 96k 28->30); 160k остаётся 32,
               на 160k измеренной точки нет ни у эталона, ни у черновика.
  llmfan Q5_K_S не трогается: 32 - единственное измеренное значение для этого кванта
  (second-grid-sources.md:221, :253), подменять его лесенкой более лёгкого кванта нельзя.

Комментарий в строке 3 (там же продублирован --n-cpu-moe) правится вместе с флагом.

Запуск: python make_bat_drafts_patch.py [--dir ЧЕРНОВИКИ] [--out ПАТЧ] [--apply-to КОПИЮ]
Саботаж-контроль: --selftest проверяет, что правило R2 не трогает llmfan, идемпотентно,
не ломает -ub/-ctk/--alias и что ROOT-укладка не появляется дважды.
"""
import argparse
import difflib
import pathlib
import re
import sys

DRAFTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
ABS_SERVER = r'set "SERVER=C:\Projects\Strata-3060Ti\llama-master\build-master\bin\llama-server.exe"'
ROOT_LINES = ('set "ROOT=%~dp0.."\r\n'
              'set "SERVER=%ROOT%\\..\\llama-master\\build-master\\bin\\llama-server.exe"')
NC_RE = re.compile(r"(--n-cpu-moe )(\d+)")
# окно из имени файла: run_llama_<модель>_<окно>.bat
WIN_RE = re.compile(r"_(\d+k)\.bat$")
LADDER = {
    "heretic-q4km": {"64k": 28, "80k": 28, "96k": 30, "128k": 30, "160k": 30},
    "hauhaucs-iq4xs": {"64k": 28, "96k": 30},
}


def family(name):
    for fam in LADDER:
        if fam in name:
            return fam
    return None


def fix(text, name):
    """Текст батника после правил; идемпотентен - второй проход ничего не меняет."""
    out = text
    if ABS_SERVER in out and 'set "ROOT=%~dp0.."' not in out:
        out = out.replace(ABS_SERVER, ROOT_LINES)
    fam, win = family(name), (WIN_RE.search(name) or [None, None])[1]
    want = (LADDER.get(fam) or {}).get(win) if fam and win else None
    if want:
        # правим только число в строках запуска и в rem-комментарии, где флаг продублирован
        out = NC_RE.sub(lambda m: m.group(1) + str(want), out)
    return out


def read_raw(path):
    """Чтение БЕЗ universal newlines: батники в CRLF, а read_text молча съедает \r,
    и патч перестал бы совпадать с файлом (поймано саботаж-контролем меры)."""
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def rows_of(text):
    """Строки с сохранённым \r: difflib тогда печатает диф, у которого каждая строка тела
    ровно как в файле, и patch -p0 проходит по CRLF-файлу."""
    parts = text.split("\n")
    return [p for p in parts[:-1]] if parts and parts[-1] == "" else parts


def build_patch(drafts, fixed_dir=None):
    chunks, touched, changed_nc = [], 0, 0
    for dp in sorted(drafts.glob("run_llama_*.bat")):
        old = read_raw(dp)
        new = fix(old, dp.name)
        if fixed_dir:
            with open(fixed_dir / dp.name, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        if old == new:
            continue
        if NC_RE.search(old) and NC_RE.search(old).group(2) != NC_RE.search(new).group(2):
            changed_nc += 1
        touched += 1
        rel = dp.as_posix()
        chunks.append("\n".join(difflib.unified_diff(
            rows_of(old), rows_of(new), fromfile=rel, tofile=rel, lineterm="")) + "\n")
    return "".join(chunks), touched, changed_nc


def selftest():
    bad = 0
    base = ('@echo off\r\nrem KV q4_0, FA on, pinned (--load-mode none), --n-cpu-moe 26, -ub 2048.\r\n'
            'setlocal\r\nset "CUDA_DIR=F:\\CUDA\\cuda-13.3"\r\n' + ABS_SERVER + '\r\n'
            'set "MODEL=D:\\Strata\\models\\x.gguf"\r\n'
            '"%SERVER%" -m "%MODEL%" -c 65536 --n-cpu-moe 26 -ngl 99 ^\r\n'
            '  -ctk q4_0 -ctv q4_0 -fa on -ub 2048 -b 2048 --load-mode none ^\r\n'
            '  --host 127.0.0.1 --port 8081 -t 6 -tb 8 --alias heretic-q4km-64k\r\n')
    h = fix(base, "run_llama_heretic-q4km_64k.bat")
    if h.count('set "ROOT=%~dp0.."') != 1 or ABS_SERVER in h:
        print("selftest: ROOT-укладка не появилась или абсолютный путь остался"); bad += 1
    if NC_RE.findall(h) != [("--n-cpu-moe ", "28"), ("--n-cpu-moe ", "28")]:
        print(f"selftest: heretic 64k не сведён к 28 в флаге и в комментарии - {NC_RE.findall(h)}"); bad += 1
    if fix(h, "run_llama_heretic-q4km_64k.bat") != h:
        print("selftest: правило не идемпотентно (второй проход меняет файл)"); bad += 1
    if "-ub 2048" not in h or "--alias heretic-q4km-64k" not in h or "-ctk q4_0" not in h:
        print("selftest: правка задела соседние флаги"); bad += 1
    l = fix(base, "run_llama_llmfan-q5_96k.bat")
    if NC_RE.findall(l) != [("--n-cpu-moe ", "26"), ("--n-cpu-moe ", "26")]:
        print("selftest: llmfan трогать нельзя, а число изменилось"); bad += 1
    g = fix(base, "run_llama_hauhaucs-iq4xs_160k.bat")
    if NC_RE.findall(g) != [("--n-cpu-moe ", "26"), ("--n-cpu-moe ", "26")]:
        print("selftest: hauhaucs 160k изменён без измеренной точки"); bad += 1
    if g.count('set "ROOT=%~dp0.."') != 1:
        print("selftest: у hauhaucs не поправлена укладка пути"); bad += 1
    # диф обязан сохранять \r: батники в CRLF, и патч без \r не совпал бы ни с одной строкой
    tmp = pathlib.Path(r"E:\tmp\bat-patch-selftest")
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "run_llama_heretic-q4km_64k.bat").write_bytes(base.replace("\r\n", "\r\n").encode("utf-8"))
    patch, touched, changed = build_patch(tmp)
    body = [l for l in patch.split("\n") if l[:1] in (" ", "-", "+") and not l.startswith(("---", "+++"))]
    if touched != 1 or changed != 1:
        print(f"selftest: на эталонном батнике патч дал файлов {touched}, правок ncmoe {changed} (ждали 1 и 1)")
        bad += 1
    if not body or any(not l.endswith("\r") for l in body):
        print(f"selftest: диф потерял CRLF - patch -p0 по таким строкам не пройдёт: {body[:2]}")
        bad += 1
    print("selftest: OK, укладка идемпотентна, лесенка точечна, соседние флаги целы, диф в CRLF"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(DRAFTS))
    ap.add_argument("--out", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                                     r"\2026-11-08_session\profiles-drafts-bat-fix.patch")
    ap.add_argument("--apply-to", default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    drafts = pathlib.Path(a.dir)
    fixed = pathlib.Path(a.apply_to) if a.apply_to else None
    if fixed:
        fixed.mkdir(parents=True, exist_ok=True)
    patch, touched, changed = build_patch(drafts, fixed)
    pathlib.Path(a.out).write_text(patch, encoding="utf-8", newline="\n")
    print(f"патч: {a.out}  байт {len(patch.encode('utf-8'))}  "
          f"файлов затронуто {touched}  из них с правкой --n-cpu-moe {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
