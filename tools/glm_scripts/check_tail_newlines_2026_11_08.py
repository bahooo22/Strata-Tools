r"""Последние байты базовых дампов и правленных текстов: где теряется финальный перевод строки.

    python check_tail_newlines_2026_11_08.py

Зачем. В отчёте pr-patch-build по tests/CMakeLists.txt моя собственная раскладка диффа дала +3/-3,
а git после применения патча - 2/2. Разница в 1 строку живёт на конце файла: difflib не печатает
маркер "\ No newline at end of file", и если база кончается без \n, а новый текст с \n, то ровная
строка endif() считается изменённой, а патч молча дописывает перевод строки. Для PR это не косметика:
editorconfig-checker в CI llama.cpp требует финальный перевод строки (коммит 70d6f1b06e в этом же PR
добавлял его к новому тесту), поэтому состояние конца файла надо видеть, а не угадывать.

Печать в консоль - ASCII: виндовская консоль переиначивает кириллицу, а здесь нужны только цифры.
"""
from __future__ import annotations

import pathlib
import re
import sys

TMP = pathlib.Path(r"E:\tmp")
FILES = {
    "ggml-cuda.cu": "dump-ggml_src_ggml-cuda_ggml-cuda.cu",
    "ggml-backend.cpp": "dump-ggml_src_ggml-backend.cpp",
    "llama-context.cpp": "dump-src_llama-context.cpp",
    "tests/CMakeLists.txt": "dump-tests_CMakeLists.txt",
    "test-cuda-upload-stream.cpp": "dump-tests_test-cuda-upload-stream.cpp",
    "docs/build.md": "cmp-ll-docs_build.md",
    "q36_engine.cu": "wire-bahooo22_Strata-pr-fa-mma-src_qwen35_q36_engine.cu",
    "q36_fa.cuh": "cmp-src_qwen35_q36_fa.cuh",
    "docs/research/fa-attention.md": "cmp-docs_research_fa-attention.md",
    "docs/research/fa-attention.ru.md": "cmp-docs_research_fa-attention.ru.md",
}
CR = re.compile(r"\r")
NL = bytes([10])


def main() -> int:
    bad = 0
    rows = []
    for label, name in FILES.items():
        p = TMP / name
        if not p.exists():
            print(f"{label}: MISSING {name}")
            bad += 1
            continue
        raw = p.read_bytes()
        tail = raw[-40:]
        cr = len(CR.findall(raw.decode("utf-8", "replace")))
        print(f"{label}: bytes={len(raw)} final_nl={raw.endswith(NL)} "
              f"CR={cr} tail={tail!r}")
        rows.append((label, len(raw), raw.endswith(NL), cr, tail))
    u8 = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session"
                      r"\tail-newlines-2026-11-08.md")
    lines = ["# Финальные переводы строки в базовых дампах (снимок 2026-11-08)", "",
             "Мера: последние 40 байт каждого дампа head-версии, есть ли финальный `\\n`, число `\\r`.",
             "Нужно потому, что difflib не печатает маркер `\\ No newline at end of file`, и ровно поэтому",
             "моя раскладка диффа по `tests/CMakeLists.txt` дала +3/-3 против git-numstat 2/2.", ""]
    for label, n, nl, cr, tail in rows:
        lines.append("- `%s`: %d байт, финальный `\\n` = %s, `\\r` = %d, конец файла: `%r`"
                     % (label, n, nl, cr, tail))
    u8.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("report: %s rc=%d" % (u8, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
