"""Офлайн-мерки секции «Проверка» плана: сквозной приказ 18.11 и пересъём куска 5.

Часть A - по каждому реальному пути модели, использованному вечером, снять `disk_of()` и
разделить «прогон с поднятым сервером» и «только отказ». Мерка - своя же `disk_of()`, а не
буква диска на глаз.

Часть B - четыре строки с отрицательным dpp пересняты ШТАТНОЙ меркой `series_report.py` по
носителям 17.11 и сверены с таблицей плана; GPU не трогается.

Коды выхода: 0 - обе части сошлись, 1 - расхождения, 2 - носителей нет и проверка не состоялась.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
SERIES = STAND / "docs" / "scripts" / "research" / "series_report.py"
DETECT_DIR = STAND / "engine" / "packaging" / "kit"
GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
TMP = pathlib.Path(r"E:\tmp")
SESSION = GLM / "2026-11-18_session"
OUT: list[str] = []
FAILS: list[str] = []
# Объяснённая находка - не расхождение: носителя нет, а число сверено другим первичником.
NOTES: list[str] = []

# Ожидаемые числа таблицы куска 5 (первичник - план jagged-cove-robin, свод 17.11).
# Разные секции свода 17.11 сняты против РАЗНЫХ баз: рычаги Страты - m96-base-1 (pp 923,7),
# фиксы серии llama - dialog-96k-ssd (pp 928,1). Подмена базы даёт -6,73 вместо -7,17.
EXPECT_128 = {"m128-prof": -1.92, "m128-up-1": 0.02}
EXPECT_STRATA96 = {"m96-base-2": 1.19}
EXPECT_LLAMA96 = {"fix29941-96k": -7.17, "fixes-96k": -9.41, "dialog-96k-ssd": 0.0}
EXPECT_Q4KM_PP = -19.76
BASE_LLAMA96_PP = 928.1
CANDIDATE_DIRS = [TMP, SESSION, GLM / "2026-11-17_session", GLM / "2026-11-16_session",
                  STAND / "artifacts"]
REPORT_1711 = TMP / "series-report-2026-11-17.md"
REPORT_1711_JSON = GLM / "2026-11-17_session" / "series-report-2026-11-17.json"


def say(line: str) -> None:
    OUT.append(line)
    print(line, flush=True)


def journal_paths() -> list[pathlib.Path]:
    """Все журналы с полными носителями вечера: каталог сессии плюс E:/tmp (пара ssd-cw).

    18.11: часть A сначала видела только `SESSION/*.jsonl` и пропускала носители пары
    `ssd-cw-*`, которые прогон пишет в `E:/tmp` - приказ 18.11 оставался непроверенным
    ровно на тех замерах, ради которых он и вводился.
    """
    return sorted(SESSION.glob("*.jsonl")) + sorted(TMP.glob("ssd-cw-*.jsonl"))


def model_paths_real() -> tuple[list[str], list[str]]:
    """Пути моделей из носителей вечера: существующие файлы и фикстуры (выдуманные)."""
    found: set[str] = set()
    # Пробелы в классе символов запрещены: прежний шаблон без \s захватывал всю командную строку
    # от «C:\Program Files\Python314\python.exe … --model D:/…gguf», путь превращался в фикстуру,
    # и модель пары вообще выпадала из проверки приказа 18.11.
    pat_model = re.compile(r"([A-Za-z]:[/\\\\][^\s\"'<>|]*?\.gguf)")
    sources = journal_paths() + list(SESSION.glob("*.txt")) + \
        list((GLM / "scripts").glob("piece6_*.py")) + list(TMP.glob("piece6_*.out")) + \
        [TMP / "master.txt"]
    for p in sources:
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for m in pat_model.finditer(text):
            found.add(m.group(1).replace("\\\\", "\\"))
    real = sorted(x for x in found if pathlib.Path(x).is_file())
    fake = sorted(x for x in found if not pathlib.Path(x).is_file())
    return real, fake


def part_a() -> None:
    say("== часть A: сквозная проверка приказа 18.11 ==")
    sys.path.insert(0, str(DETECT_DIR))
    import detect
    real, fake = model_paths_real()
    say(f"упомянутых путей модели в носителях вечера: {len(real) + len(fake)} "
        f"(реальных файлов: {len(real)}, фикстур: {len(fake)})")
    journals = journal_paths()
    say(f"журналов с носителем: {len(journals)} - " +
        ", ".join(f"{p.name} ({p.stat().st_size} Б)" for p in journals))
    for path in real:
        d = detect.disk_of(path)
        recs = 0
        filed = 0
        mismatch = 0
        for j in journals:
            for line in j.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get("model_path") != path:
                    continue
                recs += 1
                if "disk" in data:
                    filed += 1
                    if (data["disk"] or {}).get("media") != d.get("media"):
                        mismatch += 1
        started = "прогон записал строки" if recs else "сервер не поднимался (записей нет)"
        say(f"{path}: drive={d.get('drive')} media={d.get('media')} bus={d.get('bus')} "
            f"строк в носителях={recs} из них с полем disk={filed} "
            f"-> {started}")
        if recs and d.get("media") != "SSD":
            FAILS.append(f"нарушен приказ 18.11: {path} дал {d.get('media')} при {recs} записях")
        if mismatch:
            FAILS.append(f"{path}: в {mismatch} строках записанное поле disk.media не совпало "
                         f"со свежим {d.get('media')} - носитель не отражает фактический том")
        if not recs and d.get("media") == "SSD":
            say("  (путь без записей и на SSD - это смоук/отказ другого гейта, не находка)")
    for path in fake:
        say(f"фикстура (файла нет на диске, в замере не участвовала): {path}")


def run_series(files: list[pathlib.Path], baseline: str) -> dict:
    args = [str(f) for f in files if f.is_file()]
    if len(args) != len(files):
        missing = [str(f) for f in files if not f.is_file()]
        FAILS.append(f"нет носителей {missing} - пересъём не состоялся")
        return {}
    proc = subprocess.run([sys.executable, "-X", "utf8", str(SERIES), *args,
                           "--baseline", baseline, "--json"], capture_output=True,
                          text=True, errors="replace")
    if proc.returncode:
        FAILS.append(f"series_report по {baseline} дал rc={proc.returncode}: "
                     f"{(proc.stderr or '').strip()[:160]}")
        return {}
    return json.loads(proc.stdout)


def compare(rows: list[dict], expect: dict, label: str) -> None:
    seen = {row["tag"] for row in rows}
    for tag in sorted(set(expect) - seen):
        FAILS.append(f"{label}: тег {tag} не появился в сводке - ожидаемое число нечем сверить")
    for row in rows:
        tag = row["tag"]
        if tag not in expect:
            continue
        got = row.get("delta_pp_pct")
        want = expect[tag]
        ok = got is not None and abs(got - want) <= 0.01
        say(f"{label} {tag}: dpp={got if got is None else round(got, 2)} (ожидалось {want}) "
            f"pp={row['pp']} sha={row['sha']} - {'ОК' if ok else 'РАСХОЖДЕНИЕ'}")
        if not ok:
            FAILS.append(f"{label} {tag}: dpp {got}, в таблице плана {want}")


def resolve(tag: str) -> pathlib.Path | None:
    """Носитель замера по штатному имени `<tag>.log`/`<tag>.jsonl` в известных каталогах.

    Каталоги не сканируются: E:/tmp на HDD и содержит сотни тысяч файлов, скан там виснет.
    """
    for d in CANDIDATE_DIRS:
        for suffix in (".log", ".jsonl"):
            p = d / f"{tag}{suffix}"
            if p.is_file():
                return p
    return None


def base_row_from_report(path: pathlib.Path, tag: str) -> dict | None:
    """Строка базы из первичника 17.11: строка таблицы ПЛЮС отдельная строка `база ...: pp = N`.

    Две независимые записи одного числа в одном носителе; расхождение между ними - провал меры,
    а не «среднее».
    """
    if not path.is_file():
        say(f"первичник {path} не найден - секция серии llama 96k нечем сверить")
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    row = None
    for line in text.splitlines():
        s = line.strip()
        if not (s.startswith("|") and s.endswith("|")):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 6 or cells[0] != tag:
            continue
        try:
            row = {"pp": float(cells[2]), "tg_mean": float(cells[3]),
                   "sha": cells[4].strip("`"), "turns": int(cells[5]), "window": cells[1]}
        except ValueError:
            say(f"строка `{tag}` в первичнике не разобрана: {s[:90]}")
    pp_line = None
    for line in text.splitlines():
        if line.startswith(f"база `--baseline {tag}`"):
            m = re.search(r"pp = ([\d.,]+)", line)
            if m:
                pp_line = float(m.group(1).replace(",", "."))
    if row and pp_line is not None and abs(row["pp"] - pp_line) > 0.05:
        FAILS.append(f"первичник даёт для `{tag}` два разных pp: строка таблицы {row['pp']} "
                     f"против строки базы {pp_line}")
    if row is None:
        FAILS.append(f"в первичнике {path.name} нет разобранной строки `{tag}` - "
                     f"секция серии llama 96k не сверена ничем")
        return None
    row["pp_from_baseline_line"] = pp_line
    return row


def hunt_base_carrier(tag: str) -> list[str]:
    """Где в носителях вечеров упомянут тег базы: ищем команду, которая снимала свод 17.11.

    E:/tmp целиком не сканируется - каталог на HDD с сотнями тысяч файлов, скан виснет
    (урок 17.11). Каталог сессии: только тексты разумного размера, пропуски печатаются.
    """
    found = []
    for d in sorted(GLM.glob("2026-11-*_session")):
        for p in sorted(d.iterdir()):
            if p.name.startswith("piece5-"):
                # Любое своё изделие этой меры (вывод и перенаправленный повтор): печать её
                # строки = самоцитата, артефакт перестаёт быть идемпотентным.
                continue
            if not p.is_file() or p.suffix.lower() not in (".md", ".txt", ".json", ".ps1", ".py",
                                                           ".cmd", ".sh"):
                continue
            if p.stat().st_size > 8_000_000:
                found.append(f"пропущен по размеру: {p.name} ({p.stat().st_size} Б)")
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                found.append(f"не читается: {p.name} ({exc})")
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if tag in line:
                    found.append(f"{p.name}:{i}: {line.strip()[:200]}")
    return found


def load_report_sections() -> dict[str, dict]:
    """Машинный носитель мерки за 17.11: склейка pretty-JSON по секциям свода.

    Именно он, а не markdown-таблица, несёт полную точность (928.0956786085225 против 928,1)
    и отдельные поля `prompt_n` / `tg_values`.
    """
    if not REPORT_1711_JSON.is_file():
        say(f"машинного носителя {REPORT_1711_JSON.name} нет - секция серии llama остаётся "
            f"только по markdown-строке")
        return {}
    text = REPORT_1711_JSON.read_text(encoding="utf-8")
    dec, i, out = json.JSONDecoder(), 0, {}
    while i < len(text):
        while i < len(text) and text[i] in " \r\n\t":
            i += 1
        if i >= len(text):
            break
        obj, i = dec.raw_decode(text, i)
        out[obj.get("baseline", "?")] = obj
    return out


def part_b() -> None:
    say("== часть B: пересъём четырёх отрицательных dpp меркой series_report ==")
    fam128 = [TMP / "m128-base-1.log", TMP / "m128-prof.log", TMP / "m128-up-1.log"]
    res = run_series(fam128, "m128-base-1")
    if res:
        say(f"128k: файлов {len(fam128)}, записей {res['records']}, база pp={res['baseline_pp']}")
        compare(res["rows"], EXPECT_128, "128k")
    fam_strata = [TMP / "m96-base-1.log", TMP / "m96-base-2.log"]
    res = run_series(fam_strata, "m96-base-1")
    if res:
        say(f"96k рычаги Страты: записей {res['records']}, база pp={res['baseline_pp']} - "
            f"граница шума повтора")
        compare(res["rows"], EXPECT_STRATA96, "96k-рычаги")
    base_ssd = resolve("dialog-96k-ssd")
    say(f"носитель базы серии llama `dialog-96k-ssd`: "
        f"{base_ssd if base_ssd else 'не найден по штатному имени'}")
    if base_ssd:
        res = run_series([base_ssd, TMP / "fix29941-96k.log", TMP / "fixes-96k.log"],
                         "dialog-96k-ssd")
        if res:
            say(f"96k серия llama: записей {res['records']}, база pp={res['baseline_pp']}")
            compare(res["rows"], EXPECT_LLAMA96, "96k-llama")
    else:
        hits = hunt_base_carrier("dialog-96k-ssd")
        say(f"упоминания `dialog-96k-ssd` в каталогах сессий glm: {len(hits)}")
        for h in hits[:15]:
            say("  " + h)
        md_row = base_row_from_report(REPORT_1711, "dialog-96k-ssd")
        sec = load_report_sections().get("dialog-96k-ssd")
        if sec:
            srow = {r["tag"]: r for r in sec["rows"]}
            base = srow["dialog-96k-ssd"]
            say(f"машинный носитель {REPORT_1711_JSON.name}: база pp = {base['pp']}, "
                f"tg хода 2+ = {base['tg_mean']}, sha = {base['sha']}, ходов = {base['turns']}, "
                f"prompt_n = {base['prompt_n']}, cached_n = {base['cached_n']}")
            if md_row and abs(md_row["pp"] - base["pp"]) > 0.05:
                FAILS.append(f"первичники расходятся: markdown {md_row['pp']} против JSON {base['pp']}")
        base_pp = sec["baseline_pp"] if sec else (md_row["pp"] if md_row else BASE_LLAMA96_PP)
        res = run_series([TMP / "fix29941-96k.log", TMP / "fixes-96k.log"], "fix29941-96k")
        pp_by_tag = {row["tag"]: row["pp"] for row in res.get("rows", [])}
        for tag, want in sorted(EXPECT_LLAMA96.items()):
            if tag == "dialog-96k-ssd":
                continue
            pp = pp_by_tag.get(tag)
            if pp is None:
                continue
            got = round(100.0 * (pp - base_pp) / base_pp, 2)
            json_delta = next((round(r["delta_pp_pct"], 2) for r in (sec or {}).get("rows", [])
                               if r["tag"] == tag), None)
            ok = abs(got - want) <= 0.01 and (json_delta is None or json_delta == want)
            say(f"{tag}: pp {pp} tok/s (снят сегодня меркой с собственного JSONL) против базы "
                f"{base_pp} tok/s -> dpp {got} % (в таблице {want} %, в JSON-носителе 17.11 "
                f"{json_delta}) - {'согласовано' if ok else 'РАСХОЖДЕНИЕ'}")
            if not ok:
                FAILS.append(f"{tag}: dpp {got} % (JSON 17.11: {json_delta}) против {want} % в плане")
        if sec:
            pn_base = {r["tag"]: r["prompt_n"] for r in sec["rows"]}
            say(f"почему пара нечистая, измеренно: `prompt_n` базы {pn_base['dialog-96k-ssd']} "
                f"против {pn_base['fix29941-96k']} у обоих фиксов - разная длина промпта, "
                f"одна sha хода 1 тут не единственное расхождение")
        if not (TMP / "dialog-96k-ssd.log").is_file():
            NOTES.append("носителя JSONL `dialog-96k-ssd.log` ни на одном томе нет - секция "
                         "серии llama 96k переснята сегодня частично: pp фиксов штатной меркой по "
                         "их журналам, база - из машинного носителя 17.11 (полная точность) и "
                         "markdown-строки того же дня, которые друг другу равны")
    q_old = TMP / "q4km-96k-old.log"
    q_master = GLM / "2026-11-04_session" / "q4km-96k-master.log"
    q_dup = TMP / "q4km-96k-master.log"
    res = run_series([q_old, q_master], "q4km-96k-old")
    if res:
        say(f"q4km: носителей {q_old.stat().st_size} Б и {q_master.stat().st_size} Б, "
            f"записей {res['records']}, дубликат {q_dup.name} не подмешан "
            f"(файл {q_dup.stat().st_size if q_dup.is_file() else 0} Б)")
        compare(res["rows"], {"q4km-96k-master": EXPECT_Q4KM_PP}, "q4km")
        for row in res["rows"]:
            say(f"  {row['tag']}: pp={row['pp']} tg={row['tg_mean']} sha={row['sha']} "
                f"ходов={row['turns']}")


def main() -> int:
    if not SERIES.is_file():
        say(f"ПРОВАЛ: нет мерки {SERIES}")
        return 2
    part_a()
    part_b()
    say("ИТОГ: провалов=" + str(len(FAILS)) + ", объяснённых находок=" + str(len(NOTES)))
    for f in FAILS:
        say("  ПРОВАЛ: " + f)
    for n in NOTES:
        say("  ПРИНЯТО: " + n)
    (SESSION / "piece5-verification-offline.txt").write_text("\n".join(OUT) + "\n",
                                                             encoding="utf-8")
    say(f"носитель: glm/2026-11-18_session/piece5-verification-offline.txt")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
