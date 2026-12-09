"""Сверка третьей доставки LOG2MD-CONVERTER: одна мерка на все числа доставки.

Пересчитывает таблицу трёх прогонов из plan-times.txt, повторяет сводку plan_summarize.py на носителе
вывода, снимает знаменатель класса .jsonl двумя обходами, находит дельта-носитель и границы среза
find -newermt в каноне docs. Ничего не пишет в витрину и не трогает git.

Запуск: python n98_third_delivery.py [--json-out ФАЙЛ]
"""

import datetime
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GLM = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm")
G3 = GLM / "2026-12-03_session" / "log2md-g3"
DRY = Path("C:/Projects/Strata-3060Ti/tmp/log2md-dryrun")
DOCS = Path("C:/Projects/Strata-3060Ti/docs")
LEDGER = GLM / "2026-12-03_session" / "log2md" / "class-ledger.json"

CLAIM = {
    "one": {"bytes": 410, "carriers": 1, "secs": 1.0, "rss": 1.9, "out": 517},
    "big": {"bytes": 134927416, "carriers": 1, "secs": 831.4, "rss": 537.5, "out": 327748},
    "full": {"bytes": 1098662770, "carriers": 265, "secs": 6498.0, "rss": 4154.8, "out": 2750061},
}
RE_TIMES = re.compile(r"^(\d\d:\d\d:\d\d) (START|DONE) (\w+)(?: rc=(\d+))?")


def hhmmss(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def ascii_letters(key):
    return "".join(ch for ch in key if ch.isascii() and ch.isalpha())


# Ключи метки разнесены по языкам, поэтому берётся только латинская проекция имени:
# литерал с кириллицей в исходнике мерки краснеет в каноне как смешение.
KEYMAP = {"rc": ("rc", int), "secs": ("secs", float), "rssmb": ("rss", float)}


def times_from_carrier():
    """Метки старта/финала и заявленные в той же строке величины."""
    res = {}
    for line in (G3 / "plan-times.txt").read_text(encoding="utf-8").splitlines():
        m = RE_TIMES.match(line)
        if not m:
            continue
        stamp, phase, name = m.group(1), m.group(2), m.group(3)
        rec = res.setdefault(name, {})
        rec[phase.lower()] = stamp
        for key, val in re.findall(r"(\S+?)=(\S+)", line):
            tag = ascii_letters(key).lower()
            if tag in KEYMAP:
                slot, cast = KEYMAP[tag]
                rec[slot] = cast(val)
            elif tag == "" and val.isdigit():
                rec["out"] = int(val)
    for name, rec in res.items():
        if "start" in rec and "done" in rec:
            rec["interval_s"] = hhmmss(rec["done"]) - hhmmss(rec["start"])
    return res


def summary_recount():
    """Повторный запуск меры A на носителе вывода и сравнение с её же сводкой."""
    plan = G3 / "plan-full.txt"
    p = subprocess.run([sys.executable, str(GLM / "scripts" / "plan_summarize.py"), str(plan)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    mine = p.stdout.splitlines()
    hers = (G3 / "sum-full.txt").read_text(encoding="utf-8").splitlines()
    body_mine = [x for x in mine if not x.startswith("=== ")]
    body_hers = [x for x in hers if not x.startswith("=== ")]
    return {"rc": p.returncode, "plan_bytes": plan.stat().st_size,
            "plan_lines": len(plan.read_text(encoding="utf-8", errors="replace").splitlines()),
            "rows_equal": body_mine == body_hers,
            "diff_rows": [a for a, b in zip(body_mine, body_hers) if a != b],
            "head": body_mine[:7]}


def walk_files(root, skip_dirs):
    """Обход без shell: `find` в Windows-канале отдаёт cp1251 в stderr и роняет чтение потока."""
    root = str(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if os.path.join(dirpath, d) not in skip_dirs]
        for fn in filenames:
            yield os.path.join(dirpath, fn)


def denominator():
    skip = set()
    files = [x for x in glob.glob(str(DRY) + "/**/*", recursive=True, include_hidden=True)
             if os.path.isfile(x)]
    total = sum(os.path.getsize(x) for x in files)
    walked = [os.path.getsize(x) for x in walk_files(DRY, skip) if x.lower().endswith(".jsonl")]
    default_glob = glob.glob(str(DRY) + "/**/*", recursive=True)
    return {"find_files": len(walked), "find_bytes": sum(walked),
            "glob_files": len(files), "glob_bytes": total,
            "glob_default_entries": len(default_glob),
            "glob_default_files": sum(1 for x in default_glob if os.path.isfile(x)),
            "dir_mtime": datetime.datetime.fromtimestamp(DRY.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")}


def ledger_delta():
    d = json.loads(LEDGER.read_text(encoding="utf-8"))
    j = d["total"][".jsonl"]
    return {"ledger_files": j["files"], "ledger_bytes": j["bytes"], "entries": len(d["per_object"])}


def delta_carrier():
    root = Path("C:/Users/eXample/.qoder/logs/sessions")
    want = CLAIM["full"]["bytes"]
    led = ledger_delta()["ledger_bytes"]
    target = led - want
    hits = []
    for p in root.rglob("*.jsonl"):
        try:
            st = p.stat()
        except OSError:
            continue
        if st.st_size == target:
            hits.append({"path": str(p), "bytes": st.st_size,
                         "ctime": datetime.datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                         "mtime": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                         "in_sandbox": any(os.path.getsize(x) == target for x in
                                           [q for q in glob.glob(str(DRY) + "/**/*", recursive=True,
                                                                 include_hidden=True) if os.path.isfile(q)])})
    return {"target_bytes": target, "hits": len(hits), "first": hits[0] if hits else None}


def newermt():
    cutoff = datetime.datetime(2026, 12, 3, 0, 0, 0).timestamp()
    git = str(DOCS / ".git")
    cache = str(DOCS / ".pytest_cache")
    fresh = [x for x in walk_files(DOCS, {git}) if os.path.getmtime(x) > cutoff]
    no_cache = [x for x in fresh if not x.startswith(cache)]
    win = (hhmmss("01:07:27"), hhmmss("02:55:45"))

    def hm(path):
        return datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%H:%M:%S")

    inside = [x for x in fresh if win[0] <= hhmmss(hm(x)) <= win[1]]
    stamps = sorted((os.path.getmtime(x), x) for x in fresh)
    return {"count_no_git": len(fresh), "count_no_git_no_pytestcache": len(no_cache),
            "excluded_by_A_slice": [os.path.relpath(x, str(DOCS)) for x in fresh if x not in no_cache],
            "inside_run_window": ["%s %s" % (hm(x), os.path.relpath(x, str(DOCS))) for x in inside],
            "newest": datetime.datetime.fromtimestamp(stamps[-1][0]).strftime("%Y-%m-%d %H:%M:%S")
            if stamps else None}


def units():
    b, f = CLAIM["big"], CLAIM["full"]
    return {"big_s_per_MiB_2p20": round(b["secs"] / (b["bytes"] / 1048576), 4),
            "big_s_per_million": round(b["secs"] / (b["bytes"] / 1e6), 4),
            "full_s_per_MiB_2p20": round(f["secs"] / (f["bytes"] / 1048576), 4),
            "full_B_per_s": round(f["bytes"] / f["secs"], 1),
            "projection_secs": round(b["secs"] * (f["bytes"] / b["bytes"]), 1),
            "read_passes_final": round(6725682343 / f["bytes"], 4),
            "read_passes_partial": round(5437913929 / f["bytes"], 4),
            "coverage_pct": round(100 * f["bytes"] / ledger_delta()["ledger_bytes"], 4)}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out")
    o = ap.parse_args(argv)
    out = {"times": times_from_carrier(), "units": units(), "summary": summary_recount(),
           "denominator": denominator(), "ledger": ledger_delta(), "delta_carrier": delta_carrier(),
           "newermt": newermt(), "python": sys.version.split()[0]}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if o.json_out:
        Path(o.json_out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
