#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E1 серии K (09.11.2026): данные двух графиков из первичников. Без GPU, без компиляции, без git.

Читает только перечисленные в задании файлы (плюс два отчёта 07.11, где лежит A/B рычага),
пишет один JSON в glm/2026-11-09_session/. Каждое число несёт source вида файл:строка:поле.
Чего в первичниках нет - null и note с причиной; выдуманных значений нет.

Запуск:
  python chart_data.py             собрать JSON
  python chart_data.py --check     перечитать JSON и сверить каждое число со строкой источника
  python chart_data.py --selftest  саботаж-контроль парсеров (битый вход обязан отличаться)
"""
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
S08 = GLM / "2026-11-08_session"
S07 = GLM / "2026-11-07_session"
OUT_DIR = GLM / "2026-11-09_session"
OUT = OUT_DIR / "stageK-chart-data.json"
GRID = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/measurements/grid-2026-11-08.md")
PROFILES = pathlib.Path(r"C:/Projects/Strata-3060Ti/harness/reports/profiles.md")
H2D = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/research/llama-h2d-overlap.md")
PRBODY = S07 / "llama-pr-body-final.md"
CAUSE = S08 / "stageJ-vram-cause-2026-11-08.md"

WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
PROMPT_BY_WINDOW = {"64k": 64641, "80k": 77350, "96k": 86558, "128k": 121777, "160k": 139262}
WINDOW_BY_PROMPT = {v: k for k, v in PROMPT_BY_WINDOW.items()}


def rel(path):
    p = pathlib.Path(path)
    for root in (GLM, pathlib.Path(r"C:/Projects/Strata-3060Ti")):
        try:
            return str(p.relative_to(root)).replace("\\", "/")
        except ValueError:
            continue
    return str(p).replace("\\", "/")


def read_text(path, readers=None):
    if readers is not None and str(path) in readers:
        return readers[str(path)]
    return pathlib.Path(path).read_text(encoding="utf-8", errors="replace")


def num(cell):
    """Число из ячейки таблицы: снимаем жирность, пробелы-разделители и запятую дробной части."""
    if cell is None:
        return None
    t = cell.replace("**", "").replace("`", "").strip()
    t = t.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    if not t or t in ("—", "-", "–", "null"):
        return None
    # 86,568 - разделитель разрядов, а 883,04 - дробная запятая; различаем по форме
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return float(m.group(0)) if m else None


def pair(cell):
    """Пара pp/tg: '962.3 pp / 23.2 tg', '1308.9 / 15.3' или '16.7 → 17.2' (до/после)."""
    if cell is None:
        return None, None
    t = cell.replace("**", "").replace("`", "")
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:pp)?\s*/\s*(\d+(?:[.,]\d+)?)", t)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:→|->)\s*(\d+(?:[.,]\d+)?)", t)
    if not m:
        return None, None
    return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))


def parse_jsonl(text):
    """JSONL мерки: одна запись на строку. Битая строка - ошибка, а не молчаливый пропуск."""
    rows, errors = [], []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except Exception as exc:
            errors.append("строка %d: %s" % (n, exc))
            continue
        if not isinstance(obj, dict) or "pp" not in obj:
            errors.append("строка %d: нет поля pp" % n)
            continue
        obj["_line"] = n
        rows.append(obj)
    return rows, errors


def parse_stage(text):
    """Файлы stageJ: блок '== ... tag=X ==', затем JSON-строка, затем rc."""
    points, errors = [], []
    header, hline = "", 0
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("=="):
            header, hline = s, n
            continue
        if not s.startswith("{"):
            continue
        try:
            obj = json.loads(s)
        except Exception as exc:
            errors.append("строка %d: %s" % (n, exc))
            continue
        obj["_line"] = n
        obj["_header"] = header
        obj["_header_line"] = hline
        m = re.search(r"ncmoe=(\d+)", header)
        obj["_ncmoe_header"] = int(m.group(1)) if m else None
        m = re.search(r"ctx=(\d+)", header)
        obj["_ctx_header"] = int(m.group(1)) if m else None
        points.append(obj)
    return points, errors


def parse_stagek(text):
    """Сырьё серии K (09.11): блок '== model=... ctx=... ncmoe=... ==', JSON либо traceback,
    затем rc и строка 'VRAM max=N MiB строк=M'. Блок без JSON сохраняем: оборванный прогон -
    тоже observation (причина обвала видна по монитору), но pp/tg у него null."""
    blocks, errors = [], []
    cur = None
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("==") and s.endswith("=="):
            cur = {"header": s, "header_line": n, "obj": None, "line": None, "rc": None,
                   "vram_max": None, "vram_line": None, "monitor_rows": None, "failed": False}
            for key, pattern in (("model", r"model=(\S+)"), ("ncmoe", r"ncmoe=(\d+)"),
                                 ("ctx", r"ctx=(\d+)"), ("fill", r"fill=(\d+)")):
                m = re.search(pattern, s)
                cur[key] = (int(m.group(1)) if key != "model" else m.group(1)) if m else None
            blocks.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("{"):
            try:
                cur["obj"] = json.loads(s)
                cur["line"] = n
            except Exception as exc:
                errors.append("строка %d: %s" % (n, exc))
                cur["failed"] = True
        if s.startswith("Traceback"):
            cur["failed"] = True
        m = re.match(r"rc=(\d+)", s)
        if m:
            cur["rc"] = int(m.group(1))
        m = re.search(r"VRAM max=(\d+)\s*MiB\s*строк=(\d+)", s)
        if m:
            cur["vram_max"], cur["vram_line"], cur["monitor_rows"] = int(m.group(1)), n, int(m.group(2))
    return blocks, errors


def parse_md_rows(text):
    """Строки markdown-таблиц с номером строки и заголовком раздела, под которым они стоят."""
    rows, heading = [], ""
    for n, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
            continue
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append({"line": n, "heading": heading, "cells": cells})
    return rows


def md_row(rows, heading_sub, first_cell, occurrence=1):
    hits = [r for r in rows if heading_sub in r["heading"] and r["cells"] and r["cells"][0] == first_cell]
    if len(hits) < occurrence:
        return None
    return hits[occurrence - 1]


def cmd_field(obj, flag):
    cmd = obj.get("cmd") or []
    for i, tok in enumerate(cmd):
        if tok == flag and i + 1 < len(cmd):
            return cmd[i + 1]
    return None


def model_of(obj):
    m = obj.get("model_path") or cmd_field(obj, "-m") or ""
    return pathlib.PureWindowsPath(m).name if m else None


def build_of(obj):
    """Каталог сборки из cmd[0]: llama-3cf/build-stock против llama-master/build-master."""
    cmd = obj.get("cmd") or []
    if not cmd:
        return None
    b = pathlib.PureWindowsPath(cmd[0]).parent.parent
    return "%s/%s" % (b.parent.name, b.name)


def src(path, line, field):
    return "%s:%s:%s" % (rel(path), line, field)


def rec(step, pp, tg, source, note="", prompt_n=None, origin="raw", **extra):
    out = {"step": step, "pp": None if pp is None else round(pp, 2),
           "tg": None if tg is None else round(tg, 2), "source": source, "note": note,
           "origin": origin}
    if prompt_n is not None:
        out["prompt_n"] = int(prompt_n)
    out.update(extra)
    return out


def build(readers=None):
    texts = {}

    def T(path):
        key = str(path)
        if key not in texts:
            texts[key] = read_text(path, readers)
        return texts[key]

    data = {"meta": {
        "task": "E1 серии K, 09.11.2026",
        "script": "glm/scripts/chart_data.py",
        "rule": "каждое число с source файл:строка:поле; ненайденное = null + note",
        "chart1_model": "KAT IQ4_XS (llama и Страта), окно 96k",
        "chart2_model": "heretic Q4_K_M, llama форка, окна 64k-160k",
        "primaries": [],
    }}

    # сырьё серии K снято 09.11 параллельно с этой задачей; читаем, не изменяем
    kfile = OUT_DIR / "stageK-series.txt"
    kblocks, kerrs = [], []
    if kfile.exists():
        kblocks, kerrs = parse_stagek(T(kfile))
    else:
        kerrs = ["файл отсутствует"]
    data["meta"]["primaries"].append({"file": rel(kfile), "records": len(kblocks), "errors": kerrs})

    # --- график 1: llama, KAT IQ4_XS, 96k ---
    c1 = []
    stock = S08 / "stock-llama-98304-stock-gpu.jsonl"
    rows, err = parse_jsonl(T(stock))
    data["meta"]["primaries"].append({"file": rel(stock), "records": len(rows), "errors": err})
    if rows:
        r = rows[0]
        c1.append(rec("stock 3cf03257, штатные флаги, ответ 64", r["pp"], r["tg"],
                      src(stock, r["_line"], "pp/tg/prompt_tokens"),
                      note="сборка %s; ncmoe %s, -ub %s, KV q4_0; пин 3cf03257 до наших правок ggml "
                           "(grid-2026-11-08.md:24)" % (build_of(r), cmd_field(r, "--n-cpu-moe"),
                                                       cmd_field(r, "-ub")),
                      prompt_n=r.get("prompt_tokens"), model=model_of(r), binary=build_of(r)))
    else:
        c1.append(rec("stock 3cf03257, штатные флаги, ответ 64", None, None, rel(stock),
                      note="записей с полем pp нет: %s" % (err or "файл пуст")))

    stock256 = S08 / "stock-llama-98304-stock-gpu-256.jsonl"
    rows, err = parse_jsonl(T(stock256))
    data["meta"]["primaries"].append({"file": rel(stock256), "records": len(rows), "errors": err})
    if rows:
        r = rows[0]
        c1.append(rec("stock 3cf03257, ответ 256", r["pp"], r["tg"],
                      src(stock256, r["_line"], "pp/tg/prompt_tokens"),
                      note="промпт подрезан под влезание (fits_after_retries=%s), поэтому с шагом "
                           "«ответ 64» напрямую не сравним" % r.get("fits_after_retries"),
                      prompt_n=r.get("prompt_tokens"), model=model_of(r)))
    else:
        c1.append(rec("stock 3cf03257, ответ 256", None, None, rel(stock256), note="записей нет"))

    c1.append(rec("+ h2d overlap (05.11, design)", None, None,
                  "docs/research/llama-h2d-overlap.md:3,49-54:status/measured",
                  note="ступень на 96k не снята: документ имеет status design, измерен только трейс "
                       "128k (660.8 GiB, 27-32 s H2D внутри 142 s prefill); в research-index.md:17 "
                       "направление помечено no-go", origin="report"))

    ab = parse_md_rows(T(PRBODY))
    row = md_row(ab, "Additional information", "96k")
    if row is None:
        row = next((r for r in ab if r["cells"] and r["cells"][0] == "96k"), None)
    if row and len(row["cells"]) >= 4:
        off_pp, off_tg = pair(row["cells"][2])
        on_pp, on_tg = pair(row["cells"][3])
        pn = num(row["cells"][1])
        c1.append(rec("+ event lifetime / upload stream (07.11, PR #31850), флаг off", off_pp, off_tg,
                      src(PRBODY, row["line"], "Upload stream off"),
                      note="KAT IQ4_XS, q4_0 KV, -ub 8192, ncmoe 30 (строка 18); сырьё JSONL этой "
                           "пары в первичниках сеанса отсутствует, источник - отчёт",
                      prompt_n=pn, origin="report"))
        c1.append(rec("+ event lifetime / upload stream (07.11, PR #31850), флаг on", on_pp, on_tg,
                      src(PRBODY, row["line"], "Upload stream on"),
                      note="разница с off в пределах шума прогона, SHA ответа идентичен "
                           "a672c953fac1c6a3 (строка 27)", prompt_n=pn, origin="report"))
    else:
        for label in ("off", "on"):
            c1.append(rec("+ event lifetime / upload stream, флаг %s" % label, None, None,
                          rel(PRBODY), note="строка таблицы 96k не найдена", origin="report"))

    c1.append(rec("+ n_copies (GGML_SCHED_COPIES)", None, None,
                  "2026-11-08_session/patches/llama-31850-compliance.patch:ggml-backend.cpp",
                  note="изолированной точки на 96k KAT нет; рычаг снят из PR compliance-патчем "
                       "(ggml-backend.cpp 0/9), поэтому вклад его в текущем head не измерен",
                  origin="report"))

    fork = S08 / "stock-llama-98304-fork-ub2048.jsonl"
    rows, err = parse_jsonl(T(fork))
    data["meta"]["primaries"].append({"file": rel(fork), "records": len(rows), "errors": err})
    if rows:
        r = rows[0]
        c1.append(rec("форк, все патчи, ровно стоковый набор флагов (08.11, этап D)", r["pp"], r["tg"],
                      src(fork, r["_line"], "pp/tg/prompt_tokens"),
                      note="проход 1, сборка %s, ncmoe %s, -ub %s; проход 2 (%s pp) исключён как "
                           "contamination - в это время жил второй экземпляр очереди "
                           "(grid-2026-11-08.md:328-330)" % (
                               build_of(r), cmd_field(r, "--n-cpu-moe"), cmd_field(r, "-ub"),
                               rows[1]["pp"] if len(rows) > 1 else "нет"),
                      prompt_n=r.get("prompt_tokens"), model=model_of(r), binary=build_of(r)))
    else:
        c1.append(rec("форк, все патчи, стоковый набор флагов (08.11)", None, None, rel(fork),
                      note="записей нет"))

    pr = parse_md_rows(T(PROFILES))
    row = md_row(pr, "Итог 07.11", "96k")
    if row and len(row["cells"]) >= 3:
        pp, tg = pair(row["cells"][2])
        c1.append(rec("форк, наша флаговая строка (сетка 07.11)", pp, tg,
                      src(PROFILES, row["line"], "llama pp / tg"),
                      note="ncmoe 30, -ub 8192; та же строка несёт Страту 1308.9/15.3",
                      origin="report"))
    else:
        c1.append(rec("форк, наша флаговая строка (сетка 07.11)", None, None, rel(PROFILES),
                      note="строка 96k в разделе «Итог 07.11» не найдена", origin="report"))

    kat30 = next((b for b in kblocks if b.get("model") == "K-audit-kat30" and b["obj"]), None)
    if kat30:
        o = kat30["obj"]
        c1.append(rec("KAT IQ4_XS, ncmoe 30, аудит 09.11 (-ub 2048, ответ 128)", o["pp"], o["tg"],
                      src(kfile, kat30["line"], "pp/tg/prompt_n"),
                      note="VRAM max %s МиБ, запас %s МиБ - точка здорова; с точками 07.11 "
                           "(-ub 8192, ответ 256) и со стоком (-ub 2048, ответ 64) напрямую не "
                           "сравнима: различаются флаги и длина ответа" % (
                               kat30["vram_max"], 8192 - kat30["vram_max"]),
                      prompt_n=o.get("prompt_n"), origin="raw"))
    else:
        c1.append(rec("KAT IQ4_XS, ncmoe 30, аудит 09.11", None, None, rel(kfile),
                      note="блок K-audit-kat30 не найден или без JSON", origin="raw"))

    c1.append(rec("ncmoe 33", None, None,
                  "2026-11-08_session/stageJ-ncmoe33-96k.txt:2:tag",
                  note="серия ncmoe 33 снята на heretic Q4_K_M (prompt_n 86558), а график 1 - KAT "
                       "IQ4_XS (prompt_tokens 86568); точки ncmoe 33 на KAT нет ни в серии 08.11, "
                       "ни в аудите 09.11 (там KAT снят только при ncmoe 30)",
                  origin="report"))
    data["chart1_96k"] = c1

    # --- график 1: Страта, KAT IQ4_XS, 96k ---
    cs = []
    grid_rows = parse_md_rows(T(GRID))
    cs.append(rec("stock Страта 146df3c4 (fp32 KV)", None, None,
                  src(GRID, 188, "раздел 3.3") + ";" + src(GRID, 212, "строка 96k = прочерк"),
                  note="96k не снимается: fp32 KV съедает память задолго до окна, лесенка стока "
                       "закрыта на 32k (123.1 pp)", origin="report"))
    row = md_row(pr, "Super-chunk", "96k")
    if row and len(row["cells"]) >= 6:
        n1, n4 = num(row["cells"][2]), num(row["cells"][3])
        tg1, tg4 = pair(row["cells"][5])
        cs.append(rec("форк, super-chunk N=1 (05.11)", n1, tg1,
                      src(PROFILES, row["line"], "N=1 pp / tg N=1"),
                      note="prefill 2048, MTP 0, engine-sc/build-sc; N=1 совпадает с базовой сборкой "
                           "в пределах шума", origin="report"))
        cs.append(rec("+ super-chunk N=4 (05.11)", n4, tg4,
                      src(PROFILES, row["line"], "N=4 pp / tg N=4"),
                      note="Δ pp по таблице +28 %; слой-мажорный обход, эксперты слоя стейджатся "
                           "один раз на N чанков", origin="report"))
    else:
        for label in ("N=1", "N=4"):
            cs.append(rec("форк, super-chunk %s (05.11)" % label, None, None, rel(PROFILES),
                          note="строка 96k в разделе Super-chunk не найдена", origin="report"))
    row = md_row(pr, "Итог 07.11", "96k")
    if row and len(row["cells"]) >= 2:
        pp, tg = pair(row["cells"][1])
        cs.append(rec("+ FA all, super N=4 (07.11)", pp, tg,
                      src(PROFILES, row["line"], "Страта pp / tg"),
                      note="STRATA_Q36_FA_LAYER=all, STRATA_Q36_SUPER_CHUNK=4, KV q4_0, att 256, "
                           "MTP 0; профиль strata-kat-iq4xs-96k-super-main-fa", origin="report"))
    else:
        cs.append(rec("+ FA all, super N=4 (07.11)", None, None, rel(PROFILES),
                      note="строка 96k не найдена", origin="report"))

    n8 = [r for r in grid_rows if "4.2" in r["heading"] and r["cells"] and r["cells"][0] in ("1", "2")]
    if len(n8) == 2:
        pps, tgs = [], []
        for r in n8:
            pps += [num(x) for x in r["cells"][1].split("/")]
            tgs += [num(x) for x in r["cells"][2].split("/")]
        pps = [x for x in pps if x is not None]
        tgs = [x for x in tgs if x is not None]
        if len(pps) == 6:
            mean_pp = sum(pps) / len(pps)
            mean_tg = sum(tgs) / len(tgs) if tgs else None
            stated, stated_line = None, None
            for n, line in enumerate(T(GRID).splitlines(), 1):
                m = re.search(r"среднее\s+(\d+(?:\.\d+)?)\s+против контроля", line)
                if m:
                    stated, stated_line = float(m.group(1)), n
                    break
            refs = src(GRID, n8[0]["line"], "pp по повторам") + ";" + \
                src(GRID, n8[1]["line"], "pp по повторам")
            if stated_line:
                refs += ";" + src(GRID, stated_line, "среднее по тексту")
            note = ("среднее из шести %s; разброс %.1f-%.1f; tg среднее %.2f; не берём - ниже "
                    "гейта 4 %% и decode хуже контроля в пяти повторах из шести"
                    % ("/".join("%.1f" % x for x in pps), min(pps), max(pps), mean_tg or 0.0))
            if stated is not None:
                note += "; сверка с текстом раздела: заявлено %.1f, расхождение %.3f" % (
                    stated, abs(mean_pp - stated))
            cs.append(rec("super N=8 (08.11, этап C, 6 повторов)", mean_pp, mean_tg, refs,
                          note=note, origin="computed", inputs_pp=pps, inputs_tg=tgs,
                          stated_mean=stated))
        else:
            cs.append(rec("super N=8 (08.11, этап C)", None, None, rel(GRID),
                          note="ожидалось 6 повторов, разобрано %d" % len(pps), origin="computed"))
    else:
        cs.append(rec("super N=8 (08.11, этап C)", None, None, rel(GRID),
                      note="строки серий 1/2 в разделе 4.2 не найдены", origin="report"))
    cs.append(rec("ncmoe 33", None, None, "harness/reports/profiles.md:раздел Страта",
                  note="--n-cpu-moe - рычаг llama; у Страты свой кэш экспертов, точки ncmoe 33 на "
                       "96k KAT в первичниках нет", origin="report"))
    data["chart1_strata"] = cs

    # --- график 2: heretic Q4_K_M, окна 64k-160k ---
    morning_file = S08 / "grid-heretic-q4km-2026-11-08.jsonl"
    morning, err = parse_jsonl(T(morning_file))
    data["meta"]["primaries"].append({"file": rel(morning_file), "records": len(morning), "errors": err})
    by_window = {r.get("window"): r for r in morning}

    series = {}
    for name in ("stageJ-ncmoe33-windows.txt", "stageJ-ncmoe33-96k.txt", "stageJ-ncmoe36-short.txt",
                 "stageJ-ncmoe36-long.txt", "stageJ-control-and-windows.txt"):
        path = S08 / name
        pts, errs = parse_stage(T(path))
        data["meta"]["primaries"].append({"file": rel(path), "records": len(pts), "errors": errs})
        for p in pts:
            tag = p.get("tag", "")
            m = re.search(r"ncmoe(\d+)-", tag)
            if not m:
                continue
            # окно берём по prompt_n: тег «J-ncmoe36-86k» - это длина промпта 86558, а окно ctx
            # то же 98304, что у «J-ncmoe33-96k»; по суффиксу тега точка потерялась бы
            w = WINDOW_BY_PROMPT.get(p.get("prompt_n"))
            if w is None:
                m2 = re.search(r"ncmoe\d+-(\d+k)", tag)
                w = m2.group(1) if m2 else None
            if w is None:
                continue
            series.setdefault((int(m.group(1)), w), []).append((path, p))

    c2 = []
    for w in WINDOWS:
        row = {"window": w, "prompt_n": PROMPT_BY_WINDOW[w], "model": "heretic Q4_K_M"}
        m = by_window.get(w)
        if m:
            row["pp_28_30"] = round(m["pp"], 2)
            row["tg_28_30"] = round(m["tg"], 2)
            row["prompt_n"] = m.get("prompt_n", PROMPT_BY_WINDOW[w])
            row["source_28_30"] = src(morning_file, m["_line"], "pp/tg/prompt_n")
            row["note_28_30"] = ("утро 08.11, ncmoe 28 для 64k/80k и 30 для 96k/128k "
                                 "(stageJ-vram-cause-2026-11-08.md:57-66); -ub %s" % m.get("ub"))
        else:
            row["pp_28_30"] = None
            row["tg_28_30"] = None
            row["source_28_30"] = rel(morning_file)
            row["note_28_30"] = ("окно %s в утренней сетке не снято: в JSONL четыре записи "
                                 "(64k/80k/96k/128k); в stageJ-vram-cause-2026-11-08.md:66 стоит "
                                 "«не снято»" % w)
        for ncmoe, key_pp, key_tg in ((33, "pp_33", "tg_33"), (36, "pp_36", "tg_36")):
            hits = series.get((ncmoe, w), [])
            if hits:
                path, p = hits[0]
                row[key_pp] = round(p["pp"], 2)
                row[key_tg] = round(p["tg"], 2)
                row["source_%d" % ncmoe] = src(path, p["_line"], "pp/tg")
                row["note_%d" % ncmoe] = "tag %s, prompt_n %s, rc-блок %s" % (
                    p.get("tag"), p.get("prompt_n"), p.get("_header"))
                if p.get("prompt_n") != PROMPT_BY_WINDOW[w]:
                    row["note_%d" % ncmoe] += "; ВНИМАНИЕ: prompt_n отличается от эталона окна"
            else:
                row[key_pp] = None
                row[key_tg] = None
                row["source_%d" % ncmoe] = "2026-11-08_session/stageJ-ncmoe%d-*.txt" % ncmoe
                row["note_%d" % ncmoe] = "точки с tag ncmoe%d-%s в первичниках нет" % (ncmoe, w)
        c2.append(row)
    data["chart2_windows"] = c2

    # --- кривая ncmoe 30 и VRAM: нужны для E2, цифры те же первичники ---
    curve = []
    curve_files = [("stageJ-ncmoe-ab.txt", 30), ("stageJ-length-curve.txt", 30),
                   ("stageJ-length-curve-warm.txt", 30), ("stageJ-A1-r2.txt", 30),
                   ("stageJ-control-and-windows.txt", 30), ("stageJ-vram-ncmoe36.txt", 36),
                   ("stageJ-ncmoe36-long.txt", 36)]
    for name, ncmoe in curve_files:
        path = S08 / name
        pts, errs = parse_stage(T(path))
        for p in pts:
            tag = p.get("tag", "")
            if ncmoe == 30 and not (tag.startswith("J-ab-ncmoe30") or tag.startswith("J-len-")
                                    or tag.startswith("J-A1-r2") or tag.startswith("J-control30")):
                continue
            if ncmoe == 36 and not tag.startswith("J-ncmoe36"):
                continue
            curve.append({"tag": tag, "ncmoe": ncmoe, "prompt_n": p.get("prompt_n"),
                          "pp": round(p["pp"], 2), "tg": round(p["tg"], 2),
                          "wall_s": p.get("seconds"), "ub": p.get("ub"),
                          "source": src(path, p["_line"], "pp/tg/prompt_n/seconds")})
    curve.sort(key=lambda r: (r["ncmoe"], r["prompt_n"] or 0))
    data["curve_ncmoe30_36"] = curve

    vram = []
    cause_rows = parse_md_rows(T(CAUSE))
    for ncmoe, value, source, note, origin in (
        (30, 7738, src(GRID, 502, "раздел 5.1"),
         "свободно ~450 МиБ из 8192; сырой монитор nvidia-smi для ncmoe 30 в перечисленных "
         "первичниках отсутствует, источник - отчёт", "report"),
        (33, 6940, src(GRID, 502, "раздел 5.1"),
         "сырой монитор для ncmoe 33 в перечисленных первичниках отсутствует; дублируется в "
         "msg-14d2c6e.txt:30", "report"),
    ):
        vram.append({"ncmoe": ncmoe, "used_mib": value, "total_mib": 8192,
                     "source": source, "note": note, "origin": origin})
    csv_path = S08 / "stageJ-vram-ncmoe36-monitor.csv"
    vals = []
    for n, line in enumerate(T(csv_path).splitlines(), 1):
        m = re.search(r"(\d+)\s*MiB", line)
        if m:
            vals.append((n, int(m.group(1))))
    if vals:
        uniq = sorted({v for _, v in vals})
        top = uniq[-1]
        top_line = next(n for n, v in vals if v == top)
        vram.append({"ncmoe": 36, "used_mib": top, "total_mib": 8192,
                     "source": src(csv_path, top_line, "колонка memory.used"),
                     "note": "подтверждено сырым монитором: %d строк, диапазон %d-%d MiB, максимум "
                             "на строке %d; строка 1 - %d MiB до загрузки модели" % (
                                 len(vals), uniq[0], top, top_line, vals[0][1]),
                     "origin": "raw"})
    else:
        vram.append({"ncmoe": 36, "used_mib": None, "total_mib": 8192, "source": rel(csv_path),
                     "note": "строк с MiB не найдено", "origin": "raw"})
    data["vram_by_ncmoe"] = vram

    step = next((r for r in cause_rows if r["cells"] and r["cells"][0] == "61 475"), None)
    data["intra_run_step"] = {
        "pp_by_chunk": [995, 646, 460, 79],
        "tokens_by_chunk": ["4k", "32k", "35k", "43k"],
        "chunk_seconds": "26-38 с на 2048 токенов = ~550 МБ/с трафика весов",
        "source": src(CAUSE, 23, "абзац «Внутри прогона 66k»") + ";" + src(CAUSE, 24, "трафик"),
        "note": "ступенька снята по журналу прогона 66k; сырой журнал E:\\tmp\\llama-J-*.log в "
                "перечисленных первичниках не лежит, поэтому origin=report",
        "origin": "report",
    }
    krows = []
    for b in kblocks:
        o = b["obj"] or {}
        free = 8192 - b["vram_max"] if b["vram_max"] is not None else None
        note = "блок %s; rc=%s" % (b["header"], b["rc"])
        if b["failed"] or o.get("pp") is None:
            note += ("; прогон оборван (traceback, rc=%s): скорости нет, монитор снят %s строк, "
                     "VRAM max %s МиБ - причина видна по монитору, а не по pp" % (
                         b["rc"], b["monitor_rows"], b["vram_max"]))
        if free is not None:
            note += "; запас %d МиБ вычислен как 8192 - VRAM max" % free
        krows.append({
            "tag": o.get("tag") or b.get("model"), "model_slot": b.get("model"),
            "ncmoe": b.get("ncmoe"), "ctx": b.get("ctx"), "prompt_n": o.get("prompt_n"),
            "pp": round(o["pp"], 2) if o.get("pp") is not None else None,
            "tg": round(o["tg"], 2) if o.get("tg") is not None else None,
            "wall_s": o.get("seconds"), "vram_max_mib": b["vram_max"], "free_mib": free,
            "monitor_rows": b["monitor_rows"], "rc": b["rc"],
            "status": "oborvan" if (b["failed"] or o.get("pp") is None) else "ok",
            "source": src(kfile, b["line"], "pp/tg/prompt_n") if b["line"] else rel(kfile),
            "source_vram": src(kfile, b["vram_line"], "VRAM max/строк") if b["vram_line"] else rel(kfile),
            "note": note, "origin": "raw",
        })
    data["stageK_2026_11_09"] = krows

    h31 = next((r for r in krows if r["tag"] == "K-heretic31"), None)
    h32 = next((r for r in krows if r["tag"] == "K-heretic32"), None)
    h33 = next((r for r in krows if r["tag"] == "K-audit-heretic33"), None)
    if h31 and h32 and h33:
        data["headroom_finding"] = {
            "claim": "простое правило «запас < 500 МиБ -> обвал» опровергнуто серией K",
            "rows": [
                {"ncmoe": 30, "vram_max_mib": 7738, "free_mib": 454, "pp": 60.65, "origin": "report",
                 "source": src(GRID, 502, "VRAM 7738 из 8192") + ";" +
                           src(S08 / "stageJ-A1-r2.txt", 3, "pp")},
                {"ncmoe": 31, "vram_max_mib": h31["vram_max_mib"], "free_mib": h31["free_mib"],
                 "pp": h31["pp"], "origin": "raw",
                 "source": h31["source"] + ";" + h31["source_vram"]},
                {"ncmoe": 32, "vram_max_mib": h32["vram_max_mib"], "free_mib": h32["free_mib"],
                 "pp": h32["pp"], "origin": "raw",
                 "source": h32["source"] + ";" + h32["source_vram"]},
                {"ncmoe": 33, "vram_max_mib": h33["vram_max_mib"], "free_mib": h33["free_mib"],
                 "pp": h33["pp"], "origin": "raw",
                 "source": h33["source"] + ";" + h33["source_vram"]},
            ],
            "note": "при ncmoe 31 занято БОЛЬШЕ (запас %d МиБ), чем при больном 30 (454 МиБ), а pp "
                    "%s против 60.65 - значит вытеснение задаётся раскладкой аллокаций, а не только "
                    "остатком. Повтор 33 сегодня: pp %s против вчерашних 853.30 (-1.2 %%), VRAM %s "
                    "против 6940" % (h31["free_mib"], h31["pp"], h33["pp"], h33["vram_max_mib"]),
            "origin": "computed",
        }
    data["meta"]["files_read"] = sorted(rel(k) for k in texts)
    return data


def numbers_in(line):
    """Все числа строки источника: 86,568 и 139 262 - разряды, 883,04 - дробная запятая."""
    t = line.replace("**", "").replace("`", "")
    t = t.replace("\u00a0", " ").replace("\u202f", " ")
    t = re.sub(r"(?<=\d)[, ](?=\d{3}(?!\d))", "", t)
    t = t.replace(",", ".")
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]


def check(data):
    """Каждое ненулевое число обязано найтись в cited строке источника; каждый null - с note."""
    problems, checked = [], 0
    cache = {}
    keys = ("pp", "tg", "prompt_n", "pp_33", "tg_33", "pp_36", "tg_36", "pp_28_30", "tg_28_30",
            "used_mib", "vram_max_mib")

    def lines_of(refs):
        out = []
        for ref in refs:
            for one in ref.split(";"):
                parts = one.split(":")
                if len(parts) < 2 or not parts[1].isdigit():
                    continue
                p = None
                for root in (GLM, pathlib.Path(r"C:/Projects/Strata-3060Ti")):
                    cand = root / parts[0]
                    if cand.exists():
                        p = cand
                        break
                if p is None:
                    problems.append("источник не существует: %s" % one)
                    continue
                if str(p) not in cache:
                    cache[str(p)] = p.read_text(encoding="utf-8", errors="replace").splitlines()
                ls = cache[str(p)]
                n = int(parts[1])
                if 1 <= n <= len(ls):
                    out.append(ls[n - 1])
                else:
                    problems.append("строки %d нет в %s" % (n, parts[0]))
        return out

    def walk(obj):
        nonlocal checked
        if isinstance(obj, dict):
            refs = [v for k, v in obj.items() if k.startswith("source") and isinstance(v, str)]
            pool = []
            for line in lines_of(refs):
                pool += numbers_in(line)
            origin = obj.get("origin", "report")
            tol = 0.006 if origin == "raw" else 0.05
            for k in keys:
                if k not in obj:
                    continue
                v = obj[k]
                if v is None:
                    notes = [x for kk, x in obj.items() if kk.startswith("note") and x]
                    if not notes:
                        problems.append("null без note: %s" % obj.get("step", obj.get("window", k)))
                    continue
                checked += 1
                if origin == "computed" and k in ("pp", "tg"):
                    inputs = obj.get("inputs_%s" % k) or []
                    if not inputs:
                        problems.append("computed без inputs: %s" % obj.get("step"))
                        continue
                    if abs(round(sum(inputs) / len(inputs), 2) - v) > 0.006:
                        problems.append("среднее не сходится: %s=%s против inputs %s" % (
                            obj.get("step"), v, inputs))
                    missing = [x for x in inputs if not any(abs(x - y) <= 0.05 for y in pool)]
                    if missing:
                        problems.append("повторы не найдены в источнике: %s" % missing)
                    continue
                if not any(abs(x - v) <= tol for x in pool):
                    problems.append("число %s=%s не найдено в cited строках (origin=%s): %s" % (
                        k, v, origin, refs))
            if obj.get("free_mib") is not None:
                checked += 1
                base = obj.get("vram_max_mib")
                if base is not None:
                    if obj["free_mib"] != 8192 - base:
                        problems.append("запас %s не равен 8192 - %s" % (obj["free_mib"], base))
                elif not (any(abs(x - 8192) <= 0.05 for x in pool)
                          and any(abs(x - (8192 - obj["free_mib"])) <= 0.05 for x in pool)):
                    problems.append("запас %s не выводится из cited строк: %s" % (
                        obj["free_mib"], refs))
            for v in obj.get("pp_by_chunk", []):
                checked += 1
                if not any(abs(x - v) <= 0.05 for x in pool):
                    problems.append("ступенька %s не найдена в cited строках" % v)
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for x in obj:
                walk(x)

    walk(data)
    return checked, problems


def selftest():
    failures, checks = [], []

    def expect(cond, label):
        checks.append(label)
        if not cond:
            failures.append(label)

    pts, errs = parse_stage('== tag=X ==\n{"tag": "X", "pp": 1.0,}\nrc=0\n')
    expect(pts == [] and len(errs) == 1, "битый JSON в stageJ обязан дать ошибку, а не точку")
    rows, errs = parse_jsonl('{"pp": 5.0}\n{"pp": }\n')
    expect(len(rows) == 1 and len(errs) == 1, "битый JSON в JSONL не должен превращаться в число")
    rows, errs = parse_jsonl('{"pp": 5.0}\n\n')
    expect(len(rows) == 1 and not errs, "пустая строка JSONL - не ошибка")
    expect(num("**1024.0**") == 1024.0, "жирная ячейка")
    expect(num("139 262") == 139262.0, "пробел-разделитель разрядов")
    expect(num("86,568") == 86568.0, "запятая-разделитель разрядов")
    expect(num("—") is None, "прочерк = null")
    expect(pair("962.3 pp / 23.2 tg") == (962.3, 23.2), "пара pp/tg")
    expect(pair("16.7 → 17.2") == (16.7, 17.2), "пара до/после через стрелку")
    expect(pair("—") == (None, None), "прочерк в паре")
    md = "## 3.2 текст\n| окно | pp |\n| --- | ---: |\n| 96k | 619.9 |\n"
    r = md_row(parse_md_rows(md), "3.2", "96k")
    expect(r is not None and num(r["cells"][1]) == 619.9, "поиск строки под разделом")
    expect(md_row(parse_md_rows(md), "нет такого", "96k") is None, "чужой раздел не должен находиться")

    ktext = ('== model=K-x ctx=98304 fill=260000 ncmoe=31 ==\n'
             '{"tag": "K-x", "prompt_n": 86558, "pp": 794.44, "tg": 19.96, "seconds": 115.5}\n'
             'rc=0\nVRAM max=7867 MiB строк=80\n'
             '== model=K-broken ctx=98304 ncmoe=30 ==\nTraceback (most recent call last):\nrc=1\n'
             'VRAM max=7827 MiB строк=175\n')
    kb, ke = parse_stagek(ktext)
    expect(len(kb) == 2 and kb[0]["vram_max"] == 7867 and kb[0]["monitor_rows"] == 80 and not ke,
           "серия K: JSON, rc и строка монитора разобраны")
    expect(kb[1]["obj"] is None and kb[1]["failed"] and kb[1]["vram_max"] == 7827,
           "оборванный прогон сохранён с монитором и без скорости")
    tampered_k = build(readers={str(OUT_DIR / "stageK-series.txt"): ktext.replace("794.44", "1.5")})
    expect(tampered_k["stageK_2026_11_09"][0]["pp"] == 1.5,
           "саботаж серии K обязан менять число в JSON")

    base = build()
    target = S08 / "stageJ-ncmoe33-windows.txt"
    original = read_text(target)
    sabotaged = original.replace("883.0378458100433", "1.25")
    expect(sabotaged != original, "саботаж должен изменить текст (иначе контроль пустой)")
    tampered = build(readers={str(target): sabotaged})
    w64 = next(r for r in tampered["chart2_windows"] if r["window"] == "64k")
    b64 = next(r for r in base["chart2_windows"] if r["window"] == "64k")
    expect(w64["pp_33"] == 1.25 and b64["pp_33"] != 1.25,
           "число обязано браться из файла: подмена текста меняет результат")
    checked, problems = check(base)
    expect(checked > 30, "сверка должна проверить больше 30 чисел, получено %d" % checked)
    expect(not problems, "сверка базовой сборки: %s" % problems[:3])
    print("selftest: проверок %d, провалов %d" % (len(checks), len(failures)))
    for f in failures:
        print("  ПРОВАЛ: %s" % f)
    print("check: чисел сверено %d, расхождений %d" % (checked, len(problems)))
    for p in problems[:10]:
        print("  %s" % p)
    return 1 if failures or problems else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    data = build()
    if "--check" in sys.argv:
        if not OUT.exists():
            print("нет %s - сначала соберите JSON" % OUT)
            return 1
        on_disk = json.loads(OUT.read_text(encoding="utf-8"))
        if on_disk != data:
            print("JSON на диске расходится с пересборкой из первичников")
            return 1
        checked, problems = check(on_disk)
        print("check: чисел сверено %d, расхождений %d" % (checked, len(problems)))
        for p in problems:
            print("  %s" % p)
        return 1 if problems else 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                   newline="\n")
    n_num = n_null = 0
    for key in ("chart1_96k", "chart1_strata", "chart2_windows"):
        for r in data[key]:
            for k, v in r.items():
                if k in ("pp", "tg", "pp_33", "tg_33", "pp_36", "tg_36", "pp_28_30", "tg_28_30"):
                    if v is None:
                        n_null += 1
                    else:
                        n_num += 1
    print("записан %s" % rel(OUT))
    print("ступеней chart1_96k=%d chart1_strata=%d окон chart2=%d" % (
        len(data["chart1_96k"]), len(data["chart1_strata"]), len(data["chart2_windows"])))
    print("чисел %d, null %d, кривая %d точек, VRAM %d записей" % (
        n_num, n_null, len(data["curve_ncmoe30_36"]), len(data["vram_by_ncmoe"])))
    checked, problems = check(data)
    print("check: чисел сверено %d, расхождений %d" % (checked, len(problems)))
    for p in problems:
        print("  %s" % p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())