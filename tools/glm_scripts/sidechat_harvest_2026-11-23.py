#!/usr/bin/env python3
"""Сбор наработок сайда a561ee88 (сеанс, который вёл аналитическую роль до меня) в glm-хранилище.

Режимы:
  --copy     пять летучих носителей (два tool-output + три пробы) в sidechat-a561ee88/
  --agents   финальные тексты двух Explore-субагентов из её же JSONL (локальной проекции нет)
  --list     только размеры и наличие, ничего не писать
Запись — исключительно в glm/2026-11-23_session/, исходники читаются.
"""
import io
import json
import os
import shutil
import sys

SESSION = "a561ee88-f0c5-4fbc-8b61-06e05ecff32d"
STORE = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-23_session"
OUTDIR = os.path.join(STORE, "sidechat-a561ee88")

VOLATILE = [
    (r"C:\Users\eXample\.qoder\tmp\E--eXample-Documents-Source-Github-Strata-3060Ti"
     r"\tool-outputs\session-" + SESSION + r"\bc7prebw4.output", "gguf-probe-bc7prebw4.output"),
    (r"C:\Users\eXample\.qoder\tmp\E--eXample-Documents-Source-Github-Strata-3060Ti"
     r"\tool-outputs\session-" + SESSION + r"\mcp_call_call_7aa1d8f158624709ad0e8e63.txt",
     "mcp-read-chat-session-3568a3e2-7aa1d8f1.txt"),
    (r"E:\tmp\gguf_probe.py", "gguf_probe.py"),
    (r"E:\tmp\gguf_probe2.py", "gguf_probe2.py"),
    (r"E:\tmp\sm_query.py", "sm_query.py"),
]

SEGROOT = os.path.join(os.path.expanduser("~"), ".qoder", "logs", "sessions")


def segments():
    """Список jsonl-сегментов сайда (проект может быть записан под любым slug)."""
    found = []
    for slug in os.listdir(SEGROOT):
        cand = os.path.join(SEGROOT, slug, SESSION)
        if os.path.isdir(cand):
            for root, _dirs, files in os.walk(cand):
                for f in files:
                    if f.endswith(".jsonl"):
                        found.append(os.path.join(root, f))
    return sorted(found)


def blocks_of(msg):
    m = msg.get("message") or {}
    content = m.get("content")
    if isinstance(content, str):
        return [(m.get("role"), content)]
    out = []
    if isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and b.get("text"):
                out.append((m.get("role"), b["text"]))
            elif b.get("type") == "tool_result":
                inner = b.get("content")
                if isinstance(inner, str):
                    out.append(("tool_result", inner))
                elif isinstance(inner, list):
                    for x in inner:
                        if isinstance(x, dict) and x.get("text"):
                            out.append(("tool_result", x["text"]))
    return out


def agents(mode):
    files = segments()
    if not files:
        print("Сегментов сайда не найдено ни в одном slug: %s" % SEGROOT)
        return 1
    texts = []
    for path in files:
        with io.open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                ev = rec.get("event") or rec.get("type") or ""
                if ev not in ("tool.result", "tool.completed", "tool.response"):
                    continue
                data = rec.get("data") or rec
                name = (data.get("tool") or data.get("toolName") or "")
                if "Agent" not in str(name):
                    continue
                for _role, txt in blocks_of(data.get("message") or {}):
                    texts.append(txt)
                if data.get("result"):
                    r = data["result"]
                    if isinstance(r, str):
                        texts.append(r)
                    elif isinstance(r, dict):
                        for k in ("text", "output", "report", "content"):
                            if isinstance(r.get(k), str):
                                texts.append(r[k])
    if not texts:
        # запасной канал: текст отчёта лежит в записях роли assistant рядом с вызовом Agent
        for path in files:
            with io.open(path, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    msg = rec.get("message") or rec
                    if (msg.get("role") or msg.get("message", {}).get("role")) == "assistant":
                        for _r, txt in blocks_of(msg):
                            if len(txt) > 900:
                                texts.append(txt)
    texts = [t for t in texts if t.strip()]
    texts.sort(key=len, reverse=True)
    picked = texts[:4]
    if mode != "--agents":
        print("кандидатов: %d, размеры: %s" % (len(texts), [len(t) for t in texts[:8]]))
        return 0
    if not picked:
        print("Отчётов субагентов в сегментах не найдено.")
        return 2
    os.makedirs(OUTDIR, exist_ok=True)
    for i, t in enumerate(picked, 1):
        dst = os.path.join(OUTDIR, "explore-report-%02d.md" % i)
        with io.open(dst, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(t.rstrip() + "\n")
        print("записан %s (%d символов)" % (dst, len(t)))
    return 0


def listing():
    total = 0
    for src, name in VOLATILE:
        if os.path.isfile(src):
            n = os.path.getsize(src)
            total += n
            print("есть %9d Б  %s -> %s" % (n, src, name))
        else:
            print("НЕТ          0 Б  %s" % src)
    print("итого %d Б (%.0f КиБ)" % (total, total / 1024.0))
    print("сегментов: %s" % [os.path.basename(p) for p in segments()])
    return 0


def copy():
    os.makedirs(OUTDIR, exist_ok=True)
    for src, name in VOLATILE:
        if not os.path.isfile(src):
            print("пропущено (нет исходника): %s" % src)
            continue
        dst = os.path.join(OUTDIR, name)
        shutil.copyfile(src, dst)
        print("скопирован %s (%d Б)" % (dst, os.path.getsize(dst)))
    return 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--list"
    if mode == "--list":
        return listing()
    if mode == "--copy":
        return copy()
    if mode == "--agents":
        return agents("--agents")
    if mode == "--agents-list":
        return agents("--agents-list")
    print("неизвестный режим: %s" % mode)
    return 3


if __name__ == "__main__":
    sys.exit(main())
