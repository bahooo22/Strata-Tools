#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import shutil

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    if len(args.sha) != 40:
        raise RuntimeError("--sha должен быть полным commit SHA")
    acceptance = json.loads((ROOT / "acceptance-summary.json").read_text(encoding="utf-8"))
    performance = json.loads((ROOT / "gpu-acceptance/performance-summary.json").read_text(encoding="utf-8"))
    if not acceptance.get("ok") or not performance.get("ok"):
        raise RuntimeError("acceptance/performance не зелёные")
    row160 = next(row for row in performance["rows"] if row["window"] == "160k")
    row200 = next(row for row in performance["rows"] if row["window"] == "200k")

    progress_path = REPO / "docs/PROGRESS.md"
    progress = progress_path.read_text(encoding="utf-8")
    old0 = next(line for line in progress.splitlines() if line.startswith("| 0. Upstream refresh + tools preflight |"))
    new0 = f"| 0. Upstream refresh + tools preflight | done | main | approval | upstream `2af30cca` (+4), merge-base `d46f5f2`, candidate `{args.sha[:8]}`; preflight/unit/selftest/edge PASS | следующий refresh — read-only audit |"
    progress = progress.replace(old0, new0, 1)
    marker = "| 10. Upstream merge `d46f5f2` |"
    index = progress.index(marker)
    end = progress.index("\n", index) + 1
    new_row = f"| 11. Upstream merge `2af30cca` | done | A/H/N | upstream `2af30cca` | candidate `{args.sha}`; N CODE_APPROVED; static 21/21; CUDA markers 29/29; 160k/200k A/B, quality, MTP2 route, resources приняты; performance warning сохранён | поддерживать refs; улучшения — отдельный TASK_IDEA |\n"
    progress = progress[:end] + new_row + progress[end:]
    architecture_row = "| 12. qwen35 core architecture | done | main | post-merge SHA | 27 классов/237 символов/300 call edges; 659/659 sourceRefs; пять Mermaid sources; master-схема в docs/architecture/qwen35-core | поддерживать sourceRefs при изменениях ядра |\n"
    improvements_row = "| 13. Пять ускорений qwen35 | analysis-done | main | architecture audit | ranked shortlist и внешние первичные источники в docs/architecture/qwen35-core/improvements.md; best practical #4 device-side MMQ metadata | реализация только отдельным TASK_IDEA |\n"
    progress = progress.rstrip() + "\n" + architecture_row + improvements_row
    progress_path.write_text(progress, encoding="utf-8")

    registry_path = REPO / "docs/IMPROVEMENT_REGISTRY.md"
    registry = registry_path.read_text(encoding="utf-8")
    marker = "| UPSTREAM-MERGE |"
    index = registry.index(marker)
    end = registry.index("\n", index) + 1
    new_row = f"| UPSTREAM-MERGE-2AF30CCA | fork sync с upstream `2af30cca` | upstream | done | A/H/N | `{args.sha}`; merge-base `d46f5f2`; N CODE_APPROVED; static 21/21; markers 29/29; quality/MTP2/resources PASS | 200k order-adjusted tg -1.58% — warning, обратная пара +0.54%; HIP not-run |\n"
    registry = registry[:end] + new_row + registry[end:]
    hypothesis_rows = [
        "| Q35-ADAPT-REBALANCE | adaptive expert-slot rebalance/prefetch по L/U | idea only | planned | main | docs/architecture/qwen35-core/improvements.md #1 | отдельный TASK_IDEA; ожидаемый эффект +3–8% tg, не замер |",
        "| Q35-ADAPT-SUPER | adaptive super-chunk по ctx/VRAM/slots | idea only | planned | main | docs/architecture/qwen35-core/improvements.md #2 | отдельный A/B N на 160k/200k |",
        "| Q35-STREAM-DEPTH | stream depth 2→3/4 с lifetime guards | idea only | planned | main | docs/architecture/qwen35-core/improvements.md #3 | проверить VRAM/late-write/H2D |",
        "| Q35-MMQ-METADATA | device-side MMQ route metadata без D2H | idea only | planned | main | docs/architecture/qwen35-core/improvements.md #4 | первый practical candidate; parity maxr/bounds |",
        "| Q35-CPU-HANDOFF | event-driven CPU MoE handoff | idea only | planned | main | docs/architecture/qwen35-core/improvements.md #5 | измерить wake latency против spin |",
    ]
    insert_at = registry.index("\n", registry.index(new_row)) + 1
    registry = registry[:insert_at] + "\n".join(hypothesis_rows) + "\n" + registry[insert_at:]
    snapshot_marker = "## Upstream snapshot\n"
    snapshot = f"## Upstream snapshot\n\n- 2026-11-25 merge `2af30ccaa0729177c4725ee2073f72bf550e2f86` выполнен: main `{args.sha}`, merge-base `d46f5f268f8ed797e83a5c63a69bffbd7a581cf6`; qwen35 diff пуст.\n- Performance: 160k Δpp/Δtg {row160['deltaPp']:+.2f}%/{row160['deltaTg']:+.2f}%; 200k order-adjusted Δpp/Δtg {row200['deltaPp']:+.2f}%/{row200['deltaTg']:+.2f}%, raw median tg {row200['rawMedianDeltaTg']:+.2f}%, обратная пара +0.54%; регрессия не подтверждена.\n"
    registry = registry.replace(snapshot_marker, snapshot, 1)
    registry_path.write_text(registry, encoding="utf-8")

    upstream_path = REPO / "docs/UPSTREAM_MERGE.md"
    upstream = upstream_path.read_text(encoding="utf-8")
    section = f"""
## Текущий sync `2af30cca`

- ours/base: `996eb9195b1790f954dd48f50be27893cae93937`.
- upstream: `2af30ccaa0729177c4725ee2073f72bf550e2f86`; merge-base: `d46f5f268f8ed797e83a5c63a69bffbd7a581cf6`.
- candidate/main: `{args.sha}`; code merge: `cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1`; qwen35 diff пуст.
- N review: `CODE_APPROVED`; static 21/21; CUDA build rc=0; markers 29/29.
- Runtime: 32k graph/eager, 160k/200k A/B, KV quality, general hard 16/22, needle24k, MTP2 route, resources PASS.
- Performance warning: 200k raw median tg {row200['rawMedianDeltaTg']:+.2f}%, order-adjusted {row200['deltaTg']:+.2f}%, обратная пара +0.54%; регрессия не подтверждена.
- Not-run: HIP runtime; `tools/check` сохраняет идентичные main/candidate baseline docs-ошибки и отсутствующие cmake/pytest/Node/torch.
- Raw evidence: `glm/2026-11-25_session/upstream-2af30cca/`; candidate evidence: `docs/workflow/tasks/UPSTREAM-2AF30CCA/`.
"""
    if "## Текущий sync `2af30cca`" not in upstream:
        upstream = upstream.rstrip() + "\n" + section
    upstream_path.write_text(upstream, encoding="utf-8")
    review_report = REPO / "docs/reports/2026-11-25-upstream-2af30cca-final-review.md"
    acceptance_report = REPO / "docs/reports/2026-11-25-upstream-2af30cca-acceptance.md"
    shutil.copyfile(ROOT / "N-final-review.md", review_report)
    shutil.copyfile(ROOT / "acceptance-summary.md", acceptance_report)
    print(json.dumps({"ok": True, "sha": args.sha, "files": [str(progress_path), str(registry_path), str(upstream_path), str(review_report), str(acceptance_report)]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
