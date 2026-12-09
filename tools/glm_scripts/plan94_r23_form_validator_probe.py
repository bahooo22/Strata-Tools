# -*- coding: utf-8 -*-
"""Приёмка A: что именно гейт формы `--check` ловит на живом носителе (план #94, раунд 23).

Мера снимает три вопроса пробами на реальной карточке, а не чтением кода:
  1) ценз четырёх блоков и ценз цифры в трёх из них - ловит или нет;
  2) блок `## Схема хода` (mermaid) - ловится или нет;
  3) длина заголовка 40-90 (п. 2 плана) - ловится или нет.

Вызов:  python -X utf8 plan94_r23_form_validator_probe.py [--carrier ПУТЬ] [--selftest]
Код возврата: 0 - все ожиданные пробы красные/зелёные как заявлено, 1 - есть неожиданные,
2 - прогон не состоялся.
"""
import os
import re
import subprocess
import sys

WT = "C:/Projects/Strata-3060Ti/tmp/distill94-wt"
CARRIER = os.path.join(WT, "distill_jsonl.py")
CARDS = os.path.join(WT, "out-r19b", "process", "strata")
BASE = "01-7b8b96ab9b2dcd81.md"
SCRATCH = "E:/tmp/r23reconB/probe"
SCHEME_HEAD = "## Схема хода"
PROOF_MARK = "Доказательная строка:"
PY = sys.executable


def scheme_bounds(lines):
    """Границы блока `## Схема хода`: от заголовка до строки, закрывающей mermaid-фейс."""
    start = next((i for i, ln in enumerate(lines) if ln.strip() == SCHEME_HEAD), None)
    if start is None:
        return None
    opened = False
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("```"):
            if opened:
                return (start, j + 1)
            opened = True
    return None


def keep_markers(text, skip=()):
    """Что обязано выжить после точечной правки, иначе проба меряет не тот дефект."""
    lost = []
    if PROOF_MARK not in text and "доказательная строка" not in skip:
        lost.append("доказательная строка")
    if text.count("](") < 2 and "ссылки" not in skip:
        lost.append("внутритекстовые ссылки (%d)" % text.count("]("))
    if "**Идея.**" not in text and "блок Идея" not in skip:
        lost.append("блок Идея")
    return lost


def mutate(text, kind):
    if kind == "control":
        return text, "без правки (контроль)"
    if kind == "no-idea":
        out = re.sub(r"(?m)^\*\*Идея\.\*\*.*$\n(?:[^\n]*\n)*?\n", "", text, count=1)
        return (out, "блок Идея снят целиком") if out != text else (None, "якорь не найден")
    if kind == "no-digit":
        def strip_digits(m):
            return m.group(0)[:m.group(0).index("**") + 2] + re.sub(r"\d", "", m.group(0)[m.group(0).index("**") + 2:])
        out = re.sub(r"(?m)^\*\*Реализация\.\*\*.*$", strip_digits, text, count=1)
        return (out, "из блока Реализация вычерканы все цифры") if out != text else (None, "якорь не найден")
    if kind == "no-scheme":
        lines = text.split("\n")
        b = scheme_bounds(lines)
        if b is None:
            return None, "блок Схема хода с фейсом не найден"
        del lines[b[0]:b[1]]
        while lines[b[0]:b[0] + 1] == [""]:
            del lines[b[0]]
        out = "\n".join(lines)
        return (out, "сняты заголовок и mermaid-фейс (%d строк)" % (b[1] - b[0])) \
            if out != text else (None, "правка не изменила текст")
    if kind == "no-scheme-eager":
        out = re.sub(r"(?ms)^## Схема хода\s*\n.*?\n(?=\n#|\n\*\*|\Z)", "", text, count=1)
        return (out, "старая жадная правка: секция до следующей главы") \
            if out != text else (None, "секция не найдена")
    if kind == "short-title":
        out = re.sub(r"(?m)^# .*$", "# " + "короткий заголовок про стенд", text, count=1)
        return (out, "H1 = %d знаков (ниже ценза 40)" % len("короткий заголовок про стенд")) if out != text else (None, "H1 не найден")
    if kind == "long-title":
        filler = "длинный заголовок статьи про сборку llama и стенд разблокировки " * 3
        out = re.sub(r"(?m)^# .*$", "# " + filler[:120].strip(), text, count=1)
        return (out, "H1 = %d знаков (выше ценза 90)" % len(filler[:120].strip())) if out != text else (None, "H1 не найден")
    raise ValueError(kind)


def run_check(card_dir):
    argv = [PY, "-X", "utf8", CARRIER, "--check", "--cards", card_dir]
    p = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    hits = [l for l in out.splitlines() if l.startswith("РАСХОЖДЕНИЕ")]
    return p.returncode, hits, out


def one(kind, src_text):
    text, why = mutate(src_text, kind)
    if text is None:
        return (kind, why, None, [], "", [])
    skip = ("блок Идея",) if kind == "no-idea" else ()
    lost = keep_markers(text, skip)
    d = os.path.join(SCRATCH, kind)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, BASE), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    rc, hits, out = run_check(d)
    return (kind, why, rc, hits, out, lost)


def selftest():
    src = open(os.path.join(CARDS, BASE), encoding="utf-8").read()
    bad = 0
    for kind in ("no-idea", "no-scheme", "no-scheme-eager", "short-title"):
        text, why = mutate(src, kind)
        if text is None:
            print("SELFTEST | %-15s ЛОЖЬ: %s" % (kind, why))
            bad += 1
            continue
        skip = ("блок Идея",) if kind == "no-idea" else ()
        lost = keep_markers(text, skip)
        scheme_gone = SCHEME_HEAD not in text
        if kind.startswith("no-scheme"):
            mark = "схема снята: %s | потеряно: %s" % (scheme_gone, lost or "нет")
        else:
            mark = "OK: правка применима | потеряно: %s" % (lost or "нет")
        print("SELFTEST | %-15s %s" % (kind, mark))
        if kind == "no-scheme" and (lost or not scheme_gone):
            bad += 1
        if kind == "no-scheme-eager" and not lost:
            print("         ЛОЖЬ: жадная правка прошла страж изолированности "
                  "- страж не работает")
            bad += 1
    rc, _h, out = run_check(CARDS)
    print("SELFTEST | контроль на настоящем каталоге: rc=%d | %s"
          % (rc, [l for l in out.splitlines() if "ПРОВЕРКА" in l]))
    print("самопроверка: %s" % ("OK" if bad == 0 else "РАСХОЖДЕНИЙ %d" % bad))
    return 0 if bad == 0 and rc == 0 else 1


def main():
    argv = sys.argv[1:]
    global CARRIER
    if "--carrier" in argv:
        CARRIER = argv[argv.index("--carrier") + 1]
    if not os.path.exists(CARRIER):
        print("НЕТ НОСИТЕЛЯ: %s" % CARRIER)
        return 2
    if "--selftest" in argv:
        return selftest()
    src = open(os.path.join(CARDS, BASE), encoding="utf-8").read()
    print("носитель | %s" % CARRIER)
    print("карточка | %s | %d Б | H1 %d знаков | Схема хода: %s"
          % (BASE, len(src.encode("utf-8")),
             len(next(l for l in src.splitlines() if l.startswith("# "))[2:]),
             "ЕСТЬ" if "## Схема хода" in src else "нет"))
    expect = {"control": 0, "no-idea": 1, "no-digit": 1, "no-scheme": 1,
              "short-title": 1, "long-title": 1}
    bad = []
    for kind in expect:
        k, why, rc, hits, out, lost = one(kind, src)
        if rc is None:
            print("NOTRUN | %-11s %s" % (k, why))
            bad.append(("NOTRUN", k, why))
            continue
        state = "КРАСНЫЙ" if rc else "ЗЕЛЁНЫЙ"
        got = 1 if rc else 0
        tag = "" if not lost else " | ПРАВКА НЕ ИЗОЛИРОВАНА: +%s" % ", ".join(lost)
        mark = "совпало" if got == expect[k] else "РАСХОЖДЕНИЕ"
        if lost and k != "control":
            mark = "недоказательно"
        print("PROBE %-11s | %-44s | rc=%d (%s) | ожидался %d | %s%s"
              % (k, why, rc, state, expect[k], mark, tag))
        for h in hits[:4]:
            print("        %s" % h[:150])
        if mark == "РАСХОЖДЕНИЕ":
            bad.append((kind, why, rc))
    _k, why, rc, hits, out, lost = one("no-scheme-eager", src)
    print("CTRL    no-scheme-eager | %-44s | rc=%s | потеряно: %s"
          % (why, rc, ", ".join(lost) if lost else "нет"))
    for h in hits[:2]:
        print("        %s" % h[:150])
    print("== итог ==")
    print("проб: %d | неожиданных: %d" % (len(expect), len(bad)))
    for b in bad:
        print("  %s" % (b,))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
