"""Репетиция `--post` на синтетических состояниях каталога игры (находка 56).

Приёмка решает «был ли запуск» по содержимому логов, а не по их наличию. Настоящий прогон можно
проверить только один раз, поэтому он разыгран заранее вместе с четырьмя ложными случаями: возврат
страховки 12:42, лог побайтово равный снимку --stage, лог старше раскладки, лог моего синтетического
хоста в dxvk-разборе. Плюс контроль молчания: без снимка --stage мера обязана не блокировать прогон.
Восьмой случай - полное утро: все девять блоков `--post` на одном дереве сразу (находка 99).

Запуск:
    python gta4_post_rehearsal.py
Всё пишется в F:\\tmp\\g4rehearsal, боевой каталог игры только читается (md5 двух носителей
сверяются до и после).
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import time

BS = chr(92)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gta4_acceptance as a  # noqa: E402

TMP = "F:" + BS + "tmp" + BS + "g4rehearsal"
REAL = a.GAME
# Раскладка считается выставленной в момент записи d3d9.dll; «новые» логи в фикстурах свежее него.
LAYOUT = time.time() - 7200
NEW = LAYOUT + 600
OLD = LAYOUT - 86400
MAY = LAYOUT - 206 * 86400


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def asi_text(addr="6AC50000"):
    root = "F:" + BS + "GTA4"
    return "\r\n".join([
        "Initializing ASI loader",
        "Hooking dsound proc: DirectSoundCreate8",
        "Loading ASI " + root + BS + "plugins" + BS + "GTAIV.EFLC.FusionFix.asi",
        "ASI loaded : GTAIV.EFLC.FusionFix.asi, Address 0x" + addr,
        ""])


def reshade_text():
    root = "F:" + BS + "GTA4"
    rows = ["20:10:01:100 [1234] ReShade version '6.8.0.2156' (32-bit) loaded from '" + root + BS
            + "d3d9.dll' (using configuration file '" + root + BS + "ReShade.ini')",
            "20:10:01:110 [1234] Redirecting Direct3DCreate9(21): 0x00000000"]
    for i in range(9):
        rows.append(f"20:10:02:1{i:02d} [1234] Successfully compiled 'MartysMods_F{i}.fx' in 0.050 s.")
    rows.append('20:10:03:000 [1234] Registered add-on "MARTYSMODS LUT-Manager" v5, 12 functions')
    rows.append("20:10:03:100 [1234] Searching for add-ons in " + root + BS + "Addons ...")
    rows.append("20:10:04:000 [1234] Running on NVIDIA GeForce RTX 3060 Ti Driver 621")
    return "\r\n".join(rows) + "\r\n"


def hook_text():
    return "\r\n".join(["ScriptHook: Starting", "ScriptHook: Initialized", ""])


def dxvk_text():
    return "\r\n".join(["DXVK: v2.6.2", "Game name: (Failed to detect)", "D3D9: Created DXGI device", ""])


PROBE = "zz_probe_d3d9_d3d9.log"
FILES_ALL = ("asilog.txt", "plugins" + BS + "asilog.txt", "ReShade.log", "ReShadePCL.log",
             "GTAIV_d3d9.log") + a.PROCESS_FILES


def snap_of(files):
    """Снимок --stage для фикстуры: только те позиции, которые на момент снимка существовали."""
    out = {}
    for rel in FILES_ALL:
        ent = files.get(rel)
        if ent is None:
            out[rel] = {"md5": "", "size": 0, "mtime": ""}
        else:
            b = ent[0].encode("cp1251", "replace")
            out[rel] = {"md5": md5_bytes(b), "size": len(b),
                        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ent[1]))}
    return out


def build(name, files, stage_logs, ref=None, write_stage=True, extra=None):
    root = os.path.join(TMP, name)
    ses = os.path.join(TMP, name + "_ses")
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(ses, ignore_errors=True)
    os.makedirs(os.path.join(root, "plugins"), exist_ok=True)
    os.makedirs(ses, exist_ok=True)
    put(root, "d3d9.dll", b"DUMMY-CARRIER", LAYOUT)
    for rel, (text, mt) in files.items():
        put(root, rel, text.encode("cp1251", "replace"), mt)
    stage_path = os.path.join(ses, "gta4_stage_baseline.json")
    if write_stage:
        write_stage_json(stage_path, stage_logs, extra)
    if ref is not None:
        with open(os.path.join(ses, "asilog_reference_1242.txt"), "wb") as f:
            f.write(ref)
    a.GAME = root
    a.SES = ses
    a.STAGE = stage_path
    a._STAGE.clear()
    return root


def write_stage_json(stage_path, stage_logs, extra=None):
    payload = {"taken": "2026-12-01 19:13:06", "carrier": "native", "graphicsapi": "0",
               "presets": {}, "reshade_ini": {}, "logs": stage_logs}
    payload.update(extra or {})
    with open(stage_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def put(root, rel, data, mt):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    os.utime(p, (mt, mt))


def sections():
    return ("--- ASI ---\n" + "\n".join(a.asilog_verdict())
            + "\n--- ReShade ---\n" + "\n".join(a.reshade_verdict())
            + "\n--- DXVK ---\n" + "\n".join(a.dxvk_verdict())
            + "\n--- признаки ---\n" + "\n".join(a.process_proof()))


def sections_full():
    """Все блоки --post на одном дереве (находка 99): `main()` печатает девять выводов, выше - четыре.

    Каждый блок под своей защитой намеренно: смысл случая - увидеть работу ВСЕХ девяти, а не упасть
    на втором. Исключение печатается строкой и попадает в запрещённое, поэтому блокировка видна в
    цифре, а не по отсутствию вывода.
    """
    lines, buf = [], io.StringIO()

    def block(title, fn, returns=True):
        lines.append("--- " + title + " ---")
        try:
            if returns:
                lines.append("\n".join(fn()))
            else:
                with contextlib.redirect_stdout(buf):
                    fn()
                lines.append(buf.getvalue().rstrip("\n"))
                # Буфер очищается после каждого съёма: иначе следующий блок печатает чужой вывод
                # (мой же первый прогон восьмого случая показал сейвы дважды под заголовком fps).
                buf.seek(0)
                buf.truncate()
        except Exception as exc:
            lines.append(f"ИСКЛЮЧЕНИЕ {type(exc).__name__}: {exc}")

    block("файлы", lambda: [f"логов в дереве: {len(a.log_files())}"])
    block("ASI", a.asilog_verdict)
    block("ReShade", a.reshade_verdict)
    block("DXVK", a.dxvk_verdict)
    block("признаки процесса", a.process_proof)
    block("скриншоты", a.screenshot_proof)
    block("пресеты", a.preset_drift)
    block("TreeAlpha", a.tree_alpha_verdict)
    block("носители", a.carrier_drift)
    block("сейвы", a.saves_verdict, returns=False)
    block("fps", a.fps_verdict, returns=False)
    return "\n".join(lines)


def case_legit():
    leftovers = {"asilog.txt": (asi_text("00000000"), OLD)}
    stage = snap_of(leftovers)
    files = dict(leftovers)
    files["asilog.txt"] = (asi_text(), NEW)
    files["ReShade.log"] = (reshade_text(), NEW)
    files["scripthook.log"] = (hook_text(), NEW)
    files["plugins" + BS + "asilog.txt"] = (asi_text(), NEW)
    build("legit", files, stage)
    return dict(
        expect=["ЖИВ (FusionFix на Address 0x6AC50000)", "появился этим прогоном, окно игры жило",
                "ReShade version '6.8.0.2156'", "аддоны: 2 строк", "неизвестных техник в пресете: 0"],
        forbid=["это НЕ новый прогон", "ЭТО НЕ новый прогон", "раскладки", "страховка 12:42"])


def case_strahovka():
    ref = asi_text("00000000").encode("cp1251", "replace")
    stage = snap_of({"asilog.txt": (asi_text("00000000"), OLD)})
    files = {"asilog.txt": (asi_text("00000000"), NEW)}
    build("strahovka", files, stage, ref=ref)
    # "носитель переложен мерой" запрещён: каталог сеанса в этом случае пуст, печатать
    # нечего, и выдуманное подтверждение запуска здесь было бы тем же fail-open (находка 92).
    return dict(expect=["страховка 12:42", "НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",
                        "НЕТ ФАЙЛА"],
                forbid=["появился этим прогоном", "носитель переложен мерой"])


def case_stage_eq():
    base = {"asilog.txt": (asi_text("00000000"), OLD), "ReShade.log": (reshade_text(), OLD),
            "scripthook.log": (hook_text(), OLD)}
    stage = snap_of(base)
    files = dict(base)
    for rel in files:
        files[rel] = (files[rel][0], NEW)
    build("stage_eq", files, stage)
    # Ожидание переписано (находка 91): asilog.txt и скриптовые логи не содержат времени
    # запуска, поэтому идентичное содержимое со свежим mtime - это подтверждение прогона
    # (находка 56), а не его опровержение. Откат файла ловит следующий случай.
    # Разделение классов в одном случае: asilog.txt и scripthook.log печатают подтверждение,
    # ReShade.log с тем же содержимым - возврат файла (находка 91).
    return dict(expect=["содержимое идентично снимку --stage", "переписан этим прогоном",
                        "файл возвращён", "шаг 7.1 не покрыт"],
                forbid=["это НЕ новый прогон", "нового прогона после снимка не было",
                        "окно игры жило"])


def case_reshade_restored():
    base = {"ReShade.log": (reshade_text(), OLD), "asilog.txt": (asi_text("00000000"), OLD)}
    stage = snap_of(base)
    files = {"ReShade.log": (reshade_text(), NEW), "asilog.txt": (asi_text(), NEW)}
    build("reshade_restored", files, stage)
    return dict(expect=["файл возвращён", "шаг 7.1 не покрыт",
                        "ЖИВ (FusionFix на Address 0x6AC50000)"],
                forbid=["подтверждение, а не опровержение"])


def case_displaced_probe():
    """Находка 92: зонд унёс лог живого прогона из корня в сеанс. Приёмка обязана назвать
    перекладывание, а не отсутствие запуска, и не покрыть гейт отсутствующим носителем.
    Зеркальность внутри одного случая: имя с reshade в нижнем регистре попадает в печать,
    а чужой gta4_live_AdvancedHookInit.log - нет."""
    leftovers = {"asilog.txt": (asi_text("00000000"), OLD)}
    stage = snap_of(leftovers)
    build("displaced", dict(leftovers), stage)
    put(a.SES, "reshade_log_moved_1796160404.log", reshade_text().encode("cp1251", "replace"),
        NEW)
    put(a.SES, "gta4_live_AdvancedHookInit.log", hook_text().encode("cp1251", "replace"), NEW)
    return dict(expect=["НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась",
                        "носитель переложен мерой: reshade_log_moved_1796160404.log"],
                forbid=["носитель переложен мерой: gta4_live_AdvancedHookInit.log",
                        "шаг 7.1 закрыт", "ReShade version"])


def case_old_and_probe():
    leftovers = {"scripthook.log": (hook_text(), OLD)}
    stage = snap_of(leftovers)
    files = dict(leftovers)
    files.update({"asilog.txt": (asi_text(), OLD), "ReShade.log": (reshade_text(), OLD),
                  "GTAIV_d3d9.log": (dxvk_text(), MAY), PROBE: (dxvk_text(), NEW)})
    build("old", files, stage)
    return dict(expect=["гейт шага 1 НЕ покрыт", "шаг 7.1 НЕ покрыт",
                        "снято как прогоны самой меры (не запуск игры, 1)", "раскладки на",
                        "ЭТО НЕ новый прогон: файл старше раскладки"],
                forbid=["появился этим прогоном"])


def case_no_stage():
    stage = snap_of({})
    files = {"asilog.txt": (asi_text(), NEW), "ReShade.log": (reshade_text(), NEW),
             "scripthook.log": (hook_text(), NEW)}
    build("no_stage", files, stage, write_stage=False)
    return dict(expect=["ЖИВ (FusionFix на Address 0x6AC50000)", "появился этим прогоном"],
                forbid=["снимок --stage", "раскладки", "страховка 12:42"])


PRESET_FIX = "[TECHNIQUES]\r\nTechniques=F0@MartysMods_F0.fx,F1@MartysMods_F1.fx\r\n"
MENUS_FIX = ('<?xml version="1.0"?>\r\n<menu>\r\n<menupc enum="MENU_DISPLAY_TREE_LIGHTING">\r\n'
             ' <page text="PC" value="0"/>\r\n <page text="PC+" value="1"/>\r\n'
             ' <page text="Console" value="2"/>\r\n</menupc>\r\n</menu>\r\n')
CFG_FIX = "[MAIN]\r\nGraphicsAPI = 0\r\nTreeAlpha = 0\r\n"
INI_FIX = ("[GENERAL]\r\nPresetPath=.\\reshade-shaders\\Presets\\" + a.inst.PRESET_SAFE + "\r\n"
           "[OVERLAY]\r\nShowFPS=1\r\nKeyOverlay=121,1,0,0\r\n"
           "[SCREENSHOT]\r\nFileFormat=1\r\nKeyScreenshot=123,1,0,0\r\n")
FPS_FIX = "плотная улица Манхэттена = 38\nпарк = 52\nметро = 44\n"


def png_pair(root, when):
    """Два настоящих PNG, читаемых тем же PIL, что и боевые снимки; порядок пары задаёт mtime."""
    from PIL import Image
    d = os.path.join(root, "screenShots")
    os.makedirs(d, exist_ok=True)
    grad = Image.new("RGB", (64, 48))
    grad.putdata([((x * 4) % 256, (y * 8) % 256, (x + y) % 256) for y in range(48) for x in range(64)])
    paths = []
    for name, img in (("a_black.png", Image.new("RGB", (64, 48), (0, 0, 0))), ("b_grad.png", grad)):
        p = os.path.join(d, name)
        img.save(p)
        paths.append(p)
    for p, mt in zip(paths, (when, when + 60)):
        os.utime(p, (mt, mt))
    return paths


def case_full_morning():
    """Восьмой случай - полное утро (находка 99).

    Семь случаев выше проверяют по одному выводу, а `--post` печатает девять блоков: скриншоты,
    дрейф пресетов, TreeAlpha, носители и сейвы в фикстуре не запускались ни разу, а падение в любом
    из них утром стоит единственного живого запуска. Дерево собрано полным: пресеты, cfg с
    TreeAlpha = 0, frontend_menus.xml со своим доменом, ini с ShowFPS и FileFormat=1, пара PNG и
    заполненный gta4_fps_run.txt. Пути FusionFix читаются из GAME в момент вызова - до этой правки
    приёмка в фикстуре читала боевой cfg, то есть смешивала состояния (класс находки 97c).
    """
    leftovers = {"asilog.txt": (asi_text("00000000"), OLD)}
    stage = snap_of(leftovers)
    files = dict(leftovers)
    files["asilog.txt"] = (asi_text(), NEW)
    files["ReShade.log"] = (reshade_text(), NEW)
    files["scripthook.log"] = (hook_text(), NEW)
    files["plugins" + BS + "asilog.txt"] = (asi_text(), NEW)
    root = build("full_morning", files, stage, write_stage=False)
    keep = (a.FPS_FILE, a.spx.SHOT_DIR, a.spx.INI)
    for rel, text in (("plugins" + BS + "GTAIV.EFLC.FusionFix.cfg", CFG_FIX),
                      ("update" + BS + "common" + BS + "data" + BS + "frontend_menus.xml", MENUS_FIX),
                      ("ReShade.ini", INI_FIX),
                      ("reshade-shaders" + BS + "Presets" + BS + a.inst.PRESET_SAFE, PRESET_FIX),
                      ("reshade-shaders" + BS + "Presets" + BS + a.inst.PRESET_DXVK, PRESET_FIX),
                      ("reshade-shaders" + BS + "Presets" + BS + "CompleteRT_Screenshot.ini",
                       PRESET_FIX)):
        put(root, rel, text.encode("utf-8"), NEW)
    png_pair(root, NEW)
    fps = os.path.join(a.SES, "gta4_fps_run.txt")
    with open(fps, "wb") as f:
        f.write(FPS_FIX.encode("utf-8"))
    write_stage_json(a.STAGE, stage, {"binaries": a.carriers_snapshot(), "shots": [], "tree_alpha": 0})
    a._STAGE.clear()
    a.FPS_FILE = fps
    a.spx.SHOT_DIR = os.path.join(root, "screenShots")
    a.spx.INI = os.path.join(root, "ReShade.ini")
    return dict(
        sections=sections_full,
        cleanup=lambda: restore(keep),
        expect=["логов в дереве: 4", "ЖИВ (FusionFix на Address 0x6AC50000)",
                "ReShade version '6.8.0.2156'", "среди ВКЛЮЧЁННЫХ техник провалено: 0",
                "неизвестных техник в пресете: 0", "iMMERSE_D3D9_Safe.ini: включено 2",
                "TreeAlpha: 0 (PC) -> alphamul = 0.625 -> в пределах домена (0=PC, 1=PC+, 2=Console)",
                "переживает прогон: в снимке --stage было 0, сейчас 0",
                "носителей сверено: 9, расхождений с --stage: 0",
                "файлов очереди MODUPDATER в дереве нет", "КАРТИНКА", "причина в стеке эффектов",
                "ИТОГ: точек 3/3", "плотная улица Манхэттена: 38 кадров в секунду",
                "по iMMERSE_D3D9_Safe.ini",
                "RTGI (критерий шага 7.1): маршрут лога native | активный пресет iMMERSE_D3D9_Safe.ini",
                "RTGI включена в пресетах: iMMERSE_DXVK_Full.ini: 0",
                "ни разу -> критерий этой меркой не судится"],
        counts={"живой профиль (LOCALAPPDATA)": 1},
        forbid=["ИСКЛЮЧЕНИЕ", "Traceback", "домен не прочитан", "снимок --stage без поля",
                "ни один PNG не разобран", "новых снимков нет",
                "НЕТ ФАЙЛА -> игра с ReShade ещё не запускалась", "вне полосы",
                "PresetPath в ini не прочитан", "смешанный статус"])


def restore(keep):
    a.FPS_FILE, a.spx.SHOT_DIR, a.spx.INI = keep


CASES = (("настоящий прогон", case_legit), ("возврат страховки 12:42", case_strahovka),
         ("логи равны снимку --stage", case_stage_eq),

         ("ReShade.log возвращён при свежем mtime", case_reshade_restored),
         ("зонд унёс носитель из корня в сеанс", case_displaced_probe),
         ("логи старше раскладки + мой зонд", case_old_and_probe),
         ("снимка --stage нет (мера молчит)", case_no_stage),
         ("полное утро: все девять блоков", case_full_morning))


def real_hash():
    out = {}
    for fn in ("d3d9.dll", "ReShade.ini"):
        p = os.path.join(REAL, fn)
        out[fn] = a.inst.md5(p) if os.path.exists(p) else "НЕТ"
    return out


def main():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    before = real_hash()
    rows = []
    print("Репетиция --post: восемь состояний каталога (боевая (2) только читается)")
    for title, fn in CASES:
        spec = fn()
        try:
            text = spec.get("sections", sections)()
        finally:
            if spec.get("cleanup"):
                spec["cleanup"]()
        miss = [s for s in spec["expect"] if s not in text]
        hit = [s for s in spec["forbid"] if s in text]
        # Подсчёт, а не наличие: блок, напечатанный дважды (мой первый прогон восьмого случая
        # показывал сейвы под заголовком fps), подстрокой не ловится.
        for sub, want in spec.get("counts", {}).items():
            got = text.count(sub)
            if got != want:
                miss.append(f"подсчёт «{sub}»: ожидалось {want}, в выводе {got}")
        ok = not miss and not hit
        rows.append((title, ok, miss, hit))
        print(f"\n=== {title}: {'OK' if ok else 'ПРОВАЛ'}")
        print(text)
        if miss:
            print("  НЕ НАЙДЕНО ожидаемого: " + "; ".join(miss))
        if hit:
            print("  НАЙДЕНО запрещённое: " + "; ".join(hit))
    after = real_hash()
    drift = [k for k in before if before[k] != after[k]]
    print(f"\n--- состояние боевой (2) не тронуто: {len(drift)} расхождений "
          f"(d3d9.dll {before['d3d9.dll'][:12]}, ReShade.ini {before['ReShade.ini'][:12]})")
    good = len([r for r in rows if r[1]])
    print(f"РЕПЕТИЦИЯ --post: {'ПРОЙДЕНА' if good == len(rows) and not drift else 'ПРОВАЛЕНА'} "
          f"({good}/{len(rows)} случаев, расхождений боевого дерева {len(drift)})")
    return 0 if good == len(rows) and not drift else 1


if __name__ == "__main__":
    sys.exit(main())
