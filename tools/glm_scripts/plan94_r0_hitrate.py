"""Доля привязки R0: сколько из 414 готовых статей находятся в корпусе .jsonl по отпечатку темы.

План #94, стадия R0: ключ привязки обязан иметь форму носителя —
`sha256(public_text(human_text(rec).split(chr(10))[0].strip())[:200])[:16]`
(основание: `parse_inbox.py:473` и `:525`, где сайдекарный `topic` строится теми же шагами).
Мера переиспользует канонический предикат `human_text` и `public_text`, а не свою копию, и
тот же загрузчик сайдекара из `plan94_topic_form.py`.

Числа, которые печатает:
  * денониматор корпуса (каталоги / файлы / байты) против инвентаря леджера;
  * сколько записей корпуса прошли `human_text` и сколько в них различных отпечатков;
  * сколько из 414 статей имеют хотя бы одну привязку = контрольная цифра R0;
  * расщепление unmatched по признаку формы (след санации `[путь]`, `http`, длина 200);
  * проверка идемпотентности: `public_text(topic) == topic` для всех 414 (иначе форма ключа
    в сайдекаре и в логе расходится конструкционно, и доля врёт).

Запуск:
  python -X utf8 plan94_r0_hitrate.py --selftest
  python -X utf8 plan94_r0_hitrate.py --audit [--log ФАЙЛ] [--limit N]
  python -X utf8 plan94_r0_hitrate.py --preflight
  python -X utf8 plan94_r0_hitrate.py --scan [--max-dirs N] [--out FILE]
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = r"C:/Projects/Strata-3060Ti/docs"
PROJECTS = r"C:/Users/eXample/.qoder/projects"
LEDGER = os.path.join(DOCS, "meta", "distill-ledger-2026-12-03.files.json")
sys.path.insert(0, DOCS)
sys.path.insert(0, HERE)

from parse_inbox import human_text                      # noqa: E402  канон предиката
from split_chat_export import public_text               # noqa: E402  канон санации
from plan94_topic_form import entries                   # noqa: E402  загрузчик сайдекара

# Инвентарь леджера 15:21:06Z — контрольная цифрой корпуса по утверждённому плану.
CONTROL = {"dirs": 64, "files": 1001, "bytes": 10_024_447_264}
ENVELOPE = "<qoder_delegated_input_sources>"
MARK = b'"humanInput"'


def fp(sanitized: str) -> str:
    return hashlib.sha256(sanitized.encode("utf-8")).hexdigest()[:16]


def key_from_human(ht: str) -> str:
    """Отпечаток по форме носителя: first-line -> strip -> public_text -> [:200] -> sha."""
    return fp(public_text(ht.split("\n")[0].strip())[:200])


def article_keys():
    rows, total = entries()
    targets, odd = {}, []
    for e in rows:
        t = e["topic"]
        k = fp(t)
        if public_text(t) != t:
            odd.append(k)
        targets.setdefault(k, []).append({"id": e.get("id", ""), "path": e.get("adopted_path", ""),
                                          "len": len(t), "topic": t})
    return rows, total, targets, odd


def corpus_files(max_dirs=0):
    dirs = sorted(d for d in os.listdir(PROJECTS) if os.path.isdir(os.path.join(PROJECTS, d)))
    if max_dirs:
        dirs = dirs[:max_dirs]
    out = []
    for d in dirs:
        base = os.path.join(PROJECTS, d)
        for dp, _dn, fns in os.walk(base):
            for fn in fns:
                if fn.endswith(".jsonl"):
                    p = os.path.join(dp, fn)
                    out.append((d, p, os.path.getsize(p)))
    return dirs, out


def preflight(max_dirs=0):
    dirs, files = corpus_files(max_dirs)
    nbytes = sum(f[2] for f in files)
    print(f"каталогов {len(dirs)} (контроль {CONTROL['dirs']}) | файлов .jsonl {len(files)} "
          f"(контроль {CONTROL['files']}) | байт {nbytes:,} (контроль {CONTROL['bytes']:,})")
    if not max_dirs:
        ok = len(dirs) == CONTROL["dirs"]
        print("денониматор корпуса:", "OK" if ok else "РАСХОЖДЕНИЕ (файлы добавились за день)")
    if os.path.exists(LEDGER):
        led = json.loads(open(LEDGER, encoding="utf-8").read())
        cnt = led.get("counts") or {}
        rows = led.get("rows") or []
        by = sum(int(r.get("bytes") or 0) for r in rows if isinstance(r, dict))
        print(f"леджер: носитель {os.path.getsize(LEDGER):,} Б, строк rows {len(rows)}, "
              f"counts {cnt}, сумма bytes по rows {by:,}")
    return 0


def selftest():
    bad = 0
    topic = "x" * 200
    rec_plain = {"type": "user", "humanInput": {"text": topic}, "uuid": "u1"}
    rec_short = {"type": "user", "humanInput": {"text": topic + " хвост"}, "uuid": "u2"}
    k_plain, k_short = key_from_human(human_text(rec_plain)), key_from_human(human_text(rec_short))
    bad += k_plain != fp(topic)
    print(("OK  " if k_plain == fp(topic) else "РАСХОЖДЕНИЕ")
          + " | тема длиной ровно 200 даёт ожидаемый ключ при [:200]")
    no_cut = fp(public_text(rec_short["humanInput"]["text"].split("\n")[0].strip()))
    bad += k_short != k_plain
    bad += no_cut == k_plain
    print(("OK  " if k_short == k_plain and no_cut != k_plain else "РАСХОЖДЕНИЕ")
          + " | шагомер значим: с [:200] длинная реплика даёт ключ статьи, без него — другой")
    multi = {"type": "user", "humanInput": {"text": "первая\nвторая"}, "uuid": "u3"}
    bad += key_from_human(human_text(multi)) != fp("первая")
    print(("OK  " if key_from_human(human_text(multi)) == fp("первая") else "РАСХОЖДЕНИЕ")
          + " | first-line применён: многострочная реплика даёт ключ по первой строке")
    space = {"type": "user", "humanInput": {"text": "  тема  "}, "uuid": "u4"}
    bad += key_from_human(human_text(space)) != fp("тема")
    print(("OK  " if key_from_human(human_text(space)) == fp("тема") else "РАСХОЖДЕНИЕ")
          + " | strip() ДО санации: обрамляющие пробелы сняты")
    injected = {"type": "user", "humanInput": None, "uuid": "u5",
                "toolUseResult": {"content": "текст " + topic}}
    bad += bool(human_text(injected))
    print(("OK  " if not human_text(injected) else "РАСХОЖДЕНИЕ")
          + " | канарейка ложной привязки: `user` без humanInput предикат не проходит")
    meta = {"type": "user", "humanInput": {"text": "   "}, "uuid": "u6"}
    bad += bool(human_text(meta))
    print(("OK  " if not human_text(meta) else "РАСХОЖДЕНИЕ")
          + " | пустая после strip() реплика границей не считается")
    print("SELFTEST:", "PASS" if bad == 0 else f"FAIL ({bad})")
    return 0 if bad == 0 else 1


BOUNDARIES_CONTROL = 239


def audit_filter(path, limit=60001):
    """Потеряет ли побайтовый префильтр границу? Сверка с полным разбором на эталонном окне."""
    lines = boundaries = with_mark = lost = 0
    missed = []
    with open(path, "rb") as fh:
        for idx, raw in enumerate(fh):
            if idx >= limit:
                break
            lines = idx + 1
            has_mark = MARK in raw
            if has_mark:
                with_mark += 1
            try:
                rec = json.loads(raw.decode("utf-8", "replace"))
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(rec, dict) and human_text(rec):
                boundaries += 1
                if not has_mark:
                    lost += 1
                    if len(missed) < 3:
                        missed.append(lines)
    print(f"префлайт фильтра: строк {lines}, записей с литералом humanInput {with_mark}, "
          f"границ при полном разборе {boundaries}, потеряно {lost}")
    print(f"сверка с контролем окна A: границ {boundaries} против {BOUNDARIES_CONTROL} "
          + ("совпало" if boundaries == BOUNDARIES_CONTROL else "РАСХОЖДЕНИЕ"))
    print("вердикт:", "префильтр не теряет границ" if lost == 0 else
          f"ПОТЕРЯ: границ {boundaries}, строк с литералом {with_mark}, примеры строк {missed}")
    return 0 if lost == 0 else 1


def scan(max_dirs=0, out=None, quiet=False):
    rows, total, targets, odd = article_keys()
    print(f"сайдеккар: записей {total}, с полем topic {len(rows)}, "
          f"уникальных ключей {len(targets)}, неидемпотентных public_text {len(odd)}")
    dirs, files = corpus_files(max_dirs)
    print(f"скан: каталогов {len(dirs)}, файлов {len(files)}, байт {sum(f[2] for f in files):,}")
    hits = {}
    human_recs = distinct = parsed = 0
    t0 = time.time()
    for n, (d, p, size) in enumerate(files, 1):
        try:
            with open(p, "rb") as fh:
                for lineno, line in enumerate(fh, 1):
                    if MARK not in line:
                        continue
                    try:
                        rec = json.loads(line.decode("utf-8", "replace"))
                    except (json.JSONDecodeError, ValueError):
                        continue
                    if not isinstance(rec, dict):
                        continue
                    parsed += 1
                    ht = human_text(rec)
                    if not ht:
                        continue
                    human_recs += 1
                    k = key_from_human(ht)
                    distinct += k in targets
                    if k in targets:
                        rec_hit = {"dir": d, "file": os.path.basename(p), "line": lineno,
                                   "session": rec.get("sessionId", ""), "uuid": rec.get("uuid", ""),
                                   "env": ENVELOPE in ht}
                        hits.setdefault(k, []).append(rec_hit)
        except OSError as exc:
            print(f"  пропущен файл {d}: {exc.__class__.__name__}")
        if not quiet and (n % 100 == 0 or n == len(files)):
            print(f"  {n}/{len(files)} файлов, {time.time() - t0:.0f} с, "
                  f"человеческих записей {human_recs}, привязанных статей {len(hits)}/{len(targets)}")
    matched = sorted(hits)
    print(f"\nитог: записей с humanInput распознано {parsed}, непустых human_text {human_recs}, "
          f"попаданий в целевые ключи {len(matched)}")
    print(f"КОНТРОЛЬНАЯ ЦИФРА R0: привязано {len(matched)} статей из {len(rows)} "
          f"({len(matched) * 100.0 / max(1, len(rows)):.1f} %)")
    un = [k for k in targets if k not in hits]
    shape = {"след_санации_[путь]": 0, "http": 0, "ровно_200": 0, "живой_путь": 0, "иное": 0}
    for k in un:
        t = targets[k][0]["topic"]
        bucket = ("след_санации_[путь]" if "[путь]" in t else
                  "http" if "http" in t else
                  "ровно_200" if len(t) == 200 else
                  "живой_путь" if re.search(r"[A-Za-z]:[\\/]", t) else "иное")
        shape[bucket] += 1
    print("unmatched по форме темы:", ", ".join(f"{k} {v}" for k, v in shape.items() if v))
    dupes = {k: v for k, v in hits.items() if len(v) > 1}
    print(f"ключей с несколькими записями-основаниями: {len(dupes)} "
          f"(всего записей-оснований {sum(len(v) for v in hits.values())})")
    env_only = [k for k, v in hits.items() if all(r["env"] for r in v)]
    print(f"привязки только через конверт делегирования: {len(env_only)}")
    if out:
        payload = {"basis": "plan94_r0_hitrate", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                   time.gmtime()), "articles": len(rows), "unique_keys": len(targets),
                   "matched": len(matched), "human_recs": human_recs, "parsed": parsed,
                   "dirs": len(dirs), "files": len(files),
                   "bytes": sum(f[2] for f in files), "unmatched_shape": shape,
                   "envelope_only": len(env_only), "hits": {k: hits[k] for k in matched}}
        session_dir = os.path.join(HERE, "..", "2026-12-03_session", "plan94-g1")
        pathlib_out = out if os.path.isabs(out) or os.path.dirname(out) else \
            os.path.join(session_dir, out)
        with open(pathlib_out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        d = open(pathlib_out, "rb").read()
        marks = sum(d.count(m) for m in (b"eXample", b"Users", b"_work_with_llm"))
        print(f"носитель: {pathlib_out} байт {len(d):,} sha "
              f"{hashlib.sha256(d).hexdigest()[:12]} приватных маркеров {marks}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--log", default=r"C:/Users/eXample/.qoder/projects/"
                    "E--eXample-Documents-Source-Github-Strata-3060Ti/"
                    "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl")
    ap.add_argument("--limit", type=int, default=60001)
    ap.add_argument("--max-dirs", type=int, default=0)
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.audit:
        return audit_filter(a.log, a.limit)
    if a.preflight:
        return preflight(a.max_dirs)
    if a.scan:
        return scan(a.max_dirs, a.out, a.quiet)
    print("укажите --selftest, --preflight или --scan")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
