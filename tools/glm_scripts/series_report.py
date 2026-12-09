#!/usr/bin/env python3
"""Сводка по серии замеров диалогового стенда (bench_dialog.py).

Каждая строка лога — JSON-запись вида
{"tag": ..., "turn": N, "sha": ..., "prompt_n": ..., "cached_n": ..., "pp": ..., "tg": ..., "n_predict": ...}.
Ход 1 — длинный prefill, ходы 2 и дальше — decode с кэшем префикса.

    python series_report.py series1.log series2.log
    python series_report.py series.log --baseline dialog-80k
    python series_report.py series.log --json
    python series_report.py --selftest

Не-JSON строки (лог сервера, пустые строки) пропускаются молча.
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import re
import statistics
import sys
from dataclasses import dataclass, field

RE_WINDOW = re.compile(r"(\d+)\s*k(?=$|[-_ .,;:/\\])", re.IGNORECASE)
RE_MWINDOW = re.compile(r"\bm(\d{2,3})(?=$|[-_ .])", re.IGNORECASE)
REQUIRED = ("tag", "turn")


@dataclass
class Turn:
    """Один ход диалога."""
    tag: str
    turn: int
    sha: str = ""
    pp: float | None = None
    tg: float | None = None
    prompt_n: int | None = None
    cached_n: int | None = None
    n_predict: int | None = None


@dataclass
class Tag:
    """Все ходы одного тега."""
    tag: str
    turns: list[Turn] = field(default_factory=list)

    def window(self) -> str:
        """Окно из тега («128k» и подобное), если оно там есть."""
        m = RE_WINDOW.search(self.tag)
        if m:
            return f"{m.group(1)}k"
        m = RE_MWINDOW.search(self.tag)
        return f"{m.group(1)}k" if m else "—"

    def first_turn(self) -> Turn | None:
        """Ход 1 — замер prefill."""
        for t in self.turns:
            if t.turn == 1:
                return t
        return min(self.turns, key=lambda t: t.turn) if self.turns else None

    def decode_turns(self) -> list[Turn]:
        """Ходы 2 и дальше — замеры decode."""
        return [t for t in self.turns if t.turn >= 2]

    def tg_mean(self) -> float | None:
        """Среднее tg по ходам 2+."""
        values = [t.tg for t in self.decode_turns() if t.tg is not None]
        return statistics.fmean(values) if values else None

    def pp(self) -> float | None:
        """pp хода 1."""
        first = self.first_turn()
        return first.pp if first else None

    def sha1(self) -> str:
        """sha хода 1."""
        first = self.first_turn()
        return first.sha if first else ""


def _as_float(value) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_int(value) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_record(line: str) -> Turn | None:
    """Разбирает одну строку лога; None, если это не запись замера."""
    text = line.strip()
    if not text or text[0] not in "{[":
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    if any(key not in data for key in REQUIRED):
        return None
    tag = data.get("tag")
    turn = _as_int(data.get("turn"))
    if not isinstance(tag, str) or not tag or turn is None:
        return None
    return Turn(tag=tag,
                turn=turn,
                sha=str(data.get("sha") or ""),
                pp=_as_float(data.get("pp")),
                tg=_as_float(data.get("tg")),
                prompt_n=_as_int(data.get("prompt_n")),
                cached_n=_as_int(data.get("cached_n")),
                n_predict=_as_int(data.get("n_predict")))


def parse_lines(lines) -> tuple[dict[str, Tag], int, int]:
    """Группирует записи по тегу; возвращает теги, число замеров и число мусорных строк."""
    tags: dict[str, Tag] = {}
    good = 0
    junk = 0
    for line in lines:
        turn = parse_record(line)
        if turn is None:
            if line.strip():
                junk += 1
            continue
        good += 1
        tags.setdefault(turn.tag, Tag(turn.tag)).turns.append(turn)
    for item in tags.values():
        item.turns.sort(key=lambda t: t.turn)
    return tags, good, junk


def bit_pairs(tags: dict[str, Tag]) -> list[dict]:
    """Пары тегов с одинаковым окном и сравнение sha хода 1."""
    by_window: dict[str, list[Tag]] = {}
    for item in tags.values():
        by_window.setdefault(item.window(), []).append(item)
    pairs = []
    for window, group in sorted(by_window.items()):
        group.sort(key=lambda t: t.tag)
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                pairs.append({
                    "window": window,
                    "left": a.tag,
                    "right": b.tag,
                    "left_sha": a.sha1(),
                    "right_sha": b.sha1(),
                    "same": a.sha1() == b.sha1() and a.sha1() != "",
                })
    return pairs


def build(tags: dict[str, Tag], baseline: str | None) -> dict:
    """Готовит сводку: строки таблицы, дельты pp и пары битов."""
    base_pp = tags[baseline].pp() if baseline and baseline in tags else None
    rows = []
    for name in sorted(tags):
        item = tags[name]
        pp = item.pp()
        tg = item.tg_mean()
        delta = None
        if pp is not None and base_pp:
            delta = 100.0 * (pp - base_pp) / base_pp
        rows.append({
            "tag": name,
            "window": item.window(),
            "pp": pp,
            "tg_mean": tg,
            "tg_values": [t.tg for t in item.decode_turns() if t.tg is not None],
            "sha": item.sha1(),
            "turns": len(item.turns),
            "prompt_n": item.first_turn().prompt_n if item.first_turn() else None,
            "cached_n": item.first_turn().cached_n if item.first_turn() else None,
            "delta_pp_pct": delta,
        })
    return {"rows": rows, "bits": bit_pairs(tags), "baseline": baseline,
            "baseline_pp": base_pp}


def _fmt(value, digits: int = 1, dash: str = "—") -> str:
    return dash if value is None else f"{value:.{digits}f}"


def print_report(summary: dict, good: int, junk: int, out=None) -> None:
    """Печатает markdown-отчёт."""
    rows = summary["rows"]
    base = summary["baseline"]
    print(f"## Серия замеров\n", file=out)
    print(f"записей разобрано: {good}, строк пропущено как мусор: {junk}", file=out)
    if base:
        base_pp = summary["baseline_pp"]
        print(f"база `--baseline {base}`: pp = {_fmt(base_pp)}", file=out)
    print(file=out)
    header = "| tag | окно | pp хода 1 | tg ходов 2+ | sha хода 1 | ходов |"
    sep = "| --- | --- | ---: | ---: | --- | ---: |"
    if base:
        header += " dpp к базе % |"
        sep += " ---: |"
    print(header, file=out)
    print(sep, file=out)
    for row in rows:
        line = (f"| {row['tag']} | {row['window']} | {_fmt(row['pp'])} | {_fmt(row['tg_mean'], 2)} | "
                f"`{row['sha'] or '—'}` | {row['turns']} |")
        if base:
            line += f" {_fmt(row['delta_pp_pct'], 2)} |"
        print(line, file=out)

    print(file=out)
    print("## Проверка битов (sha хода 1, пары тегов с одинаковым окном)", file=out)
    pairs = summary["bits"]
    if not pairs:
        print("пар для сравнения нет: нужен хотя бы один тег с окном и два тега на это окно", file=out)
    else:
        same = 0
        for pair in pairs:
            verdict = "биты совпадают" if pair["same"] else "биты различаются"
            same += 1 if pair["same"] else 0
            print(f"- {pair['left']} <-> {pair['right']} (окно {pair['window']}): {verdict}", file=out)
            if not pair["same"]:
                print(f"    {pair['left']}: `{pair['left_sha'] or '—'}`", file=out)
                print(f"    {pair['right']}: `{pair['right_sha'] or '—'}`", file=out)
        print(file=out)
        print(f"совпало пар: {same} из {len(pairs)}", file=out)

    if rows:
        print(file=out)
        print("## Детали по тегам", file=out)
        for row in rows:
            tg_list = ", ".join(_fmt(v, 2) for v in row["tg_values"]) or "—"
            print(f"- {row['tag']} (окно {row['window']}): prompt_n = {row['prompt_n']}, "
                  f"cached_n = {row['cached_n']}, tg по ходам: {tg_list}", file=out)


def to_json(summary: dict, good: int, junk: int) -> dict:
    """Машинный вид сводки."""
    return {"records": good, "junk_lines": junk, "baseline": summary["baseline"],
            "baseline_pp": summary["baseline_pp"], "rows": summary["rows"],
            "bits": summary["bits"]}


def selftest() -> int:
    """Самопроверка на выдуманных строках: парсер не падает на мусоре, значения сходятся."""
    lines = [
        '{"tag": "dialog-96k", "turn": 1, "sha": "aaaa111122223333", "prompt_n": 77824, '
        '"cached_n": 0, "pp": 934.8, "tg": 21.5, "n_predict": 256}',
        '{"tag": "dialog-96k", "turn": 2, "sha": "bbbb111122223333", "prompt_n": 14, '
        '"cached_n": 77824, "pp": 12.0, "tg": 20.9, "n_predict": 256}',
        '{"tag": "dialog-96k", "turn": 3, "sha": "cccc111122223333", "prompt_n": 16, '
        '"cached_n": 77838, "pp": 13.0, "tg": 20.1, "n_predict": 256}',
        '{"tag": "dialog-96k-master", "turn": 1, "sha": "aaaa111122223333", "prompt_n": 77824, '
        '"cached_n": 0, "pp": 940.0, "tg": 21.0, "n_predict": 256}',
        '{"tag": "dialog-96k-other", "turn": 1, "sha": "9999111122223333", "prompt_n": 77824, '
        '"cached_n": 0, "pp": 900.0, "tg": 20.0, "n_predict": 256}',
        "это строка лога сервера, а не JSON",
        "",
        "   ",
        '{"tag": "dialog-96k", "turn": 4, "sha": "dddd", "pp": "плохо", "tg": null}',
        '[1, 2, 3]',
        '{"turn": 5}',
    ]
    tags, good, junk = parse_lines(lines)
    problems = []
    if good != 6:
        problems.append(f"разобрано записей {good}, ожидалось 6")
    if junk != 3:
        problems.append(f"мусорных строк {junk}, ожидалось 3 (пустые строки мусором не считаются)")
    if "dialog-96k" not in tags:
        problems.append("нет тега dialog-96k")
    else:
        item = tags["dialog-96k"]
        if len(item.turns) != 4:
            problems.append(f"ходов у dialog-96k {len(item.turns)}, ожидалось 4")
        if item.window() != "96k":
            problems.append(f"окно {item.window()}, ожидалось 96k")
        if abs(item.pp() - 934.8) > 0.01:
            problems.append(f"pp {item.pp()}, ожидалось 934.8")
        if abs(item.tg_mean() - 20.5) > 0.01:
            problems.append(f"tg среднее {item.tg_mean()}, ожидалось 20.5")
        if item.sha1() != "aaaa111122223333":
            problems.append(f"sha {item.sha1()}, ожидалось aaaa111122223333")
        if item.turns[3].pp is not None:
            problems.append("pp из нечисловой строки не должен разбираться")
    if "dialog-96k-master" not in tags:
        problems.append("нет тега dialog-96k-master")
    elif tags["dialog-96k-master"].window() != "96k":
        problems.append("окно тега dialog-96k-master определено неверно")

    summary = build(tags, "dialog-96k")
    pairs = summary["bits"]
    if len(pairs) != 3:
        problems.append(f"пар для сравнения битов {len(pairs)}, ожидалось 3")
    else:
        same_pairs = [p for p in pairs if p["same"]]
        diff_pairs = [p for p in pairs if not p["same"]]
        if len(same_pairs) != 1:
            problems.append(f"совпавших пар {len(same_pairs)}, ожидалась 1")
        if len(diff_pairs) != 2:
            problems.append(f"различающихся пар {len(diff_pairs)}, ожидалось 2")
        for pair in diff_pairs:
            if not pair["left_sha"] or not pair["right_sha"]:
                problems.append("в различающейся паре пустой sha")
    delta = summary["rows"][0]["delta_pp_pct"]
    if delta is None:
        problems.append("нет дельты pp для базового тега")
    elif abs(delta) > 0.01:
        problems.append(f"дельта pp {delta}, ожидалось 0")
    other_row = [r for r in summary["rows"] if r["tag"] == "dialog-96k-other"]
    if not other_row:
        problems.append("нет строки для тега dialog-96k-other")
    elif other_row[0]["delta_pp_pct"] is None:
        problems.append("у небазового тега нет дельты pp")
    elif abs(other_row[0]["delta_pp_pct"] - 100.0 * (900.0 - 934.8) / 934.8) > 0.01:
        problems.append(f"дельта pp небазового тега {other_row[0]['delta_pp_pct']}, ожидалось около -3.73")

    problems += selftest_cp1251(summary, good, junk)
    problems += selftest_mwindow()

    print("== самопроверка series_report ==")
    if problems:
        for item in problems:
            print("ПРОВАЛ:", item)
        print(f"проблем: {len(problems)}")
        return 1
    print("ОК: мусор пропущен, значения сходятся, пары битов и дельта pp считаются верно, "
          "вывод печатается в cp1251, окно извлекается из тегов m96-/m128-")
    return 0


def selftest_cp1251(summary: dict, good: int, junk: int) -> list[str]:
    """Вывод отчёта должен печататься в консоль cp1251 без UnicodeEncodeError.

    На этой машине консоль Windows в cp1251: русские буквы проходят, а Δ и ↔ — нет.
    Поэтому в отчёте только ASCII-символы, а этот кейс ловит возврат не-ASCII.
    """
    problems = []
    buffer = io.StringIO()
    print_report(summary, good, junk, out=buffer)
    text = buffer.getvalue()
    try:
        text.encode("cp1251")
    except UnicodeEncodeError as exc:
        problems.append(f"в выводе есть символ, непредставимый в cp1251: {exc}")
    for bad in ("Δ", "↔"):
        if bad in text:
            problems.append(f"в выводе остался символ {bad!r}: на этой консоли он не печатается")

    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1251", errors="strict")
    try:
        print_report(summary, good, junk, out=stream)
        stream.flush()
    except UnicodeEncodeError as exc:
        problems.append(f"печать в cp1251 упала: {exc}")
    return problems


def selftest_mwindow() -> list[str]:
    """Теги вида m96-… и m128-… должны давать окно 96k и 128k."""
    problems = []
    cases = {
        "m96-base-1": "96k",
        "m96-base-2": "96k",
        "m128-up-1": "128k",
        "m128-up-2": "128k",
    }
    tags = {name: Tag(name) for name in cases}
    for name, expected in cases.items():
        got = tags[name].window()
        if got != expected:
            problems.append(f"окно тега {name} — {got}, ожидалось {expected}")
    # пара тегов одного окна должна попасть в блок проверки битов
    for name in ("m96-base-1", "m128-up-1"):
        tags[name].turns.append(Turn(tag=name, turn=1, sha="aaaa111122223333", pp=934.8))
    pairs = bit_pairs(tags)
    windows = sorted({p["window"] for p in pairs})
    if windows != ["128k", "96k"]:
        problems.append(f"окна пар битов {windows}, ожидалось ['128k', '96k']")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description="сводка по серии замеров bench_dialog")
    ap.add_argument("logs", nargs="*", help="файлы логов со строками JSON")
    ap.add_argument("--baseline", help="тег-база для колонки дельты pp")
    ap.add_argument("--json", action="store_true", help="машинный вывод")
    ap.add_argument("--selftest", action="store_true", help="самопроверка на выдуманных строках")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.logs:
        print("нужен хотя бы один лог или --selftest", file=sys.stderr)
        return 2

    all_lines = []
    for name in args.logs:
        path = pathlib.Path(name)
        if not path.is_file():
            print(f"нет файла: {path}", file=sys.stderr)
            return 2
        all_lines.extend(path.read_text(encoding="utf-8", errors="replace").splitlines())

    tags, good, junk = parse_lines(all_lines)
    if not tags:
        print("не найдено ни одной записи замера: проверьте формат лога", file=sys.stderr)
        return 2

    summary = build(tags, args.baseline)
    if args.json:
        print(json.dumps(to_json(summary, good, junk), ensure_ascii=False, indent=1))
    else:
        print_report(summary, good, junk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
