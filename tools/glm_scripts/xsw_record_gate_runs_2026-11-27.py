# -*- coding: utf-8 -*-
"""Записывает run id гейтов в hashes.txt из живого журнала прогонов.

Нужно потому, что `publish_pr_series.ps1 -Check` сверяет строку `feature/pr-N-verify run <id> workflow=` с
`runs/poll-summary.json`, а после force-push этих строк в каноне нет: ветки запушены, прогоны есть, журнал
есть - нет только переноса факта в носитель. Числа берутся из журнала, а не из памяти; формат строки задан
регекспом чекера, а не моим вкусом.

Запуск (из glm/scripts):
    python xsw_record_gate_runs_2026-11-27.py --check
    python xsw_record_gate_runs_2026-11-27.py --write
"""
from __future__ import annotations

import json
import os
import re
import sys

GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
SES = os.path.join(GLM, "2026-11-26_session")
HASHES = os.path.join(SES, "hashes.txt")
SUMMARY = os.path.join(SES, "runs", "poll-summary.json")
LAYERS = {1: ("pr/1-daemon-rig", "feature/pr-1-verify"), 2: ("pr/2-packages-gui", "feature/pr-2-verify"),
          3: ("pr/3-i18n-themes", "feature/pr-3-verify"), 4: ("pr/4-rig-ci-release", "feature/pr-4-verify"),
          5: ("pr/5-donations", "feature/pr-5-verify")}


def gate_facts():
    """Из журнала: {номер слоя: (run_id, workflow, conclusion, sha_match, expected_sha)}."""
    data = json.load(open(SUMMARY, encoding="utf-8"))
    out = {}
    for n, (_, branch) in LAYERS.items():
        row = data.get(branch) or {}
        problems = []
        if not row.get("run_id"):
            problems.append("нет run_id")
        if row.get("conclusion") != "success":
            problems.append("conclusion=%s" % row.get("conclusion"))
        if not row.get("sha_match"):
            problems.append("sha_match=%s" % row.get("sha_match"))
        if row.get("failed_steps"):
            problems.append("failed_steps=%s" % row["failed_steps"])
        if problems:
            raise SystemExit("ОТКАЗ: %s - %s, записывать нечего" % (branch, ", ".join(problems)))
        url = str(row.get("url") or "")
        out[n] = (row["run_id"], url)
    return out


def run_line(n, run_id, url, tip):
    """Строка в формате, который читает регексп чекера: ветка, run, workflow=..."""
    return ("    %s run %s workflow=%s; head_sha=%s; %s\n"
            % (LAYERS[n][1], run_id, "ci-verify" if n <= 3 else "ci", tip[:7], url))


def rewrite(text, facts):
    """Заменяет prose-строку гейта и вставляет строку run после tip verify-ветки; идемпотентно."""
    lines = text.splitlines(keepends=True)
    out, n, tips = [], None, {}
    for line in lines:
        m = re.match(r"^(pr/(\d)-[a-z0-9-]+)\s+tip\s+[0-9a-f]{7}\s+\(([0-9a-f]{40})\)", line)
        if m:
            n = int(m.group(2))
            out.append(line)
            continue
        if n and re.match(r"^\s+гейт: feature/pr-\d-verify", line):
            out.append("  гейт: %s на origin, прогон Actions - строкой ниже\n" % LAYERS[n][1])
            continue
        m = re.match(r"^(\s+)tip verify-ветки = ([0-9a-f]{40})\s*$", line)
        if n and m:
            tips[n] = m.group(2)
            out.append(line)
            out.append(run_line(n, facts[n][0], facts[n][1], m.group(2)))
            continue
        if re.match(r"^\s+feature/pr-\d-verify run \d+ workflow=", line):
            continue
        out.append(line)
    return "".join(out), tips


def verify(new, facts, tips):
    finds = []
    for n, (run_id, _) in facts.items():
        m = re.search(r"^    %s run (\d+) workflow=(\S+).*head_sha=([0-9a-f]{7});" % LAYERS[n][1],
                      new, re.M)
        if not m:
            finds.append("нет записи run для %s" % LAYERS[n][1])
        elif m.group(1) != str(run_id):
            finds.append("%s: записан run %s, журнал даёт %s" % (LAYERS[n][1], m.group(1), run_id))
        elif m.group(3) != tips.get(n, "")[:7]:
            finds.append("%s: head_sha строки run не равен tip verify-ветки" % LAYERS[n][1])
    if len(re.findall(r"^pr/\d-[a-z0-9-]+\s+tip ", new, re.M)) != 5:
        finds.append("исчез block заголовков слоёв")
    if "  прежний прогон слоя" not in new:
        finds.append("потеряны ссылки на прежние прогоны")
    return finds


def main():
    write = "--write" in sys.argv
    if not ("--check" in sys.argv or write):
        raise SystemExit("ОТКАЗ: жду --check или --write")
    old = open(HASHES, encoding="utf-8").read()
    facts = gate_facts()
    new, tips = rewrite(old, facts)
    finds = verify(new, facts, tips)
    print("слоёв %d, строк %d -> %d, вставлено run %d, заменено гейт-строк %d, находков %d, режим %s"
          % (len(facts), len(old.splitlines()), len(new.splitlines()),
             len(re.findall(r"^    feature/pr-\d-verify run \d+ workflow=", new, re.M))
             - len(re.findall(r"^    feature/pr-\d-verify run \d+ workflow=", old, re.M)),
             sum(1 for a, b in zip([l for l in old.splitlines(keepends=True) if re.match(r"^\s+гейт: ", l)],
                                   [l for l in new.splitlines(keepends=True) if re.match(r"^\s+гейт: ", l)])
                 if a != b),
             len(finds), "write" if write else "check"))
    for f in finds:
        print("  НАХОДКА:", f)
    if finds:
        return 1
    if write and new != old:
        with open(HASHES, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(new)
        print("hashes.txt перезаписан, строк %d (было %d)"
              % (len(new.splitlines()), len(old.splitlines())))
    elif write:
        print("hashes.txt уже содержит строки run - записи нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())
