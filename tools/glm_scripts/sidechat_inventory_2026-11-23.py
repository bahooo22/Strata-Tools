#!/usr/bin/env python3
"""Съёмка описаний инструментов из исполняющего лога сеанса Qoder.

Логи вида .qoder/logs/sessions/<proj>/<sessionId>/segments/*.jsonl содержат
события tool.requested / tool.execution.finished без полного текста ответов,
но с аргументами вызовов. Скрипт отдаёт: какие файлы сеанс создал или правил,
какие команды гонял, каких субагентов поднимал.

Режимы: --files (пути Write/Edit/Notebook), --bash (команды), --agents (субагенты),
--all (всё тремя блоками, по умолчанию).
"""
import argparse
import collections
import json
import os
import sys

DEFAULT_LOG = (
    "C:/Users/eXample/.qoder/logs/sessions/"
    "E--eXample-Documents-Source-Github-Strata-3060Ti/"
    "a561ee88-f0c5-4fbc-8b61-06e05ecff32d/segments"
)


def rel_path(path, cwd):
    if not isinstance(path, str) or not path:
        return None
    if os.path.isabs(path):
        return path.replace("\\", "/")
    return (cwd.rstrip("/") + "/" + path.replace("\\", "/")).replace("\\", "/")


def load(segments_dir):
    for name in sorted(os.listdir(segments_dir)):
        if not name.endswith(".jsonl"):
            continue
        with open(os.path.join(segments_dir, name), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=DEFAULT_LOG)
    ap.add_argument("--files", action="store_true")
    ap.add_argument("--bash", action="store_true")
    ap.add_argument("--agents", action="store_true")
    ap.add_argument("--tools", action="store_true")
    ap.add_argument("--since", default=None, help="только события с ts >= подстроки, напр. 2026-11-23")
    args = ap.parse_args()
    want_all = not (args.files or args.bash or args.agents or args.tools)

    counts = collections.Counter()
    files = collections.Counter()
    bash = []
    agents = []
    statuses = collections.Counter()
    cwd = ""
    evs = 0

    for ev in load(args.log):
        if args.since and not str(ev.get("ts", "")).startswith(args.since):
            if args.since in str(ev.get("ts", "")):
                pass
            else:
                continue
        evs += 1
        typ = ev.get("type")
        data = ev.get("data") or {}
        if typ == "session.phase.started" and isinstance(data.get("cwd"), str):
            cwd = data["cwd"]
        if typ != "tool.requested":
            if typ == "tool.execution.finished":
                statuses[str(data.get("status") or data.get("ok"))] += 1
            continue
        name = str(data.get("tool_name") or data.get("name") or "?")
        counts[name] += 1
        inp = data.get("input") or data.get("args") or {}
        if isinstance(inp, str):
            try:
                inp = json.loads(inp)
            except json.JSONDecodeError:
                inp = {"raw": inp}
        if not isinstance(inp, dict):
            continue
        if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            files[rel_path(inp.get("file_path") or inp.get("notebook_path") or "", cwd)] += 1
        elif name in ("Bash", "bash"):
            bash.append((str(ev.get("ts", ""))[:19], str(inp.get("command", ""))[:400]))
        elif name in ("Agent", "agent"):
            agents.append((str(ev.get("ts", ""))[:19], str(inp.get("subagent_type") or ""),
                           str(inp.get("description") or "")[:120]))

    print(f"# событий просмотрено: {evs}; cwd сеанса: {cwd or '(не известен)'}")
    print(f"# статусы исполнений: {dict(statuses)}")
    if want_all or args.tools:
        print("\n== счётчик инструментов ==")
        for k, v in counts.most_common():
            print(f"{v:5d}  {k}")
    if want_all or args.files:
        print(f"\n== файлы Write/Edit ({len(files)} уникальных) ==")
        for p, n in files.most_common():
            print(f"{n:4d}  {p}")
    if want_all or args.bash:
        print(f"\n== команды Bash ({len(bash)}) ==")
        for ts, cmd in bash:
            one = " ".join(cmd.split())
            print(f"{ts}  {one}")
    if want_all or args.agents:
        print(f"\n== субагенты ({len(agents)}) ==")
        for ts, t, d in agents:
            print(f"{ts}  {t}  {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
