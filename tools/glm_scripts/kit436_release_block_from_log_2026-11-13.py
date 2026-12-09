#!/usr/bin/env python3
"""Сборщик блока «Меры прогона» тела релиза из двух первичников: журнала Actions и API ассета.

Зачем: в теле релиза этот блок - единственные числа, которые читает пользователь. Прежний
порядок был ручным: строки журнала переписывались глазами, и именно там появились байты
CUDA-рантайма, которых в журнале нет (печатается 492.4 МиБ, а в теле стояло 516 353 248 байт).
Генератор печатает только то, что извлечено из журнала, и отказывается (rc=2), если хотя бы
одного поля нет, - вместо подстановки числа по памяти.

Контроль честности - флаг --check-run11: на журнале уже опубликованного прогона 11 он сверяет
каждое извлечённое поле с числом, которое сегодня стоит в теле релиза. Без контроля генератор
мог бы «видеть» числа в любом входе.

Использование:
    python -X utf8 kit436_release_block_from_log_2026-11-13.py --log E:/tmp/ev_raw_job<id>.log --run 43422717479 --check-run11
    ... --log <журнал нового прогона> --run <id> --tag <тег> --write E:/tmp/kit420_run_block_new.md

Коды: 0 - блок собран (с --check-run11 - и все поля совпали с эталоном); 1 - расхождения полей
с эталоном либо прогон не зелёный; 2 - поле не извлечено из журнала, вход нечитаем или API
недоступен.
"""
import json
import re
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"


def num(n):
    """852112426 -> '852 112 426' - разрядный пробел, как в опубликованном теле."""
    return " ".join("{:,}".format(int(n)).split(","))


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        return None
    for line in p.stdout.splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


def get(url, tok):
    h = {"User-Agent": "kit-release-block", "Accept": "application/vnd.github+json"}
    if tok:
        h["Authorization"] = "token " + tok
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s (%s)" % (url.split("?")[0], e))
        raise SystemExit(2)


def strip_ts(line):
    line = re.sub(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z ", "", line)
    return re.sub(r"\x1b\[[0-9;]*m", "", line).strip()


# Поля, без которых блок неполон: каждое обязано быть дословной строкой журнала.
REQUIRED = [
    "strata_conf", "strata_build", "strata_cc", "strata_ld", "strata_cold",
    "llama_conf", "llama_build", "llama_cc", "llama_ld", "llama_cold",
    "strata_sha", "llama_sha",
    "q36_bytes", "q36_cubin", "strata_bytes", "strata_cubin",
    "ggmlcuda_bytes", "ggmlcuda_cubin", "server_bytes", "server_cubin",
    "strata_m_hit", "strata_m_total", "strata_c_ok", "strata_c_total",
    "llama_m_hit", "llama_m_total", "llama_c_ok", "llama_c_total",
    "tree_mib", "zip_mib", "runtime_mib", "files",
    "zip_entries", "zip_required", "rc_verify",
]


def fields(lines):
    f, arch = {}, set()
    clean = [strip_ts(l) for l in lines]
    rx = {
        "build": re.compile(r"^(strata|llama): настройка ([\d.]+) с, сборка ([\d.]+) с \[([^\]]+)\] "
                            r"\((\d+) компиляций, (\d+) линковок"),
        "cubin": re.compile(r"^(strata-q36|strata|ggml-cuda|llama-server): (\d+) байт, cubin \[([^\]]*)\] "
                            r"по (\d+) строкам"),
        "markers": re.compile(r"^(strata|llama): маркеров (\d+)/(\d+), коммитов с подтверждённым маркером "
                              r"(\d+) из (\d+)"),
        "weight": re.compile(r"^вес: дерево ([\d.]+) МиБ, zip ([\d.]+) МиБ, CUDA-рантайм ([\d.]+) МиБ, "
                             r"файлов (\d+)"),
        "verify": re.compile(r"^verify_zip: OK \S+ - (\d+) записей, все (\d+) обязательных на месте"),
        "rc_verify": re.compile(r"^rc\(verify_zip\)=(\d+)"),
        "rc_upload": re.compile(r"^rc\(gh release upload\)=(\d+) - тег (\S+), архив (\S+)"),
        "sha_main": re.compile(r"fetch .* \+([0-9a-f]{40}):refs/remotes/origin/main"),
        "sha40": re.compile(r"^[0-9a-f]{40}$"),
    }
    llama_switch = next((i for i, s in enumerate(clean)
                         if "branch 'kit-all-sync'" in s or "Switched to a branch 'kit-all-sync'" in s), None)
    for i, s in enumerate(clean):
        m = rx["build"].match(s)
        if m:
            who = "strata" if m.group(1) == "strata" else "llama"
            f[who + "_conf"], f[who + "_build"], f[who + "_cold"] = m.group(2), m.group(3), m.group(4)
            f[who + "_cc"], f[who + "_ld"] = m.group(5), m.group(6)
            continue
        m = rx["cubin"].match(s)
        if m:
            key = {"strata-q36": "q36", "strata": "strata", "ggml-cuda": "ggmlcuda",
                   "llama-server": "server"}[m.group(1)]
            f[key + "_bytes"], f[key + "_cubin"] = m.group(2), m.group(4)
            for a in m.group(3).split():
                arch.add(a)
            continue
        m = rx["markers"].match(s)
        if m:
            who = m.group(1)
            f[who + "_m_hit"], f[who + "_m_total"] = m.group(2), m.group(3)
            f[who + "_c_ok"], f[who + "_c_total"] = m.group(4), m.group(5)
            continue
        m = rx["weight"].match(s)
        if m:
            f["tree_mib"], f["zip_mib"], f["runtime_mib"], f["files"] = m.groups()
            continue
        m = rx["verify"].match(s)
        if m:
            f["zip_entries"], f["zip_required"] = m.groups()
            continue
        m = rx["rc_verify"].match(s)
        if m:
            f["rc_verify"] = m.group(1)
            continue
        m = rx["rc_upload"].match(s)
        if m:
            f["rc_upload"], f["upload_tag"] = m.group(1), m.group(2)
            continue
        m = rx["sha_main"].search(s)
        if m:
            f["strata_sha"] = m.group(1)
            continue
        # llama.cpp: первый 40-символьный sha ПОСЛЕ переключения на kit-all-sync. Прежний порядок
        # («второй sha в журнале вообще») брал бы любую другую печать полного хеша.
        if rx["sha40"].match(s) and llama_switch is not None and i > llama_switch and "llama_sha" not in f:
            f["llama_sha"] = s
    f["arch_count"] = len(arch)
    f["arch_list"] = " ".join(sorted(arch))
    return f, [k for k in REQUIRED if k not in f]


def build_block(f, run, asset):
    total = round(float(f["strata_build"]) + float(f["llama_build"]), 1)
    minutes = round(total / 60.0, 1)
    d = str(run.get("created_at") or "")[:10].split("-")
    day_month = "%d.%d" % (int(d[2]), int(d[1])) if len(d) == 3 else "?"
    if "rc_upload" in f:
        pub_ru = "найдены, rc(verify_zip)=%s. Архив опубликован этим прогоном: rc(gh release upload)=%s, тег %s." % (
            f["rc_verify"], f["rc_upload"], f["upload_tag"])
        pub_en = "This run published the archive: rc(gh release upload)=%s, tag %s." % (
            f["rc_upload"], f["upload_tag"])
    else:
        pub_ru = ("найдены, rc(verify_zip)=%s. Строкой публикации этот прогон не публиковал: "
                  "в журнале нет rc(gh release upload).") % f["rc_verify"]
        pub_en = ("The publishing step did not run in this job: the log carries no "
                  "rc(gh release upload) line.")
    ru = [
        "Меры прогона, собравшего именно этот архив (прогон %s от %s): %s байт,"
        % (run["id"], day_month, num(asset["size"])),
        "%s записей, из них %s МиБ занимает CUDA-рантайм. Обе сборки - с нуля, без перенесённого"
        % (f["zip_entries"], f["runtime_mib"]),
        "кэша: Strata %s (%s) - настройка %s с и компиляция %s с, %s вызовов компилятора и %s"
        % (f["strata_sha"][:7], run.get("head_branch"), f["strata_conf"], f["strata_build"],
           f["strata_cc"], f["strata_ld"]),
        "вызовов компоновщика; llama.cpp %s (kit-all-sync) - %s с и %s с, %s и %s соответственно;"
        % (f["llama_sha"][:7], f["llama_conf"], f["llama_build"], f["llama_cc"], f["llama_ld"]),
        "вместе %s с, то есть %s минуты. Проверка, что наши патчи попали в собранные бинарники:"
        % (total, minutes),
        "маркеры Strata - %s совпадения из %s при полном покрытии %s из %s проверяемых коммитов,"
        % (f["strata_m_hit"], f["strata_m_total"], f["strata_c_ok"], f["strata_c_total"]),
        "llama.cpp - %s из %s при %s из %s. cubin есть для всех %s архитектур (%s):"
        % (f["llama_m_hit"], f["llama_m_total"], f["llama_c_ok"], f["llama_c_total"],
           f["arch_count"], f["arch_list"]),
        "%s, %s и %s записей в strata-q36.exe, strata.exe и ggml-cuda.dll. llama-server.exe -"
        % (f["q36_cubin"], f["strata_cubin"], f["ggmlcuda_cubin"]),
        "%s байта и без CUDA-кода: этот код лежит в ggml-cuda.dll, а не в самом сервере."
        % num(f["server_bytes"]),
        "Формат архива проверен по байтам: заголовок и EOCD на месте, все %s обязательных записей"
        % f["zip_required"],
        pub_ru,
    ]
    en = [
        "Measures of the run that built this exact archive (run %s, %s): %s bytes over"
        % (run["id"], str(run.get("created_at"))[:10], num(asset["size"])),
        "%s entries, %s MiB of them being the CUDA runtime. Both builds are cold, with no transferred"
        % (f["zip_entries"], f["runtime_mib"]),
        "cache: Strata %s (%s) - configure %s s and build %s s, %s compiler invocations and %s"
        % (f["strata_sha"][:7], run.get("head_branch"), f["strata_conf"], f["strata_build"],
           f["strata_cc"], f["strata_ld"]),
        "linker invocations; llama.cpp %s (kit-all-sync) - %s s and %s s, %s and %s respectively;"
        % (f["llama_sha"][:7], f["llama_conf"], f["llama_build"], f["llama_cc"], f["llama_ld"]),
        "%s s together, that is %s minutes. Proof that our patches are inside the built binaries:"
        % (total, minutes),
        "Strata markers %s out of %s with all %s of %s checked commits covered, llama.cpp %s out of %s"
        % (f["strata_m_hit"], f["strata_m_total"], f["strata_c_ok"], f["strata_c_total"],
           f["llama_m_hit"], f["llama_m_total"]),
        "over %s of %s. cubin is present for all %s architectures (%s): %s, %s and %s entries"
        % (f["llama_c_ok"], f["llama_c_total"], f["arch_count"], f["arch_list"],
           f["q36_cubin"], f["strata_cubin"], f["ggmlcuda_cubin"]),
        "in strata-q36.exe, strata.exe and ggml-cuda.dll. llama-server.exe is %s bytes with no CUDA"
        % num(f["server_bytes"]),
        "code - that code lives in ggml-cuda.dll, not in the server itself. The archive format was",
        "checked by bytes: header and EOCD present, all %s mandatory entries found, rc(verify_zip)=%s."
        % (f["zip_required"], f["rc_verify"]),
        pub_en,
    ]
    return "\n".join(ru), "\n".join(en)


# Эталон - числа блока, который сегодня лежит в теле релиза (прогон 43422717479, 13.11).
# Задан полем-к-полю, а не «все цифры текста»: сплошное сравнение ловило бы числа из хешей,
# идентификатора прогона и даты, и расхождение нельзя было бы объяснить одним полем.
EXPECTED_RUN11 = {
    "strata_conf": "33.9", "strata_build": "2113.8", "strata_cc": "160", "strata_ld": "14",
    "llama_conf": "12.9", "llama_build": "3710.3", "llama_cc": "315", "llama_ld": "14",
    "strata_sha": "5db1fd60f3f1073409e8ced61989c1bc059e110f",
    "llama_sha": "b206f728c8d60b707e8251646c9177ba9237c257",
    "q36_bytes": "225470464", "q36_cubin": "84",
    "strata_bytes": "304749056", "strata_cubin": "213",
    "ggmlcuda_bytes": "144582144", "ggmlcuda_cubin": "447",
    "server_bytes": "11264", "server_cubin": "0",
    "strata_m_hit": "24", "strata_m_total": "24", "strata_c_ok": "12", "strata_c_total": "12",
    "llama_m_hit": "5", "llama_m_total": "5", "llama_c_ok": "3", "llama_c_total": "3",
    "runtime_mib": "492.4", "zip_entries": "26", "zip_required": "12", "files": "26",
}


def compare_run11(f):
    """Точечная сверка: несовпавшее поле печатается именем с двумя значениями."""
    bad, absent = [], []
    for k, v in EXPECTED_RUN11.items():
        got = f.get(k)
        if got is None:
            absent.append(k)
        elif str(got) != v:
            bad.append("%s: журнал=%s эталон=%s" % (k, got, v))
    for line in bad:
        print("  РАСХОЖДЕНИЕ: %s" % line)
    for k in absent:
        print("  ПОЛЕ НЕ ИЗВЛЕЧЕНО: %s (эталон %s)" % (k, EXPECTED_RUN11[k]))
    print("сверка с эталоном прогона 11: полей проверено=%d расходов=%d неизвлечённых=%d"
          % (len(EXPECTED_RUN11), len(bad), len(absent)))
    return len(bad) + len(absent)


def main(argv):
    opt, i = {}, 0
    while i < len(argv):
        if argv[i].startswith("--"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                opt[argv[i]], i = argv[i + 1], i + 2
                continue
            opt[argv[i]] = True
        i += 1
    if not opt.get("--log"):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен --log <файл сырого журнала>")
        raise SystemExit(2)
    try:
        with open(opt["--log"], encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журнал %s нечитаем: %s" % (opt["--log"], e))
        raise SystemExit(2)
    print("вход: %s строк=%d" % (opt["--log"], len(lines)))

    f, missing = fields(lines)
    if missing:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в журнале нет полей блока: %s" % ", ".join(missing))
        print("  блок не собирается: числа берутся только из журнала, не из памяти")
        raise SystemExit(2)
    print("полей извлечено: %d, неизвлечённых: 0" % len(f))
    if not opt.get("--run"):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нужен --run <id прогона>")
        raise SystemExit(2)

    tok = token()
    run = get("%s/repos/%s/actions/runs/%s" % (API, REPO, opt["--run"]), tok)
    tag = opt.get("--tag", "kit-2026-11-13")
    rel = get("%s/repos/%s/releases/tags/%s" % (API, REPO, tag), tok)
    assets = rel.get("assets") or []
    if not assets:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: у релиза %s нет ассета - размер брать нечем" % tag)
        raise SystemExit(2)
    asset = assets[0]
    print("прогон: id=%s status=%s conclusion=%s head_sha=%s branch=%s created=%s"
          % (run.get("id"), run.get("status"), run.get("conclusion"),
             str(run.get("head_sha"))[:8], run.get("head_branch"), run.get("created_at")))
    print("ассет: name=%s size=%d state=%s" % (asset.get("name"), asset.get("size"), asset.get("state")))
    if run.get("status") != "completed":
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прогон %s ещё %s - журнал неполон, блок не собирается"
              % (run.get("id"), run.get("status")))
        raise SystemExit(2)

    ru, en = build_block(f, run, asset)
    if opt.get("--check-run11"):
        problems = compare_run11(f)
        print("----- RU -----\n%s\n\n----- EN -----\n%s" % (ru, en))
        if problems:
            print("ИТОГ: генератор не воспроизводит эталон прогона 11 (проблем=%d)" % problems)
            raise SystemExit(1)
        print("ИТОГ: генератор воспроизводит эталон прогона 11 по всем %d полям" % len(EXPECTED_RUN11))
        raise SystemExit(0)
    if opt.get("--write"):
        if run.get("conclusion") != "success":
            print("НАХОДКА: прогон завершён как %s - записывать его числами в тело релиза нельзя"
                  % run.get("conclusion"))
            raise SystemExit(1)
        out = ru + "\n\n" + en + "\n"
        with open(opt["--write"], "w", encoding="utf-8", newline="\n") as fh:
            fh.write(out)
        print("блок записан: %s (%d байт)" % (opt["--write"], len(out.encode("utf-8"))))
        raise SystemExit(0)
    print("----- RU -----\n%s\n\n----- EN -----\n%s" % (ru, en))
    raise SystemExit(0)


main(sys.argv[1:])
