"""Генератор патч-порта ggml 6c01da62 в prefill-файлы движка Strata.

Только чтение дерева: база берётся из git show 27101229:<path>, патч пишется в
glm/2026-11-05_session/pr-fixes/. Никаких git-записей и правок рабочего дерева.

Замены (по заданию [3]):
  (а) src/prefill/moe_mmq.cu   - mul_mat_q_case<T>(ctx, a, s) -> <T, GGML_PREC_Q8>
  (б) src/prefill/mmq_kq_lib.cu - то же для Q4_K/Q5_K/Q5_1/Q6_K
  (в) src/prefill/mmq_nvfp4_w4a4.cu - DECL_MMQ_CASE -> DECL_MMQ_CASE_W4A4, вызов с GGML_PREC_Q4
  (г) src/prefill/mmq_nvfp4_w4a8.cu - DECL_MMQ_CASE остаётся (Q8), вызов с GGML_PREC_Q8

Гейты: ожидаемое число замен на файл - литерал в EXPECT (не счёт из самого текста), иначе rc=1;
хунки считаются построчно, поэтому в дифф не попадают идентичные строки-соседи.
"""

import os
import re
import subprocess
import sys

ENGINE = "C:/Projects/Strata-3060Ti/engine"
BASE = "27101229"
OUT = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/pr-fixes/ggml-6c01da62.patch"

Q8_RX = re.compile(r"mul_mat_q_case<([A-Z0-9_]+)>\(ctx, a, s\)")

# Ожидаемое число изменённых строк на файл. Литералы: если база съедет, мерка должен увидеть это сам,
# а не подстроить ожидание под факт.
EXPECT = {
    "src/prefill/moe_mmq.cu": 20,
    "src/prefill/mmq_kq_lib.cu": 4,
    "src/prefill/mmq_nvfp4_w4a4.cu": 2,
    "src/prefill/mmq_nvfp4_w4a8.cu": 1,
}

CTX = 3  # строк контекста с каждой стороны hunk'а


def git_show(path):
    res = subprocess.run(["git", "-C", ENGINE, "show", f"{BASE}:{path}"], capture_output=True)
    if res.returncode != 0:
        raise SystemExit(f"git show {BASE}:{path} failed rc={res.returncode}: "
                         f"{res.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return res.stdout.decode("utf-8", "surrogateescape")


def apply_rules(path, text, log):
    """Один файл: все правила, каждое с явным ожидаемым числом срабатываний."""
    rx = None
    if path in ("src/prefill/moe_mmq.cu", "src/prefill/mmq_kq_lib.cu"):
        rules = [(Q8_RX, r"mul_mat_q_case<\1, GGML_PREC_Q8>(ctx, a, s)", "q8-calls")]
    elif path == "src/prefill/mmq_nvfp4_w4a4.cu":
        rules = [
            (re.compile(r"^DECL_MMQ_CASE\(GGML_TYPE_NVFP4\);$", re.M),
             "DECL_MMQ_CASE_W4A4(GGML_TYPE_NVFP4);", "decl-w4a4"),
            (re.compile(r"strata_w4a4_mul_mat_q_case<GGML_TYPE_NVFP4>\(ctx, a, s\)"),
             "mul_mat_q_case<GGML_TYPE_NVFP4, GGML_PREC_Q4>(ctx, a, s)", "call-q4"),
        ]
    elif path == "src/prefill/mmq_nvfp4_w4a8.cu":
        rules = [(re.compile(r"strata_w4a8_mul_mat_q_case<GGML_TYPE_NVFP4>\(ctx, a, s\)"),
                  "mul_mat_q_case<GGML_TYPE_NVFP4, GGML_PREC_Q8>(ctx, a, s)", "call-q8")]
    else:
        raise SystemExit(f"FAIL: нет правил для {path}")

    for rx, repl, label in rules:
        text, n = rx.subn(repl, text)
        log.append(f"{path} {label}: {n}")
        if n == 0:
            raise SystemExit(f"FAIL {path} {label}: ни одного срабатывания - база не та")
    # вызов уже с prec не должен получать второй prec
    if re.search(r"GGML_PREC_[A-Z0-9]+, GGML_PREC_", text):
        raise SystemExit(f"FAIL {path}: двойной prec-аргумент")
    return text


def split_lines(text):
    """Строки с сохранением переводов; пустой хвост после финального \n не плодит лишнюю строку."""
    lines = text.splitlines(keepends=True)
    return lines


def hunk(base, new, start, stop):
    """Unified hunk для диапазона строк [start, stop) без различий снаружи."""
    lo = max(0, start - CTX)
    hi = min(len(base), stop + CTX)
    head = f"@@ -{lo + 1},{hi - lo} +{lo + 1},{hi - lo} @@\n"
    body = []
    for i in range(lo, hi):
        if base[i] == new[i]:
            body.append(" " + base[i])
        else:
            body.append("-" + base[i])
            body.append("+" + new[i])
    return head + "".join(body)


def make_hunks(base, new, path):
    bl, nl = split_lines(base), split_lines(new)
    if len(bl) != len(nl):
        raise SystemExit(f"FAIL {path}: разное число строк ({len(bl)} vs {len(nl)}) - правки не локальны")
    changed = [i for i in range(len(bl)) if bl[i] != nl[i]]
    n = len(changed)
    if n != EXPECT[path]:
        raise SystemExit(f"FAIL {path}: изменённых строк {n}, ожидалось {EXPECT[path]}")
    groups, cur = [], [changed[0]]
    for i in changed[1:]:
        if i - cur[-1] <= 2 * CTX:
            cur.append(i)
        else:
            groups.append(cur)
            cur = [i]
    groups.append(cur)
    body = "".join(hunk(bl, nl, g[0], g[-1] + 1) for g in groups)
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n" + body, n, len(groups)


def build(log):
    files = []
    for path in EXPECT:
        base = git_show(path)
        new = apply_rules(path, base, log)
        files.append((path, base, new))
    return files


def selftest():
    """Контроли: правило ловит эталон, не схлопывает портированное, а гейты реально краснеют."""
    ok = []
    etalon = "        case GGML_TYPE_Q4_K: mul_mat_q_case<GGML_TYPE_Q4_K>(ctx, a, s); break;\n"
    assert len(Q8_RX.findall(etalon)) == 1
    ok.append("rx ловит эталонный вызов")
    ported = "        case GGML_TYPE_Q4_K: mul_mat_q_case<GGML_TYPE_Q4_K, GGML_PREC_Q8>(ctx, a, s); break;\n"
    assert len(Q8_RX.findall(ported)) == 0
    ok.append("rx не схлопывает уже портированный вызов (нет двойного prec)")
    other = "    mul_mat_q_case<GGML_TYPE_Q8_0>(ctx, args, stream);\n"
    assert len(Q8_RX.findall(other)) == 0
    ok.append("rx привязан к (ctx, a, s) и не трогает другие сигнатуры")

    # саботаж 1: база без вызовов -> apply_rules выходит с rc, а не пишет пустой патч
    try:
        apply_rules("src/prefill/mmq_kq_lib.cu", "// пусто\n", [])
        raise AssertionError("САБОТАЖ НЕ СРАБОТАЛ: ноль срабатываний прошёл молча")
    except SystemExit as e:
        assert "ни одного срабатывания" in str(e)
        ok.append("саботаж: пустая база -> выход с rc=1")

    # саботаж 2: лишняя изменённая строка против EXPECT -> hunk-гейт краснеет
    base = "line0\nline1\nline2\nline3\nline4\nline5\nline6\nline7\nline8\nline9\nline10\n"
    new = base.replace("line1\n", "CHANGED1\n").replace("line9\n", "CHANGED9\n")
    try:
        make_hunks(base, new, "src/prefill/mmq_nvfp4_w4a8.cu")  # EXPECT там 1, а изменено 2
        raise AssertionError("САБОТАЖ НЕ СРАБОТАЛ: расхождение с EXPECT не поймано")
    except SystemExit as e:
        assert "ожидалось 1" in str(e)
        ok.append("саботаж: число изменённых строк против EXPECT")

    # саботаж 3: правка меняет длину файла -> гейт локальности
    try:
        make_hunks(base, base + "extra\n", "src/prefill/mmq_nvfp4_w4a8.cu")
        raise AssertionError("САБОТАЖ НЕ СРАБОТАЛ: вставка строки не поймана")
    except SystemExit as e:
        assert "не локальны" in str(e)
        ok.append("саботаж: вставка/удаление строки -> выход")

    # контроль формата: два далёких изменения = 2 hunk'а, два соседних = 1 hunk (EXPECT w4a4 = 2)
    far, n_far, h_far = make_hunks(base, base.replace("line1\n", "C1\n").replace("line9\n", "C2\n"),
                                   "src/prefill/mmq_nvfp4_w4a4.cu")
    near, n_near, h_near = make_hunks(base, base.replace("line1\n", "C1\n").replace("line2\n", "C2\n"),
                                      "src/prefill/mmq_nvfp4_w4a4.cu")
    assert (n_far, h_far) == (2, 2), (n_far, h_far)
    assert (n_near, h_near) == (2, 1), (n_near, h_near)
    assert far.count("-line1\n") == 1 and far.count("+C1\n") == 1 and " line0\n" in far
    ok.append("формат: далёкие изменения -> 2 hunk'а, соседние -> 1, контекст по 3 строки")
    print("SELFTEST OK:\n  " + "\n  ".join(ok))
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    log = []
    files = build(log)
    patch, tot, hunks = "", 0, 0
    for path, base, new in files:
        body, n, h = make_hunks(base, new, path)
        patch += body
        tot += n
        hunks += h
    if not patch.strip():
        raise SystemExit("FAIL: патч пуст")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(patch)
    plus = sum(1 for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    minus = sum(1 for ln in patch.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    if plus != minus or plus != tot:
        raise SystemExit(f"FAIL: дифф несбалансирован +{plus}/-{minus} при {tot} изменениях")
    print(" ".join(log))
    print(f"files {len(files)} hunks {hunks} +{plus}/-{minus} -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
