# -*- coding: utf-8 -*-
"""Условия 1 и 2 запроса A: пересъёмка отставки, поле exempt, края union-сверки, порог FP_LIMIT.

Каждая проба: (а) in-process структурный tm.check -> зелёный/красный, (б) CLI `--check --no-fp`,
(в) CLI `--check` (полный слой). Пробный реестр пишется рядом с каноническим (то же dirname),
поэтому пересъёмка видит canonical ручной слой и не краснеет из-за отсутствия разметки.
"""
import json
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
WT = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp\wt"
LOG = r"C:\Projects\Strata-3060Ti\tmp\n94r38fp"
sys.path.insert(0, WT)
import tag_migrate as tm  # noqa: E402

REG = os.path.join(WT, "article-tags.json")
CAT = os.path.join(WT, "tag-catalog.json")
CANON = json.loads(open(REG, encoding="utf-8").read())
DATA_PATHS = tm.read_data_paths()
res = []


def put(registry_path):
    reg = json.loads(open(registry_path, encoding="utf-8").read())
    errs = tm.check(reg, tm.load_catalog(CAT), DATA_PATHS)
    return errs


def cli(extra, name):
    t0 = time.time()
    r = subprocess.run([sys.executable, "-X", "utf8", "tag_migrate.py", "--check"] + extra,
                       cwd=WT, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    open(os.path.join(LOG, name + ".out"), "w", encoding="utf-8", newline="\n").write(out)
    lines = [l for l in out.splitlines() if l.strip()]
    print("  [%s] rc=%d %.1f c" % (name, r.returncode, time.time() - t0))
    for l in lines[:14]:
        print("      ", l[:170])
    return r.returncode, lines


def probe(tag, mutate):
    reg = json.loads(open(REG, encoding="utf-8").read())
    victim = mutate(reg)
    p = os.path.join(WT, "article-tags.%s.json" % tag)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(reg, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    st = put(p)
    print("=== %s | жертва %r | структурных ошибок %d" % (tag, victim, len(st)))
    for e in st[:3]:
        print("      S:", e[:170])
    rc_nofp, _ = cli(["--registry", "article-tags.%s.json" % tag, "--no-fp"], tag + "-nofp")
    rc_full, lines = cli(["--registry", "article-tags.%s.json" % tag], tag + "-full")
    fp = [l for l in lines if l.startswith("FP:")]
    res.append(dict(tag=tag, victim=victim, struct_errs=len(st), rc_nofp=rc_nofp,
                    rc_full=rc_full, fp_lines=len(fp),
                    fp_head=[l[:120] for l in fp[:3]],
                    tail=[l[:120] for l in lines if "CHECK FAILED" in l or l.startswith("FP OK")]))
    return victim


def m_p1a(reg):
    """Условие 1, другое поле tags: снять тег у статьи, где их больше всего."""
    victim = sorted(reg["tags"], key=lambda p: (len(reg["tags"][p]), p))[-1]
    before = list(reg["tags"][victim])
    reg["tags"][victim] = before[:-1]
    return (victim, before, list(reg["tags"][victim]))


def m_p1b(reg):
    """Условие 1, поле exempt: переписать причину у существующего exempt."""
    victim = sorted(reg["exempt"])[3]
    old = reg["exempt"][victim]
    reg["exempt"][victim] = (old + " (ручная правка вне слоя)") if old else "ручная правка вне слоя"
    return (victim, old, reg["exempt"][victim])


def m_p1c(reg):
    """Условие 1,_exempt_ вне ручного слоя: снять строку tags и объявить путь exempt."""
    cands = [p for p, t in reg["tags"].items() if len(t) >= 2 and p in DATA_PATHS]
    victim = sorted(cands, key=lambda p: (-len(reg["tags"][p]), p))[0]
    row = reg["tags"].pop(victim)
    reg["exempt"][victim] = "служебная, по решению человека"
    return (victim, row, "exempt added")


def m_p2a(reg):
    """Условие 2, лишняя строка: путь, которого нет в корпусе."""
    ghost = "docs/zzz-net-takogo-fp-probe.md"
    reg["tags"][ghost] = ["topic:q36"]
    return (ghost, "в реестре 1 тег", "в корпусе нет")


def m_p2b(reg):
    """Условие 2, отсутствующая строка: удалить реестровую строку корпуса без варианта-базы."""
    cands = [p for p in reg["tags"] if p in DATA_PATHS and tm.base_of(p) == p
             and len(reg["tags"][p]) == 1]
    victim = sorted(cands)[0]
    row = reg["tags"].pop(victim)
    return (victim, row, "строка удалена")


def m_p2c(reg):
    """Условие 2, порог: испортить 12 строк и посмотреть, сколько строк напечатано."""
    victims = sorted(reg["tags"], key=lambda p: (len(reg["tags"][p]), p))[-12:]
    for v in victims:
        reg["tags"][v] = reg["tags"][v][:1] if len(reg["tags"][v]) > 1 else reg["tags"][v]
    return (victims[:2] + ["..."], len(victims), "урезаны до одного тега")


for tag, fn in (("p1a", m_p1a), ("p1b", m_p1b), ("p1c", m_p1c),
                ("p2a", m_p2a), ("p2b", m_p2b), ("p2c", m_p2c)):
    probe(tag, fn)

with open(os.path.join(LOG, "probesA.json"), "w", encoding="utf-8", newline="\n") as fh:
    json.dump(res, fh, ensure_ascii=False, indent=1)
print("итоги:")
for r in res:
    print("  %s: struct %d | no-fp rc %d | full rc %d | FP-строк %d | %s"
          % (r["tag"], r["struct_errs"], r["rc_nofp"], r["rc_full"], r["fp_lines"],
             (r["tail"] or ["нет строки вердикта"])[0][:110]))
