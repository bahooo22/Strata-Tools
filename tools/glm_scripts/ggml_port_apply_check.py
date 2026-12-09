"""Гейт применимости ggml-6c01da62.patch к базе 27101229 на КОПИИ в E:/tmp.

Рабочее дерево C:/Projects/Strata-3060Ti/engine не редактируется: файлы берутся из git show и
складываются в E:/tmp/ggml-port-check/work по тем же относительным путям, там же и применяется.
Отдельный режим --tree делает в настоящем дереве только read-only `git apply --check` - он ничего
не записывает, а нужен потому, что файлы дерева это CRLF, а копия из git show это LF.

Контроли:
  1) git apply --check -p1 -> rc=0;
  2) git apply --stat -> сходимость +N/-M;
  3) git apply -p1 -> rc=0 и ПОФАЙЛОВЫЕ счётчики портированных мест по факту;
  4) та же мерка на копии ДО патча обязана дать ожидание «до» (26 голых вызовов, 0 портированных) -
     иначе счётчик пуст и ничего не проверяет;
  5) EOL: CR-строки меряются до и после apply, чтобы вывод про переносы относился к конкретному шагу;
  6) саботаж: повторный --check по уже применённому патчу обязан отказать (иначе патч идемпотентен-вреден);
  7) саботаж: патч с изменённым контекстом обязан отказать на --check.
"""

import os
import re
import shutil
import subprocess
import sys

ENGINE = "C:/Projects/Strata-3060Ti/engine"
BASE = "27101229"
PATCH = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-fixes/ggml-6c01da62.patch"
ROOT = "E:/tmp/ggml-port-check"
WORK = os.path.join(ROOT, "work")

PATHS = ["src/prefill/moe_mmq.cu", "src/prefill/mmq_kq_lib.cu",
         "src/prefill/mmq_nvfp4_w4a4.cu", "src/prefill/mmq_nvfp4_w4a8.cu"]

# Мерки заданы литералами, а не вычислены из проверяемого текста.
# После патча: 20 GGML_PREC_Q8 в moe_mmq.cu, 4 в mmq_kq_lib.cu, 1 в mmq_nvfp4_w4a8.cu (NVFP4 W4A8 = Q8,
# в master DECL_MMQ_CASE_W4A8 нет), 0 «голых»; в mmq_nvfp4_w4a4.cu - DECL_MMQ_CASE_W4A4 + 1 GGML_PREC_Q4.
# До патча: 24 голых вызова (20 + 4) плюс 2 вызова strata_w4a4_/w4a8_mul_mat_q_case и 0 портированных.
EXPECT_Q8_AFTER = {"moe_mmq.cu": 20, "mmq_kq_lib.cu": 4, "mmq_nvfp4_w4a8.cu": 1, "mmq_nvfp4_w4a4.cu": 0}
EXPECT_Q8_BEFORE = {"moe_mmq.cu": 0, "mmq_kq_lib.cu": 0, "mmq_nvfp4_w4a8.cu": 0, "mmq_nvfp4_w4a4.cu": 0}
EXPECT_BARE_AFTER = 0
EXPECT_BARE_BEFORE = 24
EXPECT_STRATA_AFTER = 0
EXPECT_STRATA_BEFORE = 2
EXPECT_Q4_AFTER = 1     # в w4a4
EXPECT_Q4_BEFORE = 0
EXPECT_W4A4_DECL_AFTER = 1
EXPECT_W4A4_DECL_BEFORE = 0

# все мерки с левой границей слова: без неё strata_w4a8_mul_mat_q_case<X, GGML_PREC_Q8>(...) засчитался бы
# и как mul_mat_q_case<X, GGML_PREC_Q8>(...) - то есть счётчик показал бы то, чего в файле нет
Q8_RX = re.compile(r"(?<![A-Za-z0-9_])mul_mat_q_case<[A-Z0-9_]+, GGML_PREC_Q8>\(ctx, a, s\)")
Q4_RX = re.compile(r"(?<![A-Za-z0-9_])mul_mat_q_case<GGML_TYPE_NVFP4, GGML_PREC_Q4>\(ctx, a, s\)")
BARE_RX = re.compile(r"(?<![A-Za-z0-9_])mul_mat_q_case<[A-Z0-9_]+>\(ctx, a, s\)")
STRATA_RX = re.compile(r"(?<![A-Za-z0-9_])strata_w4a[48]_mul_mat_q_case<[A-Z0-9_]+>\(ctx, a, s\)")
# якорь с $ на Windows ловит и LF, и CRLF: мерка не должна зависеть от переносов (EOL меряется отдельно)
W4A4_DECL_RX = re.compile(r"^DECL_MMQ_CASE_W4A4\(GGML_TYPE_NVFP4\);[ \t]*\r?$", re.M)
W4A8_DECL_RX = re.compile(r"^DECL_MMQ_CASE\(GGML_TYPE_NVFP4\);[ \t]*\r?$", re.M)


def run(args, cwd=None):
    res = subprocess.run(args, cwd=cwd, capture_output=True)
    return res.returncode, res.stdout.decode("utf-8", "replace"), res.stderr.decode("utf-8", "replace")


def git_show(path):
    rc, out, err = run(["git", "-C", ENGINE, "show", f"{BASE}:{path}"])
    if rc != 0:
        raise SystemExit(f"FAIL git show {path}: rc={rc} {err[:200]}")
    return out


def reset_workdir():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    for path in PATHS:
        dst = os.path.join(WORK, *path.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="") as fh:
            fh.write(git_show(path))


def counts():
    got = {"q8": {}, "q4": 0, "bare": 0, "strata": 0, "w4a4_decl": 0, "w4a8_decl": 0}
    for path in PATHS:
        with open(os.path.join(WORK, *path.split("/")), encoding="utf-8", newline="") as fh:
            text = fh.read()
        name = os.path.basename(path)
        got["q8"][name] = len(Q8_RX.findall(text))
        got["bare"] += len(BARE_RX.findall(text))
        got["strata"] += len(STRATA_RX.findall(text))
        if name == "mmq_nvfp4_w4a4.cu":
            got["q4"] = len(Q4_RX.findall(text))
            got["w4a4_decl"] = len(W4A4_DECL_RX.findall(text))
        if name == "mmq_nvfp4_w4a8.cu":
            got["w4a8_decl"] = len(W4A8_DECL_RX.findall(text))
    return got


def fmt(g):
    return ("q8[" + " ".join(f"{k}={v}" for k, v in g["q8"].items()) + "] "
            f"q4={g['q4']} bare={g['bare']} strata={g['strata']} w4a4_decl={g['w4a4_decl']} "
            f"w4a8_decl={g['w4a8_decl']}")


def diff_vs(g, exp_q8, exp_bare, exp_q4, exp_w4a4_decl, exp_strata):
    bad = []
    for k, e in exp_q8.items():
        if g["q8"].get(k, 0) != e:
            bad.append(f"q8[{k}]={g['q8'].get(k, 0)} ожидалось {e}")
    if g["bare"] != exp_bare:
        bad.append(f"bare={g['bare']} ожидалось {exp_bare}")
    if g["strata"] != exp_strata:
        bad.append(f"strata={g['strata']} ожидалось {exp_strata}")
    if g["q4"] != exp_q4:
        bad.append(f"q4={g['q4']} ожидалось {exp_q4}")
    if g["w4a4_decl"] != exp_w4a4_decl:
        bad.append(f"w4a4_decl={g['w4a4_decl']} ожидалось {exp_w4a4_decl}")
    if g["w4a8_decl"] != 1:
        bad.append(f"w4a8_decl={g['w4a8_decl']} ожидалось 1 (DECL_MMQ_CASE NVFP4 = Q8-инстанс)")
    return bad


def eol_report(tag):
    parts, total = [], 0
    for path in PATHS:
        with open(os.path.join(WORK, *path.split("/")), encoding="utf-8", newline="") as fh:
            n = fh.read().count("\r\n")
        total += n
        parts.append(f"{os.path.basename(path)}={n}")
    print(f"EOL {tag}: CR-строк {total} ({', '.join(parts)})")
    return total



def main():
    if not os.path.isfile(PATCH):
        raise SystemExit(f"FAIL: нет патча {PATCH}")
    if "--tree" in sys.argv:
        return tree_check()
    if "--selftest" in sys.argv:
        return selftest()

    reset_workdir()
    eol_before = eol_report("до apply")
    g0 = counts()
    print("до патча: " + fmt(g0))
    bad0 = diff_vs(g0, EXPECT_Q8_BEFORE, EXPECT_BARE_BEFORE, EXPECT_Q4_BEFORE,
                   EXPECT_W4A4_DECL_BEFORE, EXPECT_STRATA_BEFORE)
    if bad0:
        print("FAIL (копия не соответствует базе 27101229): " + "; ".join(bad0))
        return 1

    rc, out, err = run(["git", "apply", "--check", "-p1", PATCH], cwd=WORK)
    print(f"apply --check rc={rc}")
    if rc != 0:
        print("stderr: " + err.strip()[:600])
        return 1
    rc2, out2, err2 = run(["git", "apply", "-p1", "--stat", PATCH], cwd=WORK)
    print(f"apply --stat rc={rc2} " + (out2.strip().splitlines()[-1] if out2.strip() else err2.strip()[:200]))
    rc3, _o3, err3 = run(["git", "apply", "-p1", PATCH], cwd=WORK)
    print(f"apply rc={rc3}")
    if rc3 != 0:
        print("stderr: " + err3.strip()[:600])
        return 1
    eol_after = eol_report("после apply")
    print(f"EOL: CR-строк, добавленных шагом git apply: {eol_after - eol_before:+d}")

    got = counts()
    print("после патча: " + fmt(got))
    bad = diff_vs(got, EXPECT_Q8_AFTER, EXPECT_BARE_AFTER, EXPECT_Q4_AFTER,
                  EXPECT_W4A4_DECL_AFTER, EXPECT_STRATA_AFTER)
    if bad:
        print("FAIL: " + "; ".join(bad))
        return 1
    # саботаж: повторное применение уже применённого патча должно отказать
    rc4, _o4, _e4 = run(["git", "apply", "--check", "-p1", PATCH], cwd=WORK)
    print(f"re-apply --check rc={rc4} (ожидался ненулевой)")
    if rc4 == 0:
        print("FAIL: саботаж не сработал - патч применился повторно")
        return 1
    print(f"OK: копия {WORK}, дерево движка не тронуто")
    return 0


def selftest():
    reset_workdir()
    rc, _o, _e = run(["git", "apply", "--check", "-p1", PATCH], cwd=WORK)
    assert rc == 0, f"эталонный --check дал rc={rc}"
    bad = PATCH + ".bad"
    with open(PATCH, encoding="utf-8", newline="") as fh:
        text = fh.read()
    with open(bad, "w", encoding="utf-8", newline="") as fh:
        fh.write(text.replace("case GGML_TYPE_Q8_0:", "case GGML_TYPE_QXXX_0:", 1))
    rc2, _o2, _e2 = run(["git", "apply", "--check", "-p1", bad], cwd=WORK)
    os.remove(bad)
    assert rc2 != 0, "САБОТАЖ НЕ СРАБОТАЛ: патч с битым контекстом принят"
    # живость мерки: ожидания «после» на копии БЕЗ патча обязаны рассыпаться
    miss = diff_vs(counts(), EXPECT_Q8_AFTER, EXPECT_BARE_AFTER, EXPECT_Q4_AFTER,
                   EXPECT_W4A4_DECL_AFTER, EXPECT_STRATA_AFTER)
    assert miss, "САБОТАЖ НЕ СРАБОТАЛ: ожидания «после» зелёные на неприменённой копии"
    print("SELFTEST OK:\n  эталонный --check rc=0\n  саботаж: битый контекст -> отказ\n"
          f"  саботаж: мерка живая (на копии без патча {len(miss)} несовпадений)")
    return 0


def tree_check():
    """Read-only --check в самом дереве движка: git apply --check ничего не записывает.

    Нужно потому, что файлы рабочего дерева - CRLF (core.autocrlf=true), а копия из git show - LF:
    вывод о применимости должен относиться и к настоящему дереву.
    """
    rc, out, err = run(["git", "-C", ENGINE, "apply", "--check", "-p1", PATCH])
    print(f"tree apply --check rc={rc}")
    if out.strip():
        print("stdout: " + out.strip()[:600])
    if err.strip():
        print("stderr: " + err.strip()[:600])
    _rc, status, _e = run(["git", "-C", ENGINE, "status", "--porcelain", "--"] + PATHS)
    print("git status по 4 файлам после --check: " + (repr(status) if status.strip() else "чисто"))
    return 0 if rc == 0 else 1



if __name__ == "__main__":
    sys.exit(main())
