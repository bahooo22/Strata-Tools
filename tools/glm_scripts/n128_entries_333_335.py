# -*- coding: utf-8 -*-
"""N #92: сверка записей 333-335 (ведение сигналов + дословность моего третьего письма).

Read-only: журнал, слоты реестра, снимки A, её сеансовый jsonl, git.
Вызов: python n128_entries_333_335.py
"""
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys

CLONE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox")
WF = r"C:/Projects/Strata-3060Ti/engine/tools/workflow/workflow.py"
JOURNAL = CLONE / "docs/workflow/events.jsonl"
STATE = CLONE / "docs/workflow/state.json"
TASK = CLONE / "docs/workflow/tasks/LOG2MD-CONVERTER"
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
MINE = GLM / "2026-12-03_session/log2md-seventh/letter-to-A-92-seventh-third.md"
SESS = pathlib.Path(r"C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti")
A_JSONL = SESS / "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"
SNAPS = {
    "before-n5-o5o6": GLM / "2026-12-03_session/log2md-g3/FULL_RUN_REPORT.md.before-n5-o5o6",
    "before-n96-parity": GLM / "2026-12-03_session/log2md-g3/FULL_RUN_REPORT.md.before-n96-parity",
}
CLAIMS = {
    "REVIEW_REPORT.md": (67648, 594, 0, "37e9d5366be0", None),
    "FULL_RUN_REPORT.md": (29591, 253, 253, "3a0d166eb07f", "691302b66baa"),
}
SNAP_CLAIMS = {
    "before-n5-o5o6": (25652, 223, "0896ade7138b", "6fdb51f3c02e"),
    "before-n96-parity": (22856, 201, "70ac0f8f425e", "5ac66e112ef1"),
}


def sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def lf(b):
    return b.replace(b"\r\n", b"\n")


def profile(p):
    raw = p.read_bytes()
    return {
        "байт": len(raw),
        "строк": len(raw.decode("utf-8", "replace").splitlines()),
        "CR": raw.count(b"\r"),
        "sha12": sha12(raw),
        "lf_sha12": sha12(lf(raw)),
    }


out = {
    "мера": "n128: сверка событий 333-335 (ведение сигналов A + дословность моего третьего письма)",
    "снимок_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "режим": "read-only",
}

raw = JOURNAL.read_bytes()
lines = raw.decode("utf-8").splitlines()
out["журнал"] = {"байт": len(raw), "строк": len(lines), "sha12": sha12(raw)}
out["записи"] = {}
for idx in (331, 332, 333, 334, 335):
    d = json.loads(lines[idx - 1])
    note = d.get("note") or ""
    out["записи"][str(idx)] = {
        "time": d.get("time"),
        "event": d.get("event"),
        "actor": d.get("actor"),
        "знаков_ноты": len(note),
        "sha12_ноты": sha12(note.encode("utf-8")),
    }
out["ожидание_333_335"] = {
    "333": ["late-terminal-signal-stamped", "2026-12-03T02:46:26+00:00"],
    "334": ["signal-ledger-restamped", "2026-12-03T02:50:14+00:00"],
    "335": ["n-third-fingerprint-row-crosscheck", "2026-12-03T02:53:43+00:00"],
}
out["записи_совпали"] = all(
    out["записи"][k]["event"] == v[0] and out["записи"][k]["time"] == v[1]
    for k, v in out["ожидание_333_335"].items()
)

st = json.loads(STATE.read_text(encoding="utf-8"))
arts = st.get("artifacts", {})
parity = {}
for name, meta in arts.items():
    p = TASK / name
    disk = sha12(p.read_bytes()) if p.exists() else "НЕТ"
    parity[name] = {"автор": meta.get("author", "?"), "запись": str(meta.get("sha256", ""))[:12],
                     "диск": disk, "равно": str(meta.get("sha256", ""))[:12] == disk}
out["паритет_слотов"] = parity
out["паритет_итог"] = f"{sum(1 for v in parity.values() if v['равно'])} из {len(parity)}"
out["гейт"] = st.get("gate")

for name, (b, l, cr, sh, lfs) in CLAIMS.items():
    got = profile(TASK / name)
    row = dict(got)
    row["заявка_A"] = {"байт": b, "строк": l, "CR": cr, "sha12": sh, "lf_sha12": lfs}
    row["совпало"] = got["байт"] == b and got["строк"] == l and got["CR"] == cr and got["sha12"] == sh
    if lfs is not None:
        row["совпало_lf"] = got["lf_sha12"] == lfs
    row["дельта_байт_минус_строки"] = got["байт"] - got["строк"]
    out[name] = row

out["снимки_A"] = {}
for key, p in SNAPS.items():
    got = profile(p)
    b, l, sh, lfs = SNAP_CLAIMS[key]
    out["снимки_A"][key] = {
        "файл": p.name,
        "байт": got["байт"], "строк": got["строк"], "sha12": got["sha12"], "lf_sha12": got["lf_sha12"],
        "заявка_A": {"байт": b, "строк": l, "sha12": sh, "lf_sha12": lfs},
        "совпало": got["байт"] == b and got["строк"] == l and got["sha12"] == sh and got["lf_sha12"] == lfs,
    }

bk = GLM / "2026-12-03_session/signals-late-dup-ledger.bak-r1.md"
cur = GLM / "2026-12-03_session/signals-late-dup-ledger.md"
out["страховка_журнала_мер"] = {
    "bak-r1": {"байт": bk.stat().st_size, "sha12": sha12(bk.read_bytes()), "заявка_A": "4543f24f7eb3",
               "совпало": sha12(bk.read_bytes()) == "4543f24f7eb3"},
    "текущий": {"байт": cur.stat().st_size, "sha12": sha12(cur.read_bytes())},
}

v = {"файл_письма": MINE.name, "существование_её_jsonl": A_JSONL.exists()}
if A_JSONL.exists():
    txt = A_JSONL.read_text(encoding="utf-8", errors="replace")
    needle = MINE.read_text(encoding="utf-8", errors="replace").strip()
    hits = txt.count(needle)
    rows = [i for i, ln in enumerate(txt.splitlines(), 1) if needle in ln]
    v["знаков_файла"] = len(MINE.read_bytes().decode("utf-8"))
    v["знаков_без_конца"] = len(needle)
    v["хитов_подстрокой"] = hits
    v["строки_носителя"] = rows[:5]
    v["ровно_один_носитель"] = hits == 1
out["дословность_третьего_письма"] = v

r = subprocess.run([sys.executable, WF, "validate", "--task-id", "LOG2MD-CONVERTER"],
                   cwd=str(CLONE), capture_output=True, text=True, encoding="utf-8", errors="replace")
out["validate"] = {"rc": r.returncode, "вывод": (r.stdout or r.stderr).strip()[:200],
                   "вызов_с_cwd_клона": True}
g = subprocess.run(["git", "status", "--porcelain"], cwd=str(CLONE), capture_output=True, text=True)
grows = [x for x in g.stdout.splitlines() if x]
out["git"] = {"всего_строк": len(grows), "отслеживаемых_изменений": len([x for x in grows if not x.startswith("??")])}
r2 = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(CLONE), capture_output=True, text=True)
out["HEAD_клона"] = r2.stdout.strip()

cjk = 0
for lo, hi in ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF), (0x3000, 0x303F), (0xFF00, 0xFFEF)):
    cjk += len([c for c in raw.decode("utf-8", "replace") if lo <= ord(c) <= hi])
out["CJK_живого_журнала"] = cjk

dest = GLM / "2026-12-03_session/log2md-eighth-N/n128-entries-333-335.json"
dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8", newline="")
sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
print("записано:", dest.as_posix(), dest.stat().st_size, "Б", sha12(dest.read_bytes()))
