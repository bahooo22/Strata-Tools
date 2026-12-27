#!/usr/bin/env python
"""collect_tools.py — собрать весь текстовый инструментарий проекта Strata в C:/Projects/Strata-Tools.

Источники: glm/scripts, C:/Projects/Strata-3060Ti/{tools,harness,scripts,engine/docs/tools}, tmp-скрипты.
Только текст и код; логи/данные/бинарники/архивы исключаются; файлы >1.5 МБ пропускаются; __pycache__ пропускается.
"""
import pathlib
import re
import shutil

DST = pathlib.Path(r"C:/Projects/Strata-Tools")
EXT_OK = {".py", ".sh", ".ps1", ".bat", ".cmd", ".js", ".mjs", ".json", ".md", ".yml", ".yaml",
          ".cu", ".cuh", ".cpp", ".hpp", ".h", ".c", ".txt", ".mmd"}
EXT_NO = {".log", ".jsonl", ".bundle", ".zip", ".pack", ".png", ".jpg", ".exe", ".dll", ".bin", ".pdb", ".gguf"}
SOURCES = {
    "glm_scripts": pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts"),
    "project_tools": pathlib.Path(r"C:/Projects/Strata-3060Ti/tools"),
    "project_harness": pathlib.Path(r"C:/Projects/Strata-3060Ti/harness"),
    "project_scripts": pathlib.Path(r"C:/Projects/Strata-3060Ti/scripts"),
    "engine_docs_tools": pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/docs/tools"),
    "project_tmp": pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp"),
}
MAXB = 1_500_000
already = set()
for p in DST.rglob("*"):
    if p.is_file():
        already.add(p.name.lower())


STRATA = re.compile(r"strata|qwen4|qwen36|q36|q4lite|q4_lite|dflash2|df2|qwen3\.6|iq4_xs|iq2_|iq3_|super-chunk|"
                    r"humaneval|mbpp|gsm8k|math500|ctx_bench|general_bench|heplus|refusal|bench|accept|merge|workflow|"
                    r"build_strata|native.expert|expert.cache|kv.resident|ple.gguf|"
                    r"nemotron|nemo_|nem_|w13_|w25_|refactor_|up4_", re.I)


def keep(path: pathlib.Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:4000]
    except Exception:
        return False
    if not STRATA.search(path.name) and not STRATA.search(head):
        return False
    if path.suffix.lower() in EXT_NO or path.suffix.lower() not in EXT_OK:
        return False
    try:
        if path.stat().st_size > MAXB:
            return False
        head = path.read_bytes()[:200]
    except Exception:
        return False
    if b"\x00" in head:
        return False
    return True


def main():
    total = 0
    skipped_dup = 0
    for name, src in SOURCES.items():
        if not src.is_dir():
            print("skip missing", src)
            continue
        base = DST / "tools" / name
        for f in src.rglob("*"):
            if not f.is_file():
                continue
            rel = f.relative_to(src)
            if name == "project_tmp" and len(rel.parts) > 2:
                continue
            if "__pycache__" in rel.parts or ".git" in rel.parts:
                continue
            if not keep(f):
                continue
            dest = base / rel
            if dest.exists():
                continue
            if f.name.lower() in already:
                skipped_dup += 1          # то же имя уже есть (канон важнее копий)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
            already.add(f.name.lower())
            total += 1
    print("copied", total, "skipped-dup", skipped_dup)


if __name__ == "__main__":
    main()
