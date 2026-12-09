#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Сверка закреплённых sha256 redist-компонентов с ЖИВЫМ индексом NVIDIA.

Зачем: основной поток install_cuda_redist.ps1 сравнивает образ из индекса с пином и при
расхождении отказывается качать (rc=1). Значит неверный пин роняет job с шагом "Тулчейн CUDA"
до компиляции. Самая дешёвая проверка, которую можно сделать локально, - ровно этот шаг:
скачать индекс (единицы МеБ) и сверить его с реестром пинов. Скрипт не пересказывает вывод
CI-скрипта, а читает реестр из файла и сверяет его с сетью.

Выход: 0 - все пины совпали и живой индекс проходит гейт пригодности CI-скрипта;
1 - есть расхождения (или не прошёл саботаж-контроль);
2 - вход неверен (нет файла, индекс не скачан или неразбираем) = "проверка не состоялась".
"""
import json
import os
import re
import sys
import urllib.request

PS1 = r"C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\install_cuda_redist.ps1"
BASE = "https://developer.download.nvidia.com/compute/cuda/redist"
VERSION = "13.3.1"
OUT_DIR = r"E:\tmp\kit-ci-dry"
CACHE = os.path.join(OUT_DIR, "redistrib_%s.json" % VERSION)
MIN_COMPONENTS = 20


def die(msg, code=2):
    print("ОТКАЗ: " + msg)
    sys.exit(code)


def parse_pins(text):
    # Строка реестра:  "cuda_crt"  = @{ sha = "9227..."; min = "cuda_crt/13.3.73" }
    pat = re.compile(
        r'^\s*"([A-Za-z0-9_]+)"\s*=\s*@\{\s*sha\s*=\s*"([0-9a-f]{64})";\s*min\s*=\s*"([^"]+)"\s*\}',
        re.M)
    pins = {m.group(1): (m.group(2), m.group(3)) for m in pat.finditer(text)}
    if len(pins) < 9:
        die("из файла вычитано пинов %d (ждём не меньше 9) - реестр прочитан неверно" % len(pins))
    return pins


def parse_defaults(text):
    lists = {}
    for name in ("NEED_BUILD", "NEED_PROOF", "NEED_RUNTIME"):
        m = re.search(r"^\$" + name + r"\s*=\s*@\((.*?)\)", text, re.M | re.S)
        if not m:
            die("массив $%s не найден - состав компонентов не вычитан" % name)
        lists[name] = re.findall(r'"([^"]+)"', m.group(1))
        if not lists[name]:
            die("$%s пуст - состав не вычитан" % name)
    default = lists["NEED_BUILD"] + lists["NEED_PROOF"] + lists["NEED_RUNTIME"]
    return default, lists


def load_index():
    if not os.path.isdir(OUT_DIR):
        os.makedirs(OUT_DIR)
    url = "%s/redistrib_%s.json" % (BASE, VERSION)
    req = urllib.request.Request(url, headers={"User-Agent": "strata-kit-ci-audit/1.0"})
    data = None
    last = None
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
            break
        except Exception as e:
            last = e
    if data is None:
        die("индекс не скачан (%s): %s" % (url, last))
    with open(CACHE, "wb") as f:
        f.write(data)
    try:
        idx = json.loads(data.decode("utf-8-sig"))
    except Exception as e:
        die("индекс %d Б не разбирается как JSON: %s" % (len(data), e))
    if not isinstance(idx, dict):
        die("индекс разобран не в словарь (%d Б)" % len(data))
    # Порог берём по числу компонентов, а не по байтам: живой redistrib_13.3.1.json весит
    # 47914 Б, и прежний байтовый гейт ">= 50000" в install_cuda_redist.ps1 отклоняет его,
    # хотя индекс полный. Байты печатаем как факт, решение - по структуре.
    comps = len([k for k, v in idx.items() if isinstance(v, dict)])
    if comps < MIN_COMPONENTS:
        die("индекс %d Б, компонентов %d (ждём >= %d) - разбор несостоятелен"
            % (len(data), comps, MIN_COMPONENTS))
    return idx, len(data)


def ci_gate(text):
    """Как именно CI-скрипт решает, что индекс пригоден.

    До 12.11 это был байтовый порог (`if ($bytes -lt N)`) - он отбраковывал живой полный индекс
    47914 Б, то есть шаг "Тулчейн CUDA" прерывался до первого скачивания. После - структурный:
    метка релиза и число компонентов. Мера подстраивается под то, что в файле сейчас, чтобы одно
    и то же средство ловило и прежний дефект, и регрессию нового.

    Возвращает (стиль, порог): ("byte", N), ("struct", M) или ("none", 0).
    """
    m = re.search(r'\$bytes\s*-\s*lt\s*(\d+)', text)
    if m:
        return ("byte", int(m.group(1)))
    m2 = re.search(r'\$comps\.Count\s+-lt\s*(\d+)', text)
    if m2:
        return ("struct", int(m2.group(1)))
    return ("none", 0)


def check_gate(style, threshold, idx, nbytes):
    """Сверка живого индекса с тем гейтом пригодности, который в CI-скрипте стоит сейчас.

    Возвращает список жалоб (пусто = индекс годен) и человекочитаемую формулировку проверки.
    Байтовый стиль заведомо проваливается на живом индексе 47914 Б - это и есть прежний дефект,
    мера обязана его показывать, а не прятать.
    """
    comps = len([k for k, v in idx.items() if isinstance(v, dict)])
    label = str(idx.get("release_label", ""))
    if style == "byte":
        w = "гейт пригодности (байтовый, порог %d Б, индекс %d Б)" % (threshold, nbytes)
        if nbytes < threshold:
            return ["CI требует >= %d Б, живой индекс %d Б -> Save-Index отдаёт null, "
                    "шаг 'Тулчейн CUDA' прерывается с rc=2" % (threshold, nbytes)], w
        return [], w
    w = "гейт пригодности (структурный: метка релиза + не меньше %d компонентов, в индексе %d)" \
        % (threshold, comps)
    fails = []
    if label != VERSION:
        fails.append("release_label в индексе '%s', CI ждёт '%s'" % (label, VERSION))
    if comps < threshold:
        fails.append("компонентов %d, CI требует не меньше %d" % (comps, threshold))
    return fails, w


def flip_last(hexstr):
    """Порт ровно одного шестнадцатеричного разряда. Прежняя мутация ("0" + хвост) для пина,
    начинающегося с 0 (cuda_cuobjdump), давала исходное значение - саботаж-контроль это поймал,
    и с тех пор порт обязан быть невырожденным."""
    if not hexstr:
        return "f"
    last = hexstr[-1]
    return hexstr[:-1] + ("0" if last != "0" else "1")


def check_one(idx, name, sha, minver, mutate=False):
    """Возвращает (жалобы, размер, relative_path, "ключ/версия" из индекса).

    mutate=True намеренно портит ожидаемый хеш - саботаж-контроль: сверка обязана различать
    совпадение и несовпадение, иначе зелёный прогон ничего не доказывает.
    """
    want = flip_last(sha) if mutate else sha
    entry = idx.get(name)
    if not isinstance(entry, dict):
        return ["нет компонента '%s' в индексе" % name], 0, "", ""
    w = entry.get("windows-x86_64")
    if not isinstance(w, dict):
        return ["у '%s' нет записи windows-x86_64" % name], 0, "", ""
    got = str(w.get("sha256", "")).lower()
    # Пин min = "<ключ индекса>/<version>": сверяем именно так. Поле name в индексе -
    # человекочитаемое ("CUDA NVCC"), оно не является идентификатором и годится только как факт.
    nv = "%s/%s" % (name, entry.get("version", ""))
    rp = str(w.get("relative_path", ""))
    complaints = []
    if not got:
        complaints.append("пустой sha256 в индексе")
    elif got != want:
        complaints.append("расхождение sha256: индекс %s, ждём %s" % (got, want))
    if nv != minver:
        complaints.append("версия в индексе %s, закреплено %s" % (nv, minver))
    if not rp.startswith(name + "/"):
        complaints.append("relative_path '%s' не под каталогом '%s'" % (rp, name))
    try:
        size = int(str(w.get("size", "0")))
    except ValueError:
        size = 0
    if size <= 0:
        complaints.append("size='%s' нечитаем" % w.get("size"))
    return complaints, size, rp, nv


def main():
    if not os.path.isfile(PS1):
        die("нет файла %s" % PS1)
    with open(PS1, encoding="utf-8-sig") as f:
        text = f.read()
    pins = parse_pins(text)
    default, lists = parse_defaults(text)
    print("реестр пинов: %d записей; по умолчанию: %d компонента из %s"
          % (len(pins), len(default), ", ".join(sorted(lists))))

    idx, nbytes = load_index()
    print("индекс: %d Б, верхних ключей %d, файл %s" % (nbytes, len(idx), CACHE))

    # Гейт пригодности индекса проверяем первым: если живой индекс его не проходит, job падает
    # до сверки пинов, и все "ok" ниже были бы недостижимы.
    bad = 0
    checked = 0
    total_mib = 0.0
    style, threshold = ci_gate(text)
    if style == "none":
        die("в CI-скрипте не вычитан ни байтовый (`$bytes -lt N`), ни структурный "
            "(`$comps.Count -lt M`) критерий пригодности индекса - проверка не состоялась", 2)
    gate_fails, gate_label = check_gate(style, threshold, idx, nbytes)
    if gate_fails:
        print("ПРОВАЛ %s: %s" % (gate_label, "; ".join(gate_fails)))
        bad += 1
    else:
        print("ok   %s" % gate_label)

    for name in default:
        if name not in pins:
            print("ПРОВАЛ %s: компонента нет в реестре пинов" % name)
            bad += 1
            checked += 1
            continue
        sha, minver = pins[name]
        complaints, size, rp, nv = check_one(idx, name, sha, minver)
        checked += 1
        total_mib += size / 1048576.0
        if complaints:
            bad += 1
            print("ПРОВАЛ %s: %s" % (name, "; ".join(complaints)))
        else:
            print("ok   %-26s %8.1f MiB  %-24s %s"
                  % (name, size / 1048576.0, nv, os.path.basename(rp)))

    print("сверено: %d, сумма архивов: %.0f MiB, расхождений: %d" % (checked, total_mib, bad))

    print("-- саботаж-контроль: ждём жалобу на sha256 при испорченном пине --")
    sab = 0
    for name in default:
        if name not in pins:
            continue
        sha, minver = pins[name]
        complaints, _, _, _ = check_one(idx, name, sha, minver, mutate=True)
        if not any("sha256" in c for c in complaints):
            print("ПРОВАЛ саботажа %s: подменённый хеш не пойман (%s)" % (name, complaints))
            sab += 1
    if sab:
        die("саботаж-контроль не прошёл (%d) - мера нечестная" % sab, 1)
    print("саботаж-контроль: %d/%d испорченных пинов пойманы" % (checked, checked))

    if bad:
        print("ИТОГ: REDIST GATE MISMATCH (%d расхождений) - CI упадёт на шаге тулчейна" % bad)
        sys.exit(1)
    print("ИТОГ: REDIST OK (гейт пригодности %s + %d/%d sha256 совпали с живым индексом %s)"
          % (style, checked, checked, VERSION))
    sys.exit(0)


if __name__ == "__main__":
    main()
