"""Сводка стоковых точек (stock_point.py) в markdown-таблицы для отчёта «апстрим против форка».

    python stock_grid_table.py [--dir <session>] [--engine all|strata|llama] [--tag grid] [--out <file.md>]
    python stock_grid_table.py --selftest

Формат записи — glm/scripts/stock_point.py: engine, ctx, tag, chars, tokens_per_char, fits_after_retries,
prompt_tokens, completion_tokens, ttft_s, pp, tg, wall_s, warm, cmd, config, log; при отказе только error.

Мера ничего не додумывает: pp/tg/ttft_s только из полей записей, медиана и min..max — по снятым повторам,
причина «почему выше нельзя» — только из текста error (OOM / превышение окна / таймаут), иначе прочерк.
--selftest обязан показать, что испорченный вход меняет вывод; иначе мерка ничего не доказывает.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import statistics
import sys
import tempfile

DEFAULT_DIR = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session"
DASH = "\u2014"  # прочерк: меры нет
FILL_FULL = 0.9  # ниже этого промпт занимает окно не целиком, и точка несопоставима с лесенкой


def classify_error(err: str) -> str:
    """Ярлык причины по тексту ошибки; ничего, чего в тексте нет, не возвращается."""
    low = err.lower()
    m = re.search(r"prompt \((\d+) tokens\)", err)
    if m:
        return f"превышение окна: промпт {m.group(1)} токенов"
    if "out of memory" in low or "oom" in low or "bad_alloc" in low or "not enough memory" in low:
        return "OOM"
    if "timed out" in low or "timeout" in low:
        return "таймаут"
    if "не поднялся" in low:
        return "сервер не поднялся (/health)"
    if "завершился с кодом" in low:
        return "сервер завершился до /health"
    if "ни одного токена" in low or "без токенов" in low:
        return "пустой ответ стрима"
    if "400" in low:
        return "отказ сервера HTTP 400 (причины в тексте нет)"
    if "503" in low:
        return "сервер занят (HTTP 503)"
    return "не классифицировано"


def load_rows(directory: pathlib.Path, engine: str, tag: str | None) -> tuple[list[dict], int, int]:
    """Записи, число пропущенных (не распарсенных) строк и число файлов."""
    if not directory.is_dir():
        raise SystemExit(f"[FAIL] каталог не существует: {directory}")
    files = sorted(directory.glob("stock-*.jsonl"))
    if not files:
        raise SystemExit(f"[FAIL] нет файлов stock-*.jsonl в {directory} — сначала снимите точки stock_point.py")
    rows: list[dict] = []
    skipped = 0
    for f in files:
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                skipped += 1
                continue
            if not isinstance(d, dict) or "engine" not in d or "ctx" not in d:
                skipped += 1
                continue
            if engine != "all" and d.get("engine") != engine:
                continue
            if tag and d.get("tag") != tag:
                continue
            rows.append(d)
    if not rows:
        raise SystemExit(f"[FAIL] файлы есть ({len(files)}), но после фильтра engine={engine} tag={tag} записей нет")
    return rows, skipped, len(files)


def spread(vals: list[float], nd: int) -> str:
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return DASH
    med = round(statistics.median(vals), nd)
    if len(vals) == 1:
        return f"{med:g}"
    return f"{med:g} ({min(vals):g}..{max(vals):g})"


def fill_of(d: dict) -> float | None:
    """Доля окна, которую занял промпт: то, при каком заполнении снята точка."""
    pt, ctx = d.get("prompt_tokens"), d.get("ctx")
    if not isinstance(pt, (int, float)) or not isinstance(ctx, (int, float)) or not ctx:
        return None
    return pt / ctx


def fill_bucket(d: dict) -> float:
    """Корзина по заполнению с шагом 2 %. Точки из разных корзин вместе не медианятся:
    pp и tg зависят от доли занятого окна сильнее, чем от повтора, поэтому склейка
    пилота (заполнение ~70 %) с лесенкой (~99 %) даёт ложную строку вместо двух
    несопоставимых мер. Записи отказа (числа токенов нет) — отдельная корзина."""
    f = fill_of(d)
    return -1.0 if f is None else round(f / 0.02) * 0.02


def groups_of(rows: list[dict]) -> dict[tuple[str, str, int, float], list[dict]]:
    g: dict[tuple[str, str, int, float], list[dict]] = {}
    for d in rows:
        key = (str(d["engine"]), str(d.get("tag") or "run"), int(d["ctx"]), fill_bucket(d))
        g.setdefault(key, []).append(d)
    return g


def ceiling_reasons(rows: list[dict]) -> dict[tuple[str, str], str]:
    """Для каждой серии движок x tag: причины отказов ОКНОМ ВЫШЕ самой верхней успешной точки."""
    g = groups_of(rows)
    tops: dict[tuple[str, str], int] = {}
    for (engine, tag, ctx, _bucket), ds in g.items():
        if any("error" not in d for d in ds):
            key = (engine, tag)
            tops[key] = max(tops.get(key, ctx), ctx)
    labels: dict[tuple[str, str], set[str]] = {}
    for (engine, tag, ctx, _bucket), ds in g.items():
        key = (engine, tag)
        if key not in tops or ctx <= tops[key]:
            continue
        got = {classify_error(str(d.get("error"))) for d in ds if "error" in d}
        if got:
            labels.setdefault(key, set()).update(got)
    return {k: "; ".join(sorted(v)) for k, v in labels.items()}


def window_label(ctx: int, bucket: float) -> str:
    """Окно плюс доля, реально занятая промптом: заполнение выше порога не помечается."""
    if bucket < 0:
        return f"{ctx}"
    return f"{ctx}" if bucket >= FILL_FULL else f"{ctx} ({round(bucket * 100)} % окна)"


def render(rows: list[dict], skipped: int, nfiles: int, meta: str) -> str:
    g = groups_of(rows)
    reasons = ceiling_reasons(rows)
    lines = [f"# Стоковые точки: {meta}", ""]
    lines += ["| движок | tag | окно | повторов | pp медиана (min..max) | tg медиана (min..max) "
              "| TTFT с (min..max) | prompt tok | wall с | почему выше нельзя |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for (engine, tag, ctx, bucket) in sorted(g):
        ds = g[(engine, tag, ctx, bucket)]
        ok = [d for d in ds if "error" not in d]
        if not ok:
            continue
        pt = [d.get("prompt_tokens") for d in ok]
        wl = [d.get("wall_s") for d in ok]
        ceil = reasons.get((engine, tag), "") if ctx == max(
            c for (e, t, c, _b), dd in g.items() if (e, t) == (engine, tag) and any("error" not in d for d in dd)
        ) else ""
        lines.append(f"| {engine} | {tag} | {window_label(ctx, bucket)} | {len(ok)}/{len(ds)} "
                     f"| {spread([d.get('pp') for d in ok], 1)} | {spread([d.get('tg') for d in ok], 2)} "
                     f"| {spread([d.get('ttft_s') for d in ok], 2)} | {spread(pt, 0)} | {spread(wl, 1)} "
                     f"| {ceil or DASH} |")
    fails = [d for d in rows if "error" in d]
    lines += ["", "## Не снялось", ""]
    if fails:
        lines += ["| движок | tag | окно | классификация | сырой текст ошибки |", "|---|---|---|---|---|"]
        for d in sorted(fails, key=lambda x: (str(x["engine"]), str(x.get("tag") or "run"), int(x["ctx"]))):
            err = str(d.get("error"))
            lines.append(f"| {d['engine']} | {d.get('tag') or 'run'} | {d['ctx']} | {classify_error(err)} "
                         f"| {err[:160].replace('|', '\\|').replace(chr(10), ' ')} |")
    else:
        lines.append("Нет отказов в разобранном наборе.")
    n_ok = len(rows) - len(fails)
    lines += ["", f"Разобрано записей: {len(rows)} (успешных {n_ok}, с ошибкой {len(fails)}), "
                  f"пропущено нераспарсенных строк: {skipped}, файлов: {nfiles}.", ""]
    return "\n".join(lines)


# ---------------- саботаж-контроль ----------------

def _rec(pp, tg, ttft, ctx=4096, tag="grid", engine="strata"):
    return {"engine": engine, "ctx": ctx, "tag": tag, "prompt_tokens": 3500, "completion_tokens": 64,
            "ttft_s": ttft, "pp": pp, "tg": tg, "wall_s": ttft + 4.0}


def _write(dirpath: pathlib.Path, name: str, records: list, raw_tail: str = "") -> None:
    body = "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    (dirpath / name).write_text(body + ("\n" + raw_tail if raw_tail else "\n"), encoding="utf-8")


def selftest() -> int:
    base = [_rec(100.0, 10.0, 20.0), _rec(110.0, 12.0, 21.0), _rec(120.0, 14.0, 22.0)]
    out: list[str] = []
    with tempfile.TemporaryDirectory(prefix="stock-grid-selftest-") as tmp:
        d = pathlib.Path(tmp)
        _write(d, "stock-strata-4096-grid.jsonl", base)
        rows, skipped, nf = load_rows(d, "all", None)
        clean = render(rows, skipped, nf, "clean")
        if "110 (100..120)" not in clean or "3/3" not in clean:
            print(f"[FAIL] чистый прогон не даёт ожидаемую медиану/повторы:\n{clean}")
            return 1
        out.append("ok: чистый прогон — медиана pp 110 (100..120), повторов 3/3")

        # саботаж 1: один повтор удалён — вывод обязан измениться
        _write(d, "stock-strata-4096-grid.jsonl", base[:2])
        rows2, sk2, nf2 = load_rows(d, "all", None)
        cut = render(rows2, sk2, nf2, "sabotage: repeat removed")
        if cut == clean:
            print("[FAIL] удаление повтора не изменило вывод — мерка ничего не доказывает")
            return 1
        if "2/2" not in cut or "105 (100..110)" not in cut:
            print(f"[FAIL] при двух повторах ожидалась медиана 105 (100..110) и 2/2:\n{cut}")
            return 1
        out.append("ok: саботаж «повтор удалён» меняет вывод (110 (100..120) 3/3 -> 105 (100..110) 2/2)")

        # саботаж 2: битая строка должна попадать в счётчик пропущенных, а не ронять мерку
        _write(d, "stock-strata-4096-broken.jsonl", base, raw_tail='{"engine": "strata", "ctx": ')
        rows3, sk3, nf3 = load_rows(d, "all", None)
        broken = render(rows3, sk3, nf3, "sabotage: unparseable line")
        if sk3 != 1 or "пропущено нераспарсенных строк: 1" not in broken:
            print(f"[FAIL] нераспарсенная строка не посчитана (skipped={sk3}):\n{broken}")
            return 1
        out.append("ok: саботаж «битая строка» — пропущено нераспарсенных строк: 1, мерка не упала")

        # саботаж 3: отказ обязан попасть в таблицу «Не снялось» с классификацией из текста error
        err = {"engine": "strata", "ctx": 8192, "tag": "grid",
               "error": "RuntimeError: HTTP 400: the request exceeds the context: prompt (9000 tokens)"}
        _write(d, "stock-strata-4096-grid.jsonl", base)
        _write(d, "stock-strata-8192-grid.jsonl", [err])
        rows4, sk4, nf4 = load_rows(d, "all", None)
        failed = render(rows4, sk4, nf4, "sabotage: failure record")
        if "## Не снялось" not in failed or "превышение окна: промпт 9000 токенов" not in failed:
            print(f"[FAIL] отказ не попал в таблицу «Не снялось» с классификацией:\n{failed}")
            return 1
        if "превышение окна: промпт 9000 токенов" not in failed.split("## Не снялось")[0]:
            print("[FAIL] колонка «почему выше нельзя» не заполнена из текста error")
            return 1
        out.append("ok: саботаж «отказ» — строка в таблице «Не снялось» "
                   "и колонка «почему выше нельзя» = превышение окна: промпт 9000 токенов")

        # саботаж 5: точка того же окна, снятая при другом заполнении, не обязана сливаться
        # в одну медиану с остальными — иначе свод выдаёт несуществующий «средний» прогон
        partial = _rec(300.0, 4.0, 10.0)
        partial["prompt_tokens"] = 1000
        _write(d, "stock-strata-4096-grid.jsonl", base + [partial])
        rows5, sk5, nf5 = load_rows(d, "all", None)
        split = render(rows5, sk5, nf5, "sabotage: mixed window fill")
        same_win = [ln for ln in split.splitlines() if ln.startswith("| strata | grid | 4096")]
        if len(same_win) != 2:
            print(f"[FAIL] точки с заполнением 24 % и 86 % одного окна слились в одну строку: {same_win}")
            return 1
        if "4096 (24 % окна)" not in split or "| 300 |" not in split or "110 (100..120)" not in split:
            print(f"[FAIL] раздельные строки по заполнению окна не сведены:\n{split}")
            return 1
        out.append("ok: саботаж «разное заполнение окна» — две отдельные строки (24 % и 86 %), "
                   "медиана лесенки 110 (100..120) не испорчена")

        # саботаж 4: пустой каталог — понятная ошибка, а не пустая таблица
        empty = d / "empty"
        empty.mkdir()
        try:
            load_rows(empty, "all", None)
            print("[FAIL] пустой каталог не дал ошибку")
            return 1
        except SystemExit as e:
            if "нет файлов" not in str(e):
                print(f"[FAIL] сообщение об ошибках пустого каталога невнятное: {e}")
                return 1
            out.append(f"ok: пустой каталог давит понятную ошибку: {e}")
    print("\n".join(out))
    print("selftest ok: 5 контролей пройдено")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=DEFAULT_DIR)
    ap.add_argument("--engine", default="all", choices=["all", "strata", "llama"])
    ap.add_argument("--tag", default=None, help="фильтр по tag (grid/smoke/stock-gpu/stock-cpu), all или пусто - без фильтра")
    ap.add_argument("--out", default=None, help="записать markdown в файл (в stdout печатается всегда)")
    ap.add_argument("--selftest", action="store_true", help="саботаж-контроль на синтетическом входе")
    a = ap.parse_args()
    if a.tag == "all":
        a.tag = None
    if getattr(sys.stdout, "reconfigure", None):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.selftest:
        return selftest()
    rows, skipped, nfiles = load_rows(pathlib.Path(a.dir), a.engine, a.tag)
    meta = f"{a.dir} (engine={a.engine}, tag={a.tag or 'all'})"
    text = render(rows, skipped, nfiles, meta)
    print(text)
    if a.out:
        out_path = pathlib.Path(a.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"[записано] {out_path} ({out_path.stat().st_size} байт, {len(text.splitlines())} строк)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
