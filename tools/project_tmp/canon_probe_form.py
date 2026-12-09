"""Пробор четырёх цензов формы карточки на каноническом носителе.

Вход: три пилотные карточки слоя B (только чтение). Выход: пять прогонов
`distill_jsonl.py --check --cards-root` с кодом возврата каждого.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

SRC = Path("C:/Projects/Strata-3060Ti/tmp/distill94-wt/aftercards/process/strata")
CANON = Path("C:/Projects/Strata-3060Ti/docs")
WORK = Path("E:/tmp/canonprobe")
CARD_RE = re.compile(r"^0[0-9]-[0-9a-f]{16}\.md$")

SHORT = "Зонд окна лога: границы, циклы, сбои"
LONG = "Разбор границ эпизода в окне живого лога и проверка того, что инъекция продолжения цели" \
       " не открывает новый эпизод, снятая внешней меркой по трём подписям"


def build(variant: str, edit, noop: bool = False) -> list:
    dst = WORK / variant
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    assert not sorted(dst.iterdir())
    for card in sorted(SRC.glob("*.md")):
        assert CARD_RE.match(card.name), card.name
        text = card.read_text(encoding="utf-8")
        out = edit(text)
        (dst / card.name).write_text(out, encoding="utf-8")
        if not noop and out == text:
            raise AssertionError(f"правка не применилась: {variant}/{card.name}")
    return sorted(p.name for p in dst.iterdir())


def cut_scheme(text: str) -> str:
    start = text.index("## Схема хода")
    fence = text.index("```mermaid", start)
    close = text.index("\n```", fence) + len("\n```")
    head = text[:start].rstrip("\n")
    return head + "\n" + text[close:].lstrip("\n")


def cut_title(text: str, n: int) -> str:
    lines = text.split("\n")
    idx = next((i for i, ln in enumerate(lines) if ln.startswith("# ")), None)
    assert idx is not None, lines[:3]
    body = lines[idx][2:].strip()
    if n < len(body):
        lines[idx] = "# " + body[:n]
    else:
        lines[idx] = "# " + (body + " " + LONG)[:n].strip()
    return "\n".join(lines)


def empty_impl(text: str) -> str:
    mark = "**Реализация.**"
    start = text.index(mark)
    end = text.index("\n", start)
    out = text[:start] + mark + text[end:]
    assert out != text
    return out


CASES = [
    ("green", lambda t: t, True),
    ("cut-scheme", cut_scheme, False),
    ("title-28", lambda t: cut_title(t, 28), False),
    ("title-120", lambda t: cut_title(t, 120), False),
    ("empty-impl", empty_impl, False),
]


def run(variant: str):
    root = WORK / variant
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "distill_jsonl.py", "--check",
         "--cards-root", str(root).replace("\\", "/")],
        cwd=str(CANON), capture_output=True, text=True, encoding="utf-8",
    )
    return proc


def main() -> int:
    print(f"источник пилота: {SRC}", flush=True)
    files = sorted(p.name for p in SRC.glob("*.md"))
    print(f"карточек на входе: {len(files)} {files}", flush=True)
    for name, _ in [(f.name, None) for f in sorted(SRC.glob("*.md"))]:
        text = (SRC / name).read_text(encoding="utf-8")
        h1 = next((ln[2:].strip() for ln in text.split("\n") if ln.startswith("# ")), "")
        print(f"  {name}: H1 {len(h1)} знаков | Схема хода: {'есть' if '## Схема хода' in text else 'нет'}"
              f" | Реализация: {'есть' if '**Реализация.**' in text else 'нет'} | байт {len(text.encode('utf-8'))}",
              flush=True)
    print(f"носитель канона: {(CANON / 'distill_jsonl.py').stat().st_size} Б", flush=True)
    verdicts = []
    for variant, edit, noop in CASES:
        made = build(variant, edit, noop)
        proc = run(variant)
        tail = [ln for ln in proc.stdout.splitlines() if ln.startswith(("РАСХОЖДЕНИЕ", "ПРОВЕРКА", "карточек на диске"))]
        verdicts.append((variant, proc.returncode, len(made), tail, proc.stderr.strip()))
    print("\n=== СВОДКА ПРОБОРА ===", flush=True)
    for variant, rc, n, tail, err in verdicts:
        print(f"{variant:12s} карт {n} | rc={rc}", flush=True)
        for ln in tail:
            print(f"    {ln}", flush=True)
        if err:
            print(f"    stderr: {err[:300]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
