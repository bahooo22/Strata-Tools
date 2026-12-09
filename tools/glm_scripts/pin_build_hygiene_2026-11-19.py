#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Гигиена сборки пина strata: код, кэш, флаги, бинарник, драйвер.

Вопрос, на который отвечает: тот exe, на котором снимаются точки, собран из чистого кода
пин-коммита и с ожидаемыми значениями кэша - или в носителе сборки есть незафиксированное.

Вызов:
    python -X utf8 pin_build_hygiene_2026-11-19.py            # живой прогон
    python -X utf8 pin_build_hygiene_2026-11-19.py --selftest  # контроли (саботаж)
    python -X utf8 pin_build_hygiene_2026-11-19.py --builddir PATH --out FILE

Возвраты: 0 - все гейты зелёные; 1 - есть красный гейт; 2 - мерка не состоялась (нет входа).
Контроль rc из пайпа не берётся: вывод и код печатаются этой же программой.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
# Layout 0.2.16: сборочный корень переехал в engine/engine, поэтому и код, и вендорное ggml-дерево
# лежат глубже на один уровень. Прежний путь engine/third_party/strata-llama не существует -
# мера по нему сравнивала 0 файлов и молча считала это зелёным (замер 19.11).
GGML = r"C:\Projects\Strata-3060Ti\engine\engine\third_party\strata-llama"
# Где искать объект пина: обе репы llama на стенде его содержат (проверено 19.11).
PIN_REPOS = [r"C:\Projects\Strata-3060Ti\llama-kit", r"C:\Projects\Strata-3060Ti\llama.cpp"]
GGML_PIN = "3cf03257f"
# Git-путь кода движка в новом layout (относительно корня репы engine) - по нему считается code_gap.
SRC_PATHS = ("engine/src",)
PIN_BUILD = r"F:\tmp\sync1622-build-strata"
EXE = "strata-q36.exe"
# Что должно быть в кэше дерева пина. Расхождение = красный гейт, а не «почти совпало».
CACHE_EXPECT = {"CMAKE_BUILD_TYPE": "Release"}
CACHE_WATCH = ("STRATA_MMQ", "STRATA_MMQ_TQ_OVERLAY", "STRATA_GGML_DIR",
               "CMAKE_CUDA_ARCHITECTURES",
               "CMAKE_CXX_COMPILER", "CMAKE_CUDA_COMPILER")
OPT_FLAGS = ("/O2", "/Ob2", "/DNDEBUG")


def sh(cmd, cwd=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:  # отсутствие утилиты - причина, а не пустой результат
        return 900, f"исключение: {exc}"


def git_state(repo):
    if not os.path.exists(os.path.join(repo, ".git")):
        return {"repo": repo, "ok": False, "why": "нет .git"}
    rc1, head = sh(["git", "-C", repo, "rev-parse", "--short", "HEAD"])
    rc2, dirty = sh(["git", "-C", repo, "status", "--porcelain"])
    rc3, dt = sh(["git", "-C", repo, "show", "-s", "--format=%ci", "HEAD"])
    if rc1 or rc2 or rc3:
        return {"repo": repo, "ok": False, "why": f"git вернул {rc1}/{rc2}/{rc3}",
                "head": head.strip(), "err": (dirty + dt)[:200]}
    # Untracked-пути бинарь собрать не могут (их нет в сборочном дереве: ggml Страта берёт из
    # engine/third_party/strata-ggml), а вот изменённый отслеживаемый файл - может. Разделяю,
    # иначе стоящий в корне репы распакованный llama.cpp вечно красит гейт.
    lines = [l for l in dirty.splitlines() if l.strip()]
    n = len([l for l in lines if not l.startswith("??")])
    untracked = len(lines) - n
    return {"repo": repo, "ok": True, "head": head.strip(), "dirty": n, "untracked": untracked,
            "commit_date": dt.strip()}


def sha8(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:16]


def code_gap(repo, since_iso, paths=SRC_PATHS):
    """Сколько коммитов репозитория позже штампа exe не могли попасть в этот бинарь.

    Гипотеза пользователя 19.11: «в бинарнике strata не все проверенные и действующие
    патчи применены». Это меряется прямо: rev-list по пути исходников с --since по
    штампу времени exe. Для пин-носителя ненулевой счётчик - не дефект сборки, а само определение
    пина, поэтому цифра живёт в data, а не в гейтах.
    """
    if not os.path.isdir(os.path.join(repo, ".git")):
        return {"ok": False, "why": "нет .git"}
    rc, out = sh(["git", "-C", repo, "rev-list", "--count", "HEAD",
                  f"--since={since_iso}"] + list(paths))
    if rc:
        return {"ok": False, "why": f"rev-list вернул {rc}", "err": out[:200]}
    rc2, subj = sh(["git", "-C", repo, "log", "--format=%h %ci %s",
                    f"--since={since_iso}", "--"] + list(paths))
    subjects = [l.strip() for l in subj.splitlines() if l.strip()][:12]
    return {"ok": True, "since": since_iso, "count": int(out.strip() or 0),
            "shown": len(subjects), "subjects": subjects}


def ninja_flags(builddir):
    """Считает CXX/CUDA-правила и наличие оптимизации; без build.ninja - ValueError."""
    bn = os.path.join(builddir, "build.ninja")
    if not os.path.isfile(bn):
        raise ValueError(f"нет build.ninja в {builddir}")
    with open(bn, encoding="utf-8", errors="replace") as fh:
        txt = fh.read()
    cxx = re.findall(r"^build .*\.obj: CXX__?[^\n]*\n(?:  [^\n]*\n)*", txt, re.M)
    cuda = re.findall(r"^build .*\.cu\.obj: CUDA[^\n]*\n(?:  [^\n]*\n)*", txt, re.M)
    def count(blocks, needle):
        return sum(1 for b in blocks if needle in b)
    return {"cxx_rules": len(cxx), "cxx_o2": count(cxx, "/O2"), "cxx_ob2": count(cxx, "/Ob2"),
            "cxx_ndebug": count(cxx, "/DNDEBUG"), "cxx_od": count(cxx, "/Od"),
            "cuda_rules": len(cuda), "cuda_o2": count(cuda, "-Xcompiler=-O2")}


def cache_values(builddir):
    cm = os.path.join(builddir, "CMakeCache.txt")
    if not os.path.isfile(cm):
        raise ValueError(f"нет CMakeCache.txt в {builddir}")
    vals = {}
    with open(cm, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            m = re.match(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", ln.strip())
            if m:
                vals[m.group(1)] = m.group(2)
    bad = {k: vals.get(k, "ОТСУТСТВУЕТ") for k, v in CACHE_EXPECT.items() if vals.get(k) != v}
    return {"checked": CACHE_EXPECT, "mismatch": bad, "watch": {k: vals.get(k) for k in CACHE_WATCH}}


def nvidia():
    rc, out = sh(["nvidia-smi", "--query-gpu=driver_version,name,power.limit,power.max_limit,"
                  "memory.total,clocks.sm,clocks.mem,clocks.max.mem", "--format=csv,noheader"])
    if rc:
        return {"ok": False, "why": f"nvidia-smi rc={rc}", "raw": out[:200]}
    rc2, ver = sh(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"])
    fields = [f.strip() for f in out.strip().splitlines()[-1].split(",")] if out.strip() else []
    keys = ["driver", "name", "power_limit_w", "power_max_w", "mem_total", "clock_sm",
            "clock_mem", "clock_max_mem"]
    return {"ok": True, "driver": (ver.strip() if rc2 == 0 else None),
            "raw": out.strip(), "gpu": dict(zip(keys, fields))}


def vendor_vs_pin(pin, vendor, repos):
    """Побайтовая сверка вендорного ggml-дерева с деревом коммита-пина.

    Закрывает пробел «нет .git у checkout пина»: если каждый файл вендора равен блобу
    пина, источник сборки доказан без живого репозитория. Лишними считаются только
    документы из ALLOWED_EXTRA - иначе локальная правка утонула бы в «нет на диске».
    """
    allowed_extra = {"UPSTREAM.md"}
    for repo in repos:
        if not os.path.isdir(os.path.join(repo, ".git")):
            continue
        rc_full, full = sh(["git", "-C", repo, "rev-parse", pin])
        if rc_full:
            continue
        rc, out = sh(["git", "-C", repo, "ls-tree", "-r", "--format=%(objectname) %(path)",
                      full.strip()])
        if rc:
            continue
        want = {}
        for line in out.splitlines():
            if not line.strip():
                continue
            blob, path = line.split(" ", 1)
            want[path.replace("/", os.sep)] = blob
        diverge, missing, checked = [], 0, 0
        for path, blob in sorted(want.items()):
            p = os.path.join(vendor, path)
            if not os.path.isfile(p):
                missing += 1
                continue
            data = open(p, "rb").read()
            h = hashlib.sha1()
            h.update(b"blob %d\0" % len(data))
            h.update(data)
            checked += 1
            if h.hexdigest() != blob:
                diverge.append(path)
        have = set()
        for root, _dirs, files in os.walk(vendor):
            for f in files:
                have.add(os.path.relpath(os.path.join(root, f), vendor))
        extra = sorted(have - set(want))
        real_extra = [e for e in extra if e not in allowed_extra]
        return {"ok": True, "repo": repo, "pin_full": full.strip()[:12],
                "files_in_pin": len(want), "compared": checked, "files_on_disk": len(have),
                "absent_on_disk": missing, "diverge": diverge[:10],
                "diverge_n": len(diverge), "extra": real_extra[:10], "extra_n": len(real_extra)}
    return {"ok": False, "why": f"ни одна репа не дала ls-tree: {repos}"}


def vendor_verdict(v):
    """Решение гейта по снимку vendor_vs_pin: (ok, заметка) или (None, почему не состоялось).

    Вынесено из collect, чтобы саботаж прогонял его напрямую: без отдельного условия
    compared > 0 пустое сравнение (0 файлов на диске = битый путь) давало зелёный гейт.
    """
    if not v.get("ok"):
        return None, v.get("why")
    if v["compared"] == 0:
        return False, (f"на диске {v['files_on_disk']} файлов, из них ни один не принадлежит "
                       f"дереву пина {v['pin_full']} ({v['files_in_pin']} путей) - "
                       f"сверка не состоялась, проверь путь GGML")
    if v["diverge_n"] == 0 and not v["extra"]:
        return True, (f"{v['compared']} файлов побайтово равны блобам пина {v['pin_full']} "
                      f"(лишних кода нет); на диске всего {v['files_on_disk']}, вне дерева "
                      f"пина {v['absent_on_disk']} путей пина - обрезан CI-распаковкой")
    return False, f"расхождений {v['diverge_n']} {v['diverge']}, лишних файлов {v['extra']}"


def verdict_of(gates, required=None):
    """Вердикт по гейтам: красный - 1, не-состоявшийся обязательный - 2, иначе 0.

    Разделение нужно по двум причинам, обе измерены 19.11:
    - «не измерено» не есть провал сборки: у вендорного ggml-дерева нет .git (пин держит CI
      по GGML_PIN), и прежняя формула (1 if reds or dead) красила приёмку rc=7 при шести
      зелёных гейтах;
    - но и не всякий не-состоявшийся канал безвреден: гейты про стенд (драйвер, источник
      ggml) не зависят от дерева, поэтому формула «не состоялось ВСЕ» давала зелёный rc=0
      на несуществующем дереве. Отсюда список required: то, без чего про это дерево
      ничего не сказано.
    """
    reds = [k for k, v in gates.items() if v["ok"] is False]
    dead = [k for k, v in gates.items() if v["ok"] is None]
    req_dead = [k for k in dead if k in set(required or ())]
    return {"red": reds, "not_measured": dead, "required_not_measured": req_dead,
            "rc": 1 if reds else (2 if req_dead else 0)}


def collect(builddir, engine_repo=ENGINE):
    rep = {"stamp": datetime.now().isoformat(timespec="seconds"), "builddir": builddir,
           "gates": {}, "required": [], "data": {}}
    def gate(name, ok, note, required=True):
        # ok хранит ТРИ состояния: True/False/None. bool(None) = False, и «мерка не
        # состоялась» молча превращалось в «сборка красная» - отсюда ложный RED на
        # отсутствующем .git пина 18.11. required помечает гейты, без которых про это
        # дерево ничего не сказано; стендовые каналы (драйвер, .git пина) - False.
        rep["gates"][name] = {"ok": None if ok is None else bool(ok), "note": note,
                              "required": bool(required)}
        if required:
            rep["required"].append(name)
    try:
        rep["data"]["flags"] = ninja_flags(builddir)
        f = rep["data"]["flags"]
        # CUDA-часть здесь СПРАВОЧНАЯ: паритет CUDA-правил меряет штатный префлайн
        # (grid16_v2_compare / att_ladder), моя регулярка по build.ninja для этого не годится.
        gate("флаги_cxx", f["cxx_rules"] and f["cxx_o2"] == f["cxx_rules"] and f["cxx_od"] == 0,
             f"CXX {f['cxx_o2']}/{f['cxx_rules']} с /O2, /Ob2 {f['cxx_ob2']}, /DNDEBUG "
             f"{f['cxx_ndebug']}, /Od {f['cxx_od']}; CUDA {f['cuda_o2']}/{f['cuda_rules']} - "
             f"справочно, паритет CUDA меряет префлайн")
    except ValueError as exc:
        gate("флаги_cxx", None, f"мерка не состоялась: {exc}")
    try:
        rep["data"]["cache"] = cache_values(builddir)
        bad = rep["data"]["cache"]["mismatch"]
        gate("кэш_cmake", not bad, bad or "ожидания по CMAKE_BUILD_TYPE совпали")
    except ValueError as exc:
        gate("кэш_cmake", None, f"мерка не состоялась: {exc}")
    exe = os.path.join(builddir, EXE)
    if os.path.isfile(exe):
        st = os.stat(exe)
        rep["data"]["exe"] = {"path": exe, "bytes": st.st_size,
                              "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                              "sha8": sha8(exe)}
        gate("бинарник_есть", True, f"{st.st_size} Б, sha8 {rep['data']['exe']['sha8']}")
    else:
        gate("бинарник_есть", None, f"нет {exe}")
    for label, repo in (("engine", engine_repo), ("ggml_pin", GGML)):
        gg = ""
        try:
            gg = cache_values(builddir).get("watch", {}).get("STRATA_GGML_DIR") or ""
        except ValueError:
            gg = ""
        # Первый существующий каталог - плохой выбор: engine/third_party/strata-llama существует
        # без .git, а живой checkout пина лежит в STRATA_GGML_DIR из кэша той же сборки.
        cands = [c for c in (gg, repo) if c and os.path.isdir(c)]
        for cand in cands:
            if os.path.exists(os.path.join(cand, ".git")):
                repo = cand
                break
        else:
            if cands:
                repo = cands[0]
        g = git_state(repo)
        rep["data"][label] = g
        # Вендорный пин CI - распакованное дерево без .git: это не красный гейт сборки и не
        # обязательный канал, потому что источник ggml доказан побайтовой сверкой ниже.
        # Для engine репы без .git наоборот: без неё про дерево сборки не сказано ничего.
        if not g.get("ok"):
            gate(f"git_{label}", None,
                 (f"{g.get('why')} (пин держит CI по GGML_PIN, не это дерево)" if label == "ggml_pin"
                  else f"{g.get('why')}"), required=(label != "ggml_pin"))
        else:
            gate(f"git_{label}", g["dirty"] == 0,
                 f"HEAD {g['head']} от {g['commit_date']}, грязных путей {g['dirty']}, "
                 f"untracked {g.get('untracked', 0)}", required=(label != "ggml_pin"))
    rep["data"]["nvidia"] = nvidia()
    # Часы и драйвер - свойства стенда, а не дерева сборки: absent не блокирует приёмку
    # носителя, но сопоставимость точек меряет часовая мерка рядом с каждой точкой.
    gate("драйвер_снят", rep["data"]["nvidia"].get("ok"),
         rep["data"]["nvidia"].get("driver") or rep["data"]["nvidia"].get("why"),
         required=False)
    # Щели «exe собран раньше кода» в гейтах нет: для пина это определение, а не дефект.
    # Счётчик коммитов src/ позже штампа exe - прямое число по гипотезе 19.11.
    eng = rep["data"].get("engine", {})
    stamp = rep["data"].get("exe", {}).get("mtime")
    if eng.get("ok") and stamp:
        rep["data"]["code_gap_src"] = code_gap(eng["repo"], stamp, SRC_PATHS)
    else:
        rep["data"]["code_gap_src"] = {"ok": False,
                                       "why": f"engine ok={eng.get('ok')}, штамп exe={stamp}"}
    v = vendor_vs_pin(GGML_PIN, GGML, PIN_REPOS)
    rep["data"]["vendor_vs_pin"] = v
    ok_v, note_v = vendor_verdict(v)
    gate("ggml_источник_равен_пину", ok_v, note_v)
    rep["verdict"] = verdict_of(rep["gates"], rep["required"])
    return rep


def selftest():
    """Контроли: мерка обязана различать «зелёно», «красно» и «не состоялось»."""
    cases = []
    d = collect(PIN_BUILD)
    cases.append(("реальное_дерево_отвечает", d["verdict"]["rc"] in (0, 1), d["verdict"]))
    cases.append(("нет_дерева_это_не_ноль", collect(r"Z:\нет-такого-дерева")["verdict"]["rc"] != 0,
                  None))
    tmp = os.path.join(os.environ.get("TEMP", "."), "hyg_empty_20261119")
    os.makedirs(tmp, exist_ok=True)
    r = collect(tmp)
    cases.append(("пустой_каталог_не_зелено", r["verdict"]["rc"] != 0, r["verdict"]))
    open(os.path.join(tmp, "build.ninja"), "w", encoding="utf-8").close()
    r2 = collect(tmp)
    cases.append(("пустой_ninja_не_даёт_оптимизацию", r2["gates"]["флаги_cxx"]["ok"] is not True,
                  r2["gates"]["флаги_cxx"]))
    r3 = collect(PIN_BUILD)
    n = len([g for g in r3["data"]["flags"] if r3["data"]["flags"][g]])
    cases.append(("флаги_разобраны_не_пусто", n >= 4, n))
    # контроль три-состояния: отсутствующий .git пина = «не измерено», а не «красно»
    gp = r3["gates"].get("git_ggml_pin", {})
    cases.append(("нет_git_это_не_красно", gp.get("ok") is None, gp))
    cases.append(("не_измерено_ушло_из_red",
                  "git_ggml_pin" in r3["verdict"]["not_measured"]
                  and "git_ggml_pin" not in r3["verdict"]["red"], r3["verdict"]))
    # формула вердикта: не-состоявшийся стендовый канал приёмку не красит, красный красит
    # всегда, а не-состоявшийся ОБЯЗАТЕЛЬНЫЙ даёт отдельный код (2 - «меры не было»).
    mix = {"a": {"ok": True}, "b": {"ok": None}, "c": {"ok": True}}
    red = {"a": {"ok": True}, "b": {"ok": None}, "c": {"ok": False}}
    req_dead = {"a": {"ok": True}, "b": {"ok": None}}
    cases.append(("не_состоявшийся_не_красит", verdict_of(mix, ["a", "c"])["rc"] == 0,
                  verdict_of(mix, ["a", "c"])))
    cases.append(("красный_красит_всегда", verdict_of(red, ["a", "b", "c"])["rc"] == 1,
                  verdict_of(red, ["a", "b", "c"])))
    cases.append(("обязательный_без_меры_это_два",
                  verdict_of(req_dead, ["b"])["rc"] == 2, verdict_of(req_dead, ["b"])))
    # саботаж счётчика кода: далёкое будущее обязано дать 0, далёкое прошлое - больше нуля
    fut = code_gap(ENGINE, "2099-01-01T00:00:00", SRC_PATHS)
    old2 = code_gap(ENGINE, "2000-01-01T00:00:00", SRC_PATHS)
    cases.append(("code_gap_будущее_ноль", fut.get("ok") and fut.get("count") == 0, fut))
    cases.append(("code_gap_прошлое_неноль", old2.get("ok") and old2.get("count") > 0,
                  old2.get("count")))
    cases.append(("code_gap_без_git_не_ноль",
                  code_gap(r"Z:\нет-такого", "2000-01-01T00:00:00").get("ok") is False, None))
    # саботаж формата артефакта: collect печатает в stdout, поэтому перенаправление вывода
    # даёт непарсящий файл (этот дефект я внёс сам правкой 19.11, поэтому контроль обязателен)
    buf4 = io.StringIO()
    with contextlib.redirect_stdout(buf4):
        collect(PIN_BUILD)
    cases.append(("collect_молчит_в_stdout", buf4.getvalue() == "", len(buf4.getvalue())))
    # саботаж сверки источника: другой пин обязан дать расхождения, иначе мера пустая
    wrong = vendor_vs_pin("HEAD", GGML, PIN_REPOS)
    cases.append(("чужой_пин_даёт_расхождения",
                  wrong.get("ok") and (wrong["diverge_n"] > 0 or wrong["extra"]),
                  {"diverge_n": wrong.get("diverge_n"), "extra": wrong.get("extra"),
                   "compared": wrong.get("compared")}))
    right = vendor_vs_pin(GGML_PIN, GGML, PIN_REPOS)
    cases.append(("штатный_пин_чист", right.get("ok") and right["diverge_n"] == 0
                  and not right["extra"], right.get("compared")))
    # контроль пустой меры: сравнение обязано покрыть ненулевое число файлов, иначе
    # «расхождений 0» означает «ничего не проверялось» (болезнь layout 0.2.16, 19.11).
    cases.append(("штатный_пин_сравнивает_не_пусто", right.get("compared", 0) > 0,
                  {"compared": right.get("compared"), "on_disk": right.get("files_on_disk"),
                   "in_pin": right.get("files_in_pin")}))
    old = vendor_vs_pin(GGML_PIN, r"C:\Projects\Strata-3060Ti\engine\third_party\strata-llama",
                        PIN_REPOS)
    o_ok, o_note = vendor_verdict(old)
    cases.append(("старый_путь_дерев_не_зелен", o_ok is not True,
                  {"ok": o_ok, "note": str(o_note)[:90]}))
    e_ok, _ = vendor_verdict({"ok": True, "compared": 0, "files_on_disk": 0, "files_in_pin": 3608,
                              "pin_full": "x", "diverge_n": 0, "extra": [], "absent_on_disk": 3608})
    cases.append(("пустое_сравнение_не_зелен", e_ok is False, e_ok))
    bad = [name for name, ok, _ in cases if not ok]
    print(f"самопроверка: {len(cases) - len(bad)}/{len(cases)}")
    for name, ok, extra in cases:
        print(("OK   " if ok else "FAIL ") + name + (" " + str(extra) if extra else ""))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--builddir", default=PIN_BUILD)
    ap.add_argument("--repo", default=ENGINE)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    rep = collect(a.builddir, a.repo)
    gap = rep["data"].get("code_gap_src", {})
    stamp = rep["data"].get("exe", {}).get("mtime")
    if gap.get("ok"):
        n = gap["count"]
        print(f"коммитов src/ позже штампа exe ({stamp}): {'НЕТ' if n == 0 else n}",
              file=sys.stderr)
        for s in gap.get("subjects", []):
            print("   " + s, file=sys.stderr)
    else:
        print(f"коммитов src/ позже штампа exe: не измерено ({gap.get('why')})",
              file=sys.stderr)
    txt = json.dumps(rep, ensure_ascii=False, indent=1)
    print(txt)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(txt)
    return rep["verdict"]["rc"]


if __name__ == "__main__":
    sys.exit(main())
