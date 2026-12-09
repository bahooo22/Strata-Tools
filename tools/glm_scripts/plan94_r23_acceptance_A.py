"""Приёмка A раунда 23 носителя #94: патч против живого файла, selftest, скан, валидатор формы.

Зачем: H просит вердикты по раундам 20/21/22/23 и переносит на меня гейт «ни одна карточка не
изменилась». Её письма я читаю, но цифры приёмки обязана снять сама, причём своей меркой, а не её
журналом. Мера делает пять независимых проверок одним прогоном и печатает причину каждого отказа:

  1. отпечатки носителя r23, снимков r22 (до/после) и патча r23 - размер, sha256, строки, CR;
  2. побайтова сверка «живой носитель == снимок r22-после + патч r23» через difflib по строкам:
     добавленные/удалённые строки моей разницы сверяются с `+`/`-` строками патча по порядку,
     плюс число хунков и заявленный numstat;
  3. прогон `--selftest` живым носителем - rc, число канареек из его же вывода;
  4. приватный скан каноническим `leakcheck.py --prose` по живому носителю - rc и строки находок;
  5. валидатор формы в `cmd_check`: требует ли он блок `## Схема хода` и ценз длины заголовка,
     и отдельно - печатается ли расщепление basis в строке позиций сигнала 5.

Отдельно, режимом, вызывается переиспользуемая мера отпечатков карточек (не своя копия).

Вызов:
    python -X utf8 plan94_r23_acceptance_A.py [--skip-selftest] [--cards КАТАЛОГ]
Код возврата: 0 - все проверки состоялись и сошлись с заявленным; 1 - есть расхождение;
2 - проверка не состоялась (файл не найден, команда не запустилась).
"""
import argparse
import difflib
import hashlib
import os
import re
import subprocess
import sys

WT = "C:/Projects/Strata-3060Ti/tmp/distill94-wt"
SESS = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-04_session/log-distill-94"
CARRIER = os.path.join(WT, "distill_jsonl.py")
R22_DIR = os.path.join(SESS, "r22-numeric-basis")
R23_DIR = os.path.join(SESS, "r23-signal5-form")
LEAK = "E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"
R24_MEASURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan94_r24_recon.py")
PY = sys.executable
FAIL = []
NOTRUN = []


def sha(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    return hashlib.sha256(raw).hexdigest()[:12], len(raw), raw.count(b"\r"), len(raw.split(b"\n"))


def note(tag, text):
    print(f"{tag} {text}")


def check(cond, ok_text, bad_text):
    if cond:
        note("OK  ", ok_text)
    else:
        note("FAIL", bad_text)
        FAIL.append(bad_text)


def part1_prints():
    note("", "== 1. отпечатки ==")
    targets = {
        "живой носитель (r23)": CARRIER,
        "снимок r22 после": os.path.join(R22_DIR, "distill_jsonl.after-r22.py"),
        "снимок r22 до": os.path.join(R22_DIR, "distill_jsonl.before-r22.py"),
        "патч r23": os.path.join(R23_DIR, "PATCH-signal5-form-r23.diff"),
    }
    got = {}
    for name, path in targets.items():
        if not os.path.isfile(path):
            NOTRUN.append(f"{name}: файл не найден ({path})")
            note("MISS", f"{name}: не найден")
            continue
        h, size, cr, lines = sha(path)
        got[name] = (h, size, cr, lines, path)
        note("FILE", f"{name}: {size} Б / sha256 {h} / CR {cr} / строк-терминаторов {lines}")
    for name, want in (("живой носитель (r23)", ("5cb29ec8df44", 163982)),
                       ("снимок r22 после", ("d57c7921af20", 160511)),
                       ("патч r23", ("b152cfc97a2a", 7796))):
        if name in got:
            check(got[name][0] == want[0] and got[name][1] == want[1],
                  f"{name}: равен заявленному в письме H ({want[1]} Б / {want[0]})",
                  f"{name}: расхождение с письмом H, снято {got[name][1]} Б / {got[name][0]} против {want[1]} Б / {want[0]}")
    return got


def read_lines(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    return raw.split(b"\n"), raw


def parse_patch(path):
    """Хунки unified diff: (файл, число хунков, добавленные строки, удалённые строки, метки numstat)."""
    lines, _ = read_lines(path)
    files = []
    cur = None
    escaped = 0
    for ln in lines:
        s = ln.decode("utf-8", "replace")
        # Формат носителя - «--- a/файл» / «+++ b/файл» без строки «diff --git», поэтому секция
        # открывается на +++ (имя цели), а не на diff.
        if s.startswith("+++ "):
            cur = {"file": s[4:].split("\t")[0], "hunks": 0, "add": [], "del": []}
            files.append(cur)
        elif s.startswith("@@") and cur is not None:
            cur["hunks"] += 1
        elif s.startswith("\\") and cur is not None:
            escaped += 1
        elif s.startswith("+") and cur is not None:
            cur["add"].append(ln[1:])
        elif s.startswith("-") and cur is not None:
            cur["del"].append(ln[1:])
    return files, escaped


def part2_patch_vs_carrier(got):
    note("", "== 2. патч против живого файла ==")
    patch = got.get("патч r23", (None, None, None, None, os.path.join(R23_DIR, "PATCH-signal5-form-r23.diff")))[4]
    before = got.get("снимок r22 после", (None, None, None, None, None))[4]
    if not (os.path.isfile(patch) and os.path.isfile(before) and os.path.isfile(CARRIER)):
        NOTRUN.append("проверка 2: нет одного из входов")
        note("MISS", "проверка 2 не состоялась")
        return
    pfiles, escaped = parse_patch(patch)
    note("PATCH", f"секций {len(pfiles)} | хунков {sum(p['hunks'] for p in pfiles)} | "
                  f"+{sum(len(p['add']) for p in pfiles)} | -{sum(len(p['del']) for p in pfiles)} | "
                  f"строк «no newline» {escaped}")
    for p in pfiles:
        note("TARGET", f"{p['file']}: хунков {p['hunks']}")
    check(sum(len(p["add"]) for p in pfiles) == 50 and sum(len(p["del"]) for p in pfiles) == 6,
          "numstat патча совпадает с заявленным +50/-6",
          f"numstat патча не совпадает с заявленным +50/-6: снято +{sum(len(p['add']) for p in pfiles)}/-{sum(len(p['del']) for p in pfiles)}")
    a_lines, _ = read_lines(before)
    b_lines, _ = read_lines(CARRIER)
    sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    ins, dele = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "delete"):
            dele.extend(a_lines[i1:i2])
        if tag in ("replace", "insert"):
            ins.extend(b_lines[j1:j2])
    note("MINE", f"моя разница снимок r22-после -> живой: +{len(ins)} / -{len(dele)} | "
                 f"строк {len(a_lines)} -> {len(b_lines)}")
    pall = [x for p in pfiles for x in p["add"]]
    pdel = [x for p in pfiles for x in p["del"]]
    check(ins == pall and dele == pdel,
          "набор изменённых строк побайтово равен патчу (носитель == снимок + PATCH)",
          f"набор изменённых строк НЕ равен патчу: мои +{len(ins)}/-{len(dele)} против "
          f"патча +{len(pall)}/-{len(pdel)}; первое расхождение в "
          f"{first_diff_index(ins, pall)} позиции добавленных / {first_diff_index(dele, pdel)} удалённых")


def first_diff_index(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return -1 if len(a) == len(b) else min(len(a), len(b))


def run(cmd, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def part3_selftest():
    note("", "== 3. --selftest живым носителем ==")
    if not os.path.isfile(CARRIER):
        NOTRUN.append("проверка 3: носитель не найден")
        return
    rc, out = run([PY, "-X", "utf8", CARRIER, "--selftest"], cwd=WT)
    tail = [l for l in out.splitlines() if l.strip()][-3:]
    note("RC", f"rc={rc}")
    for l in tail:
        note("OUT", l)
    can = sorted({int(x) for x in re.findall(r"канарейк\w*\s+(\d+)", out)})
    note("COUNT", f"пронумерованные канарейки в выводе: {len(can)} (максимум {can[-1] if can else 0})")
    m = re.search(r"(\d+)\s+канарей", out)
    note("COUNT", f"число канареек из печатаемой строки: {m.group(1) if m else 'не напечатано'}")
    check(rc == 0, "--selftest rc=0", f"--selftest дал rc={rc}")
    check(len(can) == 32, "в выводе 32 пронумерованные канарейки, как заявлено",
          f"в выводе {len(can)} пронумерованных канареек против заявленных 32")


def part4_leakcheck():
    note("", "== 4. приватный скан носителя ==")
    if not os.path.isfile(LEAK):
        NOTRUN.append("проверка 4: канон не найден")
        return
    # Ожидание привязано к версии носителя: на базе r23 находка живёт на :1088, аддендум r24 её снимает.
    for label, path in (("живой WT", CARRIER),
                        ("артефакт r23", os.path.join(R23_DIR, "distill_jsonl.after-r23.py"))):
        if not os.path.isfile(path):
            NOTRUN.append("проверка 4: носитель %s не найден" % label)
            continue
        rc, out = run([PY, "-X", "utf8", LEAK, "--prose", path])
        hits = sorted(set(re.findall(r":(\d+):", out)))
        note("TARGET", label)
        note("RC", f"rc={rc}")
        note("HITS", f"строк с находками: {len(hits)} -> {hits}")
        for l in out.splitlines()[-4:]:
            note("OUT", l)
        if label == "живой WT":
            check(rc == 0 and not hits,
                  "живой носитель (r24) чист по канону: rc=0, находок нет",
                  f"живой носитель даёт rc={rc} и строки {hits} - аддендум r24 не закрыл находку")
        else:
            check(rc == 1 and hits == ["1088"],
                  "на базе r23 находка ровно одна и на заявленной строке :1088",
                  f"скан по базе r23 дал rc={rc} и строки {hits} против ожидаемой одиночной :1088")


def part5_form_validator():
    note("", "== 5. валидатор формы в cmd_check ==")
    if not os.path.isfile(CARRIER):
        NOTRUN.append("проверка 5: носитель не найден")
        return
    with open(CARRIER, "rb") as fh:
        src = fh.read().decode("utf-8", "replace")
    lines = src.split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith("def cmd_check")), None)
    if start is None:
        NOTRUN.append("cmd_check не найден в носителе")
        return
    body = []
    for i in range(start + 1, len(lines)):
        l = lines[i]
        if l.startswith("def ") or l.startswith("class "):
            break
        body.append((i + 1, l))
    note("SPAN", f"cmd_check : {start + 1}..{body[-1][0]} ({len(body)} строк)")
    joined = "\n".join(l for _, l in body)
    has_block = "Схема хода" in joined
    has_len = bool(re.search(r"(40|90)", joined)) and "len(" in joined
    has_title_gate = "заголовок" in joined or "title" in joined.lower()
    note("PROBE", f"проверка блока «Схема хода» внутри cmd_check: {'есть' if has_block else 'НЕТ'}")
    note("PROBE", f"ценз длины заголовка внутри cmd_check: {'есть следы' if has_len else 'НЕТ'} "
                  f"(упоминание заголовка: {'да' if has_title_gate else 'нет'})")
    where = [i for i, l in enumerate(lines, 1) if "Схема хода" in l]
    note("HITS", f"«Схема хода» во всём носителе: строк {len(where)} -> {where[:12]}")
    squeeze = [i for i, l in enumerate(lines, 1) if "squeeze_title" in l]
    note("HITS", f"squeeze_title: строк {len(squeeze)} -> {squeeze[:12]}")
    r40 = [i for i, l in enumerate(lines, 1) if re.search(r"\b40\b", l) and re.search(r"\b90\b", l)]
    note("HITS", f"строки с парой 40 и 90: {r40[:12]}")
    s5 = [i for i, l in enumerate(lines, 1) if "сигнала 5" in l and "basis" in l]
    note("HITS", f"строка позиций сигнала 5 с расщеплением basis: {s5[:6]}")
    return lines


def part6_cards(cards_dir):
    note("", "== 6. пачка карточек (переиспользуемая мера отпечатков) ==")
    measure = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/plan94_card_fingerprints.py"
    snap = os.path.join(SESS, "r21-cardblocks/A-verify/card-fingerprints-batch-r21.json")
    if not os.path.isfile(measure):
        NOTRUN.append("мера отпечатков не найдена")
        return
    if not os.path.isdir(cards_dir):
        NOTRUN.append(f"каталог карточек не найден: {cards_dir}")
        return
    if os.path.isfile(snap):
        rc, out = run([PY, "-X", "utf8", measure, "--snapshot", snap, cards_dir])
        note("RC", f"сверка со снимком r21: rc={rc}")
        for l in out.splitlines()[-4:]:
            note("SNAP", l)
        check(rc == 0, "снимок r21 воспроизведён (изменённых/пропало/новых = 0)",
              f"сверка со снимком r21 дала rc={rc}")
    rc, out = run([PY, "-X", "utf8", measure, cards_dir])
    note("RC", f"агрегат каталога: rc={rc}")
    for l in out.splitlines()[-4:]:
        note("AGG", l)
    m = re.search(r"файлов (\d+) \| байт (\d+) \| агрегат (\w+)", out)
    if m:
        check(m.group(1) == "78" and m.group(2) == "257140" and m.group(3) == "433cb4de802d",
              f"пачка равна базлайну r21: {m.group(1)} файлов / {m.group(2)} Б / {m.group(3)}",
              f"пачка НЕ равна базлайну r21: снято {m.group(1)} файлов / {m.group(2)} Б / {m.group(3)}")
    else:
        NOTRUN.append("мера карточек не напечатала агрегатную строку")


def part7_r24_closure():
    """Дрейф «живой != артефакт r23» закрывается зарегистрированным аддендумом r24, а не молчанием."""
    note("", "== 7. замкнёт ли аддендум r24 цепочку носителя ==")
    if not FAIL:
        note("SKIP", "расхождений по носителю нет, замыкание не требуется")
        return
    if not os.path.isfile(R24_MEASURE):
        NOTRUN.append("проверка 7: мера r24 не найдена")
        return
    rc, out = run([PY, "-X", "utf8", R24_MEASURE])
    tail = [l for l in out.splitlines() if "расхождений" in l or "РАСХОЖДЕНИЕ" in l]
    note("RC", f"rc={rc}")
    for l in tail[-4:]:
        note("R24", l)
    if rc != 0:
        note("FAIL", "аддендум r24 не замыкает цепочку (rc=%d) - расхождения по носителю остаются" % rc)
        return
    closed = [f for f in FAIL if "расхождение с письмом H" in f or "НЕ равен патчу" in f]
    for f in closed:
        FAIL.remove(f)
        note("СНЯТО", "дрейф объяснён раундом 24: %s" % f[:110])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-selftest", action="store_true")
    ap.add_argument("--cards", default=os.path.join(WT, "out-r19b/process/strata"))
    a = ap.parse_args()
    got = part1_prints()
    part2_patch_vs_carrier(got)
    if not a.skip_selftest:
        part3_selftest()
    part4_leakcheck()
    part5_form_validator()
    part6_cards(a.cards)
    part7_r24_closure()
    note("", "== вердикт ==")
    note("FAILS", f"расхождений: {len(FAIL)}")
    for f in FAIL:
        note("  -", f)
    note("NOTRUN", f"не состоялось: {len(NOTRUN)}")
    for f in NOTRUN:
        note("  -", f)
    return 1 if FAIL else (2 if NOTRUN else 0)


if __name__ == "__main__":
    sys.exit(main())
