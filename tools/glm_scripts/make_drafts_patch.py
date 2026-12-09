#!/usr/bin/env python3
r"""Патч к черновикам профилей: только функциональные правки, через json, не regex.

Правила (по сверке с живыми принятыми профилями, см. drafts-vs-live.log):
  R1 all     : канон C:\Projects вместо junction E:\...\Github в exe/cwd/lib_dirs/log/before_load;
  R2 heretic : exe/cwd/lib_dirs[0] engine -> engine-q4kd (сборка с X(12)=Q4_K в STRATA_D_FMTS);
  R3 heretic : гейт RAM 20 -> 22;   R4 llmfan: гейт 18 -> 24.
  R5 all     : имя лога без префикса strata- (в черновике logs\strata-<slug>.log, в эталоне
               logs\llmfan-q5-64k.log и во всех живых оконных профилях - logs\<slug>.log;
               префикс остался только у smoke/ab-прогонов, для окон это расхождение с эталоном).

Запуск: python make_drafts_patch.py [--dir ЧЕРНОВИКИ] [--out ПАТЧ] [--apply-to КОПИЮ]
Саботаж-контроль: --selftest проверяет, что heretic-правило не трогает llmfan/hauhaucs,
что llmfan-гейт меняется, hauhaucs остаётся 18, правило идемпотентно и не портит tokenizer,
а R5 снимает префикс strata- с имени лога ровно один раз.
"""
import argparse
import difflib
import json
import pathlib
import re
import sys

JUNC = r"E:\eXample\Documents\Source\Github\Strata-3060Ti"
CANON = r"C:\Projects\Strata-3060Ti"
GATE = re.compile(r'(gate_ram\.ps1" )(\d+)')
# хвост (?!-q4kd) обязателен: без него второй проход превращал бы engine-q4kd в engine-q4kd-q4kd
ENGINE_RE = re.compile(re.escape(CANON) + r"\\engine(?!-q4kd)")


def fix(d, name):
    """Исправленный dict профиля по правилам; name - имя файла."""
    heretic = "heretic-q4km" in name
    llmfan = "llmfan-q5" in name

    def path(v):
        v = v.replace(JUNC, CANON)
        if heretic:
            v = ENGINE_RE.sub(lambda m: m.group(0) + "-q4kd", v)
        return v

    for k in ("exe", "cwd", "log"):
        if isinstance(d.get(k), str):
            d[k] = path(d[k])
    if isinstance(d.get("log"), str):
        # R5: префикс съедает имя sluga - живой профиль пишет окно по slug без него
        d["log"] = d["log"].replace(CANON + r"\harness\logs\strata-", CANON + r"\harness\logs" + "\\")
    if isinstance(d.get("lib_dirs"), list):
        d["lib_dirs"] = [path(x) for x in d["lib_dirs"]]
    if isinstance(d.get("before_load"), str):
        d["before_load"] = d["before_load"].replace(JUNC, CANON)
        want = 22 if heretic else (24 if llmfan else None)
        if want:
            d["before_load"] = GATE.sub(lambda m: m.group(1) + str(want), d["before_load"])
    return d


def render(d):
    return json.dumps(d, ensure_ascii=False, indent=2) + "\n"


def build_patch(drafts, fixed_dir=None):
    chunks, touched = [], 0
    for dp in sorted(drafts.glob("strata-*.json")):
        old_text = dp.read_text(encoding="utf-8")
        if not old_text.endswith("\n"):
            old_text += "\n"
        new_text = render(fix(json.loads(old_text), dp.name))
        if fixed_dir:
            (fixed_dir / dp.name).write_text(new_text, encoding="utf-8", newline="\n")
        if old_text == new_text:
            continue
        touched += 1
        rel = dp.as_posix()
        # splitlines() БЕЗ keepends + lineterm="": с keepends заголовки склеивались с последней
        # строкой тела и patch -p0 отваливался «malformed patch» (поймано verify_drafts_patch.py)
        chunks.append("\n".join(difflib.unified_diff(
            old_text.splitlines(), new_text.splitlines(),
            fromfile=rel, tofile=rel, lineterm="")) + "\n")
    return "".join(chunks), touched


def selftest():
    bad = 0
    base = {
        "exe": JUNC + r"\engine\build\strata-q36.exe",
        "cwd": JUNC + r"\engine",
        "tokenizer": r"D:\Strata\packs\qwen36-heretic\tokenizer",
        "lib_dirs": [JUNC + r"\engine\build", r"F:\CUDA\cuda-13.3\bin"],
        "log": JUNC + r"\harness\logs\strata-x.log",
        "before_load": 'powershell -NoProfile -ExecutionPolicy Bypass -File "'
                       + JUNC + '\\harness\\scripts\\gate_ram.ps1" 18',
    }
    blob = json.dumps(base)
    h = fix(json.loads(blob), "strata-heretic-q4km-64k.json")
    if r"engine-q4kd\build" not in h["exe"] or h["cwd"] != CANON + r"\engine-q4kd":
        print("selftest: heretic exe/cwd не исправлены"); bad += 1
    if '" 22' not in h["before_load"]:
        print("selftest: heretic-гейт не стал 22"); bad += 1
    l = fix(json.loads(blob), "strata-llmfan-q5-96k.json")
    if "engine-q4kd" in l["exe"]:
        print("selftest: heretic-правило просочилось в llmfan"); bad += 1
    if '" 24' not in l["before_load"]:
        print("selftest: llmfan-гейт не стал 24"); bad += 1
    g = fix(json.loads(blob), "strata-hauhaucs-iq4xs-64k.json")
    if '" 18' not in g["before_load"]:
        print("selftest: hauhaucs-гейт изменён без правила"); bad += 1
    if g["exe"] != CANON + r"\engine\build\strata-q36.exe":
        print("selftest: hauhaucs exe не сведён к канону"); bad += 1
    if g["log"] != CANON + r"\harness\logs\x.log":
        print(f"selftest: R5 не снял префикс strata- из имени лога, получилось {g['log']}"); bad += 1
    if fix(json.loads(json.dumps(g)), "strata-hauhaucs-iq4xs-64k.json")["log"] != g["log"]:
        print("selftest: R5 не идемпотентен (второй проход правит имя лога)"); bad += 1
    twice = fix(json.loads(json.dumps(h)), "strata-heretic-q4km-64k.json")
    if twice != h:
        print("selftest: правило не идемпотентно (второй проход меняет файл)"); bad += 1
    if "engine-q4kd" in h["tokenizer"]:
        print("selftest: путь токенизатора испорчен правилом R2"); bad += 1
    print("selftest: OK, правила точечны, идемпотентны и не пересекают модели"
          if bad == 0 else f"selftest: ПРОВАЛ кейсов {bad}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts")
    ap.add_argument("--out", default=r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\profiles-drafts-fix.patch")
    ap.add_argument("--apply-to", default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    drafts = pathlib.Path(a.dir)
    fixed = pathlib.Path(a.apply_to) if a.apply_to else None
    if fixed:
        fixed.mkdir(parents=True, exist_ok=True)
    patch, touched = build_patch(drafts, fixed)
    pathlib.Path(a.out).write_text(patch, encoding="utf-8", newline="\n")
    print(f"патч: {a.out}  байт {len(patch.encode('utf-8'))}  файлов затронуто {touched}")
    if fixed:
        print(f"исправленные копии: {fixed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
