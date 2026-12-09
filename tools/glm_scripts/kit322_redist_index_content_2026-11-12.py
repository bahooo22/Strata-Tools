#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Что реально лежит в скачанном redistrib_13.3.1.json: метаданные, число ключей, наличие
всех 11 закрепленных компонентов и их окна-записи. Это первичник для порога размера:
прежний гейт "не меньше 50000 Б" живой индекс не проходит (47914 Б), поэтому порог обязан
стать структурным, а не байтовым."""
import json
import os
import re
import sys

CACHE = r"E:\tmp\kit-ci-dry\redistrib_13.3.1.json"
PS1 = r"C:\Projects\Strata-3060Ti\engine\packaging\kit\ci\install_cuda_redist.ps1"

if not os.path.isfile(CACHE):
    print("ОТКАЗ: нет %s - индекс не скачан, мерить нечего" % CACHE)
    sys.exit(2)
raw = open(CACHE, "rb").read()
print("размер: %d Б" % len(raw))
print("первые 200 Б: %r" % raw[:200])
if b"<html" in raw[:400].lower():
    print("НАХОДКА: это HTML, а не JSON - сетевой ответ-заглушка")
    sys.exit(1)
idx = json.loads(raw.decode("utf-8-sig"))
keys = list(idx.keys())
print("верхних ключей: %d" % len(keys))
for k in ("version", "release_date", "architecture", "os"):
    if k in idx:
        print("  %s = %r" % (k, idx[k]))
meta = [k for k in keys if not isinstance(idx[k], dict)]
print("не-словарных ключей (метаданные): %d -> %s" % (len(meta), ", ".join(map(str, meta))))
comps = [k for k in keys if isinstance(idx[k], dict)]

with open(PS1, encoding="utf-8-sig") as f:
    text = f.read()
pins = dict((m.group(1), (m.group(2), m.group(3))) for m in re.finditer(
    r'^\s*"([A-Za-z0-9_]+)"\s*=\s*@\{\s*sha\s*=\s*"([0-9a-f]{64})";\s*min\s*=\s*"([^"]+)"\s*\}', text, re.M))
print("\nзакреплено компонентов: %d" % len(pins))
missing = []
badwin = []
match = []
mismatch = []
for name, (sha, minver) in pins.items():
    e = idx.get(name)
    if not isinstance(e, dict):
        missing.append(name)
        continue
    w = e.get("windows-x86_64")
    if not isinstance(w, dict):
        badwin.append(name)
        continue
    got = str(w.get("sha256", "")).lower()
    nv = "%s/%s" % (e.get("name", ""), e.get("version", ""))
    ok_sha = (got == sha)
    ok_ver = (nv == minver)
    if ok_sha and ok_ver:
        match.append(name)
    else:
        mismatch.append("%s (sha %s, версия %s; закреплено sha %s, %s)"
                        % (name, "совпал" if ok_sha else "ИНОЙ", nv, sha[:12] + "...",
                           minver if not ok_ver else "совпала"))
    print("  %-26s windows-x86_64: size=%s sha=%s rel=%s"
          % (name, w.get("size"), got[:16] + "...", os.path.basename(str(w.get("relative_path", "")))))

print("\nсовпало с индексом: %d/%d" % (len(match), len(pins)))
if missing:
    print("нет в индексе: %s" % ", ".join(missing))
if badwin:
    print("нет оконной записи: %s" % ", ".join(badwin))
for line in mismatch:
    print("РАСХОЖДЕНИЕ: %s" % line)

sizes = []
for name in pins:
    w = (idx.get(name) or {}).get("windows-x86_64") or {}
    try:
        sizes.append(int(str(w.get("size", "0"))))
    except ValueError:
        pass
if sizes:
    print("сумма всех 11 архивов: %.0f MiB" % (sum(sizes) / 1048576.0))

print("\nпорог по числу ключей: компонентов в индексе %d (метаданные отдельно)" % len(comps))
sys.exit(0 if (len(match) == len(pins) and not missing and not badwin) else 1)
