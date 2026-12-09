#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Генератор исправленных копий bat-черновиков profiles-drafts.

Читает границы ncmoe из логов меры gguf_expert_sizes.py (никаких цифр,
вбитых вручную), сравнивает их с фактическими флагами черновиков и пишет
рядом файлы <base>.fix.bat плюс PATCH-NOTES-3568a3e2.md.

Запуск и коммиты остаются у заказчика: скрипт ничего не перезапускает и
оригиналы не трогает.

Правило выбора K: new_K = max(K в черновике, K_min при прочем 614.4 МиБ,
K живого harness-батника той же модели и окна, если такой батник есть).

--selftest проверяет парсер логов, правило и саботаж-кейсы.
"""

import argparse
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VRAM_MIB = 8192.0

# секция лога -> ключ семейства
SECTION_KEYS = {
    "KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf": "kat-iq4xs",
    "Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf": "hauhaucs-iq4xs",
    "Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf": "heretic-q4km",
    "Qwen3.6-35B-A3B-uncensored-heretic-Native-MTP-Preserved-Q5_K_S.gguf": "llmfan-q5",
}

# окно в токенах -> суффикс имени черновика
WINDOWS = {65536: "64k", 81920: "80k", 98304: "96k", 131072: "128k", 163840: "160k"}
FAMILY_NAMES = set(SECTION_KEYS.values())

# ncmoe живых harness-батников (C:\Projects\Strata-3060Ti\harness\scripts), сняты grep'ом
LIVE_HARNESS = {
    ("heretic-q4km", 65536): 28,
    ("heretic-q4km", 81920): 28,
    ("heretic-q4km", 98304): 30,
    ("heretic-q4km", 131072): 30,
    ("heretic-q4km", 163840): 30,
    ("llmfan-q5", 48000): 32,  # run_llama_q5_48k.bat, окна 96k+ у него нет
}

# длина промпта сетки 08.11 (символы master.txt -> токены llama), источник:
# glm/2026-11-08_session/second-grid-sources.md, раздел 11b
PROMPT_CHARS = {65536: (190000, 64651), 81920: (230000, 77360), 98304: (260000, 86568),
                131072: (380000, 121787), 163840: (440000, 139272)}
N_PREDICT = 256

# прочее, по которому принимается решение (критерий заказчика: ~0.6 ГиБ)
FLOOR_OTHER = 614.4

BOUND_RE = re.compile(r"^  окно\s+(\d+): KV\s+([\d.]+) МиБ(.*)$")
PAIR_RE = re.compile(r"прочее\s+([\d.]+)\s*-> ncmoe >= (\d+), запас\s+(-?[\d.]+) МиБ")
CMD_NCMOE_RE = re.compile(r"--n-cpu-moe +(\d+)")
HDR_NCMOE_RE = re.compile(r"--n-cpu-moe (\d+)")


def parse_log(path):
    """{family: {ctx: {other: (k_min, margin)}}, ...} из логов gguf_expert_sizes.py."""
    out = {}
    family = None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("=== "):
                name = line[4:].split(" (")[0].strip()
                family = SECTION_KEYS.get(name)
                continue
            if family is None or not line.startswith("  окно"):
                continue
            m = BOUND_RE.match(line.rstrip("\n"))
            if not m:
                continue
            ctx = int(m.group(1))
            pairs = {float(o): (int(k), float(g)) for o, k, g in PAIR_RE.findall(m.group(3))}
            if not pairs:
                raise ValueError("в строке окна не разобралось ни одной пары: %r" % line)
            out.setdefault(family, {})[ctx] = pairs
    return out


def merge(*logs):
    """Объединение растолокованных границ по прочему из нескольких логов."""
    acc = {}
    for log in logs:
        for fam, wins in log.items():
            for ctx, pairs in wins.items():
                acc.setdefault(fam, {}).setdefault(ctx, {}).update(pairs)
    return acc


def pick(boundaries, fam, ctx, others):
    rows = []
    for other in others:
        pair = boundaries[fam][ctx].get(other)
        if pair is None:
            raise KeyError("нет границы %s @ прочем %.1f" % (fam, other))
        rows.append((other, pair[0], pair[1]))
    return rows


def decide(k_now, rows, live):
    """Правило: не ниже границы при прочем 614.4 и не ниже живого harness."""
    floor_614 = [k for other, k, _ in rows if other == FLOOR_OTHER][0]
    return max(k_now, floor_614, live or 0), floor_614


def verdict_text(k_now, floor_614, new_k, live):
    """Называет тот ориентир, который реально задал K, а не общую фразу о границе."""
    if new_k == k_now:
        return "оставлен: K уже не ниже границы %d%s" % (
            floor_614, "" if not live else " и живого профиля %d" % live)
    if live and new_k == live and live > floor_614:
        return "поднят до живого harness-профиля %d (расчётная граница %d)" % (new_k, floor_614)
    return "поднят до расчётной границы %d" % new_k


def fix_text(text, new_k, notes):
    """Правит ncmoe в командной строке и в шапке, вставляет rem-блок перед setlocal."""
    lines = text.split("\r\n")
    is_remark = lambda l: l.strip().lower().startswith("rem")
    hits_cmd = [i for i, l in enumerate(lines) if CMD_NCMOE_RE.search(l) and not is_remark(l)]
    hits_hdr = [i for i, l in enumerate(lines) if is_remark(l) and HDR_NCMOE_RE.search(l)]
    if len(hits_cmd) != 1:
        raise ValueError("ождался ровно один запуск с --n-cpu-moe, найдено %d" % len(hits_cmd))
    idx = hits_cmd[0]
    lines[idx] = CMD_NCMOE_RE.sub("--n-cpu-moe %d" % new_k, lines[idx])
    for i in hits_hdr:
        lines[i] = HDR_NCMOE_RE.sub("--n-cpu-moe %d" % new_k, lines[i])
    at = next((i for i, l in enumerate(lines) if l.strip() == "setlocal"), None)
    if at is None:
        raise ValueError("в черновике нет строки setlocal - структура не распознана")
    lines[at:at] = ["rem"] + notes
    return "\r\n".join(lines)


def fmt_rows(rows, k_now, new_k, live):
    parts = []
    for other, k_min, margin in rows:
        cmp = "=" if k_min == new_k else ("<" if k_min < new_k else ">")
        parts.append("прочее %6.1f: K_min %2d%s%d (запас %7.1f)" % (other, k_min, cmp, new_k, margin))
    head = "ncmoe %d -> %d | правило: max(черновик, K_min@614.4%s)" % (
        k_now, new_k, ", живой harness %d" % live if live else "")
    return [head] + parts


STANDING_NOTES = [
    "rem ub/b: в этом батнике -ub 8192 при -b 2048 не действует - n_ubatch зажимается",
    "rem размером n_batch (llama-master/src/llama-context.cpp:369), то есть эффективный",
    "rem ubatch 2048. Живые harness-батники и сетка 08.11 сняты с теми же -ub 8192 -b 2048,",
    "rem поэтому флаги оставлены как есть: менять -b значит рассогласовать pp с первичником.",
    "rem Токенизатор: у llama-server нет аргумента пути словаря (в common/arg.cpp только",
    "rem --override-kv tokenizer....), словарь берётся из GGUF - в этих трёх файлах есть",
    "rem tokenizer.ggml.token_type, eos_token_id 248046 и tokenizer.chat_template.",
    "rem Каталог D:\\Strata\\packs\\qwen36-*\\tokenizer нужен только Страта-профилям.",
]


def prompt_note(ctx):
    chars, tokens = PROMPT_CHARS[ctx]
    free = ctx - tokens
    room = free - N_PREDICT
    line = "rem Промпт сетки: %d символов = %d токенов llama, окно %d -> свободно %d," % (
        chars, tokens, ctx, free)
    line2 = "rem с ответом %d токенов остаётся %d.%s" % (
        N_PREDICT, room, " Запаса хватает." if room > 0 else " ВНИМАНИЕ: ответа не влезает.")
    return [line, line2]


def selftest(tmpdir):
    fails = []

    def check(name, cond, detail=""):
        print("  [%s] %s%s" % ("OK " if cond else "FAIL", name, (" :: " + detail) if detail and not cond else ""))
        if not cond:
            fails.append(name)

    sample = "\r\n".join([
        "=== Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf (тест)",
        "  окно  65536: KV   360.0 МиБ | прочее  614.4 -> ncmoe >= 27, запас   320.1 МиБ"
        " | прочее  900.0 -> ncmoe >= 27, запас    34.5 МиБ",
        "  окно 131072: KV   720.0 МиБ | прочее  614.4 -> ncmoe >= 28, запас   368.1 МиБ",
        "",
    ])
    p = os.path.join(tmpdir, "fake.log")
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(sample)
    got = parse_log(p)
    check("парсер: семейство найдено", "hauhaucs-iq4xs" in got, str(list(got)))
    check("парсер: 64k при 614.4 = 27/320.1", got["hauhaucs-iq4xs"][65536][614.4] == (27, 320.1))
    check("парсер: 160k при 900 = 27/34.5", got["hauhaucs-iq4xs"][65536][900.0] == (27, 34.5))
    check("парсер: второй строки хватает", got["hauhaucs-iq4xs"][131072][614.4] == (28, 368.1))

    check("правило: черновик ниже границы поднимается", decide(26, [(614.4, 27, 320.1), (900.0, 27, 34.5)], None) == (27, 27))
    check("правило: черновик выше границы не трогается", decide(32, [(614.4, 28, 188.1), (900.0, 29, 310.5)], None) == (32, 28))
    check("правило: живой harness ниже граница перебивает", decide(26, [(614.4, 28, 99.9)], 30) == (30, 28))

    check("вердикт: граница названа, когда K задала она",
          verdict_text(26, 29, 29, 28) == "поднят до расчётной границы 29")
    check("вердикт: живой профиль назван, когда он выше границы",
          verdict_text(28, 29, 30, 30) == "поднят до живого harness-профиля 30 (расчётная граница 29)")
    check("вердикт: при неизменном K нет слова поднят",
          verdict_text(32, 28, 32, None) == "оставлен: K уже не ниже границы 28")
    check("вердикт: живой профиль назван и в оставлении",
          verdict_text(30, 30, 30, 30) == "оставлен: K уже не ниже границы 30 и живого профиля 30")

    text = "\r\n".join([
        "@echo off",
        "rem KV q4_0, FA on, pinned (--load-mode none), --n-cpu-moe 26, -ub 2048.",
        '"%SERVER%" -m "%MODEL%" -c 65536 --n-cpu-moe 26 -ngl 99 ^',
        "setlocal",
        "exit /b %errorlevel%",
    ])
    fixed = fix_text(text, 27, ["rem тест"])
    check("правка: командная строка изменена", "--n-cpu-moe 27 -ngl" in fixed)
    check("правка: шапка изменена", fixed.splitlines()[1].count("--n-cpu-moe 27") == 1)
    check("правка: rem-блок встал до setlocal", fixed.index("rem тест") < fixed.index("setlocal"))
    check("правка: CRLF сохранён", "\r\n" in fixed and "\n\r" not in fixed)

    try:
        fix_text("\r\n".join(["@echo off", "setlocal"]), 27, [])
        check("саботаж: батник без --n-cpu-moe должен упасть", False)
    except ValueError:
        check("саботаж: батник без --n-cpu-moe должен упасть", True)
    try:
        parse_log_lines = parse_log(p)
        bad = os.path.join(tmpdir, "bad.log")
        with open(bad, "w", encoding="utf-8", newline="") as fh:
            fh.write("=== Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-IQ4_XS.gguf (тест)\r\n"
                     "  окно  65536: KV   360.0 МиБ | что-то непонятное\r\n")
        try:
            parse_log(bad)
            check("саботаж: строка без пары прочее->ncmoe должна упасть", False)
        except ValueError:
            check("саботаж: строка без пары прочее->ncmoe должна упасть", True)
        check("саботаж: нормальный парсер жив", bool(parse_log_lines))
    except Exception as exc:  # pragma: no cover
        check("саботаж: побочная ветка не сломалась", False, repr(exc))

    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", help="каталог profiles-drafts")
    ap.add_argument("--log", action="append", default=[], help="лог gguf_expert_sizes.py (можно дважды)")
    ap.add_argument("--others", default="614.4,770.0,900.0", help="прочее, печатаемое в rem-блоке")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check-only", action="store_true", help="не писать файлы, только сводка")
    args = ap.parse_args()

    if args.selftest:
        import tempfile
        print("selftest make_draft_fixes")
        rc = selftest(tempfile.mkdtemp(prefix="mdf_"))
        print("selftest: %s" % ("OK" if rc == 0 else "ПРОВАЛ"))
        return rc

    if not args.drafts or not args.log:
        print("ПРОВАЛ: без --selftest нужны --drafts и хотя бы один --log")
        return 1

    boundaries = merge(*[parse_log(p) for p in args.log])
    others = [float(x) for x in args.others.split(",")]

    rows = []
    written = 0
    for name in sorted(os.listdir(args.drafts)):
        if not (name.startswith("run_llama_") and name.endswith(".bat") and ".fix." not in name):
            continue
        family_win = name[len("run_llama_"):-len(".bat")].split("_")
        fam, win = family_win[0], family_win[1]
        ctx = {v: k for k, v in WINDOWS.items()}[win]
        key = fam if fam in FAMILY_NAMES else None
        if key is None:
            raise ValueError("неизвестное семейство в имени батника: %s" % name)
        path = os.path.join(args.drafts, name)
        with open(path, encoding="utf-8", newline="") as fh:
            text = fh.read()
        m = CMD_NCMOE_RE.search(text)
        if not m:
            raise ValueError("в %s нет --n-cpu-moe" % name)
        k_now = int(m.group(1))
        if key not in boundaries or ctx not in boundaries[key]:
            raise KeyError("в логах нет границы для %s @ %d" % (key, ctx))
        live = LIVE_HARNESS.get((key, ctx))
        rows_b = pick(boundaries, key, ctx, others)
        new_k, floor_614 = decide(k_now, rows_b, live)
        note = fmt_rows(rows_b, k_now, new_k, live)
        verdict = verdict_text(k_now, floor_614, new_k, live)
        notes = (["rem Пересчёт ncmoe по фактическим размерам тензоров (glm/scripts/gguf_expert_sizes.py,"
                  " glm/2026-11-08_session/ncmoe-boundary-2026-11-08.md):"]
                 + ["rem   " + x for x in note]
                 + ["rem   вердикт: " + verdict]
                 + prompt_note(ctx)
                 + STANDING_NOTES)
        fixed = fix_text(text, new_k, notes)
        out = os.path.join(args.drafts, name[:-4] + ".fix.bat")
        if not args.check_only:
            with open(out, "w", encoding="utf-8", newline="") as fh:
                fh.write(fixed)
        written += 1
        rows.append((name, WINDOWS[ctx], k_now, floor_614, new_k, verdict,
                     [(o, k, g) for o, k, g in rows_b]))

    if not written:
        print("ПРОВАЛ: ни одного черновика не обработано в", args.drafts)
        return 1

    print("| батник | окно | K был | K_min@614.4 | K стал | вердикт |")
    print("|---|---|---|---|---|---|")
    for name, win, k_now, floor_614, new_k, verdict, _ in rows:
        print("| %s | %s | %d | %d | %d | %s |" % (name, win, k_now, floor_614, new_k, verdict))

    if not args.check_only:
        lines = ["# Правки в bat-черновиках profiles-drafts (сеанс 3568a3e2, 08.11)",
                 "",
                 "Сгенерировано glm/scripts/make_draft_fixes.py из логов glm/scripts/gguf_expert_sizes.py;",
                 "оригиналы не тронуты, исправленные копии лежат рядом как <base>.fix.bat.",
                 "Запуск, компиляция и коммиты - на стороне заказчика.",
                 "",
                 "Правило: новый K = max(K в черновике, K_min при прочем 614.4 МиБ, K живого harness-батника).",
                 "K_min - нижняя граница: при меньшем K веса не влезают в 8192 МиБ с поправкой на KV и GDN-state.",
                 "",
                 "| батник | окно | K был | K_min при прочем | K стал | вердикт |",
                 "|---|---|---|---|---|---|"]
        for name, win, k_now, floor_614, new_k, verdict, rows_b in rows:
            trip = "; ".join("прочее %.1f -> >=%d, запас %.1f МиБ" % (o, k, g) for o, k, g in rows_b)
            lines.append("| %s | %s | %d | %s | %d | %s |" % (name, win, k_now, trip, new_k, verdict))
        lines += ["", "## Что осталось без изменений и почему", "",
                  "- Флаги `-ub`/`-b` оставлены как в оригинале: `-ub 8192` при `-b 2048` зажимается",
                  "  размером n_batch (llama-master/src/llama-context.cpp:369), поэтому эффективный ubatch",
                  "  везде 2048. Те же пары флагов у живых harness-батников и у сетки 08.11 - менять их",
                  "  без пересъёмки pp нельзя, иначе точка сток/форк рассогласуется.",
                  "- Строка шапки `HauhauCS Q4_K_M 32 (382.9 / 25.30)` оставлена: это другая модель",
                  "  (second-grid-sources.md, раздел 4.2, строка 155 и оговорка на 29), а не опечатка",
                  "  про наш IQ4_XS.",
                  "- Путь токенизатора в llama-черновики не добавлялся: у llama-server нет аргумента",
                  "  пути словаря, словарь читается из GGUF (в этих трёх файлах tokenizer.ggml.token_type,",
                  "  eos_token_id 248046, tokenizer.chat_template). Каталог D:\\Strata\\packs\\qwen36-*\\tokenizer",
                  "  фигурирует только в Страта-профилях этого же каталога.",
                  ""]
        with open(os.path.join(args.drafts, "PATCH-NOTES-3568a3e2.md"), "w", encoding="utf-8", newline="") as fh:
            fh.write("\r\n".join(lines))
        print("\nнаписано файлов: %d (+ PATCH-NOTES-3568a3e2.md)" % written)
    return 0


if __name__ == "__main__":
    sys.exit(main())
