# -*- coding: utf-8 -*-
"""Сборка штатного .oiv-пакета для доливания 9 файлов ImNY в 5 контейнеров.

Находка 162: у OpenIV есть бесшовный канал записи - пакет формата 2.0 (assembly.xml +
content/<uuid>/<имя>). Первичник - образец `Радио.oiv` из поставки озвучки: в нём
`<archive path="pc\\audio\\Sfx\\radio_afro_beat.rpf" createIfNotExist="True" type="RPF7">`
и `<add source="<uuid>\\GENERAL">\\RADIO_AFRO_BEAT\\GENERAL</add>`. Идентификатор формата
IMG3 найден в OpenIV.exe рядом с IV/pc/RPF0 (search по utf-16), значит тот же механизм
работает для .img. createIfNotExist ставлю False: при неверном пути исполнитель должен
отказаться, а не создать пустой контейнер.

Режимы: --selftest формы, --insurance снимок ДО 5 контейнеров, --build сборка пакета,
--check перечитать собранный пакет.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET

GAME = r"F:\Games\GTA4"
PT2 = os.path.join(r"H:\gta4_mod\Immersive NY Beta 0.04", "ImmersiveNY pt2", "Main Mod")
SESS = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-12-02_session"
INS = r"E:\tmp\gta4_162_insurance"
OUT = os.path.join(INS, "gta4_imny_merge_162.oiv")

# (контейнер относительно корня игры, файл-источник в поставке, имя внутри контейнера)
ITEMS = [
    (r"pc\data\maps\east\bronx_e.img", os.path.join(PT2, r"east\bronx_e.img\bxe_lod_06.wtd"), "bxe_lod_06.wtd"),
    (r"pc\data\maps\east\brook_s3.img", os.path.join(PT2, r"east\brook_s3.img\bs3lod03.wtd"), "bs3lod03.wtd"),
    (r"pc\data\maps\east\brook_s3.img", os.path.join(PT2, r"east\brook_s3.img\og_bs3blk07build1.wdr"), "og_bs3blk07build1.wdr"),
    (r"pc\data\maps\east\brook_s3.img", os.path.join(PT2, r"east\brook_s3.img\og_bs3blk07station01.wdr"), "og_bs3blk07station01.wdr"),
    (r"pc\data\maps\east\brook_s3.img", os.path.join(PT2, r"east\brook_s3.img\og_bs3park.wdr"), "og_bs3park.wdr"),
    (r"pc\data\maps\east\queens_e.img", os.path.join(PT2, r"east\queens_e.img\ap_central_lod.wtd"), "ap_central_lod.wtd"),
    (r"pc\data\maps\east\queens_e.img", os.path.join(PT2, r"east\queens_e.img\ap_n_east_lod.wtd"), "ap_n_east_lod.wtd"),
    (r"pc\data\maps\manhat\manhat06.img", os.path.join(PT2, r"manhat\manhat06.img\cp_fountain_mh6.wdr"), "cp_fountain_mh6.wdr"),
    # Находка 169: здесь стоял вложенный вариант "DayL's Skyscraper Reflections" (59 681 Б). Это
    # опциональный довесок, а базовая поставка требует соседний файл того же имени (167 814 Б).
    # Мера покрытия всей поставки (gta4_imny_coverage_all.py) отличает варианты, генератор обязан
    # брать базовый, а не первый найденный.
    (r"pc\data\maps\manhat\manhat09.img",
     os.path.join(PT2, r"manhat\manhat09.img\rc_small_shps_dc9.wdr"),
     "rc_small_shps_dc9.wdr"),
]

FIX_NAMES = ["rc_small_shps_dc9.wdr"]
FIX_ITEMS = [it for it in ITEMS if it[2] in FIX_NAMES]
FIX_OUT = os.path.join(INS, "gta4_imny_fix_169.oiv")


def md5_bytes(data):
    return hashlib.md5(data).hexdigest()


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def assembly_xml(entries, pkg_id,
                 title=u"ImNY 0.04 - dolivanie 9 failov (162)",
                 desc=u"Dozalivaem 9 failov ImNY v 5 konteynerov bez otkata."):
    """entries: [(путь контейнера, uuid, имя источника, имя внутри архива)] -> assembly.xml."""
    by_arch = {}
    for arch, gid, src_name, in_name in entries:
        by_arch.setdefault(arch, []).append((gid, src_name, in_name))
    body = []
    for arch, rows in by_arch.items():
        body.append('<archive path="%s" createIfNotExist="False" type="IMG3">' % arch)
        for gid, src_name, in_name in rows:
            body.append('<add source="%s\\%s">%s</add>' % (gid, src_name, in_name))
        body.append("</archive>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<package version="2.0" id="%s" target="IV">\n'
        "<metadata>\n<name>%s</name>\n<version>\n<major>0</major>\n"
        "<minor>0</minor>\n<tag>2026-12-02</tag>\n</version>\n<author>\n<displayName>BaHooo</displayName>\n"
        "</author>\n<description><![CDATA[%s]]></description>\n"
        "</metadata>\n<colors>\n<headerBackground useBlackTextColor=\"False\">$FF23366A</headerBackground>\n"
        "<iconBackground>$FF3B5998</iconBackground>\n</colors>\n<content>\n%s\n</content>\n</package>\n"
        % (pkg_id, title, desc, "\n".join(body))
    )


def selftest():
    ok = 0
    cases = []
    xml = assembly_xml([(r"pc\data\maps\east\bronx_e.img", "{A}", "bxe_lod_06.wtd", "bxe_lod_06.wtd")], "{B}")
    cases.append((u"один архив - один add",
                  '<archive path="pc\\data\\maps\\east\\bronx_e.img" createIfNotExist="False" type="IMG3">' in xml
                  and '<add source="{A}\\bxe_lod_06.wtd">bxe_lod_06.wtd</add>' in xml))
    xml2 = assembly_xml([(r"a.img", "{A}", "f1", "f1"), (r"a.img", "{B}", "f2", "f2"),
                         (r"b.img", "{C}", "f3", r"sub\f3")], "{D}")
    cases.append((u"два архива, группировка", xml2.count("<archive ") == 2 and xml2.count("<add ") == 3))
    cases.append((u"вложенное имя сохраняется как есть", "<add source=\"{C}\\f3\">sub\\f3</add>" in xml2))
    cases.append((u"createIfNotExist=False на всех архивах", xml2.count('createIfNotExist="False"') == 2))
    cases.append((u"шапка target=IV версия 2.0", '<package version="2.0" id="{D}" target="IV">' in xml2))
    for name, good in cases:
        ok += 1 if good else 0
        print("  %s %s" % ("OK " if good else "НЕТ", name))
    missing = [(a, s) for a, s, _ in ITEMS if not os.path.exists(s)]
    print("  источников нет: %d %s" % (len(missing), [os.path.basename(s) for _, s in missing]))
    return 0 if ok == len(cases) and not missing else 2


def insurance(items=None, sfx="162"):
    items = items if items is not None else ITEMS
    os.makedirs(INS, exist_ok=True)
    rows, bad = [], 0
    for arch, _, _ in items:
        live = os.path.join(GAME, arch)
        dst = os.path.join(INS, os.path.basename(arch) + ".before-" + sfx)
        if not os.path.exists(live):
            print("  НЕТ ЖИВОГО: %s" % live); bad += 1; continue
        if os.path.exists(dst) and md5(dst) == md5(live):
            rows.append({"контейнер": arch, "страховка": dst, "байт": os.path.getsize(dst),
                         "md5": md5(dst), "переснят": "нет (уже равна)"})
            print("  уже снята и равна: %s" % os.path.basename(dst)); continue
        if os.path.exists(dst):
            print("  ЕСТЬ ДРУГАЯ СТРАХОВКА (не перезаписываю): %s" % dst); bad += 1; continue
        t0 = time.time()
        shutil.copy2(live, dst)
        same = md5(dst) == md5(live)
        rows.append({"контейнер": arch, "страховка": dst, "байт": os.path.getsize(dst),
                     "md5": md5(live), "равна": same, "сек": round(time.time() - t0, 1)})
        print("  %s -> %s Б, равна: %s" % (os.path.basename(arch), "{:,}".format(os.path.getsize(dst)), same))
        bad += 0 if same else 1
    log = os.path.join(SESS, "gta4_%s_insurance.json" % sfx)
    with open(log, "w", encoding="utf-8") as fh:
        json.dump({"снята": time.strftime("%Y-%m-%d %H:%M:%S"), "позиции": rows}, fh,
                  ensure_ascii=False, indent=1)
    tot = sum(os.path.getsize(r["страховка"]) for r in {x["страховка"]: x for x in rows}.values())
    print("страховок: %d уникальных, байт %s, проблем %d, журнал %s (%s Б)"
          % (len({r["страховка"] for r in rows}), "{:,}".format(tot), bad, log,
             "{:,}".format(os.path.getsize(log))))
    return 2 if bad else 0


def build(items=None, out=None, title=None, desc=None):
    """Пакет пишется один раз: перезапись уничтожила бы носитель того, что реально устанавливалось."""
    items = items if items is not None else ITEMS
    out = out or OUT
    if os.path.exists(out):
        print("пакет уже есть, не перезаписываю: %s (%s Б)" % (out, "{:,}".format(os.path.getsize(out))))
        return 2
    entries = []
    for arch, src, in_name in items:
        entries.append((arch, str(uuid.uuid4()).upper(), os.path.basename(src), in_name))
    os.makedirs(INS, exist_ok=True)
    kwargs = {}
    if title:
        kwargs["title"] = title
    if desc:
        kwargs["desc"] = desc
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content/PLACEHOLDER", "")
        for (arch, gid, src_name, in_name), (_, src, _) in zip(entries, items):
            zf.write(src, "content/%s/%s" % (gid, src_name))
        zf.writestr("assembly.xml", assembly_xml(entries, "{" + str(uuid.uuid4()).upper() + "}", **kwargs))
    tot_src = sum(os.path.getsize(s) for _, s, _ in items)
    print("пакет: %s (%s Б) | источников %d, байт %s"
          % (out, "{:,}".format(os.path.getsize(out)), len(items), "{:,}".format(tot_src)))
    return check(out, items)


def check(out=None, items=None):
    out = out or OUT
    items = items if items is not None else ITEMS
    if not os.path.exists(out):
        print("пакета нет")
        return 2
    zf = zipfile.ZipFile(out)
    ax = zf.read("assembly.xml").decode("utf-8")
    arch_rows = re.findall(r'<archive path="([^"]+)" createIfNotExist="([^"]+)" type="([^"]+)">', ax)
    adds = re.findall(r'<add source="([^"]+)">([^<]+)</add>', ax)
    names = set(zf.namelist())
    miss = [s for s, _ in adds if "content/" + s.replace("\\", "/") not in names]
    # Находка 169: имя записи говорит, ЧТО доливать, а вариант тела - КАК. Поэтому пакет сверяется
    # с источником по паре «контейнер <-> имя записи», а не по порядку строк в assembly.xml.
    root = ET.fromstring(ax)
    want = {(a.replace("\\", "/"), n): s for a, s, n in items}
    body_bad, nested = [], []
    for ar in root.iter("archive"):
        ap = ar.get("path").replace("\\", "/")
        for add in ar.iter("add"):
            key = (ap, add.text.strip())
            src = want.get(key)
            if src is None:
                body_bad.append("%s|%s нет в плане" % (ap, add.text.strip()))
                continue
            if os.path.relpath(src, PT2).count(os.sep) > 2:
                nested.append(os.path.basename(src))
            member = "content/" + add.get("source").replace("\\", "/")
            if member not in names:
                continue
            if md5_bytes(zf.read(member)) != md5(src):
                body_bad.append(add.text.strip())
    print("архивов %d (типы %s, createIfNotExist %s), add %d, файлов в content %d, отсутствует %d"
          % (len(arch_rows), sorted({t for _, _, t in arch_rows}), sorted({c for _, c, _ in arch_rows}),
             len(adds), len([n for n in names if n.startswith("content/") and n != "content/PLACEHOLDER"]),
             len(miss)))
    print("вложенных (опциональных) источников: %d %s" % (len(nested), nested))
    print("тел в пакете не равных источнику: %d %s" % (len(body_bad), body_bad))
    want_arch = len({a for a, _, _ in items})
    bad = (len(arch_rows) != want_arch or len(adds) != len(items) or miss or nested or body_bad)
    print("проблем: %d" % (1 if bad else 0))
    if bad:
        print("отсутствующие в zip: %s" % miss)
    return 2 if bad else 0


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--selftest" in argv:
        return selftest()
    if "--insurance" in argv:
        return insurance()
    if "--fix" in argv:
        print("--- страховка ДО под операцию 169 ---")
        rc = insurance(FIX_ITEMS, "169")
        if rc:
            return rc
        print("--- пакет 169 только с исправленным вариантом ---")
        return build(FIX_ITEMS, FIX_OUT,
                     title=u"ImNY 0.04 - pravka varianta rc_small_shps_dc9 (169)",
                     desc=u"Bazovyi variant faila vmesto opcionalnogo DayL-doveska.")
    if "--build" in argv:
        return build()
    if "--check" in argv:
        return check()
    if "--check169" in argv:
        return check(FIX_OUT, FIX_ITEMS)
    print("режимы: --selftest --insurance --build --check --fix --check169")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
