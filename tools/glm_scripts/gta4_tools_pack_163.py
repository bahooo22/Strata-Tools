# -*- coding: utf-8 -*-
"""Упаковка проверенных инструментов по семьям в glm/gta/<семья>.

Рабочее дерево glm/scripts остаётся носителем записи (там живые прогоны);
в семью ложится копия, из которой убрана зависимость от монтажного каталога
E:\\tmp, чтобы архивный инструмент запускался сам по себе.

Режимы:
  --plan    что попадает в каждую семью, байты, где есть якорь E:\\tmp
  --apply   скопировать, починить якорь, сверить md5, записать манифест
  --verify  архив против рабочего дерева: равны / старше / переписан
  --selftest синтетика: 1 якорь -> правка, 2 якоря -> отказ, повтор -> тот же md5
"""
import hashlib
import json
import os
import re
import shutil
import sys

GLM = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
SRC = os.path.join(GLM, "scripts")
DST = os.path.join(GLM, "gta")
SESSION = os.path.join(GLM, "2026-12-02_session")
MANIFEST = os.path.join(SESSION, "gta4_163_manifest.json")

FAMILIES = {
    "open4": [r"^gta4_oiv_", r"^gta4_openiv", r"^gta4_gxt_txt", r"^gta4_control_bytes"],
    "imny": [r"^gta4_imny", r"^gta4_interiors", r"^gta4_batchB", r"^gta4_insurance_fresh"],
    "reshade": [r"^gta4_reshade", r"^gta4_preset", r"^gta4_shot", r"^gta4_fps", r"^gta4_rtgi",
                # 248: меры живого прогона лежали в gta/reshade ручными копиями без якоря
                # всех семей, поэтому verify не мог сойтись - зарегистрированы в семье
                r"^gta4_(ab_menu_212|audio_probe_237|carrier_240|dialog_222|hang_226)",
                r"^gta4_(input_218|input_channel_223|keybd_224|overlay_239|overlay_hang_229)",
                r"^gta4_(play_228|saves_shared_234|softness_215|tree_diff_233|world_230)",
                r"^gta4_world_ab_244",
                r"^gta4_(focus_251|hotkey_249|motion_250|refuse_252)",
                # 248: gta4_ab_menu_212 и gta4_input_218 импортируют gta4_drive_204, а он
                # и его лист gta4_live_203b лежали только в E:\tmp - архив не запускался.
                r"^gta4_(drive_204|live_203b)\."],
    "patch": [r"^gta4_patch", r"^gta4_ffcfg", r"^gta4_d3d9", r"^gta4_reset_ab",
              # 248: зонды, которые приёмка и d3d9-цепочка импортируют из чужой папки
              r"^gta4_(layer_probe|pe_probe)\."],
    "accept": [r"^gta4_acceptance", r"^gta4_plan_audit", r"^gta4_doc_refs", r"^gta4_report",
               # 248: сам упаковщик был первичником в E:\tmp, и правка его зеркала
               # терялась при следующем --apply - первичник переехал в scripts/
               r"^gta4_tools_pack",
               # 248: эти пять модулей приёмка импортирует, но в семью они не ложились
               r"^gta4_(asi_probe|copies_inventory|dxvk_preflight|route|saves)\."],
}

EXTRA = {
    "open4": ["gta4_gxt_txt_161.py", "gta4_oiv_build_162.py", "gta4_openiv_menus_162.py",
            "gta4_oiv_pkg_drive_164.py", "gta4_oiv_win_shot_165.py",
            "gta4_oiv_pkg_click_166.py", "gta4_oiv_verify_167.py"],
    "imny": ["gta4_backup_chain_168.py"],
}
EXTRA_SRC = r"E:\tmp"

ALL_FAMILIES_ANCHOR = b'sys.path.extend(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), _f) for _f in os.listdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))'
TMP_ANCHOR = b'sys.path.insert(0, r"E:\\tmp")'
# соседняя семья open4 держит общий модуль gta4_oiv_tb_census; для файлов самой
# семьи эта же форма разрешается в собственную папку
# якорь добавляет ВСЕ семьи: кросс-семейные импорты (accept -> reshade, open4 -> общий модуль)
# из собственной папки не резолвятся - находка 173, поймана запуском уложенного
# gta4_acceptance.py: ModuleNotFoundError: No module named gta4_reshade_install
LOCAL_ANCHOR = b'sys.path.extend(os.path.join(os.path.dirname(os.path.dirname(__file__)), _f) for _f in os.listdir(os.path.dirname(os.path.dirname(__file__))))'


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def families(src=None):
    src = src or SRC
    names = sorted(n for n in os.listdir(src) if n.endswith(".py"))
    out = {fam: [] for fam in FAMILIES}
    for name in names:
        for fam, pats in FAMILIES.items():
            if any(re.match(p, name) for p in pats):
                out[fam].append((name, os.path.join(src, name)))
                break
    if src == SRC:
        for fam, extra in EXTRA.items():
            for name in extra:
                p = os.path.join(EXTRA_SRC, name)
                if not os.path.exists(p):
                    print("  нет сеансового носителя: " + p)
                    continue
                out[fam].append((name, p))
    for fam in out:
        seen, uniq = set(), []
        for name, p in out[fam]:
            if name in seen:
                print("  дубль имени, оставлен носитель scripts: " + name)
                continue
            seen.add(name)
            uniq.append((name, p))
        out[fam] = uniq
    return {fam: v for fam, v in out.items() if v}


def module_index(fam_map):
    """имя модуля -> семья: нужно, чтобы понять, кто тянет соседа."""
    mods = {}
    for fam, names in fam_map.items():
        for name, _path in names:
            if name.endswith('.py'):
                mods[name[:-3]] = fam
    return mods


def imports_of(data):
    out = []
    for line in data.decode("utf-8", "replace").splitlines():
        s = line.strip()
        if not (s.startswith("import ") or s.startswith("from ")):
            continue
        out.append(s.split()[1].split('.')[0])
    return out


def needs_cross(data, fam, mods):
    for w in imports_of(data):
        other = mods.get(w)
        if other and other != fam:
            return True
    return False


def repair(data, cross=False):
    """Возвращает (байты, статус). Старый якорь E:	mp чинится только при ровно одном
    вхождении и наличии import os; кросс-семейному файлу добавляется якорь всех семей."""
    out, status = data, u'чист'
    n = data.count(TMP_ANCHOR)
    if n > 1:
        return data, "ПРОПУСК: якорей %d" % n
    if n == 1:
        # 248: проверка была строкой «ровно import os» и отвергала gta4_drive_204 с
        # `import os, sys, time, ...` - os там связан, значит этого достаточно.
        if not re.search(rb"^import os\b", data, re.M):
            return data, "ПРОПУСК: нет import os"
        out = out.replace(TMP_ANCHOR, LOCAL_ANCHOR, 1)
        status = u'починен'
    if cross and ALL_FAMILIES_ANCHOR not in out:
        # вставка после последней sys.path.insert(0, ...): соседний импорт исполняется сразу за ней
        parts = out.split(bytes([10]))
        last = -1
        for k, l in enumerate(parts):
            if l.startswith(b'sys.path.insert(0, '):
                last = k
        if last < 0:
            return data, u'ПРОПУСК: нет sys.path.insert для вставки'
        parts.insert(last + 1, ALL_FAMILIES_ANCHOR)
        out = bytes([10]).join(parts)
        status = u'починен' if status == u'починен' else u'добавлен якорь семей'
    return out, status


def plan(src=None):
    problems, total = [], 0
    for fam, names in sorted(families(src).items()):
        size = 0
        anchored = 0
        for name, path in names:
            b = open(path, "rb").read()
            size += len(b)
            total += len(b)
            if b.count(TMP_ANCHOR):
                anchored += 1
            if b.count(TMP_ANCHOR) > 1:
                problems.append("%s: якорей %d" % (name, b.count(TMP_ANCHOR)))
        print("%-8s файлов %2d  байт %9d  с якорем E:\\tmp %d" % (fam, len(names), size, anchored))
    print("ИТОГО байт %d" % total)
    print("проблем: %d" % len(problems))
    for x in problems:
        print("  " + x)
    return len(problems)


def apply_fam(src=None, dst=None, log=None, mods=None):
    src = src or SRC
    dst = dst or DST
    moved, skipped, manifest, repaired = 0, [], [], 0
    mods = mods if mods is not None else module_index(families(src))
    for fam, names in sorted(families(src).items()):
        target = os.path.join(dst, fam)
        os.makedirs(target, exist_ok=True)
        for name, path in names:
            data = open(path, "rb").read()
            if not data:
                skipped.append("%s: пустой вход" % name)
                continue
            try:
                compile(data.decode("utf-8"), name, "exec")
            except (SyntaxError, UnicodeDecodeError) as exc:
                skipped.append("%s: не компилируется (%s, строка %s)"
                               % (name, type(exc).__name__, getattr(exc, "lineno", "?")))
                continue
            new, status = repair(data, needs_cross(data, fam, mods))
            out = os.path.join(target, name)
            before = md5(out) if os.path.exists(out) else "-"
            open(out, "wb").write(new)
            if open(out, "rb").read() != new:
                return 2, "не записан байт-в-байт: " + out
            if status.startswith("ПРОПУСК"):
                skipped.append("%s: %s" % (name, status))
            elif status == "починен":
                repaired += 1
            manifest.append({"fam": fam, "name": name, "src": md5(path), "dst": md5(out),
                             "size": len(new), "state": status, "prev": before})
            moved += 1
    if log:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        json.dump(manifest, open(log, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("файлов в семьях: %d, починено якорей: %d" % (moved, repaired))
    for m in manifest:
        if m["state"] == "починен":
            print("  %-34s %s -> %s" % (m["name"], m["src"], m["dst"]))
    for s in skipped:
        print("  пропуск " + s)
    print("манифест: %s" % (log or "не писался"))
    if skipped:
        print("ПРОБЛЕМА: %d файлов пропущено" % len(skipped))
        return 2, None
    return 0, None


def extra_mods():
    """Модули монтажного каталога: если их импорт встречает упакованный файл, значит
    в архив легла копия, которая без E:\\tmp не работает (находка 248)."""
    if not os.path.isdir(EXTRA_SRC):
        return set()
    return set(n[:-3] for n in os.listdir(EXTRA_SRC) if n.endswith('.py'))


def import_problems(dst=None, src=None):
    """Гейт функциональной разрешённости, а не равенства байтов (находка 173): уложенный
    gta4_acceptance.py был побайтно верен и падал ModuleNotFoundError, потому что импорт
    соседней семьи не резолвится из собственной папки."""
    dst = dst or DST
    mods = {}
    for fam in sorted(os.listdir(dst)):
        d = os.path.join(dst, fam)
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            if n.endswith(".py") and not n.startswith("__"):
                mods[n[:-3]] = fam
    anchor = b"sys.path.extend(os.path.join(os.path.dirname"
    bad, cross, unpacked = [], 0, []
    primaries = set(n[:-3] for n in os.listdir(src or SRC) if n.endswith('.py'))
    for stem, fam in sorted(mods.items()):
        raw = open(os.path.join(dst, fam, stem + '.py'), 'rb').read()
        data = raw.decode("utf-8", "replace")
        for line in data.splitlines():
            s = line.strip()
            if not (s.startswith("import ") or s.startswith("from ")):
                continue
            word = s.split()[1].split('.')[0]
            other = mods.get(word)
            if other and other != fam:
                cross += 1
                if anchor not in raw:
                    bad.append("%s/%s -> %s/%s: якоря всех семей нет"
                                 % (fam, stem, other, word))
            elif not other and (word in primaries or word in extra_mods()):
                # 248: импорт есть, а модуля в архиве нет - побайтная сверка этого не видела,
                # и уложенная копия падала ModuleNotFoundError (gta4_drive_204, gta4_live_203b).
                unpacked.append("%s/%s -> %s: первичник не упакован в семью"
                                % (fam, stem, word))
    for x in sorted(set(unpacked)):
        print(u"  ПРОБЛЕМА: " + x)
    print(u'кросс-семейных импортов: %d, неразрешённых: %d, неупакованных импортов: %d'
          % (cross, len(bad), len(set(unpacked))))
    bad = bad + sorted(set(unpacked))
    for x in bad:
        print(u"  " + x)
    return bad


def verify(src=None, dst=None):
    src = src or SRC
    dst = dst or DST
    same, repaired, stale, missing = 0, 0, [], []
    fam_map = families(src)
    # 248: ожидание считается тем же ремонтом, что и запись: apply передаёт needs_cross,
    # а repair(data) по умолчанию якорь всех семей не добавляет - меря краснила
    # собственный корректный текст (4 файла вечно «разошлись»).
    mods = module_index(fam_map)
    for fam, names in sorted(fam_map.items()):
        for name, path in names:
            a, b = path, os.path.join(dst, fam, name)
            if not os.path.exists(b):
                missing.append(fam + "/" + name)
                continue
            da, db = open(a, "rb").read(), open(b, "rb").read()
            expect, _ = repair(da, needs_cross(da, fam, mods))
            # 248: порядок проверки важен - копия, побайтно равная первичнику, но без
            # полагенного ремонта, не должна засчитываться как «равен».
            if db == expect:
                if db == da:
                    same += 1
                else:
                    repaired += 1
            else:
                stale.append("%s/%s архив %s носитель %s" % (fam, name, md5(b), md5(a)))
    print("побайтно равны: %d, с починенным якорем: %d" % (same, repaired))
    print("нет в архиве: %d, разошлись: %d" % (len(missing), len(stale)))
    for x in missing + stale:
        print("  " + x)
    bad = import_problems(dst, src)
    rc = 0 if not missing and not stale and not bad else 2
    print("проблем: %d" % (len(missing) + len(stale) + len(bad)))
    return rc


def selftest():
    box = r"E:\tmp\gta4_163_sf"
    src, dst = os.path.join(box, "src"), os.path.join(box, "dst")
    shutil.rmtree(box, ignore_errors=True)
    os.makedirs(src)
    head = b"# -*- coding: utf-8 -*-\nimport os\nimport sys\n\n"
    open(os.path.join(src, "gta4_oiv_one.py"), "wb").write(
        head + TMP_ANCHOR + b"\nimport gta4_oiv_tb_census as cb\n")
    open(os.path.join(src, "gta4_oiv_two.py"), "wb").write(
        head + TMP_ANCHOR + b"\n" + TMP_ANCHOR + b"\n")
    open(os.path.join(src, "gta4_oiv_noos.py"), "wb").write(
        b"# -*- coding: utf-8 -*-\nimport sys\n\n" + TMP_ANCHOR + b"\n")
    open(os.path.join(src, "gta4_oiv_tb_census.py"), "wb").write(b"# helper\nVALUE = 1\n")
    checks, ok = [], 0
    # 1: правка при одном якоре
    data = open(os.path.join(src, "gta4_oiv_one.py"), "rb").read()
    new, st = repair(data)
    good = st == "починен" and LOCAL_ANCHOR in new and TMP_ANCHOR not in new
    checks.append(("один якорь починен", good))
    # 2: отказ при двух якорях (класс 112c)
    data = open(os.path.join(src, "gta4_oiv_two.py"), "rb").read()
    new, st = repair(data)
    checks.append(("два якоря -> отказ", st.startswith("ПРОПУСК") and new == data))
    # 3: отказ без import os
    data = open(os.path.join(src, "gta4_oiv_noos.py"), "rb").read()
    new, st = repair(data)
    checks.append(("нет import os -> отказ", st.startswith("ПРОПУСК") and new == data))
    # 4: чистый файл не трогается
    data = b"print(1)\n"
    new, st = repair(data)
    checks.append(("без якоря не тронут", st == "чист" and new == data))
    # 5: идемпотентность по md5 второго прогона
    apply_fam(src, dst)
    a = md5(os.path.join(dst, "open4", "gta4_oiv_one.py"))
    apply_fam(src, dst)
    b = md5(os.path.join(dst, "open4", "gta4_oiv_one.py"))
    checks.append(("второй прогон тот же md5", a == b))
    # 6: рабочий носитель не тронут правками
    checks.append(("рабочее дерево целено",
                   open(os.path.join(src, "gta4_oiv_one.py"), "rb").read() == head + TMP_ANCHOR + b"\nimport gta4_oiv_tb_census as cb\n"))
    # 7: негативный контроль гейта компилируемости
    open(os.path.join(src, "gta4_oiv_broken.py"), "wb").write(b"x = '''\nunterminated\n")
    rc, _ = apply_fam(src, dst)
    checks.append(("сломанный синтаксис отвергнут",
                   rc == 2 and not os.path.exists(os.path.join(dst, "open4", "gta4_oiv_broken.py"))))
    # 8: кросс-семейный импорт (находка 173): побайтное равенство не означало работоспособность
    NLB = bytes([10])
    mods173 = {'mod_a': 'aa', 'mod_b': 'bb'}
    src173 = (b'import os' + NLB + b'import sys' + NLB + NLB
              + b'sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))' + NLB + b'import mod_b')
    fixed, st = repair(src173, needs_cross(src173, "aa", mods173))
    checks.append((u'чужой импорт получает якорь всех семей',
                   ALL_FAMILIES_ANCHOR in fixed and st != u'чист'))
    again, st_again = repair(fixed, needs_cross(fixed, 'aa', mods173))
    checks.append((u'второй прогон якорь не дублирует', again == fixed))
    naked = b'import os' + NLB + b'import mod_b' + NLB
    out2, st2 = repair(naked, needs_cross(naked, 'aa', mods173))
    checks.append((u'нет sys.path.insert -> ПРОПУСК, не тихая порча',
                   st2.startswith('ПРОПУСК') and out2 == naked))
    # 9 (248): verify обязан сходиться с apply на кросс-семейном импорте
    srcx, dstx = os.path.join(box, "srcx"), os.path.join(box, "dstx")
    shutil.rmtree(srcx, ignore_errors=True)
    shutil.rmtree(dstx, ignore_errors=True)
    os.makedirs(srcx)
    open(os.path.join(srcx, "gta4_reshade_consumer.py"), "wb").write(
        head + TMP_ANCHOR + NLB
        + b'sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))'
        + NLB + b'import gta4_openiv_probe as op' + NLB)
    open(os.path.join(srcx, "gta4_openiv_probe.py"), "wb").write(b"# helper\nVALUE = 1\n")
    apply_fam(srcx, dstx)
    checks.append((u'verify после apply даёт 0 проблем', verify(srcx, dstx) == 0))
    # 10 (248): побайтно равная, но непочиненная копия краснеет, а не засчитывается как равенство
    lazy = os.path.join(dstx, "reshade", "gta4_reshade_consumer.py")
    open(lazy, "wb").write(open(os.path.join(srcx, "gta4_reshade_consumer.py"), "rb").read())
    checks.append((u'копия без якоря всех семей -> разошлась', verify(srcx, dstx) == 2))
    # 11 (248): импорт модуля, который не попал ни в одну семью, краснеет
    srcy, dsty = os.path.join(box, "srcy"), os.path.join(box, "dsty")
    shutil.rmtree(srcy, ignore_errors=True)
    shutil.rmtree(dsty, ignore_errors=True)
    os.makedirs(srcy)
    open(os.path.join(srcy, "loose_dep.py"), "wb").write(b"VALUE = 1\n")
    open(os.path.join(srcy, "gta4_reshade_user.py"), "wb").write(
        head + TMP_ANCHOR + NLB + b'import loose_dep as ld' + NLB)
    apply_fam(srcy, dsty)
    checks.append((u'импорт не упакован в семью -> проблема', verify(srcy, dsty) == 2))
    # 12 (248): os в форме списка через запятую не считается отсутствующим
    csv = b'import os, sys, time' + NLB + NLB + TMP_ANCHOR + NLB
    new_csv, st_csv = repair(csv)
    checks.append((u'import os, sys (запятая) починен',
                   st_csv == u'починен' and LOCAL_ANCHOR in new_csv))
    for name, good in checks:
        ok += 1 if good else 0
        print("  %-30s %s" % (name, "OK" if good else "НЕТ"))
    print("самопроверка: %d/%d" % (ok, len(checks)))
    shutil.rmtree(box, ignore_errors=True)
    return 0 if ok == len(checks) else 2


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "--plan"
    if mode == "--selftest":
        sys.exit(selftest())
    if mode == "--plan":
        sys.exit(1 if plan() else 0)
    if mode == "--apply":
        rc, err = apply_fam(log=MANIFEST)
        if err:
            print("ОСТАНОВ: " + err)
        sys.exit(rc)
    if mode == "--verify":
        sys.exit(verify())
    print("неизвестный режим: " + mode)
    sys.exit(2)
