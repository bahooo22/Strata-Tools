"""Серия L, часть без GPU: откат путей KAT IQ4_XS на D:, ожидание конца очереди, сводка.

1. В действующих файлах harness (scripts, docs, README, README_en, reports) и glm/scripts
   возвращает путь KAT IQ4_XS на D: (на G: остаётся только Q5_K_S). Строки без IQ4_XS
   не трогает: Q5_K_S физически лежит на G:.
2. Ждёт маркер STAGEL_DONE в stageL-runs-2026-11-09.log (до 6 часов) и собирает
   stageK-final-summary.md из stageL-results.jsonl и sha-mtp/*.txt.

Запуск: python wait_and_summarize_stageL_2026_11_09.py
"""
import json
import pathlib
import re
import time

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESS = GLM / "2026-11-09_session"
LOG = SESS / "stageL-runs-2026-11-09.log"
RESULTS = SESS / "stageL-results.jsonl"
SUMMARY = SESS / "stageK-final-summary.md"
HARNESS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness")

OLD = [r"G:\Strata+Llama\Models\katcoder", "G:/Strata+Llama/Models/katcoder"]
NEW = [r"D:\Strata\models\katcoder", "D:/Strata/models/katcoder"]


def revert_paths() -> list[str]:
    files = [HARNESS / "README.md", HARNESS / "README_en.md", HARNESS / "reports/profiles.md"]
    files += sorted((HARNESS / "scripts").glob("*.bat")) + sorted((HARNESS / "scripts").glob("*.ps1"))
    files += sorted((HARNESS / "docs").glob("*.md"))
    files += sorted((GLM / "scripts").glob("*.sh")) + sorted((GLM / "scripts").glob("*.py"))
    touched = []
    for p in files:
        try:
            t = p.read_text(encoding="utf-8")
        except Exception:
            continue
        out = []
        hit = 0
        for line in t.splitlines(keepends=True):
            if "katcoder" in line and "IQ4_XS" in line:
                for a, b in zip(OLD, NEW):
                    if a in line:
                        line = line.replace(a, b)
                        hit += 1
            out.append(line)
        if hit:
            p.write_text("".join(out), encoding="utf-8", newline="")
            touched.append(f"{p}: {hit}")
    return touched


def wait_done(limit_h: float = 6.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < limit_h * 3600:
        if LOG.exists() and "STAGEL_DONE" in LOG.read_text(encoding="utf-8", errors="replace"):
            return True
        time.sleep(60)
    return False


def summarize() -> str:
    lines = ["# Серия L: итоговая сводка 09.11.2026", "",
             "Автосводка по stageL-results.jsonl и sha-mtp/*.txt. Проверить вручную:",
             "запас = 8192 − VRAM max; pp/tg — из поля raw.", ""]
    rows = []
    if RESULTS.exists():
        for ln in RESULTS.read_text(encoding="utf-8").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            raw = {}
            op = r.get("out")
            if op and pathlib.Path(op).exists():
                txt = pathlib.Path(op).read_text(encoding="utf-8", errors="replace").strip()
                for cand in reversed(txt.splitlines()):
                    try:
                        raw = json.loads(cand)
                        break
                    except Exception:
                        continue
            rows.append((r.get("stage", "?"), r.get("ncmoe", "?"),
                         raw.get("pp"), raw.get("tg"), r.get("vram_max_mib"), r.get("reserve_mib"),
                         raw.get("prompt_n"), raw.get("error")))
    lines += ["| точка | ncmoe | prompt | pp | tg | VRAM max | запас | примечание |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for st, nc, pp, tg, vmax, res, pn, err in rows:
        note = err or ""
        lines.append(f"| {st} | {nc} | {pn or '—'} | {fmt(pp)} | {fmt(tg)} | {vmax or '—'} | {res or '—'} | {note} |")
    lines += ["", "## SHA MTP (4k, Страта, build main)", ""]
    for name in ("sha-control.txt", "sha-0v2.txt"):
        p = SESS / "sha-mtp" / name
        if p.exists():
            tail = [l for l in p.read_text(encoding="utf-8", errors="replace").splitlines()
                    if "rc_a" in l or "sizes" in l or "float_diffs" in l]
            lines.append(f"- `{name}`: " + ("; ".join(tail) if tail else "нет строк вердикта"))
        else:
            lines.append(f"- `{name}`: файла нет")
    text = "\n".join(lines) + "\n"
    SUMMARY.write_text(text, encoding="utf-8", newline="")
    return text


def fmt(v):
    return "—" if v in (None, "") else (f"{v:.2f}" if isinstance(v, (int, float)) else str(v))


def main() -> int:
    touched = revert_paths()
    print("пути возвращены на D::", "; ".join(touched) if touched else "нечего менять")
    ok = wait_done()
    print("STAGEL_DONE:", "есть" if ok else "не дождались за 6 ч")
    print(summarize())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
