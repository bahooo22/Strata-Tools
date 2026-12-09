"""Перенос KAT-моделей G:\\Strata+Llama\\Models\\katcoder -> G:\\Strata+Llama\\Models\\katcoder.

Пользователь переместил обе KAT-модели на G:; профили harness и скрипты glm
продолжали смотреть на D:. Скрипт правит только действующие каталоги,
архивные документы (docs/archive, docs/reports, docs/research) не трогает.
"""
import pathlib
import sys

SRC = [
    (r"D:\Strata\models\katcoder", r"G:\Strata+Llama\Models\katcoder"),
    ("D:/Strata/models/katcoder", "G:/Strata+Llama/Models/katcoder"),
]
SELF = pathlib.Path(__file__).name
ROOTS = [
    pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts"),
    pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"),
]
EXTS = {".bat", ".cmd", ".ps1", ".sh", ".py", ".json", ".md"}

changed = []
for root in ROOTS:
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in EXTS or not p.is_file() or p.name == SELF:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = p.read_text(encoding="utf-8", errors="replace")
        new = text
        for a, b in SRC:
            new = new.replace(a, b)
        if new != text:
            p.write_text(new, encoding="utf-8", newline="")
            n = sum(text.count(a) for a, _ in SRC)
            changed.append((str(p), n))

for path, n in changed:
    print(f"{path}: {n}")
print(f"files_changed={len(changed)}")

# контроль: в действующих каталогах не осталось старого пути
left = []
for root in ROOTS:
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() in EXTS and p.is_file() and p.name != SELF:
            t = p.read_text(encoding="utf-8", errors="replace")
            if "G:\\Strata+Llama\\Models\\katcoder" in t or "G:/Strata+Llama/Models/katcoder" in t:
                left.append(str(p))
print("left_old_path=" + (", ".join(left) if left else "0"))
sys.exit(1 if left else 0)
