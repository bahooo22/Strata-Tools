"""Разведка якорей для таблицы «что не сработало»: где именно в первичнике стоит число.

Приложение к сводному отчёту (§1.1.1) обязано печатать каждый no-go рычаг с числом и
якорем `файл:строка`, который проверяет `docs/scripts/research/check_anchors.py`. Якорь
нельзя писать по памяти: документ мог переехать, а строка — сдвинуться. Здесь — честный
перебор: для каждого рычага свой набор регулярных выражений, и печатается ВСЁ, что
совпало, с номером строки, чтобы разметку собрал человек, а не скрипт.

Запуск:
    python -X utf8 find_reject_anchors_2026-11-10.py                 # по всем разделам docs/
    python -X utf8 find_reject_anchors_2026-11-10.py --lever fa-q40   # один рычаг
    python -X utf8 find_reject_anchors_2026-11-10.py --json ФАЙЛ      # выгрузить совпадения
    python -X utf8 find_reject_anchors_2026-11-10.py --selftest       # саботаж: пустой корень, битый паттерн
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

DOCS = pathlib.Path(r"C:\Projects\Strata-3060Ti\docs")

# Рычаг -> (разделы документов, паттерны строк с числом). Паттерны нарочито узкие:
# широкая регулярная печать даёт десятки строк и не отвечает на вопрос «какая цифра».
LEVERS = {
    "fa-q40": (["research"], [r"80\.7", r"41\.5", r"q4_0.*(?:no-go|отклон|rejected)"]),
    "lazy-att": (["research", "reports"], [r"384", r"lazy.?att", r"att_s"]),
    "hybrid-rows": (["research", "reports"], [r"1305\.6", r"1307\.7", r"hybrid.?rows"]),
    "mtp-64k": (["research"], [r"pp.{0,40}(?:-9|−9)", r"mtp.{0,60}(?:no-go|отклон)"]),
    "pinning": (["research"], [r"PINNED_LAYERS", r"37/41", r"не пинн"]),
    "cpu-pool": (["research"], [r"DRAM", r"pool.?workers", r"4 (?:потока|threads)"]),
    "large-pages": (["reports", "research", "archive"], [r"large.?pages", r"LARGE_PAGES", r"\bAWE\b", r"#5238"]),
    "cold-store": (["research"], [r"18\.5", r"cold.?stor"]),
    "ub-1024": (["measurements", "archive"], [r"-ub 1024", r"ub 1024"]),
    "nkvo": (["research", "measurements", "reports", "archive"], [r"nkvo", r"KV_ORDER"]),
    "ctx-checkpoints": (["research", "measurements", "reports", "archive"], [r"ctx.?checkpoint", r"checkpoint"]),
    "walsh-kv": (["research"], [r"WH=1", r"Уолш", r"Адамара", r"Hadamard"]),
    "rope-cache": (["research"], [r"B2", r"RoPE.{0,40}(?:cos/sin|таблиц)"]),
    "gdn-rg8": (["research"], [r"RG=8", r"3.{0,3}580", r"1\.49"]),
    "gdn-prefetch": (["research"], [r"prefetch", r"7.{0,3}230"]),
    "fa-8x16": (["research"], [r"8x16", r"741\.5", r"bank conflict"]),
    "fa-qregs": (["research"], [r"qreg", r"1291\.8", r"Q в регистрах"]),
    "fa-qdouble": (["research"], [r"double.?buffer", r"0\.7969"]),
    "fa-qldg": (["research"], [r"Q-ldg", r"1055\.9", r"k_fa_prefill"]),
    "quantize-scatter": (["research"], [r"quantize_scatter", r"5062"]),
    "offload-min-batch": (["research"], [r"OFFLOAD_MIN_BATCH", r"825\.6"]),
    "ext-t8": (["research"], [r"ext.{0,40}T ?> ?8", r"569"]),
    "cuda-graphs": (["research"], [r"CUDA_GRAPH_NODES", r"18958"]),
    "swiglu-quant": (["research"], [r"swiglu_quant", r"EXPERIMENTAL_SM60"]),
}

SKIP_NAMES = {"README.md", "README.ru.md", "README.en.md"}


def docs_for(sections):
    """Файлы выбранных разделов; архив трогается только если рычаг там и заявлен."""
    out = []
    for s in sections:
        d = DOCS / s
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*.md")):
            if p.name not in SKIP_NAMES:
                out.append(p)
    return out


def probe(lever, sections, patterns):
    hits = []
    for path in docs_for(sections):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            print(f"[НЕЧИТАЕМОЕ] {path}: {e}")
            continue
        for n, line in enumerate(lines, 1):
            for pat in patterns:
                if re.search(pat, line, re.I):
                    hits.append({"lever": lever, "file": str(path), "rel": path.relative_to(DOCS).as_posix(),
                                 "line": n, "pattern": pat, "text": line.strip()})
                    break
    return hits


def main() -> int:
    global DOCS
    ap = argparse.ArgumentParser()
    ap.add_argument("--lever", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--docs", default=str(DOCS))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    DOCS = pathlib.Path(a.docs)

    if a.selftest:
        bad = 0
        if DOCS.is_dir():
            # контроль 1: рычаг без единой находки обязан быть виден, а не молчать
            silent = [k for k in LEVERS if not probe(k, LEVERS[k][0], LEVERS[k][1])]
            for k in silent:
                print(f"[НЕТ НАХОДОК] {k}: ни одной строки с числом — разметку надо править")
            bad = len(silent)
            print(f"самотест: рычагов={len(LEVERS)}, без находок={bad}, файлов перебрано="
                  f"{len(docs_for(sorted({s for _l, (ss, _p) in LEVERS.items() for s in ss})))}")
        else:
            print(f"[КАТАЛОГ НЕЧИТАЕМ] {DOCS} — проверка не состоялась, а не «находок нет»")
            return 2
        # контроль 2: заведомо битый паттерн не должен притворяться нулевой находкой в живом файле
        if probe("bogus", ["research"], [r"НЕСУЩЕСТВУЮЩИЙМАРКЕР9123"]):
            print("[ПЛОХО] битый паттерн что-то нашёл")
            bad += 1
        return 1 if bad else 0

    levers = [a.lever] if a.lever else list(LEVERS)
    for k in levers:
        if k not in LEVERS:
            print(f"нет рычага {k}; есть: {', '.join(LEVERS)}")
            return 2
        sections, patterns = LEVERS[k]
        hits = probe(k, sections, patterns)
        print(f"\n=== {k}: находок {len(hits)} ===")
        for h in hits[:24]:
            print(f"  {h['rel']}:{h['line']}  {h['text'][:150]}")
        if len(hits) > 24:
            print(f"  … ещё {len(hits) - 24}")
        if a.json:
            pathlib.Path(a.json).write_text(json.dumps(hits, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
