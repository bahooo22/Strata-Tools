#!/usr/bin/env python3
"""Генерация патча heretic-q4k-down из фактических строк дерева (а не перепечаткой).

Якоря ищутся по СОДЕРЖАНИЮ, а не по номерам строк, поэтому патч не разъезжается, если рядом
что-то сдвинули. Правки:
  1) src/kernels/cuda/iq_kernels.cu: в обе ветки #define STRATA_D_FMTS(X) вставляется X(12)
     (Q4_K down) и после комментария "Q5_K / Q6_K downs" добавляется строка с причиной;
  2) src/kernels/native_grouped_parity.cpp: в список down-типов {20, 23, 42, 7, 8, 6} добавляется 12.
Вывод — unified diff (-p1) на stdout или в файл (--out). Файлы дерева не меняются.
--selftest: контроль на порванном входе (без X(12)-якоря скрипт обязан выйти с rc=1).
Запуск: python make_heretic_q4k_patch.py [--out <patch>] [--root <engine>] [--selftest]
"""
import argparse
import difflib
import pathlib
import sys

D_FMTS_KEY = "#define STRATA_D_FMTS(X) "
D_FMTS_NEED = "X(6) X(2)"
D_FMTS_WITH = "X(6) X(12) X(2)"
D_COMMENT_KEY = "// Q5_K / Q6_K downs:"
REASON = ("// Q4_K as well: heretic's down experts are Q4_K; without 12 here d_qk(12)=0 "
          "and STRATA_DOWN reaches its exit(1)")
PARITY_OLD = "for (int dt : {20, 23, 42, 7, 8, 6}) check(gu, dt, 512, 256, s, rng);"
PARITY_NEW = "for (int dt : {20, 23, 42, 7, 8, 6, 12}) check(gu, dt, 512, 256, s, rng);"
PARITY_TAIL_OLD = "// STRATA_D_FMTS (6 = Q5_0: UD-IQ4_XS / Q3_K_XL); IQ4_XS: n_ff % 256"
PARITY_TAIL_NEW = "// STRATA_D_FMTS (6 = Q5_0: UD-IQ4_XS / Q3_K_XL, 12 = Q4_K: heretic); IQ4_XS: n_ff % 256"


def edit_cu(text):
    """Возвращает (old_lines, new_lines) для iq_kernels.cu; падает, если якорей нет."""
    lines = text.splitlines(keepends=True)
    out = []
    n_df = n_com = 0
    for line in lines:
        if line.startswith(D_FMTS_KEY):
            if D_FMTS_WITH in line:
                sys.exit("[FAIL] iq_kernels.cu: X(12) уже в STRATA_D_FMTS — патч применён заранее")
            if D_FMTS_NEED not in line:
                sys.exit("[FAIL] iq_kernels.cu: в STRATA_D_FMTS нет пары X(6) X(2) — список изменился")
            n_df += 1
            out.append(line.replace(D_FMTS_NEED, D_FMTS_WITH, 1))
            continue
        out.append(line)
        if line.startswith(D_COMMENT_KEY):
            n_com += 1
            nl = "\n" if line.endswith("\n") else ""
            out.append(REASON + nl)
    if (n_df, n_com) != (2, 1):
        sys.exit(f"[FAIL] iq_kernels.cu: якорей найдено {n_df} STRATA_D_FMTS и {n_com} комментариев, "
                 f"ожидалось 2 и 1")
    return lines, out


def edit_parity(text):
    lines = text.splitlines(keepends=True)
    out = []
    hits = 0
    for line in lines:
        if PARITY_OLD in line:
            if PARITY_TAIL_OLD not in line:
                sys.exit("[FAIL] native_grouped_parity.cpp: цикл найден, а хвост-комментарий другой")
            hits += 1
            out.append(line.replace(PARITY_OLD, PARITY_NEW, 1).replace(PARITY_TAIL_OLD, PARITY_TAIL_NEW, 1))
            continue
        out.append(line)
    if hits != 1:
        sys.exit(f"[FAIL] native_grouped_parity.cpp: цикл down-типов найден {hits} раз, ожидалось 1")
    return lines, out


def build(root):
    cu = pathlib.Path(root) / "src/kernels/cuda/iq_kernels.cu"
    par = pathlib.Path(root) / "src/kernels/native_grouped_parity.cpp"
    for f in (cu, par):
        if not f.is_file():
            sys.exit(f"[FAIL] нет файла: {f}")
    cu_old, cu_new = edit_cu(cu.read_text(encoding="utf-8"))
    par_old, par_new = edit_parity(par.read_text(encoding="utf-8"))
    diff = []
    for rel, old, new in (("src/kernels/cuda/iq_kernels.cu", cu_old, cu_new),
                          ("src/kernels/native_grouped_parity.cpp", par_old, par_new)):
        diff += list(difflib.unified_diff(old, new, fromfile=f"a/{rel}", tofile=f"b/{rel}", lineterm=""))
    return "".join(l if l.endswith("\n") else l + "\n" for l in diff)


def selftest():
    """Контроль: на входе без якоря генератор обязан упасть, а не выдать пустой/тихий патч."""
    good = D_COMMENT_KEY + " text\n#ifdef X\n" + D_FMTS_KEY + "X(20) " + D_FMTS_NEED + "\n#endif\n"
    try:
        edit_cu(good)
    except SystemExit as e:
        print(f"selftest ok: без второй ветки STRATA_D_FMTS выход rc={e.code}")
    else:
        sys.exit("[SELFTEST FAIL] генератор проглотил неполный вход")
    try:
        edit_parity("nothing here\n")
    except SystemExit as e:
        print(f"selftest ok: паритет без цикла -> rc={e.code}")
    else:
        sys.exit("[SELFTEST FAIL] генератор паритета проглотил пустой вход")
    cu_old, cu_new = edit_cu(good.replace(D_FMTS_KEY + "X(20) ", D_FMTS_KEY + "X(20) ", 1)
                             + D_FMTS_KEY + "X(13) " + D_FMTS_NEED + "\n")
    if sum(1 for a, b in zip(cu_old, cu_new) if a != b) == 0:
        sys.exit("[SELFTEST FAIL] правка не изменила ни одной строки")
    print("selftest ok: обе ветки меняются")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--root", default=r"C:\Projects\Strata-3060Ti\engine")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return
    text = build(args.root)
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"патч записан: {args.out} ({len(text.encode('utf-8'))} байт, "
              f"{text.count(chr(10))} строк, hunks={text.count(chr(10) + '@@')})")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
