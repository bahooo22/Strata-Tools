"""Locates every occurrence of a token in the workflow journal and separates
the self-referential hit (the note that reports the count) from real ones.

Read-only. Usage:
  python n133_token_occurrences.py --token <tok> [--journal <path>] [--exclude-self]
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys

DEFAULT_JOURNAL = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl")
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def scan(journal, token):
    raw = journal.read_bytes()
    lines = [l for l in raw.split(b"\n") if l.strip()]
    hits = []
    for idx, line in enumerate(lines, 1):
        rec = json.loads(line.decode("utf-8"))
        note = rec.get("note") or ""
        as_event = rec.get("event") == token
        in_note = note.count(token)
        if not (as_event or in_note):
            continue
        pos = note.find(token)
        hits.append({
            "line": idx,
            "time": rec.get("time"),
            "event": rec.get("event"),
            "actor": rec.get("actor"),
            "as_event_name": as_event,
            "in_note_count": in_note,
            "note_context": "" if pos < 0 else note[max(0, pos - 60):pos + 90],
        })
    return {
        "journal_lines": len(lines),
        "journal_bytes": len(raw),
        "journal_sha256_raw": hashlib.sha256(raw).hexdigest()[:12],
        "journal_sha256_lf": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()[:12],
        "journal_crlf": raw.count(b"\r\n"),
        "journal_bare_lf": raw.count(b"\n") - raw.count(b"\r\n"),
        "token": token,
        "lines_holding_token": sum(1 for l in lines if token.encode() in l),
        "hits": hits,
    }


def prefixes(journal, ns):
    """Raw-sha цепочки префиксов: первые N записей журнала байт-в-байт."""
    raw = journal.read_bytes()
    nl = bytes([10])
    crlf = bytes([13, 10])
    parts = raw.split(nl)
    out = {}
    for n in ns:
        seg = nl.join(parts[:n]) + nl
        out[str(n)] = {"bytes": len(seg), "sha12_raw": hashlib.sha256(seg).hexdigest()[:12],
                       "crlf": seg.count(crlf)}
    return {"journal_records": len([x for x in parts if x.strip()]),
            "journal_bytes": len(raw),
            "journal_sha256_raw": hashlib.sha256(raw).hexdigest()[:12],
            "prefixes": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default=None)
    ap.add_argument("--prefix", type=int, action="append", default=[],
                    help="repeat: raw-sha of the first N records")
    ap.add_argument("--journal", default=str(DEFAULT_JOURNAL))
    ap.add_argument("--exclude-self", action="store_true",
                    help="drop the newest hit, which quotes the count itself")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.prefix and not args.selftest:
        print(json.dumps(prefixes(pathlib.Path(args.journal), args.prefix),
                          ensure_ascii=False, indent=2))
        return 0
    if args.selftest:
        tmp = pathlib.Path("__n133_selftest.jsonl")
        payload = [
            {"time": "t1", "event": args.token, "actor": "N", "note": ""},
            {"time": "t2", "event": "other", "actor": "A", "note": "цитата " + args.token},
            {"time": "t3", "event": "third", "actor": "A", "note": "без маркера"},
        ]
        tmp.write_text("\n".join(json.dumps(p, ensure_ascii=False) for p in payload) + "\n", encoding="utf-8")
        got = scan(tmp, args.token)
        tmp.unlink()
        ok = got["lines_holding_token"] == 2 and got["hits"][0]["as_event_name"] and got["hits"][1]["in_note_count"] == 1
        print("selftest", "OK" if ok else "FAIL", got["lines_holding_token"])
        return 0 if ok else 1

    if not args.token:
        print("nujny --token ili --prefix")
        return 2
    if CJK.search(args.token):
        print("token contains CJK - refusing")
        return 2

    res = scan(pathlib.Path(args.journal), args.token)
    if args.exclude_self and res["hits"]:
        res["hits"] = res["hits"][:-1]
        res["lines_holding_token"] -= 1
        res["excluded"] = "self-referential newest line"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def args_journal(args):
    return pathlib.Path(args.journal)


if __name__ == "__main__":
    sys.exit(main())
