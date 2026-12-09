"""Аудит mcp__builtin__send_message_to_chat_session по JSONL сеанса.

Показывает время каждой отправки, статус доставки и группы одинаковых первых строк,
чтобы отличить ретрай после отказа от повторной доставки одного и того же письма.

Запуск:
    python n_sends_audit.py [--jsonl PATH] [--marker TEXT] [--compare-file PATH]

С --compare-file сверяет текст каждой отправки с байтами файла (дословность переноса).
"""

import argparse
import collections
import glob
import json
import os

DEFAULT_DIR = r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Strata-3060Ti"
SEND_TOOL = "mcp__builtin__send_message_to_chat_session"


def blocks(record):
    msg = record.get("message") or {}
    content = msg.get("content")
    return content if isinstance(content, list) else []


def result_text(block):
    payload = block.get("content")
    if isinstance(payload, list):
        return "".join(x.get("text", "") for x in payload if isinstance(x, dict))
    return str(payload or "")


def prompt_of(block):
    inp = block.get("input") or {}
    args = inp.get("arguments")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if not isinstance(args, dict):
        args = {}
    text = args.get("prompt")
    return text if isinstance(text, str) else ""


def prompt_bytes_match(prompt, raw):
    body = prompt.encode("utf-8")
    if body == raw:
        return "equal"
    if body == raw.rstrip(b"\r\n"):
        return "equal_modulo_final_line_break"
    if prompt.replace("\r\n", "\n").encode("utf-8") == raw.replace(b"\r\n", b"\n"):
        return "equal_modulo_line_endings"
    return "DIFFERENT"


def first_diff(a, b):
    """Позиция первого отличающегося байта (или длина общего префикса)."""
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n if len(a) != len(b) else -1


def collect(path, marker):
    calls, order, results, texts = {}, [], {}, {}
    with open(path, "rb") as handle:
        for line_no, raw in enumerate(handle, 1):
            try:
                record = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                continue
            stamp = record.get("timestamp")
            for block in blocks(record):
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("name") == "mcp_call":
                    inp = block.get("input") or {}
                    if inp.get("toolName") != SEND_TOOL:
                        continue
                    prompt = prompt_of(block)
                    key = block.get("id")
                    first = prompt.splitlines()[0][:80] if prompt else "(empty prompt)"
                    calls[key] = (line_no, stamp, first, len(prompt), marker in prompt)
                    texts[key] = prompt
                    order.append(key)
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                    text = result_text(block)
                    if "messageSent" in text:
                        status = "messageSent"
                    elif not text.strip():
                        status = "empty_result"
                    else:
                        status = "error: " + text[:70].replace("\n", " ")
                    results[block["tool_use_id"]] = status
    return calls, order, results, texts


def scan_inbound(path, raw):
    """Ищем письмо получателя в его же JSONL: блок type==text у роли user."""
    needle = raw.decode("utf-8", "replace").splitlines()[0]
    user_text = 0
    hits = []
    with open(path, "rb") as handle:
        for line_no, line in enumerate(handle, 1):
            try:
                record = json.loads(line.decode("utf-8", "replace"))
            except Exception:
                continue
            if (record.get("message") or {}).get("role") != "user":
                continue
            for block in blocks(record):
                if isinstance(block, dict) and block.get("type") == "text":
                    user_text += 1
                    text = block.get("text") or ""
                    if needle in text:
                        hits.append((line_no, record.get("timestamp"), len(text),
                                     prompt_bytes_match(text, raw)))
    return user_text, hits


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jsonl", default=None)
    parser.add_argument("--marker", default="")
    parser.add_argument("--compare-file", default=None)
    parser.add_argument("--inbound-file", default=None)
    parser.add_argument("--line", type=int, default=0)
    args = parser.parse_args()
    path = args.jsonl
    if not path:
        candidates = sorted(
            glob.glob(os.path.join(DEFAULT_DIR, "*.jsonl")),
            key=lambda p: os.path.getmtime(p),
            reverse=True,
        )
        if not candidates:
            raise SystemExit("нет JSONL-сеансов в " + DEFAULT_DIR)
        path = candidates[0]
    print("jsonl =", path, "bytes =", os.path.getsize(path))
    calls, order, results, texts = collect(path, args.marker)
    firsts = collections.Counter(calls[k][2] for k in order)
    dups = {k: v for k, v in firsts.items() if v > 1}
    print("sends =", len(order), "unique_firsts =", len(firsts), "dup_groups =", dups)
    for key in order:
        line_no, stamp, first, chars, hit = calls[key]
        status = results.get(key, "no_result")
        delivered = status == "messageSent"
        flags = []
        if firsts[first] > 1:
            flags.append("DUP")
        if not delivered:
            flags.append("NOT_DELIVERED")
        if hit:
            flags.append("MARKER")
        tail = ("  <== " + ",".join(flags)) if flags else ""
        print(f"  line {line_no:>6}  {stamp}  chars {chars:>5}  {status:<40} {first}{tail}")
    if args.compare_file:
        with open(args.compare_file, "rb") as handle:
            raw = handle.read()
        print("compare_file =", args.compare_file, "bytes =", len(raw))
        verdicts = collections.Counter()
        for key in order:
            line_no, stamp, _first, chars, _hit = calls[key]
            if args.line and line_no != args.line:
                continue
            verdict = prompt_bytes_match(texts[key], raw)
            verdicts[verdict] += 1
            body = texts[key].encode("utf-8")
            detail = "" if verdict != "DIFFERENT" else f"  pervoe_razlichie_bayt {first_diff(body, raw)}"
            print(f"  {verdict}  line {line_no}  {stamp}  prompt {len(body)} B / {chars} zn.  "
                  f"fayl {len(raw)} B{detail}")
            if verdict != "DIFFERENT":
                print(f"  MATCH {verdict}")
        print("verdicts =", dict(verdicts))
    if args.inbound_file:
        with open(args.inbound_file, "rb") as handle:
            raw_in = handle.read()
        user_text, in_hits = scan_inbound(path, raw_in)
        print("inbound_file =", args.inbound_file, "bytes =", len(raw_in))
        print("user_text_blocks =", user_text, "inbound_hits =", len(in_hits))
        for line_no, stamp, chars, verdict in in_hits:
            print(f"  INBOUND {verdict}  line {line_no}  {stamp}  chars {chars}")
    hits = [calls[k] for k in order if calls[k][4]]
    if hits:
        print("marker_hits =", len(hits), "delivered =", sum(1 for h in hits if results.get(
            next(k for k in order if calls[k] == h)) == "messageSent"))


if __name__ == "__main__":
    main()
