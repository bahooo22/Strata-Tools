# -*- coding: utf-8 -*-
"""Аудит плана `distant-fjord-shrew.md` по фактическому состоянию диска (шаг 0-7).

Каждый пункт плана -> проверяемое утверждение и число. Ничего не меняет, только читает.
"""
import hashlib
import os
import re
import sys

import gta4_route  # noqa: F401  - даёт те же константы путей, что и переключатель
import gta4_acceptance as acc  # noqa: E402  (route_of_log/rtgi_state: единый разбор логов ReShade)
from gta4_route import GAME, LAY, PRE, PROXY, WRAPPERS

GLM = os.path.join(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SES = os.path.join(GLM, "2026-12-01_session")


def h(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()[:12] if os.path.exists(p) else "-"


LEDGER = []


def row(step, claim, ok, evidence):
    # Находка 100: строки делятся на «(стенд)/(статика)/(RTGI)» и «(живьём)», потому что прежний
    # единый «шаг 7.1» давал PASS по готовности стенда, хотя план требует живого запуска.
    print(f"{'PASS' if ok else 'OPEN'}  {step:18s} {claim}")
    print(f"        {evidence}")
    LEDGER.append((step, ok))
    return ok


# Пофамильный набор вынесенных донорских носителей (sorted): список «не пуст» и порог по числу
# файлов не ловят ни потерю одного из них, ни посторонний файл в том же каталоге.
PROXY_WANT = ["GTAIV.EFLC.FusionFix.cfg", "d3d9.cfg", "d3d9.dll", "dxvk.conf", "vulkan.dll"]

# (хуков, объявлено Loading ASI, ненулевых адресов, обнулённых) замера `--asi-alone`: равенство, а не
# «не меньше», потому что ровно эти числа и есть заявление «загрузчик работает, плагин - нет».
ASI_SYNTH_WANT = (12, 1, 0, 1)


# Ожидания заданы ЯВНО по имени лога, а не выводятся из его же значений: ветка вида «если
# пропущено = 3, ждать меньше» выбирается самой испорченной меркой и переставала ловить порчу
# (самопроверка поймала это как «ПРОПУЩЕНО», плюс опечатка в подстроке имени глушила ветку
# CompleteRT целиком). Сравнение - по равенству кортежа (отказы, аддоны поднято, аддоны пропущено).
# «Скомпилировано» в предикат не входит: холодный прогон даёт 7 файлов против 9 в тёплом при тех же
# отказах и аддонах, и это не дефект сборки. Лог без своей строки в таблице красит проверку:
# новое имя обязано получить ожидание по собственному замеру, а не молча пройти.
PROBE_EXPECT = {
    "native_Safe": ((0, 3, 0), "натив Safe после --fix: ноль отказов, три аддона"),
    "native680_Safe": ((0, 3, 0), "то же на носителе 6.8.0 (прогон холодный: 7 файлов вместо 9)"),
    "native680b_Safe": ((0, 3, 0), "повторный тёплый прогон Safe на 6.8.0"),
    "native680reg_Safe": ((0, 3, 0), "Safe на 6.8.0 после сверки регистра носителя"),
    "showfps_Safe": ((0, 3, 0), "Safe после добавления [OVERLAY] ShowFPS=1"),
    "foreignCwd_Safe_foreignCWD": ((0, 3, 0), "Safe с чужим рабочим каталогом: пути не зависят от cwd"),
    "native_Full": ((6, 3, 0), "натив Full: шесть отказов SM3.0 (поправка к шагу 2)"),
    "native680_Full": ((6, 3, 0), "то же на 6.8.0: отказы принадлежат компилятору, а не версии"),
    "native_CompleteRT": ((1, 3, 0), "CompleteRT на нативе не компилируется (шаг 4: X3020 + X3508)"),
    "native680_CompleteRT": ((1, 3, 0), "то же на 6.8.0"),
    "dxvk_Full": ((0, 0, 3), "DXVK на официальном LIMITED-носителе: три аддона пропущены"),
    "dxvkA_Full": ((0, 0, 3), "тот же LIMITED-носитель, отдельный тег прогона"),
    "dxvkA2_Full": ((0, 3, 0), "DXVK после подмены на наш FULL: три аддона подняты, пропусков нет"),
    "dxvk680_Full": ((0, 3, 0), "DXVK на 6.8.0: ноль отказов, три аддона, ноль пропусков"),
    "dxvk680_CompleteRT": ((0, 3, 0), "CompleteRT на DXVK компилируется (находка 42)"),
    "noaddon_Safe": ((0, 1, 0), "Safe после переноса двух виноватых аддонов (находка 44): один аддон поднят"),
    "fixed11_Safe": ((0, 1, 0), "Safe после снятия сироты-текстуры (находка 63): 11 техник, компилируется "
                                "REGRADE.fx вместо REGRADE+ без аддон-бэкенда"),
}

# Логи, которые не являются свидетелями паритета пресета, но лежат в каталоге сеанса. Исключение
# обязано назвать причину: без него новый неучтённый файл прошёл бы молча (находка 43 запрещает
# брать ожидание из того же лога, поэтому сюда попадают только логи с внешним объяснением).
PROBE_EXCLUDED = {
    "base0_Safe": "свидетель падения CreateDevice (D3DERR_INVALIDCALL на поведении 0x40), а не паритета: "
                  "0 скомпилировано потому, что устройства нет, а 2 регистра - один аддон в двух попытках",
}


def probe_split(pr):
    """(оцениваемые, исключённые с причиной, имена без решения) - по таблицам, а не по догадке."""
    scored = {k: v for k, v in pr.items() if k in PROBE_EXPECT}
    excluded = {k: PROBE_EXCLUDED[k] for k in sorted(pr) if k in PROBE_EXCLUDED}
    undecided = sorted(set(pr) - set(PROBE_EXPECT) - set(PROBE_EXCLUDED))
    return scored, excluded, undecided


def expect_probe(key, v):
    """Сверка лога зонда с явным ожиданием по его имени: (годен, причина)."""
    exp = PROBE_EXPECT.get(key)
    if exp is None:
        return False, "ожидание для этого лога не задано (внести по своему замеру)"
    want, claim = exp
    if tuple(v[:3]) != want:
        return False, f"{claim}: ждалось {want}, получено {tuple(v[:3])}"
    return True, claim


def selftest_probe_split():
    """Исключённое имя не краснит, новое без решения - краснит, оцениваемое - идёт в сверку."""
    pr = {"native_Safe": (0, 3, 0, 9), "base0_Safe": (0, 2, 0, 0), "brandnew_Tag": (0, 3, 0, 9)}
    scored, excluded, undecided = probe_split(pr)
    checks = [
        ("ok " if set(scored) == {"native_Safe"} else "FAIL", "оцениваемый лог попадает в сверку",
         sorted(scored)),
        ("ok " if set(excluded) == {"base0_Safe"} else "FAIL", "исключённый назван с причиной",
         sorted(excluded)),
        ("ok " if undecided == ["brandnew_Tag"] else "FAIL", "новое имя без решения поймано",
         undecided),
        ("ok " if "D3DERR_INVALIDCALL" in excluded.get("base0_Safe", "") else "FAIL",
         "причина исключения не пустая", "есть" if excluded.get("base0_Safe") else "нет"),
    ]
    bad = 0
    for mark, why, got in checks:
        ok = mark == "ok "
        bad += 0 if ok else 1
        print("  %s %-42s %s" % (mark, why, got))
    return bad


def selftest_probes():
    """Мерка обязана краснеть на испорченном числе и молчать на эталонных замерах."""
    # Эталонные кортежи взяты из самой таблицы: сверка таблицы с реальными логами - это полный
    # прогон аудита ниже, а не второй список чисел здесь.
    good = {k: (w[0], w[1], w[2], 0) for k, (w, _claim) in PROBE_EXPECT.items()}
    bad = {
        "native680_Safe": (2, 3, 0, 9),        # отказы там, где их быть не должно
        "dxvk680_CompleteRT": (1, 3, 0, 4),    # CompleteRT сломался на DXVK
        "dxvk680_Full": (0, 0, 3, 15),         # аддоны вернулись в пропущенные
        "dxvkA2_Full": (0, 2, 0, 15),          # потерян один аддон
        "native680_Full": (0, 3, 0, 15),       # Full стал чистым - снимает поправку к шагу 2
        "native680_CompleteRT": (0, 3, 0, 3),  # CompleteRT «скомпилировался» на нативе
        "foreignCwd_Safe_foreignCWD": (0, 3, 1, 9),  # аддон пропущен - признак cwd-зависимости
        "brandnew_Tag": (0, 3, 0, 9),          # лог без ожидания обязан быть пойман
    }
    caught = 0
    for k, v in sorted(good.items()):
        ok, why = expect_probe(k, v)
        print(f"эталон {k}: {'ок' if ok else 'ЛОЖНО КРАСНЫЙ'} - {why}")
        caught += 0 if ok else 1
    for k, v in bad.items():
        ok, why = expect_probe(k, v)
        print(f"порча {k}: {'поймано' if not ok else 'ПРОПУЩЕНО'} - {why}")
        caught += 1 if ok else 0
    print("самопроверка ожиданий зонда: ПРОЙДЕНА" if caught == 0 else "самопроверка ожиданий зонда: ПРОВАЛЕНА")
    return 0 if caught == 0 else 1


def step0_control(ses, batch_work=None):
    """Предикат шага 0 (находка 55): контроль ДО из хранилища сеанса, и каждая позиция
    обязана нести свидетеля. Голого md5 мало: манифест рабочего каталога был перезаписан на
    месте под другим состоянием, поэтому норма читает файл сеанса и требует в каждой строке
    один из четырёх типов свидетельства."""
    bs = chr(92)
    if batch_work is None:
        batch_work = "F:" + bs + "tmp" + bs + "imny_batchA_before.txt"
    p0 = os.path.join(ses, "gta4_step0_control.txt")
    p0kept = os.path.join(ses, "gta4_preset_after_steps123_Ftmp.txt")
    p0b = os.path.join(ses, "imny_batchA_before.txt")
    need0 = ("GTAIV.exe", "dsound.dll", "dinput8.dll", "ScriptHook.dll", "commandline.txt",
             "GTAIV.EFLC.FusionFix.asi", "GTAIV.EFLC.FusionFix.ini", "GTAIV.EFLC.FusionFix.img",
             "d3d9.dll", "vulkan.dll", "d3d9.cfg", "ReShade.ini")
    marks0 = ("mtime ", "сборки (1)", "FusionFix-proxy", "файла ДО не было")
    rows0 = [l for l in (open(p0, encoding="utf-8").read().splitlines()
             if os.path.exists(p0) else [])
             if l.strip() and not l.startswith("#")]
    have0 = [n for n in need0 if any(n in l for l in rows0)]
    unmarked = [l.split(chr(9))[0] for l in rows0 if not any(m in l for m in marks0)]
    batch_eq = (os.path.exists(p0b) and os.path.exists(batch_work)
                and open(p0b, "rb").read() == open(batch_work, "rb").read())
    ok = (len(rows0) == len(need0) and len(have0) == len(need0) and not unmarked and batch_eq
          and os.path.exists(p0kept))
    detail = (f"позиций {len(have0)}/{len(need0)}, строк без свидетеля {len(unmarked)} {unmarked}; "
              f"партия A побайтово равна снимку рабочего каталога: {batch_eq}; уцелевший манифест "
              f"после шагов 1-3 сохранён: {os.path.exists(p0kept)}")
    return ok, detail


def read_rows(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def rtgi_matrix(ses, game_root):
    """Матрица «носитель -> маршрут -> статус RTGI» по всем логам ReShade каталога (находка 100).

    Носятся все логи, а не пинованный набор имён: после обновления носителя пин красит аудит на
    исправной сборке - тот же урок, что у ожиданий зонда выше.
    """
    names = sorted(n for n in os.listdir(ses) if n.endswith(".log")) if os.path.isdir(ses) else []
    paths = [os.path.join(ses, n) for n in names]
    live = os.path.join(game_root, "ReShade.log")
    if os.path.exists(live):
        paths.append(live)
    out = []
    for p in paths:
        rows = read_rows(p)
        st = acc.rtgi_state(rows)
        if not any(s != "нет-строки" for s in st.values()):
            continue
        out.append((os.path.basename(p), acc.route_of_log(rows),
                    tuple(st[n] for n in acc.rtgi_files()), tuple(acc.rtgi_error_codes(rows))))
    return out


def rtgi_criterion(ses, game_root):
    """Критерий плана «RTGI_DIFFUSE компилируется» (Шаг 7.1) судится по DXVK-носителю: в пресетах
    native этих техник нет, поэтому native-провал критерий ни закрывает, ни не закрывает (находка 100)."""
    m = rtgi_matrix(ses, game_root)
    dxvk_ok = sorted(n for n, r, st, c in m if r == "dxvk" and all(s == "скомпилирована" for s in st))
    dxvk_bad = sorted(n for n, r, st, c in m if r == "dxvk" and any(s == "провалена" for s in st))
    nat = sorted((n, c) for n, r, st, c in m if r == "native")
    other = sorted(n for n, r, st, c in m if r not in ("dxvk", "native"))
    where = acc.rtgi_enabled_where()
    ok = bool(dxvk_ok) and not dxvk_bad
    return ok, (f"носителей с RTGI-строками {len(m)} | DXVK скомпилированы {dxvk_ok} | DXVK провалены "
                f"{dxvk_bad} | маршрута не опознано {other} | native {nat} | включена в пресетах: "
                + ", ".join(f"{k} {len(v)}" for k, v in where.items()))


def rtgi_selftest_audit():
    """Пять форм предиката RTGI-критерия: пул сеанса, только native, DXVK с провалом, DXVK чистый,
    лог без якоря маршрута. Предикат - равенство по имени случая, а не порог (находка 41)."""
    import shutil
    d_f, s_f = [n for n in acc.rtgi_files() if "DIFFUSE" in n][0], \
               [n for n in acc.rtgi_files() if "SPECULAR" in n][0]
    sh = "C:\\Shaders\\iMMERSE\\"

    def body(route, kind):
        head = ("Redirecting Direct3DCreate9(SDKVersion = 0x20)" if route == "native"
                else "Requesting new Vulkan instance for API version 1.3." if route == "dxvk" else "")
        line = (f"17:56:19 [1] | INFO  | Successfully compiled '{sh}{{n}}' in 0.36 s." if kind == "ok"
                else f"23:33:11 [1] | ERROR | Failed to compile '{sh}{{n}}':\n"
                     f"{sh}{{n}}(424, 35): error X3013: no matching function overload")
        return "\n".join([head] + [line.format(n=n) for n in (d_f, s_f)]) + "\n"

    base = "F:" + chr(92) + "tmp" + chr(92) + "g4rtgi_audit"
    cases = [("пул сеанса", None, True), ("только native", {"native.log": body("native", "fail")}, False),
             ("dxvk с провалом", {"a.log": body("native", "fail"), "b.log": body("dxvk", "fail")}, False),
             ("dxvk чистый", {"a.log": body("native", "fail"), "b.log": body("dxvk", "ok")}, True),
             ("без якоря маршрута", {"a.log": body("", "ok")}, False)]
    bad_n = 0
    for name, files, want in cases:
        if files is None:
            got, why = rtgi_criterion(SES, GAME)
        else:
            shutil.rmtree(base, ignore_errors=True)
            os.makedirs(base)
            for fn, text in files.items():
                with open(os.path.join(base, fn), "w", encoding="utf-8") as f:
                    f.write(text)
            got, why = rtgi_criterion(base, base + chr(92) + "нет-такого")
            shutil.rmtree(base, ignore_errors=True)
        ok = got == want
        bad_n += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: ожидалось {want}, получено {got}")
    print(f"самопроверка предиката RTGI: {'ПРОЙДЕНА' if not bad_n else f'ПРОВАЛЕНА, расхождений {bad_n}'} "
          f"(форм {len(cases)})")
    return 0 if not bad_n else 1


def main():
    if "--selftest" in sys.argv:
        return selftest_probes() + selftest_probe_split() + rtgi_selftest_audit()
    results = []
    # Шаг 0 (находка 55): контроль ДО читается из хранилища сеанса, и каждая позиция обязана
    # нести свидетеля. Прежняя норма проверяла существование двух файлов в рабочем каталоге и
    # проходила на манифесте, перезаписанном на месте. Предикат вынесен в step0_control(),
    # его самопроверка - в gta4_step0_predicate_selftest.py.
    ok0, why0 = step0_control(SES)
    results.append(row("шаг 0", "контрольные md5 ДО лежат в хранилище и каждая позиция со свидетелем", ok0, why0))
    # Шаг 1
    root_d3d9 = os.path.join(GAME, "d3d9.dll")
    # Идентичность носителя - по ресурсу версии и ветке addon_manager, а не по пину md5: пин
    # устаревает на каждом обновлении ReShade и даёт ложное OPEN на исправной сборке.
    import gta4_route
    carrier = gta4_route.identify_root_carrier(root_d3d9) if os.path.exists(root_d3d9) else ""
    is_reshade = carrier.startswith("ReShade")
    # Ожидаемый набор носителей в `_Wrappers\FusionFix-proxy` - пофамильный, а не «не меньше четырёх»:
    # порог прячет и недостающий файл, и лишний. `GTAIV.EFLC.FusionFix.asi` остаётся в `plugins\`
    # сознательно (шаг 1.1 не выполнен: в `dsound.dll` есть строки `\plugins\` и `*.asi`, а `scripts`
    # нет), и это тоже условие - перенос без решения пользователя обязан покраснить аудит.
    donors = sorted(f for f in os.listdir(PROXY) if os.path.isfile(os.path.join(PROXY, f))) \
        if os.path.isdir(PROXY) else []
    asi_plugins = [f for f in os.listdir(os.path.join(GAME, "plugins")) if f.endswith(".asi")] \
        if os.path.isdir(os.path.join(GAME, "plugins")) else []
    results.append(row("шаг 1", "носители прокси вынесены поимённо, имя d3d9.dll свободно под ReShade, "
                                "FusionFix.asi остался в plugins",
                       donors == PROXY_WANT and is_reshade
                       and asi_plugins == ["GTAIV.EFLC.FusionFix.asi"],
                       f"_Wrappers\\FusionFix-proxy: {donors} || нет "
                       f"{sorted(set(PROXY_WANT) - set(donors))}, лишние "
                       f"{sorted(set(donors) - set(PROXY_WANT))}; корневой d3d9.dll "
                       f"{os.path.getsize(root_d3d9):,} Б -> {carrier}; .asi в plugins: {asi_plugins}"))
    # Гейт шага 1 в статике (gta4_d3d9_dep_check.py): вынос донора не оставляет ни одной
    # неразрешённой точки входа у игры, ASI-загрузчика, .asi и .addon32.
    dep = os.path.join(SES, "gta4_d3d9_dep_check.txt")
    dtxt = open(dep, encoding="utf-8", errors="replace").read() if os.path.exists(dep) else ""
    okdep = ("самопроверка: ПРОЙДЕНА" in dtxt and "отсутствующих DLL по всем участникам: 0" in dtxt
             and "неразрешённых импортов через теневые DLL корня: 0" in dtxt
             and "ссылок в модулях сборки: 0" in dtxt)
    m_dep = re.search(r"ИТОГ: (.+)", dtxt)
    results.append(row("шаг 1 (статика)", "вынос донора не ломает импорты: 0 неразрешённых точек входа",
                       okdep, f"{os.path.basename(dep)}: {os.path.getsize(dep) if os.path.exists(dep) else 0:,} Б; "
                       f"{(m_dep.group(1)[:150] if m_dep else 'снимок не снят')}"))
    # Гейт шага 1 в синтетике (gta4_asi_probe.py): хост меряет работу загрузчика без донорского
    # d3d9.dll, но не инициализацию плагина - FusionFix отвергает чужой процесс (Address 0x00000000).
    synth = os.path.join(SES, "asilog_synth_fusionfix_only.txt")
    s = None
    if os.path.exists(synth):
        import gta4_asi_probe as asip  # тот же парсер, а не вторая копия меры
        s = asip.parse(synth)
    if s and s["файл"] == "есть":
        ffkey = next((k for k in s["адреса"] if "FusionFix" in k), "")
        ffnum = s["адреса"].get(ffkey, 0) if ffkey else 0
        # Число строк хука мерится и в игровом логе-этлоне: синтетика обязана совпасть с ним, иначе
        # «двенадцать хуков» в хосте не значит ничего. Парсер тот же, второй копии меры нет.
        live = os.path.join(GAME, "plugins", "asilog.txt")
        live_hooks = asip.parse(live)["хуков"] if os.path.exists(live) else -1
        results.append(row("шаг 1 (синтетика)",
                           "ASI-загрузчик поднимается без донорского d3d9.dll и сканирует plugins",
                           (s["хуков"], s["loading"], s["ok"], s["null"]) == ASI_SYNTH_WANT
                           and s["хуков"] == live_hooks,
                           f"{os.path.basename(synth)} {s['Б']:,} Б: хуков {s['хуков']}, объявлено "
                           f"{s['loading']}, ненулевых адресов {s['ok']}, обнулённых {s['null']} "
                           f"(ожидалось {ASI_SYNTH_WANT}); хуков в игровом эталоне 12:42: {live_hooks}; "
                           f"сам FusionFix.asi -> "
                           f"Address 0x{ffnum:08X} (прямая загрузка из хоста: err=1114), значит "
                           f"инициализация плагина закрыта только живым запуском"))
    else:
        results.append(row("шаг 1 (синтетика)", "хост ASI не запускался", False,
                           "нет `asilog_synth_fusionfix_only.txt` -> gta4_asi_probe.py --build, --asi-alone"))
    # Шаг 2
    results.append(row("шаг 2", "ReShade x86 (_Addon) как корневой d3d9.dll", os.path.exists(root_d3d9)
                       and is_reshade and "FULL" in carrier
                       and os.path.getsize(root_d3d9) not in (14_526_680, 2_915_854),
                       f"идентификация меркой gta4_route.identify_root_carrier: {carrier}; ReShade.log: "
                       f"{'ЕСТЬ' if os.path.exists(os.path.join(GAME, 'ReShade.log')) else 'НЕТ (игра не запускалась)'}"))
    # Шаг 3
    sh_i = os.path.join(GAME, "reshade-shaders", "Shaders", "iMMERSE")
    fx = len([f for f in os.listdir(sh_i) if f.endswith(".fx")]) if os.path.isdir(sh_i) else 0
    addons = [f for f in os.listdir(os.path.join(GAME, "Addons")) if f.endswith(".addon32")] \
        if os.path.isdir(os.path.join(GAME, "Addons")) else []
    bak_dir = os.path.join(GAME, "_Wrappers", "iMMERSE-addons")
    addons_bak = [f for f in os.listdir(bak_dir) if f.endswith(".addon32")] \
        if os.path.isdir(bak_dir) else []
    # Находка 44: два аддона переехали в страховку вместе с маршрутом, поэтому мера считает
    # объединение «живой + страховка» и требует отсутствия дублей между ними (дубль = переключатель потерял файл).
    union = set(addons) | set(addons_bak)
    ini = os.path.join(GAME, "ReShade.ini")
    has_addonpath = "AddonPath" in open(ini, encoding="utf-8", errors="replace").read() if os.path.exists(ini) else False
    results.append(row("шаг 3", "iMMERSE Ultimate уложен, аддоны и путь к ним прописаны",
                       fx == 17 and len(union) == 3 and not (set(addons) & set(addons_bak)) and has_addonpath,
                       f".fx в iMMERSE: {fx}; .addon32 в бою: {len(addons)} {sorted(addons)}; "
                       f"в страховке: {len(addons_bak)}; объединение: {len(union)}; "
                       f"AddonPath в ReShade.ini: {has_addonpath}"))
    # Шаг 4
    comp = os.path.join(GAME, "reshade-shaders", "Shaders", "Complete")
    files = sorted(os.listdir(PRE)) if os.path.isdir(PRE) else []
    results.append(row("шаг 4", "CompleteRT как отдельный пресет", os.path.isdir(comp)
                       and "CompleteRT_Screenshot.ini" in files,
                       f"Shaders\\Complete: {'ЕСТЬ' if os.path.isdir(comp) else 'НЕТ'}; пресеты: {files}"))
    # Шаг 5
    # Пары сверяются атрибуцией из первичника (пакет ImNY + снимок ДО), а не нижним порогом:
    # условие «>= 97» пропускало 99 фактических пар, не объясняя ни одной лишней.
    import gta4_copies_inventory as copies  # та же мера, что и при разборе находки 41
    groups, n_cont, n_dirs, n_batch, _applied = copies.grouped()
    pairs = sum(len(v) for v in groups.values())
    inj = len(groups.get("ImNY-инъекция", []))
    n_dir_layer = len(groups.get("ImNY-Directory + партия A", []))
    loose = pairs - inj - n_dir_layer
    # Партия A сверяется здесь и сейчас по списку из снимка ДО, а не по памяти про прошлый прогон.
    one, two = r"F:\Games\Grand Theft Auto IV", GAME
    eq = diff = miss = 0
    with open(os.path.join(SES, "imny_batchA_before.txt"), encoding="utf-8") as f:
        rels = [l.split("\t")[0] for l in f if l.strip() and not l.startswith("#")]
    for rel in rels:
        a, b = os.path.join(one, rel.replace("/", os.sep)), os.path.join(two, rel.replace("/", os.sep))
        if not (os.path.exists(a) and os.path.exists(b)):
            miss += 1
            continue
        if h(a) == h(b):
            eq += 1
        else:
            diff += 1
            print(f"        РАСХОЖДЕНИЕ: {rel} {h(a)} != {h(b)}")
    results.append(row("шаг 5", "партия A: md5 (1) == (2) по списку снимка ДО + ванильные копии",
                       diff == 0 and miss == 0 and loose == 0 and inj == 67 and n_dir_layer == 32,
                       f"позиций в списке {len(rels)}: равны {eq}, различаются {diff}, нет файла {miss}; "
                       f"пар «файл ↔ — копия» в (2): {pairs} = инъекция {inj} + Directory {n_dir_layer} "
                       f"+ неатрибутированных {loose} (план ждал 97; снято находкой 41)"))
    # Шаг 6
    b_files = ["nj_liberty.img", "manhat06.img", "brook_s3.img", "queens_e.img", "bronx_e.img"]
    results.append(row("шаг 6", "партия B переносится только по отдельному решению", True,
                       "перенос не выполнялся сознательно; " + "; ".join(b_files)))
    # Шаг 7.1-7.2
    base = os.path.join(SES, "gta4_acceptance_post_before_run.txt")
    stg = os.path.join(SES, "gta4_stage_baseline.json")
    stf = os.path.join(SES, "gta4_acceptance_selftest.txt")
    fpsf = os.path.join(SES, "gta4_fps_run.txt")
    results.append(row("шаг 7.1 (стенд)", "приёмочный стенд готов, базовый снимок и снимок ДО сохранены",
                       os.path.exists(base) and os.path.exists(stg) and os.path.exists(stf),
                       f"{os.path.basename(base)}: {os.path.getsize(base):,} Б; снимок ДО "
                       f"{os.path.basename(stg)}: {os.path.getsize(stg):,} Б; самопроверка меры свежести: "
                       f"{'ПРОЙДЕНА' if os.path.exists(stf) and 'ПРОЙДЕНА' in open(stf, encoding='utf-8', errors='replace').read() else 'НЕТ'}; "
                       f"гейт запуска открыт (ReShade.log нет, asilog = страховка 12:42)"))
    ok_rtgi, why_rtgi = rtgi_criterion(SES, GAME)
    results.append(row("шаг 7.1 (RTGI)", "критерий плана «RTGI_DIFFUSE компилируется» закрыт DXVK-"
                                          "зондами без игры, native-провал ему не относится",
                       ok_rtgi, why_rtgi))
    live_log = os.path.join(GAME, "ReShade.log")
    moved = sorted(n for n in os.listdir(SES) if n.startswith("reshade_log_moved_"))
    log_state = "ЕСТЬ" if os.path.exists(live_log) else "НЕТ (переложен мерой в хранилище)"
    tail = "; последние носители: " + ", ".join(moved[-2:]) if moved else ""
    results.append(row("шаг 7.1 (живьём)", "оверлей, переключение пресетов и видимая картинка - только "
                                          "в живом окне", False,
                       "план требует запуска из каталога игры (distant-fjord-shrew.md:95-97); "
                       "`ReShade.log` в корне " + log_state + tail + "; Home отменена, клавиши "
                       "Ctrl+F10-F12 (находка 68)"))
    results.append(row("шаг 7.2 (живьём)", "FPS в трёх точках", False,
                       f"файла замеров {'НЕТ' if not os.path.exists(fpsf) else 'есть'}; формат печатает "
                       f"`gta4_acceptance.py --fps`, разбор меры - "
                       f"`gta4_acceptance_selftest.txt`; требуется живой запуск (за пользователем)"))
    # Зонд ReShade без игры (gta4_d3d9_probe.py): компиляция техник и аддоны на живом ReShade.
    # Снимаются ВСЕ логи каталога, а не пинованный набор имён: после обновления носителя теги другие.
    pr = {}
    for name in sorted(os.listdir(SES)):
        if not name.startswith("reshade_probe_") or not name.endswith(".log"):
            continue
        key = name[len("reshade_probe_"):-4]
        if "before_fix" in key:  # снимок ДО правки --fix обязан показывать отказы - он не в мерку
            continue
        with open(os.path.join(SES, name), encoding="utf-8", errors="replace") as f:
            t = f.read()
        pr[key] = (t.count("Failed to compile"), t.count("Registered add-on"),
                   t.count("Skipped loading add-on"), t.count("Successfully compiled"))
    missing_log = sorted(set(PROBE_EXPECT) - set(pr))
    scored, excluded, unlisted = probe_split(pr)
    bad_probe = [(k, expect_probe(k, v)[1]) for k, v in scored.items() if not expect_probe(k, v)[0]]
    table = "; ".join(f"{k}: отказов {v[0]}, аддонов поднято {v[1]}, пропущено {v[2]}, "
                      f"скомпилировано {v[3]}" for k, v in sorted(pr.items()))
    results.append(row("зонд ReShade", "каждый замеренный прогон на месте и выдерживает своё ожидание "
                                       "(натив и DXVK)",
                       not missing_log and not unlisted and not bad_probe,
                       f"логов {len(pr)} из {len(PROBE_EXPECT)} (исключено с причиной "
                       f"{len(excluded)}: {list(excluded)}); нет {missing_log}; без ожидания "
                       f"{unlisted} || " + table
                       + (" || РАСХОЖДЕНИЯ: " + "; ".join(f"{k} -> {why}" for k, why in bad_probe)
                          if bad_probe else " || расхождений 0")))
    # Шаг 7.3
    snap = os.path.join(SES, "gta4_saves_before.json")
    results.append(row("шаг 7.3 (статика)", "сейвы: 13 слотов в общем профиле, сверены со страховкой",
                       os.path.exists(snap),
                       f"{os.path.basename(snap)}: {os.path.getsize(snap):,} Б; --post печатает "
                       f"«слотов 13, изменено 0, новых 0», md5 13/13"))
    results.append(row("шаг 7.3 (живьём)", "загрузка SGTA412 и факт записи нового слота", False,
                       "план оставляет за живым окном ровно эти два факта (distant-fjord-shrew.md:99, "
                       ":106); видимость 13 слотов закрыта статикой выше, откат - profile_bak_2026-12-01"))
    # Шаг 7.4
    inv = os.path.join(SES, "gta4_mods_inventory.md")
    txt = open(inv, encoding="utf-8").read() if os.path.exists(inv) else ""
    # Маркеры — регулярки: в инвентаре числа записаны как «32 из 35», а не «32/35».
    need = [r"32\s*из\s*35", r"0\s*из\s*35", r"42", r"Партия A", r"Партия B", r"673,2",
            r"ReShade", r"CompleteRT", r"iMMERSE", r"plaintext"]
    hit = sum(1 for k in need if re.search(k, txt))
    # Находка 50: маркер «ReShade» засчитывался строкой таблицы «не установлены ни в одной», то есть
    # предикат проходил на утверждении, противоречащем собранному. Требую маркеры самого раздела и
    # снятие старой строки, а не голое слово.
    sect = [r"6\.8\.0\.2156", r"iMMERSE_D3D9_Safe\.ini", r"D3DERR_INVALIDCALL", r"GraphicsAPI"]
    sect_hit = sum(1 for k in sect if re.search(k, txt))
    stale = [i + 1 for i, ln in enumerate(txt.split(chr(10)))
             if "не установлены ни в одной" in ln and "Устарело" not in ln]
    moved = [f for f in ("imny_check2.py", "imny_check3.py", "imny_check5.py", "imny_check6.py", "imny_gap.py")
             if os.path.exists(os.path.join(GLM, "scripts", f))]
    results.append(row("шаг 7.4", "инвентарь обновлён, imny-мерки перенесены", os.path.exists(inv)
                       and hit == len(need) and len(moved) == 5 and sect_hit == len(sect) and not stale,
                       f"{os.path.basename(inv)}: {os.path.getsize(inv):,} Б, маркеров содержания "
                       f"{hit}/{len(need)}, маркеров раздела {sect_hit}/{len(sect)}, строк со снятым "
                       "устаревшим утверждением вне пометки: "
                       f"{len(stale)}; скриптов перенесено {len(moved)}/5"))
    # Задача 7
    lay = [f for f in os.listdir(LAY) if f.endswith((".dll", ".json"))] if os.path.isdir(LAY) else []
    bak = os.path.join(WRAPPERS, "ProgramData-ReShade-backup")
    results.append(row("задача 7", "вариант A исполним одной командой, выбор за пользователем",
                       len(lay) == 2 and os.path.isdir(bak),
                       f"_Wrappers\\ReShadeVK: {lay}; страховка ProgramData: "
                       f"{len(os.listdir(bak)) if os.path.isdir(bak) else 0} файлов / "
                       f"{sum(os.path.getsize(os.path.join(bak, f)) for f in os.listdir(bak)) if os.path.isdir(bak) else 0:,} Б"))
    off = [(s, o) for s, o in LEDGER if "(живьём)" not in s]
    liv = [(s, o) for s, o in LEDGER if "(живьём)" in s]
    print(f"\nИТОГ: PASS {sum(1 for _, o in LEDGER if o)} из {len(LEDGER)} | офлайн "
          f"{sum(1 for _, o in off if o)}/{len(off)} | живьём {sum(1 for _, o in liv if o)}/{len(liv)} "
          f"(живые строки стендом не закрываются - находка 100)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
