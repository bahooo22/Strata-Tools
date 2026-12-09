from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import sys
import time
from pathlib import Path

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
DEFAULT_OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/prefix-cache")
DEFAULT_MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
DEFAULT_EXE = pathlib.Path(r"F:/tmp/q35-prefix-cache-build/strata-q36.exe")
DEFAULT_ROOT = pathlib.Path(r"E:/tmp/cand-q35-prefix-cache/terminal")
DEFAULT_MASTER = pathlib.Path(r"E:/tmp/master.txt")

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/terminal/tools")
from strata_tokenizer import Tokenizer

sys.path.insert(0, str(DEFAULT_ROOT / "tools/qwen35"))
from q36_harness import Eng

_spec = importlib.util.spec_from_file_location("route_matrix", SCRIPTS / "q35_route_matrix_2026-11-25.py")
_route = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_route)
barrier = _route.barrier


def request(eng: Eng, ids: list[int], n: int) -> dict[str, object]:
    started = time.time()
    eng.send("GEN %d deterministic=1 %s" % (n, ",".join(map(str, ids))))
    tokens: list[int] = []
    resume = None
    fresh = None
    ttft = None
    done = None
    while True:
        line = eng.line(timeout=600)
        if line is None:
            raise RuntimeError("engine ended")
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line.startswith("RESUME "):
            resume = int(line.split()[1])
        elif line.startswith("PP "):
            fields = line.split()
            fresh = int(fields[2])
        elif line.startswith("T "):
            if ttft is None:
                ttft = time.time() - started
            tokens.append(int(line.split()[1]))
        elif line.startswith("DONE"):
            done = line
            break
    return {"tokens": tokens, "resume": resume, "fresh": fresh, "ttft": ttft,
            "wall": time.time() - started, "done": done}


def first_diff(a: list[int], b: list[int]) -> int | None:
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            return i
    if len(a) != len(b):
        return min(len(a), len(b))
    return None


def decide(full_stable: bool, split_stable: bool, geometry_diff: bool | None,
           resume_matches_split: bool | None) -> dict[str, object]:
    if not full_stable or not split_stable:
        return {"code": "UNSTABLE", "conclusion": "Повторы F/S нестабильны; эксперимент невалиден",
                "next": "Повторить order-controlled прогон, не менять restore"}
    if geometry_diff is True:
        if resume_matches_split is True:
            return {"code": "GEOMETRY_ONLY", "conclusion": "Geometry доказана; restore совпал с split",
                    "next": "Не патчить restore; выбрать quality acceptance или boundary alignment"}
        if resume_matches_split is False:
            return {"code": "GEOMETRY_AND_RESTORE", "conclusion": "Geometry доказана; resume отличается от split",
                    "next": "Сначала isolate restore/placement, затем выбор acceptance"}
        return {"code": "GEOMETRY_PROVEN", "conclusion": "Geometryalone достаточно для расхождения",
                "next": "Запустить R arm перед выбором fix"}
    if resume_matches_split is False:
        return {"code": "RESTORE", "conclusion": "Geometry не воспроизвелась; resume отличается от split",
                "next": "Исследовать restore/placement, не выравнивать boundaries вслепую"}
    return {"code": "NOT_REPRODUCED", "conclusion": "F/S/R совпали; исходное расхождение не воспроизведено",
            "next": "Проверить harness, order и provenance исходного результата"}


def run_arm(label: str, kind: str, ids: list[int], args: argparse.Namespace, out: Path,
            override_token: int | None = None) -> dict[str, object]:
    env = dict(os.environ)
    env["STRATA_Q35_PREFIX_CACHE"] = "1" if kind == "R" else "0"
    env["STRATA_Q36_FIXED_SLOTS"] = "1"
    env["STRATA_Q36_CKPT_N"] = "4"
    env["STRATA_Q36_CKPT_EVERY"] = "4096"
    env["STRATA_Q36_CKPT_TRACE"] = "1"
    env["STRATA_ENGINE_STALL_S"] = "120"
    argv = ["--native", str(args.model), "--max-context", "32768", "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--kv-type", "q4_0", "--super-chunk", "8", "--mtp", "0",
            "--fa", "-2", "--fa-tile", "4", "--vram-reserve-mib", "512", "--att-mb", "256"]
    log = out / f"geometry-check-{label}-engine.log"
    barrier()
    eng = Eng(str(args.exe), argv, env=env, log=str(log))
    try:
        primer = None
        if kind in {"S", "R"}:
            primer_n = 2 if kind == "R" else 1
            primer = request(eng, ids[:7000], primer_n)
            if len(primer["tokens"]) != primer_n:
                raise RuntimeError(f"{label}: primer emitted {len(primer['tokens'])} tokens, expected {primer_n}")
        if kind == "R" and override_token is None:
            override_token = (primer["tokens"][-1] + 1) % args.vocab_size
        prompt_ids = ids if override_token is None else ids[:7000] + [override_token] + ids[7001:]
        row = request(eng, prompt_ids, 32)
        row.update({"label": label, "kind": kind, "primer": primer, "engineLog": str(log),
                    "overrideToken": override_token})
        if kind == "F":
            if row["fresh"] != 7500:
                raise RuntimeError(f"{label}: expected fresh=7500, got {row['fresh']}")
        else:
            if row["resume"] != 7000 or row["fresh"] != 500:
                raise RuntimeError(f"{label}: expected resume=7000 fresh=500, got {row['resume']} {row['fresh']}")
        return row
    finally:
        eng.close()


def write_md(path: Path, report: dict[str, object]) -> None:
    rows = report["rows"]
    lines = [
        "# Q35-PREFIX-CACHE — controlled geometry check",
        "",
        f"- Статус: `{report['status']}`.",
        f"- Решение: `{report['decision']['code']}`.",
        f"- Вывод: {report['decision']['conclusion']}.",
        f"- Следующий шаг: {report['decision']['next']}.",
        "",
        "| Arm | Повтор | resume | fresh | tokens | first diff vs F1 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    f1 = rows["F1"]["tokens"]
    for name in ("F1", "S1", "S2", "F2", "R1", "S3"):
        if name not in rows:
            continue
        row = rows[name]
        diff = first_diff(f1, row["tokens"])
        lines.append(f"| {name} | {row['kind']} | {row['resume']} | {row['fresh']} | {len(row['tokens'])} | {diff} |")
    lines.extend([
        "",
        "## Контроль",
        "",
        "- F: полный prompt 7500, prefix cache off.",
        "- S: primer 7000 с max_new=1, затем prompt 7500; prefix cache off, resume 7000 без checkpoint restore.",
        "- R: тот же split, но prefix cache on и checkpoint resume 7000.",
        "- `STRATA_Q36_FIXED_SLOTS=1` запрещает rebalance; `deterministic=1` восстанавливает начальный placement.",
        "- Primer max_new=1 emits token, но не обрабатывает его; `RESUME 7000` подтверждает неизменность state/live.",
        "- Порядок F-S-S-F; optional R-S после proof.",
        "",
        "## Результат",
        "",
        f"- F stable: `{report['fullStable']}`.",
        f"- S stable: `{report['splitStable']}`.",
        f"- Geometry diff: `{report['geometryDiff']}`.",
        f"- R == S: `{report['resumeMatchesSplit']}`.",
        f"- Decoded F1 == S1: `{report['decodedAnswersEqual']}`.",
        "",
        "Runtime evidence сохранён в JSON и engine logs. Tests/build/GPU были выполнены только оператором A, не H.",
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("geometry", "resume", "all"), default="geometry")
    parser.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--server-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--master", type=Path, default=DEFAULT_MASTER)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    tokenizer = Tokenizer.from_gguf(str(args.model))
    args.vocab_size = len(tokenizer.tokens)
    ids = tokenizer.encode(args.master.read_text(encoding="utf-8", errors="replace")[:30000])[:7500]
    if len(ids) != 7500:
        raise RuntimeError(f"expected 7500 tokens, got {len(ids)}")

    order = ["F1", "S1", "S2", "F2"]
    if args.stage in {"resume", "all"}:
        order.extend(["R1", "S3"])
    rows = {}
    resume_override = None
    for label in order:
        kind = label[0]
        rows[label] = run_arm(label, kind, ids, args, args.out,
                              override_token=resume_override if label == "S3" else None)
        if label == "R1":
            resume_override = rows[label]["overrideToken"]

    full_stable = rows["F1"]["tokens"] == rows["F2"]["tokens"]
    split_rows = [rows[name]["tokens"] for name in ("S1", "S2") if name in rows]
    split_stable = all(tokens == split_rows[0] for tokens in split_rows[1:])
    geometry_diff = (rows["F1"]["tokens"] != rows["S1"]["tokens"]) if full_stable and split_stable else None
    resume_matches_split = None
    if "R1" in rows and "S3" in rows and split_stable:
        resume_matches_split = rows["R1"]["tokens"] == rows["S3"]["tokens"]
    decision = decide(full_stable, split_stable, geometry_diff, resume_matches_split)
    decoded_f = tokenizer.decode(rows["F1"]["tokens"])
    decoded_s = tokenizer.decode(rows["S1"]["tokens"])
    report = {
        "taskId": "Q35-PREFIX-CACHE",
        "date": "2026-11-26",
        "status": "completed-by-A",
        "stage": args.stage,
        "exe": str(args.exe),
        "model": str(args.model),
        "profile": {"ctx": 32768, "prefill": 2048, "superChunk": 8, "kvType": "q4_0", "mtp": 0,
                    "fixedSlots": True, "deterministic": True},
        "rows": rows,
        "fullStable": full_stable,
        "splitStable": split_stable,
        "geometryDiff": geometry_diff,
        "resumeMatchesSplit": resume_matches_split,
        "firstDiffFullSplit": first_diff(rows["F1"]["tokens"], rows["S1"]["tokens"]),
        "decodedAnswersEqual": decoded_f == decoded_s,
        "decodedFull": decoded_f,
        "decodedSplit": decoded_s,
        "decision": decision,
    }
    json_path = args.out / "summary-geometry-check.json"
    md_path = args.out / "summary-geometry-check.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_md(md_path, report)
    print(json.dumps({"ok": True, "decision": decision["code"], "json": str(json_path), "md": str(md_path)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
