"""Площадь порта MMQ-наслоения engine на новую голову llama.cpp (замер 18.11, офлайн).

Вопрос, на который скрипт отвечает числом, а не мнением: что именно перестаёт компилироваться,
если strata собирается против дерева на `2ba6f5c83`, а не против вендорного пина `3cf03257f`.

Ничего не собирается, GPU не трогается: только чтение двух деревьев и греп по engine.
Коды выхода: 0 - площадь измерена, 1 - одно из деревьев не читается, 2 - мерка не состоялась.
"""
from __future__ import annotations

import pathlib
import re
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
ENGINE = STAND / "engine"
OLD = ENGINE / "third_party" / "strata-llama" / "ggml" / "src" / "ggml-cuda"
NEW = STAND / "llama.cpp" / "ggml" / "src" / "ggml-cuda"
OUT: list[str] = []
FAILS: list[str] = []

# Поля блока аргументов, на которых держится наша наслоенная часть.
REMOVED_FIELDS = ("expert_bounds", "ncols_max", "ncols_opt")
ADDED_FIELDS = ("tile_spec", "fusion")


def say(line: str = "") -> None:
    OUT.append(line)
    print(line, flush=True)


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def grep_files(root: pathlib.Path, pattern: re.Pattern) -> dict[str, list[tuple[int, str]]]:
    """Хиты по *.cu/*.cuh/*.cpp/*.hpp/*.in одного дерева: файл -> [(строка, текст)]."""
    hits: dict[str, list[tuple[int, str]]] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".cu", ".cuh", ".cpp", ".hpp", ".in"):
            continue
        for n, line in enumerate(read(p).splitlines(), 1):
            if pattern.search(line):
                hits.setdefault(str(p.relative_to(root)), []).append((n, line.strip()))
    return hits


def dump(title: str, hits: dict[str, list[tuple[int, str]]], limit: int = 40, show_text: bool = True) -> int:
    total = sum(len(v) for v in hits.values())
    say(f"{title}: файлов {len(hits)}, хитов {total}")
    for f, rows in sorted(hits.items(), key=lambda kv: -len(kv[1]))[:limit]:
        say(f"  {f}: {len(rows)} " + (", ".join(str(n) for n, _ in rows[:12]) if not show_text else ""))
        if show_text:
            for n, text in rows[:4]:
                say(f"      :{n}: {text[:150]}")
    return total


def declarations(root: pathlib.Path, name: str) -> list[str]:
    """Стки объявлений шаблонной функции, включая строку `template <...>` над ними."""
    out = []
    text = read(root / "mmq.cuh")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.search(rf"\b{name}\b", line) and ("template" in line or "(" in line):
            if i and lines[i - 1].lstrip().startswith("template"):
                out.append(lines[i - 1].strip() + " | " + line.strip()[:120])
            else:
                out.append(line.strip()[:130])
    return out


def main() -> int:
    for tag, d in (("пин", OLD), ("новая голова", NEW)):
        if not (d / "mmq.cuh").is_file():
            say(f"ПРОВАЛ: нет mmq.cuh в дереве {tag}: {d}")
            return 2

    say("== 1. Арность mul_mat_q_case и её обёрток ==")
    for tag, d in (("пин 3cf03257f", OLD), ("новая 2ba6f5c83", NEW)):
        say(f"  {tag}:")
        for name in ("mul_mat_q_case", "mul_mat_q_switch_fusion", "mul_mat_q_switch_J", "mul_mat_q_kernel"):
            for line in declarations(d, name)[:6]:
                say(f"    {name}: {line}")

    say("== 2. Судьба полей блока аргументов ==")
    for field in REMOVED_FIELDS + ADDED_FIELDS:
        old_n = len(re.findall(rf"\b{field}\b", read(OLD / "mmq.cuh")))
        new_n = len(re.findall(rf"\b{field}\b", read(NEW / "mmq.cuh")))
        mark = "исчезло" if old_n and not new_n else ("появилось" if new_n and not old_n else "оба дерева")
        say(f"  {field:16s} mmq.cuh: пин {old_n:3d} -> новая {new_n:3d}   {mark}")

    say("== 3. Макросы instantiation (на них держатся наши .cu.in) ==")
    for tag, d in (("пин", OLD), ("новая", NEW)):
        text = read(d / "mmq.cuh")
        for mac in ("DECL_MMQ_CASE", "DECL_MMQ_CASE_W4A4"):
            m = re.search(rf"#define {mac}\(.*?\n(\s+\\?.*?\n)*", text)
            say(f"  {tag} {mac}: " + (m.group(0).strip().replace("\n", " ~ ")[:190] if m else "нет"))

    say("== 4. Что в engine держится на старой форме ==")
    n_arity = dump("  вызовы mul_mat_q_case<", grep_files(ENGINE / "src", re.compile(r"\bmul_mat_q_case<")),
                   show_text=False)
    n_inc = dump("  включения mmq.cuh", grep_files(ENGINE / "src", re.compile(r'#include\s+"mmq\.cuh"')),
                 show_text=False)
    n_fields = 0
    for field in REMOVED_FIELDS:
        n_fields += dump(f"  обращения к {field} (в новой голове поля нет)",
                         grep_files(ENGINE / "src", re.compile(rf"\b{field}\b")), show_text=False)
    n_args = dump("  конструирование mmq_args", grep_files(ENGINE / "src", re.compile(r"\bmmq_args\b")),
                  show_text=False)
    tab = ENGINE / "src" / "prefill" / "moe_mmq_tab.cuh"
    tab_lines = len(read(tab).splitlines()) if tab.is_file() else 0
    say(f"  зеркало планировщика moe_mmq_tab.cuh: {tab_lines} строк (пересинхронизация против новой mmq.cuh)")
    cmake = read(ENGINE / "cmake" / "backends" / "cuda.cmake")
    fp = re.findall(r"_strata_mmq_tab_known ([0-9a-f]{64})", cmake)
    say(f"  отпечаток зеркала в cuda.cmake: {fp if fp else 'нет'} - при смене дерева путь молча выключается")

    say("== 5. Гейт размера носителя (что падает при смене блока аргументов) ==")
    for f, rows in sorted(grep_files(ENGINE / "src", re.compile(
            r"strata_kq_abi|abi_args_size|STRATA_KQ_ABI_VERSION")).items()):
        for n, text in rows[:4]:
            say(f"  {f}:{n}: {text[:150]}")

    say("== 6. Чем апстрим заменил наши таблицы указателей ==")
    for f, rows in sorted(grep_files(ENGINE / "src", re.compile(r"\bp\.bounds\b|expert_bytes / type_bytes")).items()):
        for n, text in rows[:4]:
            say(f"  engine {f}:{n}: {text[:150]}")
    say("  новая голова, производитель tile_spec:")
    for f, rows in sorted(grep_files(NEW.parent, re.compile(r"ggml_cuda_mm_id_tile_spec \* __restrict__ tile_spec|"
                                                            r"tile_spec\[")).items())[:8]:
        for n, text in rows[:3]:
            say(f"    {f}:{n}: {text[:150]}")

    say("== 7. Есть ли путь без наслоения ==")
    off = re.search(r"STRATA_MMQ=OFF.*", read(ENGINE / "cmake" / "backends" / "cuda.cmake"))
    say(f"  {off.group(0)[:170] if off else 'не найдено'}")
    absent = ENGINE / "src" / "prefill" / "mmq_absent.cpp"
    say(f"  заглушка MMQ-половины при OFF: {absent.name} {'есть' if absent.is_file() else 'НЕТ'}")

    say("== ИТОГ ==")
    say(f"  правок арности вызова: {n_arity}; файлов с включением mmq.cuh: {n_inc}; "
        f"обращений к удалённым полям: {n_fields}; упоминаний mmq_args: {n_args}; "
        f"строк зеркала планировщика: {tab_lines}")
    if not n_arity and not n_fields:
        FAILS.append("в engine не найдено ни одного обращения к старой форме - мерка не состоялась")
    if FAILS:
        for f in FAILS:
            say("  ПРОВАЛ: " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    code = main()
    SESSION = GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session")
    (SESSION / "piece20-mmq-port-surface.txt").write_text("\n".join(OUT) + "\n", encoding="utf-8")
    print(f"носитель: glm/2026-11-18_session/piece20-mmq-port-surface.txt", flush=True)
    sys.exit(code)
