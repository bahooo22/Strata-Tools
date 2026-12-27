"""bench-tail.py - live window for a running benchmark: watches a JSONL result file and prints each new row
(the task id, OK/FAIL and what the model answered) until the file stops growing (or forever with --follow).

  python -X utf8 bench-tail.py PATH.jsonl [--chars 500] [--title "..."]
"""
import argparse
import json
import pathlib
import sys
import time


def fmt(row: dict, chars: int) -> str:
    name = row.get("task") or row.get("id") or (str(row.get("suite")) + " " + str(row.get("subject") or "")) or "?"
    ok = row.get("ok")
    sec = row.get("sec")
    extra = ""
    if "got" in row or "want" in row:
        extra = "  got=%r want=%r" % (str(row.get("got"))[:40], str(row.get("want"))[:40])
    if "refused" in row:
        extra += "  refused=%s" % row.get("refused")
    if "letter" in row:
        extra += "  letter=%s" % row.get("letter")
    if "hit_full" in row:
        extra += "  hit=%s" % row.get("hit_full")
    text = row.get("answer") or row.get("content") or row.get("final") or row.get("answer_head") or ""
    if not isinstance(text, str):
        text = str(text)
    text = " ".join(text.split())
    if len(text) > chars:
        text = text[:chars] + " …"
    head = "  [%s] %s%s%s" % (name, {True: "OK", False: "FAIL", None: "…"}[ok], ("  %ss" % sec) if sec is not None else "", extra)
    return head + ("\n    " + text if text else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--chars", type=int, default=500)
    ap.add_argument("--follow", action="store_true", help="keep waiting after the file stops growing")
    ap.add_argument("--poll", type=float, default=1.5)
    a = ap.parse_args()
    p = pathlib.Path(a.path)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("== живой вывод тестов: %s" % p, flush=True)
    print("== (обновляется по мере ответов модели; не закрывай окно)", flush=True)
    n = 0
    ok = 0
    idle = 0.0
    while True:
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []
        except OSError:
            lines = []
        while n < len(lines):
            try:
                row = json.loads(lines[n])
            except ValueError:
                n += 1
                continue
            n += 1
            ok += 1 if row.get("ok") else 0
            print(fmt(row, a.chars), flush=True)
            print("  — всего: %d, ok: %d" % (n, ok), flush=True)
        if not a.follow and n >= len(lines):
            idle += a.poll
            if idle > 1800:          # 30 min of silence: stop
                break
        time.sleep(a.poll)
    print("== конец: строк %d, ok %d" % (n, ok), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
