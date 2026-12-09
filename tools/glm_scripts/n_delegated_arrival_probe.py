# -*- coding: utf-8 -*-
"""Атрибуция прихода текста в сеансовый JSONL: роль, тип блока, время.

Зонд read-only. Отвечает на вопрос «это входящее письмо или моё рассуждение»
по носителя, а не по памяти. Учитывает, что текст делегированного письма
лежит в блоках `user` c подтипом `text` либо в служебных конструкциях
(`qoder_delegated_input_sources`, `tool_result`), и различает эти случаи.

Запуск:
    python -X utf8 n_delegated_arrival_probe.py --needle log2md-ninth-N [...]
    python -X utf8 n_delegated_arrival_probe.py --selftest
"""

import argparse
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

DEFAULT = pathlib.Path(
    "C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti/"
    "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"
)
DELEG_KEYS = ("qoder_delegated_input_sources", "delegated_input", "sessionRef")


def block_texts(msg):
    for b in (msg.get("content") or []):
        if isinstance(b, dict):
            yield b.get("type"), (b.get("text") or b.get("content") or "")
        elif isinstance(b, str):
            yield "raw_string", b


def excerpt(blob, needle, width=140):
    i = blob.find(needle)
    if i < 0:
        return ""
    lo = max(0, i - width // 2)
    return blob[lo:i + width].replace("\n", " ")


def scan(path, needles, max_hits, detail=False):
    hits = {n: [] for n in needles}
    total = 0
    with path.open("rb") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            total += 1
            blob = line.decode("utf-8", "replace")
            present = [n for n in needles if n in blob]
            if not present:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                for n in present:
                    hits[n].append({"line": lineno, "parse": "FAIL"})
                continue
            msg = rec.get("message") or {}
            role = msg.get("role") or rec.get("role")
            kinds = [t for t, txt in block_texts(msg) if any(n in str(txt) for n in present)]
            flags = [k for k in DELEG_KEYS if k in blob]
            for n in present:
                row = {
                    "line": lineno,
                    "type": rec.get("type"),
                    "role": role,
                    "block_types": kinds,
                    "deleg_markers": flags,
                    "time": rec.get("timestamp") or rec.get("time"),
                }
                if detail:
                    row["excerpt"] = excerpt(blob, n)
                hits[n].append(row)
    return total, hits


def report(total, hits, needles, max_hits, detail=False):
    print(f"записей в носителе: {total:,}")
    for n in needles:
        rows = hits[n]
        print(f"\nигла {n}: вхождений {len(rows)}")
        if not rows:
            print("  НОЛЬ - игла в носителе отсутствует")
            continue
        first = rows[0]
        print(f"  первое: строка {first.get('line')} time={first.get('time')} "
              f"type={first.get('type')} role={first.get('role')} "
              f"блоки={first.get('block_types')} делег={first.get('deleg_markers')}")
        groups = {}
        for r in rows:
            key = (str(r.get("role")), str(r.get("type")), ",".join(r.get("block_types") or []))
            groups[key] = groups.get(key, 0) + 1
        print("  распределение (role, type, блоки):")
        for (role, rtype, blocks), cnt in sorted(groups.items(), key=lambda kv: -kv[1]):
            print(f"    {role:10s} {rtype:12s} [{blocks:22s}] {cnt}")
        incoming = [r for r in rows
                    if r.get("role") == "user" and "text" in (r.get("block_types") or [])]
        for r in incoming[:max_hits]:
            print(f"    ВХОДЯЩИЙ user/text: строка {r['line']} {r['time']} "
                  f"делег={r['deleg_markers']}")
        if detail:
            print("  ВСЕ строки роли user:")
            for r in rows:
                if r.get("role") != "user":
                    continue
                print(f"    {r['line']} {r['time']} блоки={r['block_types']} "
                      f"делег={r['deleg_markers']}")
                print(f"      …{r.get('excerpt', '')[:180]}…")


SELFTEST = [
    {"type": "message", "timestamp": "T1",
     "message": {"role": "assistant", "content": [{"type": "thinking", "text": "иглаAAA think"}]}},
    {"type": "message", "timestamp": "T2",
     "message": {"role": "user", "content": [{"type": "text", "text": "иглаAAA incoming"}]}},
    {"type": "message", "timestamp": "T3",
     "message": {"role": "user", "content": [{"type": "tool_result", "content": "иглаAAA result"}],
                 "qoder_delegated_input_sources": ["x"]}},
]


def selftest():
    import tempfile
    fd, name = tempfile.mkstemp(suffix=".jsonl")
    tmp = pathlib.Path(name)
    with open(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(json.dumps(r, ensure_ascii=False) for r in SELFTEST) + "\n")
    total, hits = scan(tmp, ["иглаAAA"], 5)
    u_text = len([r for r in hits["иглаAAA"]
                  if r.get("role") == "user" and "text" in (r.get("block_types") or [])])
    tool = len([r for r in hits["иглаAAA"]
                if r.get("role") == "user" and "tool_result" in (r.get("block_types") or [])])
    tmp.unlink()
    ok = total == 3 and u_text == 1 and tool == 1
    print(f"selftest: {'OK' if ok else 'ПРОВАЛ'} | записей {total} "
          f"| user/text {u_text} (ожидание 1) | tool_result {tool} (ожидание 1)")
    return 0 if ok else 1


ap = argparse.ArgumentParser()
ap.add_argument("--jsonl", default=str(DEFAULT))
ap.add_argument("--needle", action="append", default=[])
ap.add_argument("--max-hits", type=int, default=8)
ap.add_argument("--detail", action="store_true")
ap.add_argument("--selftest", action="store_true")
a = ap.parse_args()
if a.selftest:
    raise SystemExit(selftest())
if not a.needle:
    print("нужна хотя бы одна --needle")
    raise SystemExit(2)
p = pathlib.Path(a.jsonl)
if not p.exists():
    print("НЕТ НОСИТЕЛЯ:", p)
    raise SystemExit(1)
print("носитель:", p)
total, hits = scan(p, a.needle, a.max_hits, a.detail)
report(total, hits, a.needle, a.max_hits, a.detail)
