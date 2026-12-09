#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Живой smoke собранного комплекта: строку печатает recommend.py, сервер поднимает тот же бинарник.

Зачем отдельная мера. §4.5 требует, чтобы «напечатанная строка = строка, которая реально стартует».
Прошлый smoke мерил сборку в `engine-kit-kitall/build-kit`, то есть не тот носитель, который уезжает
пользователю. Здесь профиль собирается из блока `launch`, который `kit\\recommend.py` выдал для
упакованного дерева, и запускается `bin\\strata-q36.exe` из этого дерева. `lib_dirs` — только `bin`
комплекта: если бы комплект не нёс нужный CUDA-рантайм, движок поднялся бы с ошибкой загрузки dll, и
мера это покажет, а не замажет путём `F:\\CUDA`.

Что сверяется до прогона (иначе цифры снимаются не за то, что напечатано):
  - `--max-context` в args равен заказанному окну;
  - exe из launch-блока существует на диске после развёртывания относительно корня комплекта;
  - args и env launch равны args и env профиля, на который ссылается `src` правила этого окна
    в `harness/kit/recommend.py`; расхождение печатается списком, иначе цифры снимаются не за ту
    строку, которую видит пользователь. Super-chunk и FA двигают код движка и в args не видны,
    поэтому env сверяется по ключам `ENV_KEYS` тем же сравнением: без него рекомендации лесенки
    оставались бы вовсе без проверки.

Эталоном всегда был профиль-источник правила, а не отдельная карта имён: профили
`strata-kitall-*-super` и `strata-kitall-*-fa-super` (07-08.11) зафиксировали super 4 и reserve 1024,
а coder-сетка 11.11 приняла для 64k/80k/96k/224k super 8 и для 128k att 256 с reserve 512, то есть
сверка с ними рождала бы ложнокрасное расхождение на корректном комплекте.

Запуск: python -X utf8 kit322_kitlive_smoke_2026-11-11.py [--windows 98304,131072] [--super 8]
Коды: 0 все окна сняты; 1 сверка launch с принятым профилем не сошлась; 2 сервер не поднялся или
нет входа (комплект, модель, master.txt).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/kitlive-smoke")
CFG = pathlib.Path(r"E:/tmp/kitlive-profiles")
LIVE = ROOT / "harness" / "scripts" / "live_strata.py"
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
MASTER = pathlib.Path(r"E:/tmp/master.txt")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
# Символы master.txt по окнам — те же, что в сетке 07.11 и в harness/scripts/grid_run.py,
# иначе pp/tg этого прогона нельзя ставить в один ряд с прежними клетками.
CHARS = {65536: 190000, 81920: 230000, 98304: 260000, 131072: 380000, 163840: 440000}
# Профиль-источник правила того окна: его имя measure берёт из `src` в STRATA_RULES, а не из карты.
sys.path.insert(0, str(ROOT / "harness" / "kit"))
import recommend as RECO  # noqa: E402
ENV_KEYS = ("STRATA_Q36_FA_LAYER", "STRATA_Q36_SUPER_CHUNK")


def accepted_of(window: int) -> tuple[str, dict] | None:
    """(имя, содержимое) профиля, на который ссылается `src` правила окна; None — если связи нет."""
    rule = next((r for r in RECO.STRATA_RULES if r["window"] == window), None)
    if rule is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: окно %d отсутствует в STRATA_RULES" % window)
        return None
    path = ROOT / rule["src"]
    if not path.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: правило окна %d ссылается на %s, файла нет" % (window, rule["src"]))
        return None
    return rule["src"], json.loads(path.read_text(encoding="utf-8"))


def recommend(kit: pathlib.Path, window: int) -> dict | None:
    """JSON от рекомендатора комплекта; rc=1 — это «дано с предупреждением», он тоже годится."""
    cmd = [sys.executable, "-X", "utf8", str(kit / "kit" / "recommend.py"),
           "--gguf", str(MODEL), "--window", str(window), "--json",
           "--kit-dir", str(kit)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode >= 2:
        print("ПРОВАЛ МЕРЫ: recommend rc=%d\n%s" % (proc.returncode, proc.stdout.decode("utf-8", "replace")[-800:]))
        return None
    out = proc.stdout.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        print("ПРОВАЛ МЕРЫ: recommend не напечатал JSON (rc=%d)" % proc.returncode)
        return None


def diff_args(rec: list[str], acc: list[str]) -> list[str]:
    """Попарное сравнение флага и значения: список расхождений, пустой = профили совпали."""
    def pairs(a):
        out, i = {}, 0
        while i < len(a):
            if a[i].startswith("--"):
                out[a[i]] = a[i + 1] if i + 1 < len(a) else ""
                i += 2
            else:
                i += 1
        return out
    p, q = pairs(rec), pairs(acc)
    bad = []
    for k in sorted(set(p) | set(q)):
        if p.get(k) != q.get(k):
            bad.append("%s: комплект=%r принятый=%r" % (k, p.get(k), q.get(k)))
    return bad


def diff_env(rec: dict, acc: dict) -> list[str]:
    """Расхождения по ключам env, которые двигают код движка: FA и super-chunk."""
    bad = []
    for k in ENV_KEYS:
        a, b = str(rec.get(k)), str(acc.get(k))
        if a != b:
            bad.append("%s: комплект=%s принятый=%s" % (k, a, b))
    return bad


def write_profile(kit: pathlib.Path, window: int, rec: dict, port: int, acc: dict) -> str:
    launch = rec["launch"]
    name = "strata-kitlive-%d" % window
    exe = kit / launch["exe"]
    args = launch["args"][1:]
    args[args.index("--native") + 1] = str(MODEL)
    prof = dict(acc)
    prof.update(exe=str(exe), cwd=str(kit), args=args, env=dict(launch.get("env") or {}),
                lib_dirs=[str(kit / "bin")], model_name=name, port=port,
                log=str(GLM / ("%s.log" % name)))
    # Профиль прогона - не артефакт проекта: в harness/config он оставался бы незакоммиченным
    # мусором в git-репе (замер 11.11 23:02 так и сделал). Пишем вне дерева и передаём live путь.
    CFG.mkdir(parents=True, exist_ok=True)
    path = CFG / (name + ".json")
    path.write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(path)


# Формат строки единый во всех живых логах (проверено по harness/logs/*.log):
#   session 0: prompt 86589 tokens = 0 reused + 86589 read in 73908 ms (1171.6 tok/s),
#   256 generated in 16504 ms (15.5 tok/s), drafts accepted 0 of 0 (length)
# Прежний шаблон `prompt <число> tok/s … generated <число> tok/s` не совпадал ни с одной такой
# строкой: скорость prefill стоит в скобках после `read in … ms`, а слово `generated` предваряет
# число токенов. Прогон 11.11 22:32 дал ПРОВАЛ МЕРЫ при работающем движке - ложнокрасное.
PP_TG_RE = re.compile(r"read in \d+ ms \(([0-9.]+) tok/s\), \d+ generated in \d+ ms \(([0-9.]+) tok/s\)")


def selftest() -> int:
    """Парсер обязан ловить настоящую строку и отвергать битую, иначе зелёный прогон ничего не утверждает."""
    real = ("strata serve: session 0: prompt 86589 tokens = 0 reused + 86589 read in 73908 ms "
            "(1171.6 tok/s), 256 generated in 16504 ms (15.5 tok/s), drafts accepted 0 of 0 (length)")
    m = PP_TG_RE.search(real)
    found = bool(m) and float(m.group(1)) == 1171.6 and float(m.group(2)) == 15.5
    broken = ["", "prompt 1171.6 tok/s, generated 15.5 tok/s",
              "read in 73908 ms (1171.6 tok/s), 256 generated in"]
    rejected = all(PP_TG_RE.search(b) is None for b in broken)
    print("самопроверка парсера: настоящая строка %s, битые %s"
          % ("ловится" if found else "НЕ ловятся", "отвергнуты" if rejected else "ПРОПУЩЕНЫ"))
    # Второй контроль: эталон меры обязан оставаться профилем, на который ссылается правило. Если
    # `src` и значения лесенки разъедутся, прогон сверялся бы не с точкой истины и был бы зелёным
    # молча - именно так прошлый эталон (strata-kitall-*-fa-super, super 4) расходился с лесенкой.
    linked = found and rejected
    for w in sorted(CHARS):
        got = accepted_of(w)
        if got is None:
            linked = False
            continue
        src_name, acc = got
        rule = next(r for r in RECO.STRATA_RULES if r["window"] == w)
        env = acc.get("env") or {}
        want = {"STRATA_Q36_FA_LAYER": RECO.STRATA_FIXED["fa_layer"],
                "STRATA_Q36_SUPER_CHUNK": rule["super_chunk"]}
        for k in ENV_KEYS:
            if str(env.get(k)) != str(want[k]):
                linked = False
                print("   РАСХОЖДЕНИЕ: окно %d: %s профиль %s=%r, лесенка=%r"
                      % (w, k, src_name, env.get(k), want[k]))
    print("связь «правило -> профиль-источник»: %s" % ("держится" if linked else "РАЗОРВАНА"))
    return 0 if linked else 1


def run_live(name: str, chars: int, port: int) -> dict | None:
    cmd = [str(PY), str(LIVE), name, "2048", str(chars), str(port)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace")
    pp = tg = None
    for line in reversed(proc.stdout.splitlines()):
        m = PP_TG_RE.search(line)
        if m:
            pp, tg = float(m.group(1)), float(m.group(2))
            break
    if pp is None:
        print("ПРОВАЛ МЕРЫ: %s не напечатал строку «read in … ms (pp tok/s), … generated in … ms (tg tok/s)» (rc=%d)"
              % (name, proc.returncode))
        tail = "\n".join(proc.stdout.splitlines()[-12:])
        print(tail)
        return None
    usage = {}
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            try:
                usage = json.loads(line).get("usage") or {}
            except ValueError:
                pass
    return {"cfg": name, "pp": pp, "tg": tg, "usage": usage}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", default=str(ROOT / "dist" / "gpu-infer-kit"))
    ap.add_argument("--windows", default="98304,131072")
    ap.add_argument("--selftest", action="store_true",
                    help="проверить парсер строк скоростей на настоящем и битом входе, GPU не нужен")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    kit = pathlib.Path(a.kit)
    windows = [int(x) for x in a.windows.split(",") if x.strip()]
    if not (kit / "kit" / "recommend.py").is_file() or not (kit / "bin" / "strata-q36.exe").is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет комплекта %s (нужны kit/recommend.py и bin/strata-q36.exe)" % kit)
        return 2
    if not MODEL.is_file() or not MASTER.is_file():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет модели или %s" % MASTER)
        return 2
    for w in windows:
        if w not in CHARS:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: окно %d без длины промпта" % w)
            return 2
    GLM.mkdir(parents=True, exist_ok=True)

    bad = 0
    rows = []
    for i, w in enumerate(windows):
        rec = recommend(kit, w)
        if rec is None:
            return 2
        launch = rec.get("launch") or {}
        if not launch.get("args"):
            print("ПРОВАЛ МЕРЫ: в recommend нет блока launch для окна %d" % w)
            return 2
        args = launch["args"]
        if args[args.index("--max-context") + 1] != str(w):
            print("ПРОВАЛ: заказано окно %d, а в launch --max-context %s" % (w, args[args.index("--max-context") + 1]))
            bad += 1
        if not (kit / launch["exe"]).is_file():
            print("ПРОВАЛ: exe из launch не найден: %s" % (kit / launch["exe"]))
            bad += 1
        got = accepted_of(w)
        if got is None:
            return 2
        src_name, acc = got
        deltas = diff_args(args[1:], acc["args"]) + diff_env(launch.get("env") or {}, acc.get("env") or {})
        print("=== окно %d: launch против профиля-источника правила %s ===" % (w, src_name))
        print("   basis=%s env=%s" % (rec.get("basis"), json.dumps(launch.get("env"), ensure_ascii=False)))
        for d in deltas:
            print("   РАСХОЖДЕНИЕ: %s" % d)
        bad += len(deltas)
        for wrec in (rec.get("warnings") or []):
            print("   предупреждение: %s" % wrec)
        prof = write_profile(kit, w, rec, 8098 + i, acc)
        res = run_live(prof, CHARS[w], 8098 + i)
        if res is None:
            return 2
        rows.append((w, res))
        print("   %s: pp %.1f / tg %.1f  usage=%s" % (res["cfg"], res["pp"], res["tg"], json.dumps(res["usage"])))

    print("=== свод живого smoke комплекта ===")
    for w, res in rows:
        print("   окно %7d  pp %8.1f  tg %6.1f" % (w, res["pp"], res["tg"]))
    print("   сверка launch: расхождений %d" % bad)
    if bad:
        print("КОНТРОЛЬ НЕ ПРОЙДЕН: напечатанная строка расходится с принятым профилем")
        return 1
    print("ЖИВОЙ SMOKE: строка рекомендатора поднимает комплект, числа сняты")
    return 0


sys.exit(main())
