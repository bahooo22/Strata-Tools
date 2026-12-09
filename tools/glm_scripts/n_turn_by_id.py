"""Поиск хода N по Turn ID в её сеансовом JSONL и печать финальных текстовых блоков.

Read-only. Вызов:
    python -X utf8 n_turn_by_id.py TurnHex [--jsonl ПУТЬ] [--tail-blocks N]

Turn ID в сигнале supervise приходит как `agent-message:<64 hex>`; в JSONL тот же
хеш лежит в полях записи (message.id / id / turnId - перебираем строки на вхождение).
"""
import argparse
import json
import pathlib
import sys

DEFAULT_JSONL = pathlib.Path(
    r"C:/Users/eXample/.qoder/projects/"
    r"E--eXample-Documents-Source-Github-Strata-3060Ti/9ba7a8a6-9973-4bce-8a66-93acde030932.jsonl"
)


def blocks_of(rec):
    msg = rec.get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return [("text", content)]
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                for kind in ("text", "thinking", "tool_use", "tool_result"):
                    if kind in b:
                        payload = b[kind]
                        if kind in ("tool_use", "tool_result"):
                            payload = "<" + kind + ">"
                        out.append((kind, payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)))
        return out
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("turn", help="64-символьный хеш из Turn ID")
    ap.add_argument("--jsonl", type=pathlib.Path, default=DEFAULT_JSONL)
    ap.add_argument("--tail-blocks", type=int, default=4)
    ap.add_argument("--raw", action="store_true", help="печатать блоки целиком")
    args = ap.parse_args()

    path = args.jsonl
    hits = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            if args.turn in line:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                hits.append((lineno, rec))
    print("файл:", path, "| строк с хешем:", len(hits))
    for lineno, rec in hits:
        msg = rec.get("message") or {}
        bl = blocks_of(rec)
        print(
            f"  строка {lineno} | role={msg.get('role') or rec.get('role')} "
            f"| ts={rec.get('timestamp')} | blocks={[k for k, _ in bl]}"
        )
    for lineno, rec in hits[-args.tail_blocks:]:
        print(f"=== содержимое строки {lineno} ===")
        for kind, payload in blocks_of(rec):
            if kind in ("text", "thinking"):
                text = payload or ""
                if not args.raw:
                    text = text[:2600]
                print(f"[{kind}] {len(payload or '')} зн:")
                print(text)
                print("---")
    return 0


if __name__ == "__main__":
    sys.exit(main())
