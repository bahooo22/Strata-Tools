"""Задержка доставки supervise-канала: её отправка против появления письма в моём сеансе.

Мера читает ДВА JSONL:
  * журнал отправляющей стороны - вызовы mcp__builtin__send_message_to_chat_session
    с непустым arguments.prompt, статус доставки берётся из tool_result (messageSent);
  * журнал принимающей стороны - первую user-запись, в тексте которой встречается
    первая строка этого же prompt. Разметка этой записи и есть факт доставки.

Вывод: письмо, время отправки, время доставки, разрыв. Если письмо не найдено у
принимающей - оно ещё в полёте (очередь), а не потеряно.

Запуск:
    python n_delivery_latency.py [--sender PATH] [--receiver PATH] [--since 2026-12-02]
"""

import argparse
import datetime
import json
import os

PROJECT = r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Strata-3060Ti"
SEND_TOOL = "mcp__builtin__send_message_to_chat_session"


def records(path):
    with open(path, "rb") as handle:
        for line_no, raw in enumerate(handle, 1):
            try:
                yield line_no, json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                continue


def texts(record):
    msg = record.get("message") or {}
    blocks = msg.get("content")
    out = []
    if isinstance(blocks, list):
        for bl in blocks:
            if isinstance(bl, dict) and bl.get("type") == "text":
                out.append(bl.get("text") or "")
            elif isinstance(bl, str):
                out.append(bl)
    elif isinstance(blocks, str):
        out.append(blocks)
    return out


def role(record):
    msg = record.get("message") or {}
    return msg.get("role") or record.get("role")


def sent_letters(path):
    calls, results = [], {}
    for line_no, rec in records(path):
        msg = rec.get("message") or {}
        blocks = msg.get("content")
        if not isinstance(blocks, list):
            continue
        for bl in blocks:
            if not isinstance(bl, dict):
                continue
            if bl.get("type") == "tool_use" and bl.get("name") == "mcp_call":
                inp = bl.get("input") or {}
                if inp.get("toolName") != SEND_TOOL:
                    continue
                prompt = (inp.get("arguments") or {}).get("prompt") or ""
                if not prompt.strip():
                    continue
                calls.append({
                    "id": bl.get("id"), "line": line_no, "ts": rec.get("timestamp"),
                    "first": prompt.splitlines()[0].strip(),
                })
            elif bl.get("type") == "tool_result" and bl.get("tool_use_id"):
                payload = bl.get("content")
                if isinstance(payload, list):
                    payload = "".join(x.get("text", "") for x in payload if isinstance(x, dict))
                text = str(payload or "")
                if bl["tool_use_id"] in {c["id"] for c in calls}:
                    results[bl["tool_use_id"]] = "delivered" if "messageSent" in text else "rejected"
    for call in calls:
        call["status"] = results.get(call["id"], "no_result")
    return calls


def arrivals(path, wanted, since):
    found = {}
    for line_no, rec in records(path):
        stamp = str(rec.get("timestamp") or "")
        if since and not stamp.startswith(since):
            continue
        if role(rec) != "user":
            continue
        blob = "\n".join(texts(rec))
        for key in wanted:
            if key and key in blob and key not in found:
                found[key] = (stamp, line_no)
    return found


def gap(a, b):
    if not a or not b:
        return "?"
    fmt = "%Y-%m-%dT%H:%M:%S.%fZ"
    try:
        ta = datetime.datetime.strptime(a, fmt).replace(tzinfo=datetime.timezone.utc)
        tb = datetime.datetime.strptime(b, fmt).replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return "?"
    secs = int((tb - ta).total_seconds())
    return f"{secs // 60} мин {secs % 60:02d} с" if secs >= 0 else f"отрицательный ({secs} с)"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sender", default=os.path.join(PROJECT, "9ba7a8a6-9973-4bce-8a66-93acde030932.jsonl"))
    parser.add_argument("--receiver", default=os.path.join(PROJECT, "443fddf1-c6a1-4de1-a762-0b61e5ca941c.jsonl"))
    parser.add_argument("--since", default="2026-12-02")
    args = parser.parse_args()

    calls = [c for c in sent_letters(args.sender) if (c["ts"] or "").startswith(args.since)]
    latest = {}
    for call in calls:
        if call["status"] == "delivered":
            prev = latest.get(call["first"])
            if prev is None or prev["ts"] < call["ts"]:
                latest[call["first"]] = call
        elif call["first"] not in latest:
            latest.setdefault(call["first"], call)
    wanted = {key: None for key in latest}
    arrived = arrivals(args.receiver, wanted, args.since)
    print("sender   =", os.path.basename(args.sender))
    print("receiver =", os.path.basename(args.receiver))
    print("since    =", args.since, " sends(delivered) =", sum(1 for c in calls if c["status"] == "delivered"))
    rows = []
    for key, call in latest.items():
        at, _ = arrived.get(key, (None, None))
        rows.append((call["ts"] or "", key, call["status"], at, gap(call["ts"], at)))
    for ts, key, status, at, g in sorted(rows):
        print(f"  {ts}  {status:<9} -> {at or 'В ПОЛЁТЕ (очередь)'}  задержка {g:<14} {key[:64]}")


if __name__ == "__main__":
    main()
