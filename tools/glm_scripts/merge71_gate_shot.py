# -*- coding: utf-8 -*-
# Съёмка merge-gate на текущем дереве с дампом отчёта и разбивкой блокеров по префиксам.
# Использование: python merge71_gate_shot.py ФАЙЛ_ОТЧЕТА [--run-checks]
# Выход: rc гейта, result, число блокеров, счётчики по префиксам, отдельно якорные блокеры.

import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
PLAN = "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"
ANCHOR_PREFIXES = ("ours-anchor-missing", "upstream-anchor-missing", "anchor", "drop-replacement-missing")


def main():
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "tmp/nmerge71/gate-untitled.json"
    extra = ["--run-checks"] if "--run-checks" in sys.argv else []
    g = subprocess.run([sys.executable, "-X", "utf8", "-m", "tools.upstream_merge.merge_gate.cli",
                        "check", "--repo", ".", "--plan", PLAN, "--format", "json"] + extra,
                       cwd=str(REPO), capture_output=True, text=True, encoding="utf-8")
    out.write_text(g.stdout, encoding="utf-8")
    print("отчёт: %s | %d Б | stderr %d Б" % (out, out.stat().st_size, len(g.stderr or "")))
    if g.stderr:
        print("stderr:", g.stderr.strip()[:400])
    try:
        rep = json.loads(g.stdout)
    except Exception as exc:
        print("ОТКАЗ: отчёт не JSON (%s), rc=%d" % (exc, g.returncode))
        return 3
    blockers = rep.get("blockers") or []
    print("rc=%d | result=%s | блокеров %d" % (g.returncode, rep.get("result"), len(blockers)))
    # Блокеры приходят строками вида "код: детализация" (иногда словарём) — нормализуем к коду.
    def code_of(b):
        if isinstance(b, dict):
            return b.get("code") or b.get("kind") or json.dumps(b, ensure_ascii=False)
        return str(b).split(":", 1)[0].strip()

    counts = {}
    for b in blockers:
        code = code_of(b)
        counts[code] = counts.get(code, 0) + 1
    for code, num in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print("  %-42s %d" % (code, num))
    anchor = [b for b in blockers if code_of(b).startswith(ANCHOR_PREFIXES)]
    print("якорных блокеров: %d%s" % (len(anchor), "" if anchor else " -> нет"))
    for b in anchor:
        print("   ", b)
    tree = rep.get("tree") or {}
    if tree:
        print("дерево:", tree)
    print("полный список блокеров:")
    for b in blockers:
        print("  -", b if isinstance(b, str) else json.dumps(b, ensure_ascii=False))
    checks = rep.get("checks") or []
    if checks:
        print("исполненные checks: %d" % len(checks))
        for c in checks:
            print("  - %s | ok=%s | rc=%s | %s" % (c.get("name"), c.get("ok"), c.get("returncode"),
                                                   (c.get("stderr") or c.get("stdout") or "").strip()[:120]))
    if rep.get("notRun"):
        print("notRun: %d -> %s" % (len(rep["notRun"]), json.dumps(rep.get("notRunReasons") or {}, ensure_ascii=False)[:300]))
    cs = rep.get("checkState") or {}
    for key in ("before", "after"):
        if isinstance(cs.get(key), dict):
            print("checkState.%s: head=%s dirty=%d" % (key, str(cs[key].get("head"))[:9], len(cs[key].get("status") or [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
