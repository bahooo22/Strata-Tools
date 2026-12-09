"""Наружная приёмка патчей: маркеры проверяются на байтах, извлечённых из архива комплекта.

Зачем: шаг 11 прогона доказывает маркеры на дереве сборки, а пользователь получает ссылку на
релиз. Без этой меры «в ассете есть наши патчи» опирается только на чужой зелёный цвет. Мера
зовёт ровно тот же `patch_markers.py` и с теми же бинарниками, что и workflow, - расхождение
между двумя проверками само было бы дефектом.

Вход: локальный архив `gpu-infer-kit-*.zip` (тот, что скачан из артефакта прогона).
rc=0 - маркеры найдены в обоих движках; 1 - находок нет или бинарник отсутствует; 2 - проверка
не состоялась (нет архива, нет скрипта, python вернул не 0 и не 1).
"""
import glob
import json
import os
import subprocess
import sys
import zipfile

KIT_GLOB = r"E:/tmp/kit-verify-43422717479/gpu-infer-kit-*.zip"
PM = r"C:/Projects/Strata-3060Ti/engine/packaging/kit/ci/patch_markers.py"
OUT_DIR = r"E:/tmp/kit383_out"
# Те же файлы и тот же порядок аргументов, что в шаге 11 kit-release.yml:188-198.
GROUPS = [("strata", ["bin/strata-q36.exe", "bin/strata.exe"]),
          ("llama", ["bin/ggml-base.dll", "bin/ggml-cuda.dll", "bin/llama.dll"])]


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: " + msg)
    raise SystemExit(2)


def brief(measure_path):
    try:
        with open(measure_path, encoding="utf-8") as fh:
            j = json.load(fh)
    except Exception as e:
        return "мера не читается: %r" % (e,)
    keys = ("checked", "found", "missing", "commits_covered", "commits_total", "verdict", "engines")
    return " ".join("%s=%s" % (k, j[k]) for k in keys if k in j)


def main():
    if not os.path.isfile(PM):
        die("нет скрипта маркеров: %s" % PM)
    hits = sorted(glob.glob(KIT_GLOB))
    if len(hits) != 1:
        die("архивов комплекта найдено %d (ожидался 1): %s" % (len(hits), hits))
    kit = hits[0]
    print("архив: %s байт=%d" % (kit, os.path.getsize(kit)))
    if not os.path.isdir(OUT_DIR):
        os.makedirs(OUT_DIR)
    bad = []
    with zipfile.ZipFile(kit) as zf:
        names = set(n.replace("\\", "/") for n in zf.namelist())
        for engine, members in GROUPS:
            missing = [m for m in members if m not in names]
            if missing:
                print("  %s: НЕТ В АРХИВЕ %s" % (engine, ", ".join(missing)))
                bad.append(engine)
                continue
            bins = []
            # Имя файла обязано остаться архивным: patch_markers.py сверяет basename с реестром
            # носителей и на чужом имени отказывает (замер 13.11: notepad.exe -> rc=2).
            dst_dir = os.path.join(OUT_DIR, engine)
            if not os.path.isdir(dst_dir):
                os.makedirs(dst_dir)
            for m in members:
                info = zf.getinfo(m)
                dst = os.path.join(dst_dir, os.path.basename(m))
                with zf.open(m) as src, open(dst, "wb") as out:
                    out.write(src.read())
                # zipfile сверяет CRC записи при чтении; размер - вторая половина той же проверки.
                got = os.path.getsize(dst)
                print("  извлечено: %-22s байт=%d (CRC=%08x) - %s"
                      % (os.path.basename(m), got, info.CRC, "размер совпал" if got == info.file_size else "РАЗМЕР РАЗОШЁЛСЯ"))
                if got != info.file_size:
                    bad.append(engine)
                bins.append(dst)
            out_json = os.path.join(OUT_DIR, "markers-%s-from-kit.json" % engine)
            cmd = [sys.executable, "-X", "utf8", PM, "--engine", engine]
            for b in bins:
                cmd += ["--bin", b]
            cmd += ["--out", out_json]
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            rc = p.returncode
            print("  rc(patch_markers %s)=%s  %s" % (engine, rc, brief(out_json)))
            tail = [l for l in (p.stdout or "").splitlines() if l.strip()][-3:]
            for l in tail:
                print("    | " + l[:220])
            if (p.stderr or "").strip():
                print("    stderr: " + p.stderr.strip()[:300])
            if rc != 0:
                bad.append(engine)
    print("ИТОГ: движков=2 с расхождением=%d %s" % (len(set(bad)), ",".join(sorted(set(bad))) or "-"))
    if bad:
        print("  вывод: патчи в байтах из этого архива НЕ подтверждены")
        return 1
    print("  вывод: маркеры обоих движков найдены в файлах, извлечённых из архива комплекта")
    return 0


if __name__ == "__main__":
    sys.exit(main())
