"""Приёмка шага 7.1 плана (F:\\Games\\GTA4) по логам после живого запуска.

Якоря взяты из исходников ReShade@main, а не из памяти:
  source/runtime.cpp:1992  "error: <entry>: compute shaders are not supported in D3D9/D3D10"
                           (в лог попадает целиком через :2194 "Failed to compile '%s':\\n%s")
  source/runtime.cpp:2182/2184 "Successfully compiled '%s' in %f s." ("with warnings")
  source/runtime.cpp       "Running on %s Driver %u.%u."
  source/runtime.cpp       "Preset '%s' uses unknown technique '%*s'."
  source/addon_manager.cpp "Searching for add-ons (*.addon", "Loading add-on from '%s' ...",
                           "Skipped loading add-on from '%s' because this build of ReShade has only
                           limited add-on functionality.", 'Registered add-on "%s" v%hu...'
  source/addon_manager.cpp:214-236 путь аддонов = каталог ini, обход не рекурсивен.

Запуск:
    python gta4_acceptance.py --stage          снимок фактов и md5 логов ДО живого прогона
    python gta4_acceptance.py --pre     состояние ДО запуска (что есть и чего нет)
    python gta4_acceptance.py --post    разбор логов после запуска
    python gta4_acceptance.py --fps            разбор трёх точек FPS из файла сеанса
    python gta4_acceptance.py --fps-selftest   самопроверка меры FPS на двух фикстурах
    python gta4_acceptance.py --fix-donor      перезаписать донорский cfg живым (игра закрыта)
"""
import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gta4_reshade_install as inst  # noqa: E402
import gta4_preset_check as pc  # noqa: E402
import gta4_asi_probe as asip  # noqa: E402  (PARSE_LOG: единый разбор asilog.txt по адресам)
import gta4_reshade_rebind as rb  # noqa: E402  (WANTED: единая таблица переназначенных клавиш)
import gta4_shot_pixels as spx  # noqa: E402  (stats/verdict_one: единая формула пикселей зонда)

GAME = inst.GAME
HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = ("ReShade.log", "ReShadePCL.log", "asilog.txt")
# Логи цепочки хуков пишутся только живым GTAIV.exe, поэтому служат байтовым свидетельством «окно жило».
PROCESS_FILES = ("scripthook.log", "ScriptHookDotNet.log", "AdvancedHookInit.log")
COMPUTE_ANCHOR = "compute shaders are not supported in D3D9/D3D10"
ADDON_DIRS = ("Searching for add-ons", "Loading add-on from", "Skipped loading add-on",
              "Registered add-on", "Failed to load add-on", "Add-on failed to initialize")
SES = os.path.join(HERE, "..", "2026-12-01_session")
STAGE = os.path.join(SES, "gta4_stage_baseline.json")
FPS_FILE = os.path.join(SES, "gta4_fps_run.txt")
# Шаг 7.3 плана: три точки замера (плотная улица Манхэттена / парк / метро). Ключи ищутся по
# подстроке, чтобы форма файла (регистр, «=» или «:», порядок) не ломала мерку.
FPS_POINTS = (("плотная улица Манхэттена", ("манхет", "улиц", "street", "urban")),
              ("парк", ("парк", "park")),
              ("метро", ("метро", "metro", "subway", "station")))
FPS_BAND = {"плотная улица Манхэттена": (25, 45)}


def read(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read().decode("utf-8", "replace")


def md5_safe(p):
    """ScriptHook держит свой лог открытым без READ_SHARE, пока игра работает, и побайтовый хэш тогда
    читается PermissionError. Для приёмки это не потеря данных, а отдельное свидетельство: процесс жив
    прямо сейчас, и файл пишется этим прогоном (боевой прогон 22:19 упал на этом же месте).

    Причина отказа берётся из `inst.hold_reason`, а не из `exc.winerror`: у PermissionError на этом
    Python winerror = None (находка 69), так что по исключению живой лог неотличим от отказа по правам
    или от недоступного тома - а это ровно тот случай, где «удержание» значит «гейт покрыт»."""
    try:
        return inst.md5(p)
    except OSError as exc:
        reason = inst.hold_reason(p)
        if reason == "удержание":
            return "УДЕРЖИВАЕТСЯ ЖИВЫМ ПРОЦЕССОМ"
        return f"НЕЧИТАЕМ: {type(exc).__name__} ({reason or 'файл открылся - сбой чтения, повторить'})"


def log_files():
    out = []
    for d in (GAME, os.path.join(GAME, "plugins")):
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith((".log", ".txt")) and os.path.isfile(os.path.join(d, fn)):
                p = os.path.join(d, fn)
                out.append((os.path.relpath(p, GAME), os.path.getsize(p),
                            time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
    return out


def asilog_verdict():
    lines = []
    # Раскладка считается поставленной с момента записи корневого d3d9.dll: лог ASI старше него
    # относится к запуску с ДОНОРСКИМ d3d9.dll и сам по себе гейт шага 1 не покрывает.
    lay = os.path.getmtime(os.path.join(GAME, "d3d9.dll")) if os.path.exists(os.path.join(GAME, "d3d9.dll")) else 0
    recs = []
    for rel in ("asilog.txt", os.path.join("plugins", "asilog.txt")):
        p = os.path.join(GAME, rel)
        text = read(p)
        if text is None:
            # Форма записи общая с веткой найденного файла: (rel, data, mark, stale, live).
            # Прежняя версия добавляла шестое поле, и распаковка ниже падала ValueError на
            # отсутствующем логе - штатном состоянии каталога перед первым прогоном (находка 90).
            recs.append((rel, None, "НЕТ ФАЙЛА", False, False))
            continue
        rows = text.splitlines()
        loading = [l for l in rows if "Loading ASI " in l]
        loaded = [l for l in rows if "ASI loaded :" in l]
        ff = [l for l in loading if "FusionFix" in l]
        # Разбор адреса - из той же меры, что и синтетический прогон (gta4_asi_probe.parse):
        # строка `ASI loaded` пишется и при Address 0x00000000 (LoadLibrary NULL), поэтому
        # «ЖИВ» по числу строк был бы ложно-зелёным гейтом шага 1.
        addr = {k: v for k, v in asip.parse(p)["адреса"].items() if "FusionFix" in k}
        ffnum = max(addr.values()) if addr else -1
        mt = os.path.getmtime(p)
        live = bool(ff) and ffnum > 0
        if live:
            mark = f"ЖИВ (FusionFix на Address 0x{ffnum:08X})"
        elif ff and ffnum == 0:
            mark = ("ПРОБЛЕМА: загрузчик объявил FusionFix, но `Address 0x00000000` - LoadLibrary "
                    "вернул NULL (DllMain FALSE), плагин не инициализирован")
        elif ff:
            mark = "ПРОБЛЕМА: у строки `ASI loaded` нет разбора адреса"
        else:
            # Ветки обязаны различаться: раньше обе печатали просто «ПРОБЛЕМА», и по выводу было
            # не понять, потеряна ли строка FusionFix или очередь .asi оборвалась на середине.
            mark = (f"ПРОБЛЕМА: строк FusionFix нет, хотя очередь закрыта "
                    f"(loaded {len(loaded)} против loading {len(loading)})"
                    if len(loaded) >= len(loading) else
                    f"ПРОБЛЕМА: обрыв очереди .asi (loading {len(loading)}, loaded {len(loaded)}) "
                    "- плагин мог не дойти до загрузки")
        stale = bool(lay) and mt < lay
        note = "" if stale else freshness_note(p, rel, mt, lay)
        recs.append((rel, (rows, loading, loaded, ff), mark, stale, live))
        if note:
            recs[-1] = recs[-1][:2] + (f"{mark}; {note}",) + recs[-1][3:]
    # Гейт решается по обоим носителям сразу: боевой прогон пишет корневой `asilog.txt`, а копия в
    # `plugins\` остаётся от весеннего запуска с донорским d3d9.dll. Прежняя версия на этом паре
    # печатала «гейт шага 1 НЕ покрыт» рядом с живым корневым логом.
    covered = any((not r[3]) and r[4] for r in recs)
    for rel, data, mark, stale, live in recs:
        if stale:
            lay_s = time.strftime("%H:%M:%S", time.localtime(lay))
            mark += (f"; лог СТАРЕЕ раскладки (d3d9.dll от {lay_s}) -> "
                     + ("остаток запуска с донорским носителем, гейт шага 1 покрыт свежим логом"
                        if covered else "гейт шага 1 НЕ покрыт"))
        if data is None:
            lines.append(f"  {rel}: {mark}")
            continue
        rows, loading, loaded, ff = data
        mt = os.path.getmtime(os.path.join(GAME, rel))
        lines.append(f"  {rel}: {len(rows)} строк, Loading ASI {len(loading)}, "
                     f"ASI loaded {len(loaded)}, FusionFix {len(ff)} -> {mark} "
                     f"(mtime {time.strftime('%H:%M:%S', time.localtime(mt))})")
        for l in ff:
            lines.append(f"    {l.strip()[:120]}")
    return lines


DEV_KINDS = (
    ("CreateDevice", "Redirecting IDirect3D9::CreateDevice", "IDirect3D9::CreateDevice failed with error code"),
    ("Reset", "Redirecting IDirect3DDevice9::Reset", "IDirect3DDevice9::Reset failed with error code"),
)


def device_probe(rows):
    """Пробы устройства по порядку строк: GTA IV перебирает форматы, и отказ одной пробы - это не отказ
    запуска. Живой лог 22:24 содержал `IDirect3D9::CreateDevice failed with error code
    D3DERR_INVALIDCALL` (= ровно код диалога -2005530516), а приёмка печатала только «WARNING 3», то есть
    не отвечала на главный вопрос прогона (находка 61). Возвращает {имя пробы: [[параметр, отказ, индекс]]},
    индекс последней отклонённой пробы и хвост лога после неё."""
    out, last_bad = {}, -1
    for name, start, fail in DEV_KINDS:
        at = []
        for i, l in enumerate(rows):
            if start in l:
                m = re.search(r"BehaviorFlags = 0x([0-9A-Fa-f]+)", l)
                at.append([m.group(1).upper() if m else "-", False, i])
            elif fail in l:
                last_bad = i
                if at:
                    at[-1][1] = True
                else:
                    at.append(["?", True, i])
        out[name] = at
    return out, last_bad, (rows[last_bad + 1:] if last_bad >= 0 else rows)


def device_probe_note(rows):
    pr, last_bad, tail = device_probe(rows)
    out = []
    for name, _start, _fail in DEV_KINDS:
        at = pr[name]
        if not at:
            out.append(f"    пробы {name}: строк перехвата НЕТ -> слой не видел эту точку")
            continue
        rej = [a[0] for a in at if a[1]]
        tail_comp = sum(1 for l in tail if "Successfully compiled '" in l)
        tail_preset = sum(1 for l in tail if "Reading preset" in l or "Successfully loaded preset" in l)
        if at[-1][1]:
            verdict = (f"ОТКАЗ: последняя проба {name} отклонена (D3DERR_INVALIDCALL = 0x8876086C, код "
                       f"диалога -2005530516); после неё в логе скомпилировано {tail_comp}, пресетов "
                       f"прочитано {tail_preset}")
        elif rej:
            verdict = (f"штатный перебор: отклонены {', '.join(rej)}, следующая проба принята (после "
                       f"отказа скомпилировано {tail_comp}, пресетов прочитано {tail_preset}) -> окно живёт")
        else:
            verdict = "все пробы приняты"
        out.append(f"    пробы {name}: {len(at)}, отклонено {len(rej)} ({', '.join(rej) or 'нет'}) -> {verdict}")
    return out


def dead_enabled(fail_rows, enabled_fx):
    """Пересечение проваленных компиляций со списком ВКЛЮЧЁННЫХ техник (находка 73).

    Счётчик «Failed to compile» сам по себе не решал: среди 6 провалов 5 принадлежали
    выключенным техникам, и чёрный экран давала ровно одна - включённая LUT-менеджер.
    """
    names = {x.lower() for x in enabled_fx}
    dead = set()
    for l in fail_rows:
        if "'" not in l:
            continue
        path = l.split("'", 1)[1].split("'")[0]
        base = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base and base in names:
            dead.add(base)
    return sorted(dead)


def enabled_fx_names(preset):
    p = os.path.join(GAME, "reshade-shaders", "Presets", preset)
    text = read(p)
    if text is None:
        return []
    return [t.split("@", 1)[1].strip() for t in pc.ids(text, "Techniques") if "@" in t]


# Находка 100: план требует «RTGI_DIFFUSE компилируется» (Шаг 7, distant-fjord-shrew.md:95-97), а этой
# проверкой не занималась ни одна мера. Маршрут берётся из самого лога, а не из cfg: cfg описывает
# текущее дерево, лог - тот прогон, о котором печатается строка.
ROUTE_ANCHORS = (("native", "Redirecting Direct3DCreate9("),
                 ("dxvk", "Requesting new Vulkan instance"))
PRESETS_ALL = (inst.PRESET_DXVK, inst.PRESET_SAFE, "CompleteRT_Screenshot.ini")


def route_of_log(rows):
    hits = [name for name, anchor in ROUTE_ANCHORS if any(anchor in l for l in rows)]
    return hits[0] if len(hits) == 1 else ("native+dxvk" if hits else "не опознан")


def rtgi_files():
    """Файлы RTGI-техник: имена берутся из inst.COMPUTE_ONLY, чтобы список классов compute жил один."""
    return [x.split("@", 1)[1] for x in inst.COMPUTE_ONLY if "RTGI" in x]


def rtgi_state(rows):
    out = {}
    for name in rtgi_files():
        low = name.lower()
        bad = any("Failed to compile '" in l and low in l.lower() for l in rows)
        ok = any("Successfully compiled '" in l and low in l.lower() for l in rows)
        out[name] = "провалена" if bad else ("скомпилирована" if ok else "нет-строки")
    return out


def rtgi_error_codes(rows):
    """Коды ошибок компиляции именно RTGI-файлов: прогон 23:32 падал на X3013, а не на COMPUTE_ANCHOR,
    поэтому ссылка на compute-класс объяснением служить не может."""
    out = set()
    for l in rows:
        low = l.lower()
        if "error x" in low and any(n.lower() in low for n in rtgi_files()):
            m = re.search(r"error (x\d+)", low)
            if m:
                out.add(m.group(1).upper())
    return sorted(out)


def rtgi_enabled_where():
    res = {}
    for preset in PRESETS_ALL:
        names = {x.lower() for x in enabled_fx_names(preset)}
        res[preset] = [n for n in rtgi_files() if n.lower() in names]
    return res


def active_preset():
    """Имя активного пресета из ReShade.ini (PresetPath), а не константа Safe: прогон 23:32 шёл на
    iMMERSE_DXVK_Full.ini, и пересечение его провалов со Safe выдавало «провалено 0» (находка 100)."""
    for l in (read(os.path.join(GAME, "ReShade.ini")) or "").splitlines():
        s = l.strip()
        if s.startswith("PresetPath") and "=" in s:
            return s.split("=", 1)[1].replace("\\", "/").rsplit("/", 1)[-1].strip()
    return ""


def rtgi_note(rows):
    """Строка статуса RTGI с named-причиной, по какой половине шага 7.1 она судит (находка 100)."""
    st, route, act = rtgi_state(rows), route_of_log(rows), active_preset()
    where = rtgi_enabled_where()
    on = sorted(n for n, s in st.items() if s == "скомпилирована")
    bad = sorted(n for n, s in st.items() if s == "провалена")
    unk = sorted(n for n, s in st.items() if s == "нет-строки")
    codes = rtgi_error_codes(rows)
    out = [f"    RTGI (критерий шага 7.1): маршрут лога {route} | активный пресет {act or 'не прочитан'} "
           f"| скомпилировано {len(on)} {on} | провалено {len(bad)} {bad} | без строк {len(unk)} {unk}"
           + (f" | коды ошибок {codes}" if codes else "")]
    out.append("    RTGI включена в пресетах: "
               + ", ".join(f"{k}: {len(v)}" for k, v in where.items()))
    if route == "dxvk" and bad:
        out.append("    !! RTGI провалена на DXVK-маршруте -> шаг 7.1 по DXVK этой причиной не закрыт")
    elif route == "dxvk" and on and not unk:
        out.append("    RTGI скомпилирована на DXVK-маршруте -> критерий «RTGI_DIFFUSE компилируется» "
                   "покрыта этим прогоном")
    elif route == "native" and bad:
        out.append(f"    RTGI провалена на native: в нативных пресетах её нет "
                   f"(включена только в {inst.PRESET_DXVK}), поэтому критерий переносится на DXVK-прогон "
                   f"(задача 20), а native этим провалом не оправдан и не обвинён")
    elif unk and not on and not bad:
        out.append("    RTGI не компилировалась в этом прогоне ни разу -> критерий этой меркой не судится")
    else:
        out.append("    RTGI: смешанный статус -> шаг 7.1 по RTGI остаётся открыт")
    return out


def reshade_log_pick(game=None):
    """(путь лога, словами-источник): исполнитель пишет не обязательно в `ReShade.log`.

    Первичник 6.8.0 открывает лог по пути ini с заменой расширения (dll_main.cpp:161-163), а если
    файл удерживает другой экземпляр - пробует `ReShade.log1`..`ReShade.log10` (:166-175). Мера берёт
    самый свежий из существующих и печатает всё множество, иначе прогон при открытой игре читался бы
    как «запуска не было» рядом со живым свидетелем (класс находки 91)."""
    root = game or GAME
    cand = []
    for i in range(11):
        p = os.path.join(root, "ReShade.log" + ("" if i == 0 else str(i)))
        if os.path.exists(p):
            cand.append((os.path.getmtime(p), p))
    if not cand:
        return None, "ни `ReShade.log`, ни `ReShade.log1`..`log10` в корне нет"
    _, best = max(cand)
    names = ", ".join(os.path.basename(p) for _, p in sorted(cand, reverse=True))
    return best, ("взят %s из существующих (%s) - при занятом логе ReShade уходит в `.log1`..`.log10` "
                  "(dll_main.cpp:166-175)" % (os.path.basename(best), names))


def reshade_verdict():
    p, lnote = reshade_log_pick()
    text = read(p) if p else None
    if text is None:
        return (["  ReShade.log: НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",
                 f"    кандидаты лога: {lnote} (находка 108b)"]
                + displaced_log_note())
    name = os.path.basename(p)
    rows = text.splitlines()
    out = [f"  {name}: {os.path.getsize(p):,} Б, {len(rows)} строк, mtime "
           f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(p)))}",
           f"    свидетель: {lnote} (находка 108b)"]
    # Свежесть обязательна и здесь: до находки 46 в корне лежал лог моего матричного прогона, и он
    # читался бы как «ReShade жил в этом запуске».
    lay = (os.path.getmtime(os.path.join(GAME, "d3d9.dll"))
           if os.path.exists(os.path.join(GAME, "d3d9.dll")) else 0)
    # repeatable=False: строки ReShade.log начинаются с времени запуска, поэтому побайтовое
    # равенство снимку при свежем mtime - возврат файла (находка 91), а не перезапуск.
    note = freshness_note(p, name, os.path.getmtime(p), lay, subject="шаг 7.1",
                          repeatable=False)
    if note:
        out.append(f"    {note}")
    for l in rows:
        if l.startswith("Running on") or ("ReShade " in l and "version" in l.lower()):
            out.append(f"   banner: {l.strip()[:140]}")
            break
    for key in ("Redirecting Direct3DCreate9", "Initializing", "Created swapchain"):
        hit = [l for l in rows if key in l]
        if hit:
            out.append(f"    {key}: {len(hit)} строк")
    addon = [l for l in rows if any(a in l for a in ADDON_DIRS)]
    out.append(f"    аддоны: {len(addon)} строк")
    for l in addon[:8]:
        out.append(f"      {l.strip()[:150]}")
    skipped = [l for l in rows if "only limited add-on functionality" in l]
    out.append(f"    {'ДА' if skipped else 'нет'} «limited add-on functionality» "
               f"({len(skipped)}) -> {'поднят НЕ _Addon' if skipped else '_Addon подтверждён'}")
    findir = [l for l in rows if "Searching for add-ons" in l]
    for l in findir[:2]:
        out.append(f"      путь поиска: {l.strip()[:150]}")
    comp = [l for l in rows if COMPUTE_ANCHOR in l]
    out.append(f"    compute-ошибок D3D9: {len(comp)}")
    fails = [l for l in rows if "Failed to compile '" in l]
    out.append(f"    «Failed to compile»: {len(fails)}")
    for l in fails[:6]:
        out.append(f"      {l.strip()[:150]}")
    dead = dead_enabled(fails, enabled_fx_names(active_preset() or inst.PRESET_SAFE))
    src = ("по " + (active_preset() or inst.PRESET_SAFE)
           + ("" if active_preset() else " (PresetPath в ini не прочитан, взят Safe)"))
    if dead:
        out.append(f"    !! среди ВКЛЮЧЁННЫХ техник провалено: {len(dead)} {dead} {src} "
                   f"-> шаг 7.1 этой причиной не закрыт")
    else:
        out.append(f"    среди ВКЛЮЧЁННЫХ техник провалено: 0 {src} "
                   f"(всего провалов {len(fails)}, все у выключенных)")
    out += rtgi_note(rows)
    unk = [l for l in rows if "uses unknown technique" in l]
    out.append(f"    неизвестных техник в пресете: {len(unk)}")
    for l in unk[:6]:
        out.append(f"      {l.strip()[:150]}")
    out += device_probe_note(rows)
    # Формат строки в ReShade 6.7.3: "15:24:46:337 [27388] | ERROR | ..."; "[ERROR]" в нём не встречается.
    err = len([l for l in rows if "| ERROR |" in l])
    warn = len([l for l in rows if "| WARN" in l])
    out.append(f"    всего строк ERROR {err}, WARNING {warn}")
    return out


PROBE_PREFIX = "zz_probe"


def dxvk_verdict():
    """Логи dxvk-маршрута. Решают автор и возраст файла, а не само его наличие: в корне лежит
    `GTAIV_d3d9.log` от 2026-05-09 (весенний прогон, находка 5) и логи моего синтетического хоста
    (`zz_probe_*`). Без пометки всё это читается как «DXVK запускался в этом сеансе»."""
    root_dll = os.path.join(GAME, "d3d9.dll")
    lay = os.path.getmtime(root_dll) if os.path.exists(root_dll) else 0
    cands = [rel for rel, _, _ in log_files() if "d3d9" in rel.lower() or "dxvk" in rel.lower()]
    mine = [r for r in cands if os.path.basename(r).startswith(PROBE_PREFIX)]
    cands = [r for r in cands if r not in mine]
    out = []
    if mine:
        sizes = ", ".join(f"{os.path.basename(r)} {os.path.getsize(os.path.join(GAME, r)):,} Б"
                          for r in mine)
        out.append(f"  снято как прогоны самой меры (не запуск игры, {len(mine)}): {sizes}")
    if not cands:
        out.append("  логов DXVK от игры нет -> dxvk-маршрут этой сборкой не запускался")
        return out
    for rel in cands:
        p = os.path.join(GAME, rel)
        mt = os.path.getmtime(p)
        text = read(p) or ""
        hits = {k: text.count(k) for k in ("DXVK", "vulkan", "VK_LAYER_reshade", "Failed to open dynamic library")}
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt))
        if lay and mt < lay:
            who = (f"НЕ ЭТОТ ЗАПУСК: старше раскладки на {(lay - mt) / 86400:.0f} сут"
                   f" (d3d9.dll от {time.strftime('%Y-%m-%d %H:%M', time.localtime(lay))})")
        else:
            who = "свежее раскладки -> принадлежит этому окну"
        out.append(f"  {rel}: {os.path.getsize(p):,} Б, mtime {stamp} -> {who}")
        out.append(f"      счётчики: {hits}")
        for l in text.splitlines():
            if "VK_LAYER" in l or ("layer" in l.lower() and "ReShade" in l):
                out.append(f"      {l.strip()[:150]}")
    return out


def preset_drift():
    out = ["  пресеты (после запуска ReShade перезаписывает активный):"]
    for name in (inst.PRESET_DXVK, inst.PRESET_SAFE, "CompleteRT_Screenshot.ini"):
        p = os.path.join(GAME, "reshade-shaders", "Presets", name)
        if not os.path.exists(p):
            out.append(f"    {name}: НЕТ ФАЙЛА")
            continue
        ids = pc.ids(read(p), "Techniques")
        back = [i for i in ids if any(d in i for d in inst.COMPUTE_ONLY)]
        # В Full compute-техники включены намеренно (маршрут DXVK их и держит), в Safe — это дефект.
        note = f" <- В Safe быть не должно: {', '.join(back)}" if back and name == inst.PRESET_SAFE else ""
        out.append(f"    {name}: включено {len(ids)}, compute-рискованных {len(back)}{note}, mtime "
                   f"{time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(p)))}")
    return out


def saves_verdict():
    """Дрейф слотов после живого сохранения. Отдельного профиля (1) нет (находка 16): сравнивается
    общий LOCALAPPDATA-профиль с его снапшотом ДО и со страховкой profile_bak_2026-12-01."""
    snap = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                        "2026-12-01_session", "gta4_saves_before.json")
    if not os.path.exists(snap):
        print(f"  снапшота сейвов нет: {snap}")
        return
    import gta4_saves as sv
    data = sv.slots()
    with open(snap, encoding="utf-8") as f:
        old = json.load(f).get("LOCALAPPDATA", {})
    cur = data.get("LOCALAPPDATA", {})
    changed = [k for k in old if k in cur and cur[k][2] != old[k][2]]
    new = [k for k in cur if k not in old]
    print(f"  живой профиль (LOCALAPPDATA): слотов {len(cur)}, изменено {len(changed)}, новых {len(new)}")
    for k in changed + new:
        print(f"    после запуска: {k} ({cur[k][0]:,} Б, "
              f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(cur[k][1]))})")
    sv.cmp_backup(data)


_STAGE = {}


def stage():
    """Словарь снимка --stage (читается один раз за прогон); None, если снимок не делался."""
    if "data" not in _STAGE:
        _STAGE["data"] = None
        if os.path.exists(STAGE):
            with open(STAGE, encoding="utf-8") as f:
                _STAGE["data"] = json.load(f)
    return _STAGE["data"]


def _tstamp(s):
    try:
        return time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


def freshness_note(p, rel, mt, lay, ref=None, base=None, subject="гейт шага 1",
                   repeatable=True):
    """Пустая строка = прогон новый; иначе причина словами. mtime обновляет возврат страховки
    (находка 29), поэтому решают сравнения содержимого, а не время файла. subject - какое именно
    место сборки остаётся непокрытым: у `asilog.txt` это шаг 1, у `ReShade.log` - шаг 7.1.
    repeatable=False для лога, где каждая строка начинается с времени запуска: там
    побайтовое равенство снимку при свежем mtime - возврат файла, а не перезапуск (находка 91)."""
    if mt and lay and mt < lay:
        return (f"лог СТАРЕЕ раскладки (d3d9.dll от "
                f"{time.strftime('%H:%M:%S', time.localtime(lay))}) -> {subject} НЕ покрыт")
    cur = md5_safe(p)
    if cur.startswith("УДЕРЖИВАЕТСЯ"):
        # Хэш недоступен, потому что файл пишет живой процесс: сравнивать нечего, и это прогон, а не
        # возврат страховки.
        return ""
    ref = ref or os.path.join(SES, "asilog_reference_1242.txt")
    if os.path.exists(ref) and cur == inst.md5(ref):
        return ("содержимое побайтово = страховка 12:42 -> это НЕ новый прогон (её вернула "
                f"мера), {subject} не покрыт")
    data = base if base is not None else stage()
    entry = ((data or {}).get("logs", {}) or {}).get(rel) or {}
    if entry.get("md5") and cur == entry["md5"]:
        taken = _tstamp((data or {}).get("taken"))
        if taken is None:
            return (f"содержимое побайтово = снимок --stage от {entry.get('mtime', '?')} -> лог не "
                    "менялся с тех пор; у снимка нет метки `taken`, сильнее мерить нельзя")
        ts = time.strftime("%H:%M:%S", time.localtime(taken))
        lay_s = (time.strftime("%H:%M:%S", time.localtime(lay)) if lay else "?")
        if mt and mt > taken:
            if not repeatable:
                # Находка 91: в этом классе строк есть wall-clock время запуска, поэтому идентичное
                # содержимое не мог дать новый запуск - файл вернули и коснулись mtime.
                return (f"содержимое побайтово = снимок --stage от {ts} при mtime свежее -> "
                        f"в этом логе каждая строка со временем запуска, значит файл возвращён, "
                        f"а не дописан прогоном; {subject} не покрыт")
            # Находка 56: скриптовые логи байтово равны себе от запуска к запуску, поэтому идентичное
            # содержимое, записанное ПОСЛЕ снимка, - подтверждение прогона, а не опровержение.
            return ""
        if not lay or taken > lay:
            # Находка 67: снимок ДО переснят уже в ходе прогона, и прежняя версия на этом пару печатала
            # «прогона не было» рядом с живым баннером лога.
            return (f"содержимое побайтово = снимок --stage от {ts}, но снимок снят НЕ раньше раскладки "
                    f"({lay_s}) -> он переснят в ходе прогона и НЕ отрицает его; решают время записи "
                    f"против раскладки и содержание лога")
        return (f"содержимое побайтово = снимок --stage от {ts} (снят ДО раскладки {lay_s}) и с тех пор "
                f"лог не переписывался -> нового прогона после снимка не было, {subject} не покрыт")
    return ""


def displaced_log_note(limit=3):
    """Находка 92: отсутствие файла в (2) не значит «запуска не было»: зонд перекладывает
    носитель в каталог сеанса. Печать говорит, где лежит свидетель, и не трогает гейт - его
    решает корень, потому что именно в него пишет игра.

    Возвращает строки печати; пустой список, если переложенных логов нет (каталог сеанса
    может быть недоступен - тогда мера молчит, а не падает)."""
    try:
        names = sorted((n for n in os.listdir(SES)
                        if n.startswith(("reshade_log_moved_", "gta4_live_"))
                        and n.endswith(".log") and "reshade" in n.lower()),
                       key=lambda n: os.path.getmtime(os.path.join(SES, n)), reverse=True)
    except OSError:
        return []
    rows = []
    for n in names[:limit]:
        p = os.path.join(SES, n)
        mt = time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(p)))
        rows.append("    носитель переложен мерой: " + n + " (" + format(os.path.getsize(p), ",")
                    + " Б, mtime " + mt + ") -> запуск был, файла в (2) нет")
    return rows


def input_keys_note(itext):
    """Клавиши живого прогона по эталону меры переназначения (находка 64), без второй копии правила."""
    sec = (itext or "").split(rb.SECTION, 1)
    body = sec[1].split("[", 1)[0] if len(sec) > 1 else ""
    in_sec = {}
    for ln in body.splitlines():
        if "=" in ln and not ln.strip().startswith(";"):
            key, val = ln.split("=", 1)
            in_sec[key.strip()] = val.strip()
    out = []
    for key, binding, human, what in rb.WANTED:
        exp, cur = rb.value_of(binding), in_sec.get(key, "")
        if cur == exp:
            flag = f"ok - {human}"
        elif not cur:
            flag = (f"НЕТ КЛЮЧА -> работает штатная {rb.DEFAULTS[key]}"
                    if key in rb.DEFAULTS else f"НЕТ КЛЮЧА -> {what} нечем вызвать")
        else:
            flag = f"ОТЛИЧАЕТСЯ от {exp} -> жди {human}, а не клавишу {cur}"
        out.append(f"{key}={cur or '(нет ключа)'} -> {flag}")
    return out


CHECKLIST = (
    "0) python gta4_route.py --check           -> native, корневой d3d9.dll = ReShade FULL, GraphicsAPI = 0",
    "1) запустить F:\\Games\\GTA4\\GTA4_NATIVE.bat (или ярлык с рабочей папкой = каталог игры):\n"
    "   ASI-загрузчик ищет .asi и пишет asilog.txt ОТНОСИТЕЛЬНО cwd процесса (находка 33), поэтому\n"
    "   прямой запуск GTAIV.exe из чужого каталога дал бы 0 загруженных плагинов при живом хуке dsound\n"
    "   Запускать У МОНИТОРА, не по RDP: в сеансе удалённого стола видеоадаптеров 0, и Direct3D не\n"
    "   создаёт устройство ещё до меню (находка 74 - живой отказ игры, а не вывод из лога). По RDP\n"
    "   после прогона читать можно (логи, screenShots), но само подключение забирает вывод себе, и\n"
    "   картинка на мониторе гаснет - та же форма, что «after alt+tab картинка на секунду»",
    "2) диалог обновлений FusionFix/dinput8 не должен появиться: с находки 157 CheckForUpdates = 0 в\n"
    "   обеих копиях cfg (plugins\\ и _Wrappers\\FusionFix-proxy\\), и --post читает ключ с диска.\n"
    "   Если всё же появится - ответить «Don't update this time»: установка свежих модулей меняет\n"
    "   носители, и --post не сможет отличить подмену от своего прогона",
    "3) в главном меню нажать Ctrl+F10           -> оверлей ReShade открылся (это закрывает шаг 7.1):\n"
    "   штатно в v6.8.0 оверлей на Home (`gta4_reshade_keys.py`, якорь по первичнику: `_overlay_key_data[0] = 0x24`),\n"
    "   но находка 64 переназначила клавиши в ReShade.ini, потому что штатной клавиши «выключить эффекты»\n"
    "   нет (`runtime.hpp:272` = `_effects_key_data[4] = {}`) и чёрный экран эффектов было нечем отделить\n"
    "   от чёрного экрана игры. Теперь: Ctrl+F10 оверлей, Ctrl+F11 эффекты, Ctrl+F12 скриншот,\n"
    "   Ctrl+F9 reload, Ctrl+F7 - вернуть боевой пресет, Ctrl+F8 - скриншотный CompleteRT (находка 107).\n"
    "   Стартует пресет из StartupPresetPath; лог пишется, потому что запись включена по умолчанию:\n"
    "   dll_main.cpp:158 читает [INSTALL] Logging, которого в ini нет, а путь лога = путь ini с\n"
    "   расширением .log; [GENERAL] Logging первичник 6.8.0 не читает вовсе (находка 108).",
    "3b) если экран чёрный - Ctrl+F12 (снимок ДО), затем Ctrl+F11 и снова Ctrl+F12 (снимок ПОСЛЕ):\n"
    "   картинка появилась = чёрный принадлежит эффектам (находка 63 сняла такую технику: 12 -> 11),\n"
    "   осталось чёрным = причина не в них. Файлы лягут в screenShots, и --post посчитает по ним\n"
    "   mean/dark_pct/uniq4096 - то есть вердикт станет числом (находка 71).\n"
    "   До нажатий выждать: первый прогон компилирует шейдеры 1 мин 43 с (23:32:26 -> 23:34:09),\n"
    "   и всё это время экран тёмный - это не чёрный экран находки 61",
    "4) в оверлее переключить пресет iMMERSE_D3D9_Safe -> среди ВКЛЮЧЕННЫХ техник нет проваленных\n"
    "   компиляций. Находка 73: мерка «ошибок компиляции ноль» решала по числу техник и пропустила\n"
    "   LUT-менеджер (пустая LUTs\\ -> деление на ноль -> error X4579 на sm_3_0, 23:33:52). Снята и она:\n"
    "   11 -> 10 техник, поэтому список провалов из лога теперь сверяется со списком включённых",
    "5) загрузить сейв SGTA412                   -> шаг 7.3: запись в общий профиль",
    "6) три точки FPS (шаг 7.2): плотная улица Манхэттена / парк / метро. Счётчик ReShade виден без\n"
    "   оверлея, потому что генератор кладёт `[OVERLAY] ShowFPS=1` (по умолчанию 2 = только с открытым\n"
    "   оверлеем, а клавиши переключения FPS в 6.8.0 нет); своим счётчиком тоже можно. Число снимается\n"
    "   глазами с монитора: файл снимка пишется до отрисовки интерфейса (первичник 6.8.0, on_present),\n"
    "   а снимок с интерфейсом требует SaveOverlayShot=1 - в боевом ini там 0, так что три снимка\n"
    "   закрывают картинку шага 7.1, а не числа",
    "6b) в парке посмотреть на куст с трёх шагов    -> листья отдельные, с просветами (находка 75):\n"
    "   в cfg прогона стояло TreeAlpha = 7 при домене 0=PC / 1=PC+ / 2=Console (домен читается из\n"
    "   update\\common\\data\\frontend_menus.xml, MENU_DISPLAY_TREE_LIGHTING). Вне домена switch не находит\n"
    "   case и оставляет alphamul = 4.0f (shaders.ixx@cad0970:495-502) = консольная альфа, листва\n"
    "   пробивается насплошь. Поставлен 0; проверка `gta4_ffcfg_set.py --check` после запуска скажет,\n"
    "   пережил ли правку старт (cfg писался на старте прогона: mtime 23:32:08 = секунда asilog.txt)",
    "7) выйти из игры, затем: python gta4_acceptance.py --post",
    "8) числа FPS вписать в 2026-12-01_session\\gta4_fps_run.txt и: python gta4_acceptance.py --fps",
)


def carriers_snapshot():
    """md5 носителей на пути загрузки и файлов очереди MODUPDATER.

    Нужен потому, что в `GTAIV.EFLC.FusionFix.asi` найдена строка MODUPDATER (замер: `Connecting to
    GitHub: {}`, `Do you want to download these updates?`, `>Don't update this time`), а у `dinput8.dll`
    mtime = 12:41 - минута живого замера `asilog.txt`. Значит канал обновления в этом дереве работает,
    и приёмка обязана видеть, не подменил ли живой прогон носители, пока игра была запущена.
    """
    rel = ("d3d9.dll", "dsound.dll", "dinput8.dll", "GTAIV.exe",
           ("plugins", "GTAIV.EFLC.FusionFix.asi"), ("plugins", "GTAIV.EFLC.FusionFix.ini"),
           "d3d9.dll.deleteonnextlaunch", "dinput8.dll.deleteonnextlaunch",
           ("plugins", "GTAIV.EFLC.FusionFix.asi.deleteonnextlaunch"))
    out = {}
    for key in rel:
        r = key if isinstance(key, str) else key[1]
        p = os.path.join(GAME, *key) if isinstance(key, tuple) else os.path.join(GAME, key)
        out[r] = {"Б": os.path.getsize(p), "md5": inst.md5(p)} if os.path.exists(p) else {"Б": None, "md5": "НЕТ"}
    return out


def update_switch_state():
    """CheckForUpdates в обеих копиях cfg (находка 157): читается с диска, а не из памяти о правке."""
    rel = FF_CFGS
    out = {}
    for parts in rel:
        p = os.path.join(GAME, *parts)
        if not os.path.exists(p):
            out["\\".join(parts)] = "файла нет"
            continue
        with open(p, "rb") as fh:
            found = re.findall(rb"(?m)^CheckForUpdates\s*=\s*(-?\d+)", fh.read())
        out["\\".join(parts)] = (found[0].decode("ascii") if len(found) == 1
                                 else ("двойной ключ" if found else "ключа нет"))
    return out


def carrier_drift():
    """Сверка носителей с снимком --stage: подмена файла во время живого прогона = находка, а не деталь."""
    base = stage() or {}
    snap = base.get("binaries") or {}
    now = carriers_snapshot()
    if not snap:
        return ["  снимок --stage без поля `binaries` -> сравнить не с чем (переснять --stage)"]
    lines, changed = [], []
    for name, cur in now.items():
        old = snap.get(name, {"md5": "НЕТ"})
        if old["md5"] != cur["md5"]:
            changed.append(f"{name}: было {old['md5'][:12]} -> стало {cur['md5'][:12]}")
    queue = [n for n, v in now.items() if n.endswith(".deleteonnextlaunch") and v["md5"] != "НЕТ"]
    lines.append(f"  носителей сверено: {len(now)}, расхождений с --stage: {len(changed)}")
    lines += [f"  ИЗМЕНЁН: {c}" for c in changed]
    if queue:
        lines.append(f"  очередь MODUPDATER ещё в дереве ({len(queue)} файла): {', '.join(queue)} - "
                     "это leftovers от 2026-05-17; по строкам плагина при следующем запуске удаляются САМИ "
                     "файлы-маркеры, а не те же имена без суффикса")
    else:
        lines.append("  файлов очереди MODUPDATER в дереве нет (живой прогон их съел - ожидаемо)")
    sw = update_switch_state()
    off = all(v == "0" for v in sw.values())
    lines.append("  выключатель апдейтера: %s -> %s" % (
        ", ".join("%s = %s" % (k, v) for k, v in sw.items()),
        "диалог обновления не должен появляться (находка 157); если появится - отвечать "
        "«Don't update this time»" if off else
        "АПДЕЙТЕР ВКЛЮЧЁН - живые носители могут подмениться прямо во время прогона"))
    if off and queue:
        lines.append("     с выключенной проверкой очередь может не удалиться сама: %d файла мусора, "
                     "на приёмку не влияют" % len(queue))
    return lines


def stage_baseline():
    """Только читает (2) и пишет один JSON в каталог сеанса. Нужен потому, что ложный «ЖИВ» уже
    получали дважды: по mtime (его обновляет возврат страховки) и по строке лога."""
    import gta4_route  # identify_root_carrier и пути того же переключателя, а не вторая копия меры
    print("--- префлайт маршрута ---")
    root = os.path.join(GAME, "d3d9.dll")
    carrier = gta4_route.identify_root_carrier(root) if os.path.exists(root) else "НЕТ ФАЙЛА"
    size = f"{os.path.getsize(root):,} Б" if os.path.exists(root) else "-"
    print(f"корневой d3d9.dll: {size} -> {carrier}")
    for fn in ("vulkan.dll", "d3d9.cfg", "dxvk.conf"):
        p = os.path.join(GAME, fn)
        print(f"  {fn} в корне: {'ЕСТЬ' if os.path.exists(p) else 'НЕТ (так и должно быть на native)'}")
    cfg = os.path.join(GAME, "plugins", "GTAIV.EFLC.FusionFix.cfg")
    api = [l.strip() for l in (read(cfg) or "").splitlines() if l.strip().startswith("GraphicsAPI")]
    print(f"  FusionFix.cfg: md5={inst.md5(cfg)[:12] if os.path.exists(cfg) else '-'} {api}")
    print("--- рабочий каталог запуска ---")
    for fn in ("GTA4_NATIVE.bat", "GTA4_DXVK.bat"):
        p = os.path.join(GAME, fn)
        body = read(p) or ""
        which = "native" if "NATIVE" in fn else "dxvk"
        need = ('cd /d "%~dp0"', "--route " + which, "ROUTE SWITCH FAILED")
        miss = [k for k in need if k not in body]
        state = ("cd /d + переключатель " + which + " + остановка при его отказе"
                 if not miss else
                 ("файла нет" if not body else "НЕ НАЙДЕНО: " + " | ".join(miss)))
        print(f"  {fn}: {state}")
    import gta4_dxvk_preflight as dp
    print("  Кнопка DXVK найдёт носители, слой и настройки: %s (подробности: gta4_dxvk_preflight.py)"
          % dp.summary())
    print("  ASI-загрузчик ищет `.asi` и пишет `asilog.txt` ОТНОСИТЕЛЬНО cwd процесса: в прогоне с чужим "
          "каталогом хук dsound есть (12 строк), а `Loading ASI` = 0 (находка 33). Отсюда требование к "
          "живому прогону: запуск только из каталога игры - `GTA4_NATIVE.bat` или ярлык с рабочей папкой = "
          "каталог игры. Пути ReShade от cwd не зависят (находка 31), зависимость принадлежит загрузчику.")
    print("  Кнопка обязана сама переключать маршрут (находка 47): пока в корне лежит "
          "native-носитель, обе кнопки запускают один и тот же путь. Переключатель больше "
          "не перезаписывает кнопку (находка 54): cmd.exe читает .bat по ходу выполнения, "
          "поэтому починка вынесена в отдельный `gta4_route.py --fix-bats`.")
    print("--- пресеты (побайтовый контроль формы) ---")
    presets = {}
    for name in (inst.PRESET_DXVK, inst.PRESET_SAFE, "CompleteRT_Screenshot.ini"):
        p = os.path.join(GAME, "reshade-shaders", "Presets", name)
        if not os.path.exists(p):
            print(f"  {name}: НЕТ ФАЙЛА")
            continue
        on = pc.ids(read(p), "Techniques")
        presets[name] = {"md5": inst.md5(p), "size": os.path.getsize(p), "on": len(on)}
        print(f"  {name}: {os.path.getsize(p):,} Б md5={inst.md5(p)[:12]} включено техник {len(on)}")
    print("--- ReShade.ini: что решит первый кадр живого прогона ---")
    ini = os.path.join(GAME, "ReShade.ini")
    # Находка 108: список решают первичник и приёмка, а не память о старом ini. [GENERAL] Logging,
    # LogPath, PresetSearchPaths, ScreenshotPath в 6.8.0 не читает никто (обход source/), поэтому их
    # пустые строки были бы ложной красной причиной; запись лога решает [INSTALL] Logging (dll_main.cpp:158).
    keys = ("EffectSearchPaths", "TextureSearchPaths", "PresetPath", "StartupPresetPath", "AddonPath",
            "SkipLoadingDisabledEffects", "ShowFPS", "SavePath", "FileFormat", "PresetShortcutKeys",
            "PresetShortcutPaths", "PerformanceMode")
    itext = read(ini) or ""
    inival = {}
    for k in keys:
        m = re.search(rf"^{k}=(.*)$", itext, re.M)
        inival[k] = m.group(1).strip() if m else ""
        got = inival[k]
        if k == "StartupPresetPath":
            flag = "ok" if got.endswith(inst.PRESET_SAFE) else f"ожидался {inst.PRESET_SAFE}"
        elif k == "ShowFPS":
            # runtime.hpp:424 даёт 2, runtime_gui.cpp:813 показывает счётчик только при оверлее
            flag = ("ok - FPS виден без оверлея" if got == "1"
                    else "2/пусто = FPS скрыт, пока оверлей закрыт (шаг 7.2 нечем мерить)")
        elif k == "SavePath":
            flag = ("ok - пиксельная мера ищет там же" if got
                    else "ПУСТО: ReShade возьмёт свой default, а gta4_shot_pixels.py читает ini (находка 108)")
        elif k == "FileFormat":
            flag = ("ok - 1 = png" if got == "1"
                    else f"{got or 'ключа нет'} != 1: пиксельная мера читает только png (находка 97)")
        elif k in ("PresetShortcutKeys", "PresetShortcutPaths"):
            flag = ("ok" if got else "ПУСТО: Ctrl+F7/Ctrl+F8 ничего не переключают (находка 107)")
        elif k == "PerformanceMode":
            flag = got or "ключа нет -> штатно 0"
        else:
            flag = "ok" if got else "ПУСТО"
        print(f"  {k}={got or '(нет ключа)'} -> {flag}")
    print(f"  ReShade.ini: {os.path.getsize(ini):,} Б md5={inst.md5(ini)[:12]}"
          if os.path.exists(ini) else "  ReShade.ini: НЕТ ФАЙЛА")
    print("  относительные пути из этого ini проверены прогоном зонда с чужим рабочим каталогом "
          "(находка 31): ReShade разворачивает их от каталога конфига, лог и техники пришли из (2)")
    print("--- [INPUT]: клавиши, которыми мерится живой прогон (находка 64) ---")
    for line in input_keys_note(itext):
        print("  " + line)
    binies = carriers_snapshot()
    print("--- носители на пути загрузки: md5 ДО прогона ---")
    for name, v in binies.items():
        mark = "НЕТ" if v["md5"] == "НЕТ" else f"{v['Б']:,} Б md5={v['md5'][:12]}"
        print(f"  {name}: {mark}")
    print("  `dinput8.dll` в этом дереве обновлялся 2026-12-01 12:41 (минута живого замера `asilog.txt`), "
          "то есть MODUPDATER работает и имеет право подменить носитель во время приёмоточного запуска. "
          "Список `*.deleteonnextlaunch` (3 файла от 2026-05-17 10:24) тоже здесь: это очередь на удаление, "
          "а не активные хуки.")
    logs = {}
    print("--- логи: снимок ДО (мерит свежесть прогона по содержимому) ---")
    lp, lnote = reshade_log_pick()
    print("  свидетель шага 7.1: " + (os.path.basename(lp) if lp else "нет ни одного") + " | " + lnote)
    for rel in ("asilog.txt", os.path.join("plugins", "asilog.txt"), "ReShade.log",
                "ReShadePCL.log", "GTAIV_d3d9.log") + PROCESS_FILES:
        p = os.path.join(GAME, rel)
        if not os.path.exists(p):
            logs[rel] = {"md5": "", "size": 0, "mtime": ""}
            print(f"  {rel}: НЕТ ФАЙЛА -> после живого прогона обязан появиться")
            continue
        logs[rel] = {"md5": md5_safe(p), "size": os.path.getsize(p),
                     "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))}
        got = logs[rel]["md5"]
        print(f"  {rel}: {logs[rel]['size']:,} Б "
              + (f"md5={got[:12]}" if not got.startswith("УДЕРЖИВАЕТСЯ") else got)
              + f" от {logs[rel]['mtime']}")
    print("--- скриншоты ReShade: снимок ДО (пиксели решают шаг 7.1, находка 71) ---")
    shot_dir, shot_src = spx.shot_dir()
    shots = sorted(f for f in os.listdir(shot_dir) if f.lower().endswith(".png")) if os.path.isdir(shot_dir) else []
    print("  каталог снимков: " + shot_src)
    if not os.path.isdir(shot_dir):
        print(f"  {os.path.relpath(shot_dir, GAME)}: НЕТ КАТАЛОГА -> первый Ctrl+F12 создаст его сам")
    print(f"  снимков ДО: {len(shots)} -> после прогона мерка судит только по новым именам")
    print("\n--- чек-лист прогона ---")
    for line in CHECKLIST:
        print(f"  {line}")
    print(f"\n  откат сейвов: F:\\Games\\Grand Theft Auto IV\\profile_bak_2026-12-01 (страховка, 13/13 md5)")
    os.makedirs(SES, exist_ok=True)
    prev = stage()
    if prev and prev.get("taken"):
        # Снимок ДО - свидетель прогона, а не состояние каталога: перед перезаписью предыдущий
        # уходит в архив, иначе повторный --stage стирает базу сравнения --post (находка 1).
        stamp = prev["taken"].replace(" ", "_").replace(":", "")
        arch = os.path.join(SES, "gta4_stage_baseline.%s.json" % stamp)
        shutil.copyfile(STAGE, arch)
        print(f"  предыдущий снимок ДО ({prev['taken']}) -> архив {os.path.basename(arch)}")
    with open(STAGE, "w", encoding="utf-8") as f:
        json.dump({"taken": time.strftime("%Y-%m-%d %H:%M:%S"), "carrier": carrier,
                   "graphicsapi": api, "presets": presets, "reshade_ini": inival,
                   "binaries": binies, "logs": logs, "shots": shots,
                   "tree_alpha": tree_alpha_state()[0]}, f,
                  ensure_ascii=False, indent=1)
    print(f"  снимок: {os.path.relpath(STAGE, HERE)}")
    return 0


def parse_fps(text):
    """{точка: (имя_строки, число|None, причина)}. Причина пишется словами: «нет строки»,
    «нет разделителя», «пусто - не замерено», «значение не число» - иначе незаполненный шаблон
    и настоящая опечатка дают один ответ (находка 106)."""
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] in "#;":
            continue
        sep = "=" if "=" in s else (":" if ":" in s else "")
        if not sep:
            rows.append((s, None, "нет разделителя «=» или «:»"))
            continue
        name, _, val = s.partition(sep)
        num = None
        try:
            num = float(val.strip().replace(",", ".").split()[0])
        except (ValueError, IndexError):
            pass
        if num is None and not val.strip():
            rows.append((name.strip(), None, "пусто - не замерено"))
            continue
        rows.append((name.strip(), num, "" if num is not None else f"значение не число: {val.strip()}"))
    out = {}
    for label, subs in FPS_POINTS:
        hits = [r for r in rows if any(x in r[0].lower() for x in subs)]
        out[label] = hits[0] if hits else None
    return out


def fps_verdict():
    if not os.path.exists(FPS_FILE):
        print(f"файла замеров нет: {os.path.relpath(FPS_FILE, HERE)}")
        print("формат - по строке на точку, число = кадров в секунду:")
        for label, _ in FPS_POINTS:
            print(f"  {label} = ")
        return 1
    got = parse_fps(read(FPS_FILE) or "")
    n = 0
    for label, hit in got.items():
        if hit is None:
            print(f"  {label}: НЕТ СТРОКИ в файле (точка не замерена)")
        elif hit[1] is None:
            if hit[2].startswith("пусто"):
                print(f"  {label}: не замерено - значение после разделителя пустое (строка «{hit[0]}»)")
            else:
                print(f"  {label}: ПРОБЛЕМА - {hit[2]} (строка «{hit[0]}»)")
        else:
            n += 1
            v = hit[1]
            band = FPS_BAND.get(label)
            note = (f"; оценка плана {band[0]}-{band[1]} - вне полосы, это отчёт, а не норматив"
                    if band and not band[0] <= v <= band[1] else "")
            print(f"  {label}: {v:g} кадров в секунду (строка «{hit[0]}»){note}")
    print(f"\nИТОГ: точек {n}/3. По решению «FPS вторичен» числа идут в отчёт и ничего "
          f"не выключают; для свода - python gta4_plan_audit.py (строка шага 7.2).")
    return 0 if n == 3 else 1


def fps_selftest():
    good = "плотная улица Манхэттена = 31\nпарк: 44\nметро = 27\n"
    bad = "плотная улица Манхэттена = счётчик не успел\nпарк 44\n"
    g, b = parse_fps(good), parse_fps(bad)
    okg = all(x and x[1] is not None for x in g.values())
    okb = (b["плотная улица Манхэттена"][1] is None
           and "не число" in b["плотная улица Манхэттена"][2]
           and b["парк"][1] is None and "разделител" in b["парк"][2]
           and b["метро"] is None)
    carriers = []
    for nm in ("gta4_fps_run.template.txt", "gta4_fps_run.txt"):
        pth = os.path.join(SES, nm)
        if not os.path.exists(pth):
            carriers.append((nm, False, "файла нет"))
            continue
        cs = parse_fps(read(pth) or "")
        rs = [v[2] for v in cs.values() if v]
        okc_row = len(rs) == 3 and all(r == "" or r.startswith("пусто") for r in rs)
        carriers.append((nm, okc_row, "формат носителя соблюдён" if okc_row else str(rs)))
    okc = all(x[1] for x in carriers)
    for nm, good, why in carriers:
        print(f"  {'ок' if good else 'ПРОВАЛ'}  носитель {nm}: {why}")
    print(f"самопроверка меры FPS: полные три точки распознаны = {okg}; "
          f"текст вместо числа / строка без разделителя / отсутствующая точка различены = {okb}; "
          f"реальные носители разобраны = {okc}")
    return 0 if okg and okb and okc else 1


def device_selftest():
    """Четыре формы проб обязаны различаться: иначе «WARNING» в логе остаётся unanswered, и отказ
    формата неотличим от отказа запуска (находка 61)."""
    cd_ok = "1 | INFO  | Redirecting IDirect3D9::CreateDevice(this = 0513FF20, BehaviorFlags = 0x14)"
    cd_ok2 = "2 | INFO  | Redirecting IDirect3D9::CreateDevice(this = 0513FF20, BehaviorFlags = 0x44)"
    bad = "3 | WARN  | IDirect3D9::CreateDevice failed with error code D3DERR_INVALIDCALL."
    comp = "4 | INFO  | Successfully compiled 'a.fx'"
    rst = "5 | INFO  | Redirecting IDirect3DDevice9::Reset(this = 05126F10)"
    cases = [
        ("перебор форматов", [cd_ok, bad, cd_ok2, comp], "штатный перебор"),
        ("отказ последней пробы", [cd_ok, bad], "ОТКАЗ"),
        ("все пробы приняты", [cd_ok2, comp], "все пробы приняты"),
        ("перехвата нет", [rst, "IDirect3DDevice9::Reset failed with error code X"], "строк перехвата НЕТ"),
    ]
    bad_n = 0
    for name, rows, want in cases:
        got = " / ".join(device_probe_note(rows))
        ok = want in got
        bad_n += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: ожидалось «{want}», в выводе "
              f"{'ЕСТЬ' if ok else 'НЕТ'}")
    print(f"самопроверка проб устройства: {'ПРОЙДЕНА' if not bad_n else f'ПРОВАЛЕНА, расхождений {bad_n}'}")
    return 0 if not bad_n else 1


TREE_ALPHAMUL = {0: 0.625, 1: 1.0, 2: 4.0}
TREE_FALLBACK = 4.0


# Находка 99: пути выводятся из GAME в момент вызова. Константа, вычисленная при импорте, осталась
# бы боевым деревом, когда репетиция меняет GAME, - тот же класс замерзшего значения, что 97c.
def ff_cfg_path():
    return os.path.join(GAME, "plugins", "GTAIV.EFLC.FusionFix.cfg")


FF_CFGS = (("plugins", "GTAIV.EFLC.FusionFix.cfg"),
           ("_Wrappers", "FusionFix-proxy", "GTAIV.EFLC.FusionFix.cfg"))


def ff_menus_path():
    return os.path.join(GAME, "update", "common", "data", "frontend_menus.xml")


def tree_alpha_domain():
    """Домен пункта Tree Alpha берётся из установленного frontend_menus.xml, а не из памяти о нём."""
    text = read(ff_menus_path())
    if text is None:
        return None
    m = re.search(r'<menupc enum="MENU_DISPLAY_TREE_LIGHTING">(.*?)</menupc>', text, re.S)
    if not m:
        return None
    pairs = re.findall(r'text="([^"]+)"[^>]*value="(-?\d+)"', m.group(1))
    return {int(v): t for t, v in pairs}


def tree_alpha_state(cfg_text=None):
    """(cfg-значение, эффективная alphamul, домен). Ключа нет -> дефолт 0."""
    domain = tree_alpha_domain()
    text = cfg_text if cfg_text is not None else read(ff_cfg_path())
    if text is None:
        return None, None, domain
    m = re.search(r"^TreeAlpha\s*=\s*(-?\d+)", text, re.M)
    if not m:
        return None, TREE_ALPHAMUL[0], domain
    raw = int(m.group(1))
    return raw, TREE_ALPHAMUL.get(raw, TREE_FALLBACK), domain


def tree_alpha_carriers():
    """TreeAlpha по всем носителям cfg (находка 190): раньше сверялся только plugins, а второй
    носитель существует на диске и может нести прежнее значение. Значение читается с диска,
    отсутствие файла отличается от отсутствия ключа."""
    out = {}
    for parts in FF_CFGS:
        p = os.path.join(GAME, *parts)
        if not os.path.exists(p):
            out["\\".join(parts)] = "файла нет"
            continue
        with open(p, "rb") as fh:
            found = re.findall(rb"(?m)^TreeAlpha\s*=\s*(-?\d+)", fh.read())
        out["\\".join(parts)] = (found[0].decode("ascii") if len(found) == 1
                                 else ("двойной ключ" if found else "ключа нет (default 0)"))
    return out


def tree_alpha_verdict():
    """Находка 74: значение TreeAlpha никто не пересекал с его же законным доменом.

    В cfg прогона 23:32 стояло TreeAlpha = 7 при домене 0..2. Switch в shaders.ixx (cad0970,
    строки 495-502) не находит case и оставляет static alphamul = 4.0f, то есть консольную альфу:
    листья пробиваются насплошь, кусты выглядят плоскими карточками. В соседней установке того же
    asi (md5 совпадает) стоит 0 = PC = 0.625.
    """
    raw, eff, domain = tree_alpha_state()
    if domain is None:
        return ["  TreeAlpha: домен не прочитан из frontend_menus.xml -> мера ничего не решает (КРАСНО)"]
    labels = ", ".join("%d=%s" % (k, domain[k]) for k in sorted(domain))
    if raw is None:
        lines = ["  TreeAlpha: ключа в cfg нет -> игра берёт default 0 (%s) -> alphamul = %.3f"
                 % (domain.get(0, "?"), eff)]
    elif raw in domain:
        lines = ["  TreeAlpha: %d (%s) -> alphamul = %.3f -> в пределах домена (%s)"
                 % (raw, domain[raw], eff, labels)]
    else:
        lines = ["  TreeAlpha: %d -> alphamul = %.3f -> ЗНАЧЕНИЕ ВНЕ ДОМЕНА (%s)" % (raw, eff, labels),
                 "     switch (shaders.ixx@cad0970:500-502) не находит case, остаётся инициализация "
                 "alphamul = 4.0f (строка 495) = консольная альфа;",
                 "     починка: Tree Alpha = PC в меню игры (Advanced Graphics) или TreeAlpha = 0 в "
                 "plugins\\GTAIV.EFLC.FusionFix.cfg при закрытой игре"]
    carr = tree_alpha_carriers()
    for name, val in sorted(carr.items()):
        lines.append("  носитель %s: TreeAlpha = %s" % (name, val))
    nums = {k: v for k, v in carr.items() if re.fullmatch(r"-?\d+", v)}
    if len(set(nums.values())) > 1:
        lines.append("  РАСХОЖДЕНИЕ носителей: %s -> игрой читается только plugins; носитель "
                     "_Wrappers создаётся из живого один раз при отсутствии файла (gta4_route.py:151) "
                     "и не обновляется, то есть он старше правки; починка: перезаписать носитель "
                     "живым при закрытой игре"
                     % ", ".join("%s = %s" % (k, v) for k, v in sorted(nums.items())))
    base = stage() or {}
    if "tree_alpha" in base:
        was = base["tree_alpha"]
        if was == raw:
            lines.append("  переживает прогон: в снимке --stage было %s, сейчас %s" % (was, raw))
        else:
            lines.append("  НЕ переживает прогон: в снимке --stage было %s, сейчас %s -> значение "
                         "приходит не из cfg; закреплять через OverrideTreeAlpha в ini (сейчас 0.0 = "
                         "«оставить выбор меню»)" % (was, raw))
    return lines


def tree_alpha_selftest():
    """Пять форм: 0, 1, 2, вне домена, ключа нет; плюс контроль, что пути следуют за GAME (находка 99)."""
    cases = [("TreeAlpha = 0", 0.625), ("TreeAlpha = 1", 1.0), ("TreeAlpha = 2", 4.0),
             ("TreeAlpha = 7", 4.0), ("", 0.625)]
    bad = 0
    for text, want in cases:
        _, eff, _ = tree_alpha_state("[MISC]" + chr(10) + text + chr(10))
        ok = eff is not None and abs(eff - want) < 1e-9
        bad += 0 if ok else 1
        print("  фикстура %-16s -> alphamul %s (ожидал %s) %s"
              % (text or "<ключа нет>", eff, want, "ок" if ok else "РАСХОЖДЕНИЕ"))
    probe, note = path_follows_game_probe()
    bad += 0 if probe else 1
    print("  " + note)
    for name, ok, note in carriers_pair_probe():
        bad += 0 if ok else 1
        print("  %s %s" % ("ок " if ok else "РАСХОЖДЕНИЕ", note))
    print("самопроверка TreeAlpha: расхождений %d из %d" % (bad, len(cases) + 1 + 4))
    return 0 if bad == 0 else 2


def carriers_pair_probe():
    """Четыре состояния пары cfg (находка 190): носитель не должен исчезать из меры молча."""
    global GAME
    keep = GAME
    tmp = "F:" + chr(92) + "tmp" + chr(92) + "g4cfgpair"
    shutil.rmtree(tmp, ignore_errors=True)
    rows = []
    try:
        GAME = tmp
        live = os.path.join(GAME, *FF_CFGS[0])
        donor = os.path.join(GAME, *FF_CFGS[1])
        os.makedirs(os.path.dirname(live), exist_ok=True)
        os.makedirs(os.path.dirname(donor), exist_ok=True)
        with open(live, "w", encoding="utf-8") as f:
            f.write("[MISC]" + chr(10) + "TreeAlpha = 0" + chr(10))
        with open(donor, "w", encoding="utf-8") as f:
            f.write("[MISC]" + chr(10) + "TreeAlpha = 7" + chr(10))
        got = tree_alpha_carriers()
        vals = sorted(got.values())
        rows.append(("оба носителя читаются раздельно", vals == ["0", "7"],
                     "носители %s -> %s" % (sorted(got), vals)))
        os.remove(donor)
        got2 = tree_alpha_carriers()
        rows.append(("отсутствующий носитель = «файла нет», а не 0",
                     any(v == "файла нет" for v in got2.values()), "носители %s" % sorted(got2.values())))
        with open(donor, "w", encoding="utf-8") as f:
            f.write("[MISC]" + chr(10) + "GraphicsAPI = 1" + chr(10))
        got3 = tree_alpha_carriers()
        rows.append(("носитель без ключа отличается от носителя с нулём",
                     sum(1 for v in got3.values() if v.startswith("ключа нет")) == 1,
                     "носители %s" % sorted(got3.values())))
        with open(donor, "w", encoding="utf-8") as f:
            f.write("[MISC]" + chr(10) + "TreeAlpha = 0" + chr(10) + "TreeAlpha = 2" + chr(10))
        got4 = tree_alpha_carriers()
        rows.append(("двойной ключ в носителе краснеет, а не берётся первое",
                     "двойной ключ" in got4.values(), "носители %s" % sorted(got4.values())))
        return rows
    finally:
        GAME = keep
        shutil.rmtree(tmp, ignore_errors=True)


def donor_repair_plan(live, donor, running):
    """Починка второго носителя cfg (закрытие находки 190): план обязан назвать причину, а не молча
    перезаписывать файл. `live`/`donor` - байты или None, `running` - жив ли GTAIV.exe.

    Порядок здесь первичен: FusionFix создаёт донор из живого один раз при отсутствии файла
    (gta4_route.py:151) и больше его не обновляет, поэтому донор подчинён живому, а не наоборот."""
    if running:
        return "нельзя", "GTAIV.exe жив: asi пишет cfg при выходе и затрёт починку"
    if live is None:
        return "нельзя", "живого plugins-cfg нет - копировать нечего"
    if donor is None:
        return "создать", "донорского cfg нет на диске - создаётся из живого"
    if live == donor:
        return "не требуется", "носители побайтно равны (md5 %s)" % hashlib.md5(live).hexdigest()[:12]
    return ("перезаписать", "донор (md5 %s) расходится с живым (md5 %s) - первичен живой"
            % (hashlib.md5(donor).hexdigest()[:12], hashlib.md5(live).hexdigest()[:12]))


def game_running_or_unknown():
    """(жив?, причина_отказа). Возвращать False при собственном сбое проверки - это значит «починка
    разрешена на слово», чего мера не имеет права утверждать (класс 69: отказ надо различать)."""
    try:
        import gta4_ab_menu_212 as ab
    except Exception as exc:
        return None, "стенд A/B не импортируется: %r" % (exc,)
    try:
        return bool(ab.gtaiv_pids()), None
    except Exception as exc:
        return None, "gtaiv_pids() упал: %r" % (exc,)


def fix_donor():
    """Перезапись донорского cfg живым при закрытой игре, со страховкой ДО и побайтовой сверкой после."""
    live, donor = os.path.join(GAME, *FF_CFGS[0]), os.path.join(GAME, *FF_CFGS[1])
    lb = open(live, "rb").read() if os.path.exists(live) else None
    db = open(donor, "rb").read() if os.path.exists(donor) else None
    running, why_unknown = game_running_or_unknown()
    if running is None:
        print("ДОНОР: состояние GTAIV.exe не прочитано (%s) -> починка НЕ выполняется" % why_unknown)
        return 2
    act, why = donor_repair_plan(lb, db, running)
    print("ДОНОР: план = %s | %s" % (act, why))
    for key, val in sorted(tree_alpha_carriers().items()):
        print("  носитель %-46s TreeAlpha = %s" % (key, val))
    if act != "перезаписать" and act != "создать":
        return 0 if act == "не требуется" else 1
    out_dir = os.path.join(HERE, "..", "2026-12-03_session")
    if not os.path.isdir(out_dir):
        print("ДОНОР: каталог страховки %s отсутствует -> починка НЕ выполняется" % out_dir)
        return 2
    ins = os.path.join(out_dir, "insurance_221_FusionFix-proxy.cfg")
    if os.path.exists(ins):
        print("ДОНОР: страховка уже снята (%s md5=%s) -> не перезаписываем"
              % (os.path.basename(ins), hashlib.md5(open(ins, "rb").read()).hexdigest()[:12]))
    elif db is not None:
        with open(ins, "wb") as fh:
            fh.write(db)
        print("ДОНОР: страховка ДО -> %s (%d Б md5=%s)"
              % (ins, len(db), hashlib.md5(db).hexdigest()[:12]))
    with open(donor, "wb") as fh:
        fh.write(lb)
    after = open(donor, "rb").read()
    if after != lb:
        print("ДОНОР: ПРОБЛЕМА - после записи байты не совпали с живым (%d против %d)"
              % (len(after), len(lb)))
        return 1
    print("ДОНОР: записано %d Б md5=%s, побайтовая сверка с живым пройдена"
          % (len(after), hashlib.md5(after).hexdigest()[:12]))
    for key, val in sorted(tree_alpha_carriers().items()):
        print("  носитель %-46s TreeAlpha = %s" % (key, val))
    return 0


def donor_repair_selftest():
    """Шесть состояний плана починки, включая негативы: живой процесс и отсутствующий живой cfg
    запрещают запись, равные носители не требуют её, а отсутствие донора отличается от расхождения."""
    a, b = b"[MISC]\r\nTreeAlpha = 0\r\n", b"[MISC]\r\nTreeAlpha = 7\r\n"
    cases = [
        ("живая игра запрещает запись",
         donor_repair_plan(a, b, True) == ("нельзя", "GTAIV.exe жив: asi пишет cfg при выходе и затрёт починку")),
        ("нет живого cfg - копировать нечего",
         donor_repair_plan(None, b, False)[0] == "нельзя"),
        ("равные носители = починка не требуется",
         donor_repair_plan(a, a, False)[0] == "не требуется"),
        ("отсутствие донора отличается от расхождения",
         (donor_repair_plan(a, None, False)[0], donor_repair_plan(a, b, False)[0]) == ("создать", "перезаписать")),
        ("в плане названы оба md5, а не один",
         all(h in donor_repair_plan(a, b, False)[1] for h in
             (hashlib.md5(a).hexdigest()[:12], hashlib.md5(b).hexdigest()[:12]))),
        ("пустой донор (0 Б) - расхождение, а не «равен» и не «нет файла»",
         donor_repair_plan(a, b"", False)[0] == "перезаписать"),
    ]
    bad = 0
    for name, ok in cases:
        print("  %-52s %s" % (name, "ок" if ok else "РАСХОЖДЕНИЕ"))
        bad += 0 if ok else 1
    print("donor_repair_selftest: %d случаев | расхождений %d" % (len(cases), bad))
    return 1 if bad else 0


def path_follows_game_probe():
    """Фикстурное дерево под другим GAME обязано дать своё TreeAlpha, а не боевое (находка 99).

    До правки пути cfg и frontend_menus.xml вычислялись при импорте: подмена GAME оставляла чтение
    боевого дерева, и любая фикстура смешивала два состояния - тот класс замерзшего значения, что 97c.
    """
    global GAME
    keep = GAME
    tmp = "F:" + chr(92) + "tmp" + chr(92) + "g4ffprobe"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        GAME = tmp
        os.makedirs(os.path.dirname(ff_cfg_path()), exist_ok=True)
        os.makedirs(os.path.dirname(ff_menus_path()), exist_ok=True)
        with open(ff_cfg_path(), "w", encoding="utf-8") as f:
            f.write("[MAIN]\nTreeAlpha = 2\n")
        with open(ff_menus_path(), "w", encoding="utf-8") as f:
            f.write('<menupc enum="MENU_DISPLAY_TREE_LIGHTING">'
                    '<page text="PC" value="0"/><page text="Console" value="2"/></menupc>')
        raw, eff, domain = tree_alpha_state()
        ok = raw == 2 and abs(eff - 4.0) < 1e-9 and domain == {0: "PC", 2: "Console"}
        return ok, ("фикстурное дерево под другим GAME -> TreeAlpha %s, alphamul %s, домен %s -> "
                    "пути резолвятся при вызове %s"
                    % (raw, eff, sorted(domain or {}), "ок" if ok else "РАСХОЖДЕНИЕ"))
    except Exception as exc:
        return False, f"контроль путей дал исключение {type(exc).__name__}: {exc}"
    finally:
        GAME = keep
        shutil.rmtree(tmp, ignore_errors=True)


def compile_dead_selftest():
    """Пять форм пересечения «провал компиляции ↔ включённая техника» обязаны различаться (находка 73)."""
    on = ["MartysMods_LUTMANAGER.fx", "MartysMods_REGRADE.fx"]
    cases = [
        ("провал у выключенной", ["23:33:11 | ERROR | Failed to compile 'C:\\Shaders\\iMMERSE\\MartysMods_FFTBLOOM.fx':"], on, []),
        ("провал у включённой", ["23:33:52 | ERROR | Failed to compile 'C:\\Shaders\\iMMERSE\\MartysMods_LUTMANAGER.fx':"], on,
         ["martysmods_lutmanager.fx"]),
        ("регистр пути не решает", ["Failed to compile 'C:\\SHADERS\\immersE\\martysmods_lutmanager.fx':"], on,
         ["martysmods_lutmanager.fx"]),
        ("провалов нет", [], on, []),
        ("строка без кавычек", ["Failed to compile:"], on, []),
    ]
    bad_n = 0
    for name, rows, enabled, want in cases:
        got = dead_enabled(rows, enabled)
        ok = got == want
        bad_n += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: ожидалось {want or 'пусто'}, получено {got or 'пусто'}")
    print(f"самопроверка пересечения компиляций: {'ПРОЙДЕНА' if not bad_n else f'ПРОВАЛЕНА, расхождений {bad_n}'}")
    return 0 if not bad_n else 1


def rtgi_selftest():
    """Шесть форм статуса RTGI: пять синтетических плюс сверка с двумя настоящими логами (находка 100).

    Реальные носители обязательны: синтетика проверяет разбор строк, а вот то, что прогон 23:32 падал на
    X3013, а не на COMPUTE_ANCHOR, известно только из первичника.
    """
    files = rtgi_files()
    if len(files) != 2:
        print(f"  BAD список RTGI из inst.COMPUTE_ONLY: {files} (ожидалось 2)")
        print("самопроверка RTGI: ПРОВАЛЕНА, расхождений 1")
        return 1
    d_f = [n for n in files if "DIFFUSE" in n][0]
    s_f = [n for n in files if "SPECULAR" in n][0]
    sh = "C:\\Shaders\\iMMERSE\\"

    def body_rows(kind, name):
        if kind == "ok":
            return [f"17:56:19 [1] | INFO  | Successfully compiled '{sh}{name}' in 0.367000 s."]
        if kind == "fail":
            return [f"23:33:11 [1] | ERROR | Failed to compile '{sh}{name}':",
                    f"{sh}{name}(424, 35): error X3013: no matching function overload"]
        return []

    cases = [
        ("native + провал", ["Redirecting Direct3DCreate9(SDKVersion = 0x20)"]
         + body_rows("fail", d_f) + body_rows("fail", s_f), "переносится на DXVK-прогон"),
        ("dxvk + скомпилированы", ["Requesting new Vulkan instance for API version 1.3."]
         + body_rows("ok", d_f) + body_rows("ok", s_f), "покрыта этим прогоном"),
        ("dxvk + провал", ["Requesting new Vulkan instance for API version 1.3."]
         + body_rows("fail", d_f) + body_rows("fail", s_f), "!! RTGI провалена на DXVK-маршруте"),
        ("нет якорей маршрута", body_rows("fail", d_f) + body_rows("fail", s_f), "маршрут лога не опознан"),
        ("одна техника без строки", ["Requesting new Vulkan instance for API version 1.3."]
         + body_rows("ok", d_f), "смешанный статус"),
        ("ни одной RTGI-строки", ["Requesting new Vulkan instance for API version 1.3."],
         "ни разу -> критерий этой меркой не судится"),
    ]
    bad_n = 0
    for name, body, want in cases:
        text = "\n".join(rtgi_note(body))
        ok = want in text
        bad_n += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: жду «{want}» -> {'есть' if ok else 'НЕТ'}")
    real = (("живой native 23:32", "reshade_log_moved_1796160404.log", "native", ["провалена"], ["X3013"]),
            ("зонд dxvk 17:56", "reshade_probe_dxvk680_Full.log", "dxvk", ["скомпилирована"], []))
    for name, fn, want_route, want_state, want_codes in real:
        p = os.path.join(SES, fn)
        body = (read(p) or "").splitlines()
        if not body:
            print(f"  BAD {name}: носитель {fn} не читается")
            bad_n += 1
            continue
        st = rtgi_state(body)
        got = (route_of_log(body), sorted(set(st.values())), rtgi_error_codes(body))
        want = (want_route, want_state, want_codes)
        ok = got == want
        bad_n += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: {fn} -> {got}"
              + ("" if ok else f" (ожидалось {want})"))
    print(f"самопроверка RTGI: {'ПРОЙДЕНА' if not bad_n else f'ПРОВАЛЕНА, расхождений {bad_n}'} "
          f"(форм {len(cases)} + носителей {len(real)})")
    return 0 if not bad_n else 1


def displaced_log_note_of(ses, limit=3):
    """Версия печатной меры для произвольного каталога сеанса: самопроверка обязана мерить
    фикстуру, а не живое хранилище, иначе её результат зависит от порядка моих же снимков."""
    global SES
    keep = SES
    try:
        SES = ses
        return displaced_log_note(limit)
    finally:
        SES = keep


def acceptance_selftest():
    """Самопроверка меры свежести: все причины «прогон не новый» обязаны различаться, при отсутствии
    снимка --stage мера обязана молчать (иначе она блокирует любой прогон), а равенство снимку решает
    только когда снимок снят ДО раскладки (находки 56, 67)."""
    d = r"F:\tmp\gta4_acc_selftest"
    os.makedirs(d, exist_ok=True)
    bodies = {"ref": b"// insurance 12:42\n", "stage": b"// stage snapshot bytes\n",
              "new": b"// genuinely new run\n"}
    paths = {}
    for k, body in bodies.items():
        paths[k] = os.path.join(d, f"log_{k}.txt")
        with open(paths[k], "wb") as f:
            f.write(body)
    ref_path = os.path.join(d, "asilog_reference.txt")
    with open(ref_path, "wb") as f:
        f.write(bodies["ref"])
    base = {"logs": {"asilog.txt": {"md5": inst.md5(paths["stage"]), "mtime": "2026-12-01 18:24:16"}}}
    cases = [
        ("содержимое = страховка", freshness_note(paths["ref"], "asilog.txt", 5, 1, ref=ref_path, base=base),
         "страховка 12:42"),
        ("содержимое = снимок --stage", freshness_note(paths["stage"], "asilog.txt", 5, 1, ref=ref_path, base=base),
         "--stage"),
        ("новое содержимое", freshness_note(paths["new"], "asilog.txt", 5, 1, ref=ref_path, base=base), ""),
        ("пустой снимок не блокирует",
         freshness_note(paths["stage"], "asilog.txt", 5, 1, ref=ref_path, base={"logs": {}}), ""),
        ("mtime старше раскладки",
         freshness_note(paths["new"], "asilog.txt", 1_000, 2_000, ref=ref_path, base=base), "СТАРЕЕ"),
    ]
    # Три состояния отношения «снимок --stage / раскладка / запись лога» (находки 56 и 67): равенство
    # снимку опровергает прогон только когда снимок снят ДО раскладки и файл с тех пор не писали.
    lay_t = _tstamp("2026-12-01 18:13:54")
    md5_stage = base["logs"]["asilog.txt"]["md5"]
    def snap(taken_str, rel="asilog.txt"):
        return {"taken": taken_str, "logs": {rel: {"md5": md5_stage, "mtime": taken_str}}}
    cases += [
        ("снимок переснят в ходе прогона (находка 67)",
         freshness_note(paths["stage"], "asilog.txt", lay_t + 600, lay_t, ref=ref_path,
                        base=snap("2026-12-01 18:24:16")), "НЕ отрицает"),
        ("снимок ДО раскладки, лог не менялся",
         freshness_note(paths["stage"], "asilog.txt", lay_t, lay_t, ref=ref_path,
                        base=snap("2026-12-01 18:13:54")), "не было"),
        ("лог переписан после снимка, содержимое идентично (находка 56)",
         freshness_note(paths["stage"], "asilog.txt", lay_t + 600, lay_t, ref=ref_path,
                        base=snap("2026-12-01 18:00:00")), ""),
        ("класс с метками времени: идентично снимку при свежем mtime (находка 91)",
         freshness_note(paths["stage"], "ReShade.log", lay_t + 600, lay_t, ref=ref_path,
                        base=snap("2026-12-01 18:00:00", "ReShade.log"), repeatable=False),
         "файл возвращён"),
        ("класс с метками времени: содержимое новое (находка 91)",
         freshness_note(paths["new"], "ReShade.log", lay_t + 600, lay_t, ref=ref_path,
                        base=snap("2026-12-01 18:00:00", "ReShade.log"), repeatable=False), ""),
    ]
    # Клавиши (находка 64): контроль обязан краснеть и на отсутствующем [INPUT], и на чужом значении,
    # иначе переключатель маршрута потерял бы переназначение молча (класс находки 54).
    live_ini = read(os.path.join(GAME, "ReShade.ini")) or ""
    pre_ini = read(os.path.join(SES, "ReShade_ini_before_rebind.ini")) or ""
    dis_dir = os.path.join(d, "fixture_seS")
    os.makedirs(dis_dir, exist_ok=True)
    with open(os.path.join(dis_dir, "reshade_log_moved_1796160404.log"), "wb") as f:
        f.write(("displaced live log fixture" + chr(10)).encode("utf-8"))
    cases += [
        ("носитель переложен: сеанс с логом зонда",
         "; ".join(displaced_log_note_of(dis_dir)),
         "носитель переложен мерой"),
        ("носителя нет: пустой каталог молчит",
         "; ".join(displaced_log_note_of(os.path.join(d, "net_takogo"))), ""),
    ]

    # Находка 108b: имя свидетеля решает исполнитель, а не мера. Фикстуры задают mtime явно, иначе
    # результат зависел бы от порядка создания файлов в моей же самопроверке.
    def pick_case(name, files, newest):
        root = os.path.join(d, name)
        os.makedirs(root, exist_ok=True)
        for i, fn in enumerate(files):
            fp = os.path.join(root, fn)
            with open(fp, "wb") as fh:
                fh.write(("log fixture " + fn + chr(10)).encode("utf-8"))
            os.utime(fp, (1700000000 + 60 * i, 1700000000 + 60 * i))
        got, note = reshade_log_pick(root)
        return (os.path.basename(got) if got else "НИ ОДНОГО") + " | " + note

    cases += [
        ("свежий свидетель уехал в .log1",
         pick_case("pick_both", ["ReShade.log", "ReShade.log1"], 1), "ReShade.log1"),
        ("обычный прогон: свидетель в ReShade.log",
         pick_case("pick_base", ["ReShade.log"], 0), "ReShade.log"),
        ("ни одного лога: печать причины",
         pick_case("pick_none", [], 0), "ни `ReShade.log`"),
    ]

    cases += [
        ("боевой ini: Ctrl+F10 на месте", "; ".join(input_keys_note(live_ini)), "ok - Ctrl+F10"),
        ("пре-образец до переназначения: ключей нет", "; ".join(input_keys_note(pre_ini)), "НЕТ КЛЮЧА"),
        ("ключ портится на другое значение",
         "; ".join(input_keys_note(live_ini.replace(rb.value_of(rb.WANTED[0][1]), rb.DEFAULTS["KeyOverlay"]))),
         "ОТЛИЧАЕТСЯ"),
    ]

    # Регресс находки 90: отсутствующий лог - не исключение, а обычный вход `--post` до первого
    # запуска, поэтому ветка обязана вернуть печать, а не упасть. Падение превращается в красную
    # строку формы, чтобы самопроверка показала причину, а не оборвалась.
    def missing_log_case():
        empty = os.path.join(d, "empty_game")
        os.makedirs(os.path.join(empty, "plugins"), exist_ok=True)
        keep = globals()["GAME"]
        try:
            globals()["GAME"] = empty
            return "; ".join(asilog_verdict())
        except Exception as exc:
            return "ИСКЛЮЧЕНИЕ: %s: %s" % (type(exc).__name__, exc)
        finally:
            globals()["GAME"] = keep

    cases += [("лога нет: печать без падения", missing_log_case(), "НЕТ ФАЙЛА")]

    # Регресс находки 97-98: «PNG нет» и «PNG есть, но пикселей нет» - разные причины, и раньше приёмка
    # печатала «не нажимали» для снимок чужого формата, а «все имена уже были» для нечитаемого файла.
    # Каждый случай обязан называть свою причину словами, иначе красная строка уводит на лишнюю правку.
    def shot_cases():
        out, keep_dir, keep_ini = [], spx.SHOT_DIR, spx.INI
        now = time.time()

        def fill(path, seq):
            """Реальные PNG (их читает PIL) и реальные НЕ-PNG; порядок пары задаётся mtime, не списком."""
            low = os.path.basename(path).lower()
            if "black" in low or "grad" in low:
                from PIL import Image
                if "black" in low:
                    im = Image.new("RGB", (64, 48), (0, 0, 0))
                else:
                    im = Image.new("RGB", (64, 48))
                    im.putdata([((x * 4) % 256, (y * 8) % 256, (x + y) % 256)
                                for y in range(48) for x in range(64)])
                im.save(path)
                os.utime(path, (now - 900 + 300 * seq, now - 900 + 300 * seq))
                return
            head = (b"\x89PNG\r\n\x1a\n" if low.endswith(".png") else
                    b"BM" if low.endswith(".bmp") else b"\xff\xd8\xff\xe0")
            with open(path, "wb") as f:
                f.write(head + b"\x00" * 40)

        # (дело, файлы в каталоге / None - каталога нет, содержимое ini, что обязано быть в строке)
        spec = (("jpg при ini=png", ["old.jpg"], b"[SCREENSHOT]\nFileFormat=1\n", "до текущей настройки"),
                ("bmp при ini без ключа", ["old.bmp"], b"[SCREENSHOT]\n", "FileFormat = "),
                ("jpg при ini=2 (формат просит ini)", ["old.jpg"], b"[SCREENSHOT]\nFileFormat=2\n",
                 "в новом прогоне не будет"),
                ("PNG битый", ["broken.png"], b"[SCREENSHOT]\nFileFormat=1\n", "не разобран"),
                ("пара чёрный/картинка", ["a_black.png", "b_grad.png"], b"[SCREENSHOT]\nFileFormat=1\n",
                 "в стеке эффектов"),
                ("пустой каталог", [], b"[SCREENSHOT]\nFileFormat=1\n", "не сработал"),
                ("каталога нет", None, b"[SCREENSHOT]\nFileFormat=1\n", "создаёт сам"))
        for name, fnames, ini_body, want in spec:
            tag = "%04d" % (1000 + len(out) * 7)
            target = os.path.join(d, "shots_" + tag)
            ini_path = os.path.join(d, "ini_" + tag + ".ini")
            with open(ini_path, "wb") as f:
                f.write(ini_body)
            if fnames is not None:
                os.makedirs(target, exist_ok=True)
                for seq, fn in enumerate(fnames or ["readme.txt"]):
                    fill(os.path.join(target, fn), seq)
            spx.SHOT_DIR, spx.INI = target, ini_path
            try:
                out.append((name, "; ".join(screenshot_proof()), want))
            except Exception as exc:  # noqa: BLE001 - падение тоже красная форма, а не тишина
                out.append((name, "ИСКЛЮЧЕНИЕ: %s" % type(exc).__name__, want))
            finally:
                spx.SHOT_DIR, spx.INI = keep_dir, keep_ini
        return out

    for nm, printed, want in shot_cases():
        cases.append(("screenShots " + nm + ": причина названа", printed, want))
    bad = 0
    for name, got, want in cases:
        ok = (want in got) if want else got == ""
        bad += 0 if ok else 1
        print(f"  {'OK ' if ok else 'BAD'} {name}: «{got or 'пусто (прогон новый)'}»")
    # Удержание файла без READ_SHARE (как делает ScriptHook): хэш не читается, мера обязана молчать,
    # а после освобождения - вернуться к обычному хэшу. Без этого контроля --stage падал на живом
    # прогоне 22:19 (находка 58) и упал бы снова на снимке ДО.
    held = os.path.join(d, "log_held.txt")
    with open(held, "wb") as f:
        f.write(bodies["new"])
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    h = k32.CreateFileW(held, 0x80000000, 0, None, 3, 0x80, None)
    ok_h = bool(h) and h not in (-1, 0xFFFFFFFFFFFFFFFF)
    got_h = md5_safe(held) if ok_h else "удержание не удалось"
    note_h = freshness_note(held, "asilog.txt", 5, 1, ref=ref_path, base=base) if ok_h else "-"
    # Находка 69: у исключения, которое даёт open() на удержанном файле, winerror = None. Маркер
    # обязан приходить из CreateFileW - контроль краснеет, если предикат снова вернётся к exc.winerror.
    winerr = "не бросил"
    try:
        open(held, "rb").read()
    except OSError as exc:
        winerr = exc.winerror
    k32.CloseHandle(h)
    got_r = md5_safe(held)
    # Отказ по другой причине не должен читаться как «окно живо»: каталог и отсутствующий файл дают
    # PermissionError/OSError без удержания по CreateFileW.
    got_dir = md5_safe(d)
    got_miss = md5_safe(os.path.join(d, "no_such_file.log"))
    for name, cond in (("файл удержан без READ_SHARE", ok_h),
                       ("хэш = маркер удержания", got_h.startswith("УДЕРЖИВАЕТСЯ")),
                       (f"маркер не зависит от winerror (winerror={winerr})",
                        got_h.startswith("УДЕРЖИВАЕТСЯ") and winerr is None),
                       ("при удержании мера молчит", note_h == ""),
                       ("после освобождения хэш читается", len(got_r) == 32),
                       (f"каталог НЕ выдаётся за удержание ({got_dir[:34]})",
                        not got_dir.startswith("УДЕРЖИВАЕТСЯ")),
                       (f"нет файла - НЕ удержание ({got_miss[:30]})",
                        not got_miss.startswith("УДЕРЖИВАЕТСЯ"))):
        bad += 0 if cond else 1
        print(f"  {'OK ' if cond else 'BAD'} {name}")
    print(f"самопроверка свежести: {'ПРОЙДЕНА' if not bad else f'ПРОВАЛЕНА, расхождений {bad}'} "
          f"(фикстуры: {d})")
    return 0 if not bad else 1


def process_proof():
    """Свидетельство «окно игры жило» по байтам, а не по памяти: эти три файла пишет цепочка
    ScriptHook, которая поднимается только в настоящем GTAIV.exe (синтетический хост их не создаёт).
    Побайтовое равенство снимку --stage здесь НЕ опровергает прогон: содержимое этих логов одинаково
    от запуска к запуску, поэтому решает время записи относительно раскладки."""
    data = stage() or {}
    before = (data.get("logs") or {})
    root_dll = os.path.join(GAME, "d3d9.dll")
    lay = os.path.getmtime(root_dll) if os.path.exists(root_dll) else 0
    out = []
    for fn in PROCESS_FILES:
        p = os.path.join(GAME, fn)
        entry = before.get(fn) or {}
        had = entry.get("md5") or ""
        if not os.path.exists(p):
            out.append(f"  {fn}: НЕТ ФАЙЛА" + ("" if not had else " (на снимке --stage он был)"))
            continue
        mt = os.path.getmtime(p)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt))
        cur = md5_safe(p)
        if cur.startswith("УДЕРЖИВАЕТСЯ"):
            out.append(f"  {fn}: {os.path.getsize(p):,} Б, mtime {stamp} -> файл открыт и удерживается "
                       "процессом (хэш не читается) = ОКНО ИГРЫ ЖИВОЙ прямо сейчас")
            continue
        if not had:
            verdict = "файла на снимке --stage не было -> появился этим прогоном, окно игры жило"
        elif lay and mt < lay:
            verdict = (f"ЭТО НЕ новый прогон: файл старше раскладки (d3d9.dll от "
                       f"{time.strftime('%H:%M:%S', time.localtime(lay))})")
        elif cur == had:
            verdict = (f"переписан этим прогоном (mtime {stamp} свежее раскладки), содержимое "
                       f"идентично снимку --stage от {entry.get('mtime', '?')} - лог одинаков от "
                       "запуска к запуску, так что это подтверждение, а не опровержение")
        else:
            verdict = f"изменён с --stage (было {had[:12]}) -> окно игры жило"
        out.append(f"  {fn}: {os.path.getsize(p):,} Б, mtime {stamp} -> {verdict}")
    return out


def screenshot_proof():
    """Пиксели по скриншотам игры: «картинка видна» становится числом (находка 71).

    Нужно потому, что зеркальная мера `gta4_shot_ab.py` требует `CreateDevice`, а в отключённом
    сеансе агента `adapters=0`. Снимок пишет сама игра по Ctrl+F12, и он же - то, что видит глаз
    на мониторе. Атрибуция «этот прогон» идёт по ИМЕНИ файла против списка `--stage`, а не по
    времени: mtime переписывается любыми посторонними действиями (находка 56).
    """
    data = stage() or {}
    before = set(data.get("shots") or []) if data else None
    shot_dir, shot_src = spx.shot_dir()
    if not os.path.isdir(shot_dir):
        return ["  screenShots: НЕТ КАТАЛОГА (путь: " + shot_src + ") -> Ctrl+F12 в прогоне не "
                "нажимали, и по пикселям шаг 7.1 не закрыт (это отсутствие замера, а не чёрный "
                "экран); каталог ReShade создаёт сам при первом снимке (`create_directories`, "
                "находки 97 и 108)"]
    files = sorted((os.path.join(shot_dir, f) for f in os.listdir(shot_dir)
                    if f.lower().endswith(".png")), key=os.path.getmtime)
    if not files:
        other = spx.others()
        if other:
            # Тот же класс слепоты, что находка 97: снимки были, но не в PNG. Причина печатается мерой
            # (`spx.fmt_cause`), а не своей копией правила, - иначе два носителя разъедутся при правке.
            return ["  screenShots: PNG нет, но есть " + ", ".join(other) + " -> снимки были, а формат "
                    "не тот; " + spx.fmt_cause(other) + " (маппинг 6.8.0: 1=png)"]
        return ["  screenShots: каталог есть, PNG нет -> Ctrl+F12 не сработал (клавишу меряет "
                "`ReShade.ini`: KeyScreenshot=123,1,0,0 = Ctrl+F12)"]
    out, fresh, skipped = [], [], 0
    for p in files:
        s, why = spx.stats(p)
        if s is None:
            skipped += 1
            out.append(f"  {os.path.basename(p)}: ПРОПУСК -> {why}")
            continue
        is_new = before is None or os.path.basename(p) not in before
        tag = ("базалайна нет (снимок --stage отсутствует) - возраст не судится" if before is None
               else "НОВЫЙ этим прогоном" if is_new else "был на снимке --stage")
        out.append(f"  {os.path.basename(p)[:34]:34s} {s['mtime']} {s['w']}x{s['h']} {s['size']:,} Б "
                   f"mean={s['mean']} dark_pct={s['dark']} uniq4096={s['uniq']} -> {spx.verdict_one(s)} "
                   f"[{tag}]")
        if is_new:
            fresh.append(s)
    if not fresh:
        # «Новых снимков нет» и «ни один снимок не читается» - разные причины, и печатать первую из
        # них при живых, но неразобранных файлах значит уводить на правку, которая ничего не изменит.
        if skipped:
            out.append("  ни один PNG не разобран: файлы есть, а пикселей нет - причина в строках "
                       "ПРОПУСК выше, а не в отсутствии снимков")
        elif before:
            out.append("  новых снимков нет: все имена уже были на снимке --stage -> этот прогон "
                       "пикселей не дал")
        return out
    out.append("  " + spx.pair_verdict(fresh).strip())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--pre", action="store_true")
    ap.add_argument("--post", action="store_true")
    ap.add_argument("--fps", action="store_true")
    ap.add_argument("--fix-donor", action="store_true")
    ap.add_argument("--fps-selftest", action="store_true")
    a = ap.parse_args()
    if a.stage:
        return stage_baseline()
    if a.selftest:
        rc1 = acceptance_selftest()
        print()
        rc2 = device_selftest()
        print()
        rc3 = compile_dead_selftest()
        print()
        rc4 = tree_alpha_selftest()
        print()
        rc5 = rtgi_selftest()
        print()
        rc6 = donor_repair_selftest()
        return rc1 or rc2 or rc3 or rc4 or rc5 or rc6
    if a.fix_donor:
        return fix_donor()
    if a.fps_selftest:
        return fps_selftest()
    if a.fps:
        return fps_verdict()
    files = log_files()
    print(f"Файлы логов в (2): {len(files)}")
    for rel, size, mt in files:
        print(f"  {rel:34s} {size:12,} Б  {mt}")
    if a.pre:
        ini = os.path.join(GAME, "ReShade.ini")
        print(f"\nReShade.ini: {os.path.getsize(ini):,} Б md5={inst.md5(ini)[:12]}" if os.path.exists(ini)
              else "\nReShade.ini: НЕТ")
        print(f"корневой d3d9.dll: {os.path.getsize(os.path.join(GAME, 'd3d9.dll')):,} Б "
              f"md5={inst.md5(os.path.join(GAME, 'd3d9.dll'))[:12]}")
        print("\n".join(preset_drift()))
        return 0
    print("\n--- ASI ---")
    print("\n".join(asilog_verdict()))
    print("\n--- ReShade ---")
    print("\n".join(reshade_verdict()))
    print("\n--- DXVK ---")
    print("\n".join(dxvk_verdict()))
    print("\n--- признаки живого процесса игры ---")
    print("\n".join(process_proof()))
    print("\n--- скриншоты: пиксели того, что реально отдано на экран (находка 71) ---")
    print("\n".join(screenshot_proof()))
    print("\n--- дрейф пресетов ---")
    print("\n".join(preset_drift()))
    print("\n--- TreeAlpha в cfg FusionFix (находка 74) ---")
    print("\n".join(tree_alpha_verdict()))
    print("\n--- носители и очередь MODUPDATER ---")
    print("\n".join(carrier_drift()))
    print("\n--- сейвы (шаг 7.3) ---")
    saves_verdict()
    return 0


if __name__ == "__main__":
    sys.exit(main())
