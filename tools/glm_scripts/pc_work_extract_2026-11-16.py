"""Извлечение того, что реально делалось на локальном ПК, за окно 14.11 16:30 -> сейчас.

Режимы:
  --git      все репозитории стенда: коммиты после 2026-11-14 16:00 (локальное время)
             с автором, датой, numstat-агрегатом; поиск .git на глубине до 3
  --jsonl    хронология из логов сеансов Qoder: реплики пользователя, содержательные
             ответы ассистента, вызовы инструментов (Write/Edit/Bash/гит) с целями
             и агрегат «какие файлы правились»
  --repos    только список найденных репозиториев (префлайт для --git)

Метки времени в JSONL — UTC, локальное время = UTC + 3 ч. Выход --jsonl пишется
артефактом, сводка печатается в консоль. Только чтение чужих файлов.
"""

import datetime as dt
import json
import pathlib
import subprocess
import sys
from collections import Counter, defaultdict

SINCE_LOCAL = dt.datetime(2026, 11, 14, 16, 0)
SINCE_UTC = SINCE_LOCAL - dt.timedelta(hours=3)

SCAN_ROOTS = [
    pathlib.Path(r"C:\Projects"),
    pathlib.Path(r"E:\eXample\Documents\Source\Github"),
]

SESSION_LOGS = [
    pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock\211f8688-a11f-4b8f-ba1c-23d9f6b9a227.jsonl"),
    pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-gpu-unlock\d1f8d1b8-f1fe-4798-914e-d452926abd8b.jsonl"),
    pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Fork-github-desktop-bahooo\db0a8691-d410-4d0c-851e-e75022322ff1.jsonl"),
    pathlib.Path(r"C:\Users\eXample\.qoder\projects\E--eXample-Documents-Source-Github-Qoder-i18n\f2b0972f-db6e-4d94-869d-6b6656ba0efb.jsonl"),
]

OUT_MD = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\pc-work-timeline-2026-11-16.md")
OUT_COMMITS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\git-commits-since-2026-11-14-1600.txt")

SKIP_USER_PREFIXES = (
    "<system-reminder", "<local-command", "Caveat:", "This session is being continued",
    "<command-name", "<command-message", "[Request interrupted", "<task-notification",
)

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
RUN_TOOLS = {"Bash"}
AGENT_TOOLS = {"Agent", "TaskCreate", "TaskUpdate"}

MAX_ASSISTANT_CHARS = 2200


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def find_repos():
    found = []
    for root in SCAN_ROOTS:
        if not root.exists():
            continue
        for depth in range(1, 4):
            pattern = "/".join(["*"] * depth)
            for d in sorted(root.glob(pattern)):
                if not d.is_dir():
                    continue
                if (d / ".git").exists():
                    found.append(d)
    # дубликаты по имени
    uniq = {}
    for d in found:
        uniq[str(d).lower()] = d
    return sorted(uniq.values())


def numstat_total(text):
    files = 0
    adds = dels = 0
    for ln in text.splitlines():
        parts = ln.split("\t")
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit():
            files += 1
            adds += int(parts[0])
            dels += int(parts[1])
    return files, adds, dels


def mode_repos() -> int:
    print("=== --repos: найдено репозиториев ===")
    for d in find_repos():
        rc, out, _ = run(["git", "-C", str(d), "rev-parse", "--abbrev-ref", "HEAD"])
        rc2, remote, _ = run(["git", "-C", str(d), "config", "--get", "remote.origin.url"])
        print(f"  {d}  [{out.strip()}]  origin={remote.strip()}")
    return 0


def mode_git() -> int:
    lines = []
    per_repo = {}
    fmt = "%H\x1f%h\x1f%ad\x1f%an\x1f%s"
    for d in find_repos():
        rc, out, err = run(["git", "-C", str(d), "log", "--all", "--no-merges",
                            f"--since={SINCE_LOCAL:%Y-%m-%d %H:%M:%S}",
                            "--date=iso-local", f"--pretty=format:{fmt}"])
        if rc != 0:
            print(f"  git log failed in {d}: {err.strip()[:120]}")
            continue
        commits = [c for c in out.splitlines() if c.strip()]
        if not commits:
            continue
        lines.append(f"\n### {d}")
        n_files = n_add = n_del = 0
        for c in commits:
            full, short, when, who, subj = (c.split("\x1f") + [""] * 5)[:5]
            rc2, ns, _ = run(["git", "-C", str(d), "show", "--numstat",
                              "--format=", full])
            f, a, dl = numstat_total(ns)
            n_files += f
            n_add += a
            n_del += dl
            lines.append(f"  {short} {when} {who}: {subj}  (+{a}/-{dl}, {f} файлов)")
        lines.append(f"  ИТОГО: {len(commits)} коммитов, {n_files} файлов, +{n_add}/-{n_del}")
        per_repo[str(d)] = (len(commits), n_add, n_del)
    print("=== --git: коммиты после 2026-11-14 16:00 (локально) ===")
    body = "\n".join(lines) if lines else "коммитов не найдено"
    print(body)
    OUT_COMMITS.parent.mkdir(parents=True, exist_ok=True)
    OUT_COMMITS.write_text(body, encoding="utf-8")
    print(f"\n  артефакт: {OUT_COMMITS}")
    tot = sum(v[0] for v in per_repo.values())
    print(f"  сводка: репозиториев с коммитами={len(per_repo)}, коммитов всего={tot}")
    return 0


def classify(text: str) -> str:
    low = text.lower()
    gpu = any(k in low for k in ("5080", "kit572", "home-pc", "foreign"))
    i18n = any(k in low for k in ("i18n", "qoder", "локализа", "plugin", "skill"))
    desktop = "github desktop" in low or "desktop-" in low
    return "5080" if gpu and not i18n else ("i18n" if i18n else ("desktop" if desktop else "стенд"))


def content_iter(obj):
    msg = obj.get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        yield "text", content
    elif isinstance(content, list):
        for part in content:
            if not isinstance(part, dict):
                continue
            kind = part.get("type")
            if kind == "text":
                yield "text", part.get("text", "")
            elif kind == "tool_use":
                yield "tool_use", part
            elif kind == "tool_result":
                yield "tool_result", part
            elif kind == "thinking":
                yield "thinking", part.get("thinking", "")


def mode_jsonl() -> int:
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    out = []
    edited = Counter()
    bash_targets = Counter()
    per_day = defaultdict(Counter)
    stats = Counter()

    for log in SESSION_LOGS:
        if not log.exists():
            out.append(f"\n## ЛОГ НЕ НАЙДЕН: {log}\n")
            continue
        out.append(f"\n\n# Сеанс {log.parent.name[:8]} ({log.name})\n")
        with log.open("r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    stats["строки-не-JSON"] += 1
                    continue
                stamp = obj.get("timestamp") or obj.get("ts") or ""
                try:
                    t_utc = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                    t_loc = t_utc.astimezone() .replace(tzinfo=None)
                except Exception:
                    t_loc = None
                if t_loc is None or t_loc < SINCE_LOCAL:
                    continue
                stats["записей в окне"] += 1
                per_day[t_loc.strftime("%m-%d")]["записей"] += 1
                role = (obj.get("message") or {}).get("role") or obj.get("type") or "?"
                hhmm = t_loc.strftime("%m-%d %H:%M")
                for kind, payload in content_iter(obj):
                    if kind == "thinking":
                        continue
                    if kind == "tool_result":
                        continue
                    if kind == "text":
                        text = (payload or "").strip()
                        if not text:
                            continue
                        if role == "user":
                            if text.startswith(SKIP_USER_PREFIXES):
                                continue
                            out.append(f"\n**[{hhmm}] ПОЛЬЗОВАТЕЛЬ:** {text}\n")
                        elif role == "assistant" and len(text) >= 200:
                            cut = text[:MAX_ASSISTANT_CHARS]
                            if len(text) > MAX_ASSISTANT_CHARS:
                                cut += f" …[усечено, всего {len(text)} симв.]"
                            out.append(f"\n[{hhmm}] ОТВЕТ: {cut}\n")
                    elif kind == "tool_use":
                        name = payload.get("name")
                        inp = payload.get("input") or {}
                        if name in EDIT_TOOLS:
                            p = str(inp.get("file_path", ""))
                            edited[p] += 1
                            if p:
                                out.append(f"[{hhmm}] {name} {p}")
                        elif name in RUN_TOOLS:
                            cmd = str(inp.get("command", "")).replace("\n", " ")
                            bash_targets[cmd[:120]] += 1
                            if any(k in cmd for k in ("git commit", "robocopy", "move ", "Copy-Item",
                                                       "Remove-Item", "cmake", "dotnet build",
                                                       "llama-server", "strata-q36", "python scripts")):
                                out.append(f"[{hhmm}] Bash: {cmd[:300]}")
                        elif name in AGENT_TOOLS:
                            desc = str(inp.get("description", inp.get("subject", "")))[:120]
                            out.append(f"[{hhmm}] {name}: {desc}")

    out.append("\n\n# АГРЕГАТ: файлы, которые правились\n")
    for p, n in edited.most_common(200):
        out.append(f"  {n:>3}x  {p}")
    out.append("\n# АГРЕГАТ: команды с заметными мишенями\n")
    for c, n in bash_targets.most_common(120):
        out.append(f"  {n:>3}x  {c}")
    out.append("\n# АГРЕГАТ: записи по дням\n")
    for day in sorted(per_day):
        out.append(f"  {day}: записей {per_day[day]['записей']}")

    OUT_MD.write_text("\n".join(out), encoding="utf-8")
    print("=== --jsonl готово ===")
    for k, v in sorted(stats.items()):
        print(f"  {k}: {v}")
    print(f"  уникальных файлов правилось: {len(edited)}")
    print(f"  размер артефакта: {OUT_MD.stat().st_size:,} Б  -> {OUT_MD}")
    return 0


def main() -> int:
    args = [a for a in sys.argv[1:] if a.startswith("--")] or ["--repos"]
    modes = {"--git": mode_git, "--jsonl": mode_jsonl, "--repos": mode_repos}
    for a in args:
        fn = modes.get(a)
        if fn is None:
            print(f"неизвестный режим: {a}")
            return 2
        rc = fn()
        if rc:
            return rc
    return 0


if __name__ == "__main__":
    sys.exit(main())
