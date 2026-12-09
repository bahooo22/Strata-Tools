"""Приёмка r13, офлайн-сведение: ответы берутся из сохранённых сканов носителя
`OUT/r13-set{A,B}.json`, сам `distill_jsonl.py` в этом прогоне НЕ запускается.

Сверка: канонические эталоны A/B, гейт 18, объединённая сумма 36.
rc наружу: 0 только если мерка вернула 0, оба набора и форма дают «ЗАЧИТЕНО»,
`project_agreed` равен пинам (A=18, B=19) и сумма >= 36, а отпечаток носителя не
изменился за прогон; иначе 1 с перечислением причин.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

CAR = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/distill94-wt/distill_jsonl.py")
OUT = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/distill94-out")
HERE = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/plan94-r13")
CANON = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-03_session/plan94-g1")
MEASURE = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/plan94_blind_compare.py")
UNATTR_BASIS = {"unattributed", "article-only"}
EXPECTED_AGREED = {"A": 18, "B": 19}
MIN_SUM = 36
SETS = {
    "A": {"scan": "r13-setA.json", "skel": "blind-20-episodes.json", "gold": "blind-20-labels.json",
          "name": "A(окно,r13-офлайн)"},
    "B": {"scan": "r13-setB.json", "skel": "blind20-setB-episodes.json", "gold": "blind20-setB-labels.json",
          "name": "B(gpu-unlock,r13-офлайн)"},
}
REASONS = []


def sha12(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:12]


opt = argparse.ArgumentParser()
opt.add_argument("--expect-carrier", default="",
                 help="ожидается носитель с этим sha256(12); пусто = проверять только неизменность")
args = opt.parse_args()

carrier_before = sha12(CAR)
print("носитель: %s %s | в прогоне не запускается, ответы — из сохранённых сканов r13"
      % (CAR.name, carrier_before))
if args.expect_carrier and carrier_before != args.expect_carrier:
    REASONS.append("отпечаток носителя %s != ожидаемый %s" % (carrier_before, args.expect_carrier))

for sname, cfg in SETS.items():
    scan = json.loads((OUT / cfg["scan"]).read_text(encoding="utf-8"))
    byid = {e["chunk_id"]: e for e in scan["episodes"]}
    skel = json.loads((CANON / cfg["skel"]).read_text(encoding="utf-8"))
    answers, missing, art = [], 0, 0
    for rec in skel:
        cid = str(rec["chunk_id"])
        e = byid.get(cid)
        if e is None:
            missing += 1
            answers.append({"n": "n%02d" % rec["n"], "chunk_id": cid,
                            "project": "НЕ НАЙДЕН", "basis": "missing"})
            continue
        a = e["attribution"]
        if a["basis"] in UNATTR_BASIS:
            art += a["basis"] == "article-only"
            proj = "не аттрибуровано"
        else:
            proj = a.get("project") or "other"
        answers.append({"n": "n%02d" % rec["n"], "chunk_id": cid, "project": proj,
                        "basis": a["basis"], "signal": a.get("signal"),
                        "confidence": a.get("confidence"),
                        "parentChunkId": a.get("parentChunkId", "")})
    (HERE / ("answer-r13-set%s.json" % sname)).write_text(
        json.dumps({"answers": answers}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cnt = {}
    for a in answers:
        cnt[a["project"]] = cnt.get(a["project"], 0) + 1
    bcnt = {}
    for a in answers:
        bcnt[a["basis"]] = bcnt.get(a["basis"], 0) + 1
    print("набор %s: позиций %d, не найдено %d | проекты %s | basis %s | article-only %d"
          % (sname, len(answers), missing, cnt, bcnt, art))

md_out, json_out, log_out = ("blind-r13-offline.md", "blind-r13-offline.json", "r13-gate-offline.log")
arg = [str(MEASURE),
       "--labels", str(CANON / SETS["A"]["gold"]), "--answer", str(HERE / "answer-r13-setA.json"),
       "--skeleton", str(CANON / SETS["A"]["skel"]), "--name", SETS["A"]["name"],
       "--labels2", str(CANON / SETS["B"]["gold"]), "--answer2", str(HERE / "answer-r13-setB.json"),
       "--skeleton2", str(CANON / SETS["B"]["skel"]), "--name2", SETS["B"]["name"],
       "--gate", "18", "--combined-min", "36",
       "--out-md", str(HERE / md_out), "--out-json", str(HERE / json_out)]
p = subprocess.run([sys.executable, "-X", "utf8"] + arg, capture_output=True, text=True,
                   encoding="utf-8", cwd=str(HERE))
print("### гейт r13-офлайн: rc=%d" % p.returncode)
print(((p.stdout or "") + (p.stderr or "")).strip()[:2600])
if p.returncode != 0:
    REASONS.append("мерка вернула rc=%d" % p.returncode)

carrier_after = sha12(CAR)
print("носитель после: %s (не изменился: %s)" % (carrier_after, carrier_after == carrier_before))
if carrier_after != carrier_before:
    REASONS.append("носитель изменился за прогон: %s -> %s" % (carrier_before, carrier_after))

try:
    res = json.loads((HERE / json_out).read_text(encoding="utf-8"))
except (OSError, ValueError) as exc:
    res = None
    REASONS.append("вывод мерки не читается как JSON: %r" % (exc,))
if res is not None:
    total = 0
    for sname in ("A", "B"):
        key = next((k for k in res if k.startswith("set_%s(" % sname)), None)
        if key is None:
            REASONS.append("в выводе нет набора %s" % sname)
            continue
        got = res[key]
        total += got.get("project_agreed", -1)
        if got.get("verdict") != "ЗАЧИТЕНО":
            REASONS.append("набор %s: вердикт %r" % (sname, got.get("verdict")))
        if got.get("project_agreed") != EXPECTED_AGREED[sname]:
            REASONS.append("набор %s: project_agreed=%s != пин %s"
                           % (sname, got.get("project_agreed"), EXPECTED_AGREED[sname]))
    form = res.get("form") or {}
    if form.get("verdict_form") != "ЗАЧИТЕНО":
        REASONS.append("форма: вердикт %r" % (form.get("verdict_form"),))
    if total < MIN_SUM:
        REASONS.append("объединённая сумма %d < %d" % (total, MIN_SUM))
    else:
        print("объединённая сумма project_agreed = %d (минимум %d)" % (total, MIN_SUM))

(HERE / log_out).write_text(((p.stdout or "") + (p.stderr or "")) + "\nrc=%d\n" % p.returncode,
                            encoding="utf-8")
for fn in (md_out, json_out, log_out):
    fp = HERE / fn
    print("отпечаток %s: %s (%d Б)" % (fn, sha12(fp), fp.stat().st_size))

if REASONS:
    for r in REASONS:
        print("ПРОВАЛ: " + r)
    sys.exit(1)
print("ВЕРДИКТ: гейт подтверждён отпечатком вывода, расхождений с пинами нет")
