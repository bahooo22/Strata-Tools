"""Зонд ReShade без игры: собирает и гоняет x86 D3D9-процесс рядом с d3d9.dll сборки (2).

Зачем: гейт шага 1 (FusionFix через dsound.dll) и пост-прогон шага 7.1 требуют живого запуска
GTA IV; этот зонд снимает с ReShade всё, что не зависит от игры, - загрузку dll, баннер,
поднятие аддонов, компиляцию техник активного пресета и compute-ошибки D3D9.

Якоря разбора не свои: берутся из gta4_acceptance.py (COMPUTE_ANCHOR, ADDON_DIRS), уже сверенных
с исходниками crosire/reshade@main.

Запуск:
    python gta4_d3d9_probe.py --build                 cl из VS, amd64_x86, в F:\\tmp\\g4probe
    python gta4_d3d9_probe.py --run Safe              текущий боевой пресет
    python gta4_d3d9_probe.py --run Full              проверка compute-ошибок на нативном D3D9
    python gta4_d3d9_probe.py --run Both             Safe и Full подряд
    python gta4_d3d9_probe.py --report               разбор снятых логов из каталога сеанса

Лог игры при этом не создаётся: снимается именно `ReShade.log` в корне (2), переносится в
каталог сеанса и удаляется с носителя, чтобы живой запуск дал чистый файл.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.abspath(os.path.join(HERE, "..", "2026-12-01_session"))
GAME = r"F:\Games\GTA4"
TMP = r"F:\tmp\g4probe"
SRC = os.path.join(HERE, "gta4_probe_d3d9.c")
EXE = os.path.join(TMP, "zz_probe_d3d9.exe")
GAME_EXE = os.path.join(GAME, "zz_probe_d3d9.exe")
INI = os.path.join(GAME, "ReShade.ini")
LOG = os.path.join(GAME, "ReShade.log")
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"
FALLBACK_VCVARS = r"F:\Program Files\Microsoft Visual Studio\18\Professional"

sys.path.insert(0, HERE)
import gta4_acceptance as acc  # noqa: E402
import gta4_preset_check as pc  # noqa: E402


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def find_vcvars():
    if os.path.exists(VSWHERE):
        out = subprocess.run([VSWHERE, "-latest", "-property", "installationPath"],
                             capture_output=True, text=True).stdout.strip()
        if out:
            cand = os.path.join(out, "VC", "Auxiliary", "Build", "vcvarsamd64_x86.bat")
            if os.path.exists(cand):
                return cand
    cand = os.path.join(FALLBACK_VCVARS, "VC", "Auxiliary", "Build", "vcvarsamd64_x86.bat")
    return cand if os.path.exists(cand) else None


def build():
    vcvars = find_vcvars()
    if not vcvars:
        print("vcvarsamd64_x86.bat не найден -> cl недоступен, зонд не собрать")
        return 1
    print(f"vcvars: {vcvars}")
    os.makedirs(TMP, exist_ok=True)
    shutil.copyfile(SRC, os.path.join(TMP, "zz_probe_d3d9.c"))
    bat = os.path.join(TMP, "build.bat")
    with open(bat, "w", encoding="ascii") as f:
        f.write("@echo off\r\n"
                f'call "{vcvars}" || exit /b 11\r\n'
                f"cd /d \"{TMP}\" || exit /b 12\r\n"
                "cl /nologo /W3 /O2 /MT zz_probe_d3d9.c /Fe:zz_probe_d3d9.exe "
                "/link d3d9.lib user32.lib gdi32.lib || exit /b 13\r\n")
    if os.path.exists(EXE):
        os.remove(EXE)
    run = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True, errors="replace")
    tail = (run.stdout + "\n" + run.stderr).strip().splitlines()[-12:]
    print(f"rc={run.returncode}")
    for l in tail:
        print("  " + l[:160])
    if not os.path.exists(EXE):
        return 1
    print(f"собрано: {os.path.getsize(EXE):,} Б md5={md5(EXE)[:12]}")
    return 0


def active_preset():
    with open(INI, encoding="utf-8-sig", errors="replace") as f:
        m = re.search(r"^PresetPath=(.+)$", f.read(), re.M)
    return m.group(1).strip() if m else ""


def set_preset(name):
    """Возвращает исходные байты ini, чтобы восстановить их после прогона."""
    with open(INI, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig", errors="replace")
    value = r".\reshade-shaders\Presets\%s.ini" % name
    for key in ("PresetPath", "StartupPresetPath"):
        text = re.sub(rf"^{key}=.*$", lambda m, k=key: f"{k}={value}", text, flags=re.M)
    out = text.encode("utf-8")
    if raw.startswith(b"\xef\xbb\xbf"):
        out = b"\xef\xbb\xbf" + out
    with open(INI, "wb") as f:
        f.write(out)
    return raw


def give_back(moved):
    """Возврат носителя (находка 92): вынесенный лог живого прогона обязан вернуться, если
    корень снова пуст, иначе приёмка печатает «запуска не было» по переложенному файлу."""
    if moved and os.path.exists(moved) and not os.path.exists(LOG):
        shutil.move(moved, LOG)
        print("лог прогона возвращён в (2): " + os.path.basename(moved))
        return True
    return False


def run_probe(tag, foreign_cwd=False):
    if not os.path.exists(EXE):
        print("зонд не собран -> сначала --build")
        return None
    moved = None
    if os.path.exists(LOG):
        moved = os.path.join(SESSION, f"reshade_log_moved_{int(time.time())}.log")
        shutil.move(LOG, moved)
        print("старый ReShade.log перенесён из (2) в каталог сеанса: " + os.path.basename(moved))
    before = md5(INI)
    shutil.copyfile(EXE, GAME_EXE)
    # Чужой рабочий каталог нужен одним прогоном: все пути в ReShade.ini вида `.\...`, и если они
    # разрешаются от cwd процесса, то живой запуск через оболочку запуска даст пустой список техник.
    run_cwd = TMP if foreign_cwd else GAME
    print(f"зонд в (2): {os.path.getsize(GAME_EXE):,} Б md5={md5(GAME_EXE)[:12]} (ini md5 {before[:12]}, "
          f"cwd прогона {run_cwd})")
    try:
        proc = subprocess.run([GAME_EXE], cwd=run_cwd, capture_output=True, text=True,
                              errors="replace", timeout=300)
        print(f"rc={proc.returncode}, stdout {len(proc.stdout)} Б")
        for l in proc.stdout.splitlines():
            print("  | " + l[:140])
        if proc.stderr.strip():
            print("stderr:", proc.stderr.strip()[:300])
    except subprocess.TimeoutExpired:
        print("таймаут 300 с: процесс завис (ReShade не отпускает Present?)")
        return None
    finally:
        if os.path.exists(GAME_EXE):
            os.remove(GAME_EXE)
        if INI_BACKUP is not None:
            with open(INI, "wb") as f:
                f.write(INI_BACKUP)
            print(f"ini восстановлен: md5 {md5(INI)[:12]} (был {before[:12]})")
    if not os.path.exists(LOG) and not os.path.exists(os.path.join(run_cwd, "ReShade.log")):
        print("ReShade.log НЕ создан ни в (2), ни в cwd прогона -> ReShade в этом процессе "
              "не инициализировался")
        give_back(moved)
        return None
    src = LOG if os.path.exists(LOG) else os.path.join(run_cwd, "ReShade.log")
    dst = os.path.join(SESSION, f"reshade_probe_{PROBE_TAG}_{tag}.log")
    shutil.move(src, dst)
    print(f"лог снят: {os.path.basename(dst)} {os.path.getsize(dst):,} Б (из {os.path.dirname(src)})")
    give_back(moved)
    return dst


def report(fresh=()):
    fresh_names = [os.path.basename(p) for p in fresh if p]
    names = [n for n in sorted(os.listdir(SESSION))
             if n.startswith("reshade_probe_") and n.endswith(".log") and "before_fix" not in n]
    # Свежий прогон печатается первым: в алфавитном порядке хвост вывода - это всегда старый лог,
    # и «tail» за прогонов с неалфавитным тегом читается как результат этого прогона.
    names = [n for n in fresh_names if n in names] + [n for n in names if n not in fresh_names]
    for name in names:
        path = os.path.join(SESSION, name)
        text = acc.read(path) or ""
        rows = text.splitlines()
        mark = "  <- свежий прогон" if name in fresh_names else ""
        print(f"\n=== {name}: {os.path.getsize(path):,} Б, {len(rows)} строк{mark}")
        banner = [l for l in rows if l.startswith("Running on") or "version" in l.lower()]
        for l in banner[:2]:
            print(f"  banner: {l.strip()[:140]}")
        addon = [l for l in rows if any(a in l for a in acc.ADDON_DIRS)]
        print(f"  аддон-строк {len(addon)}")
        for l in addon[:10]:
            print(f"    {l.strip()[:150]}")
        comp = [l for l in rows if acc.COMPUTE_ANCHOR in l]
        fails = [l for l in rows if "Failed to compile" in l]
        ok = [l for l in rows if "Successfully compiled" in l]
        unk = [l for l in rows if "uses unknown technique" in l]
        print(f"  скомпилировано успешно {len(ok)}, «Failed to compile» {len(fails)}, "
              f"compute-ошибок {len(comp)}, неизвестных техник {len(unk)}")
        for l in (fails + comp + unk)[:8]:
            print(f"    ! {l.strip()[:150]}")
        err = len([l for l in rows if "| ERROR |" in l])
        warn = len([l for l in rows if "| WARN" in l])
        print(f"  всего ERROR {err}, WARNING {warn}")
        for l in ok[:20]:
            print(f"    + {l.strip()[:120]}")
    return 0


INI_BACKUP = None
PROBE_TAG = "native"


def failed_files(tag):
    """Имена .fx, которые ReShade отверг в прогоне (первичник - снятый лог, а не догадка)."""
    path = os.path.join(SESSION, f"reshade_probe_{PROBE_TAG}_{tag}.log")
    if not os.path.exists(path):
        print(f"лога прогона нет: {path}")
        return set()
    out = set()
    for l in (acc.read(path) or "").splitlines():
        if "Failed to compile" in l and chr(39) in l:
            out.add(os.path.basename(l.split(chr(39))[1]))
    return out


def trim_preset(name, drop):
    """Убрать из Techniques строки @<файл>.fx для drop; TechniqueSorting не трогаем (в ней
    полный список, порядок). Возвращает (было, стало)."""
    path = os.path.join(GAME, "reshade-shaders", "Presets", name + ".ini")
    with open(path, "rb") as f:
        raw = f.read()
    shutil.copyfile(path, os.path.join(SESSION, f"preset_before_fix_{name}.ini"))
    text = raw.decode("utf-8-sig", "replace")
    m = re.search(r"^Techniques=(.*)$", text, re.M)
    if not m:
        print("строки Techniques нет")
        return 0, 0
    items = [x for x in m.group(1).split(",") if x.strip()]
    keep = [x for x in items if not any(x.endswith("@" + d) for d in drop)]
    text = text[:m.start(1)] + ",".join(keep) + text[m.end(1):]
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))
    return len(items), len(keep)


def main():
    global INI_BACKUP, PROBE_TAG
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--run", choices=("Safe", "Full", "Both", "CompleteRT"))
    ap.add_argument("--fix", help="убрать из пресета техники файлов, проваленных в снятом логе, и "
                                  "перепроверить прогоном (Safe | Full | CompleteRT)")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--tag", default="native", help="подпись в имени лога: native | dxvk")
    ap.add_argument("--foreign-cwd", action="store_true",
                    help="крутить зонд с рабочим каталогом " + TMP + " вместо корня (2): мерка на то, "
                         "зависят ли относительные пути из ReShade.ini от cwd процесса")
    a = ap.parse_args()
    PROBE_TAG = a.tag
    preset_of = {"Safe": "iMMERSE_D3D9_Safe", "Full": "iMMERSE_DXVK_Full",
                 "CompleteRT": "CompleteRT_Screenshot"}
    if a.fix:
        name = preset_of[a.fix]
        drop = failed_files(a.fix)
        if not drop:
            print("проваленных файлов в логе нет -> править нечего")
            return report()
        before, after = trim_preset(name, drop)
        print(f"{name}: техник было {before}, стало {after}; убрано по файлам: {', '.join(sorted(drop))}")
        INI_BACKUP = set_preset(name)
        print(f"активный пресет на прогон: {active_preset()}")
        return report([run_probe(a.fix + ("_foreignCWD" if a.foreign_cwd else ""), a.foreign_cwd)])
    if a.build:
        rc = build()
        if rc or not a.run:
            return rc
    if a.run:
        want = {"Safe": [("Safe", preset_of["Safe"])], "Full": [("Full", preset_of["Full"])],
                "CompleteRT": [("CompleteRT", preset_of["CompleteRT"])],
                "Both": [("Safe", preset_of["Safe"]), ("Full", preset_of["Full"])]}[a.run]
        dsts = []
        for tag, name in want:
            print(f"\n--- прогон {name} ---")
            INI_BACKUP = None
            pr = os.path.join(GAME, "reshade-shaders", "Presets", name + ".ini")
            if not os.path.exists(pr):
                print(f"пресета нет: {pr}")
                continue
            print(f"активный пресет до правки: {active_preset()}")
            INI_BACKUP = set_preset(name)
            print(f"активный пресет на прогон: {active_preset()} "
                  f"({os.path.getsize(pr):,} Б, включено техник "
                  f"{len(pc.ids(acc.read(pr), 'Techniques'))})")
            dsts.append(run_probe(tag + ("_foreignCWD" if a.foreign_cwd else ""), a.foreign_cwd))
        return report(dsts)
    if a.report:
        return report()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
