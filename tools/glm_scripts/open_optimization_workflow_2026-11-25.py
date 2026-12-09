#!/usr/bin/env python3
from __future__ import annotations

import argparse
import pathlib
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
WORKFLOW = REPO / "tools/workflow/workflow.py"
BASE = "5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a"

TASKS = {
    "Q35-ROUTE-SELECTOR": """# TASK_IDEA Q35-ROUTE-SELECTOR

- goal: адаптировать upstream per-layer route selector `q36_layer_route` для qwen35 без MMQ: fused → int8 → grouped по слою, типу и форме.
- source: upstream `engine/src/qwen35/q36_engine.cu:2012-2041`; fork `engine/src/qwen35/q36_engine.cu:2146,3082-3115`.
- expected_effect: оценка +5–15% pp на 160k/200k; приёмка обязана подтвердить ≥5% end-to-end.
- base_sha: `5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a`.
- branch: `task/Q35-ROUTE-SELECTOR`.

## Алгоритм

1. H читает upstream route selector, наш P0/P1/P4 и `q36_prompt_route.hpp`.
2. Предложить минимальную адаптацию без восстановления MMQ и без смены публичного default.
3. Сохранить exact fallback на текущий int8/grouped path.
4. A после утверждения создаёт candidate; N проверяет routing, parity и fallback.

## Приёмка

- KAT IQ4_XS, graph on, q4_0, MTP0, super-chunk8, att256, reserve512, FA v2/tile4.
- 160k/200k A/B; route counts, outputs, pp/tg, quality/MTP2/resources.
- Любой выигрыш ниже 5% архивируется.
""",
    "Q35-VRAM-RECLAIM": """# TASK_IDEA Q35-VRAM-RECLAIM

- goal: освободить VRAM под expert slots и измерить влияние на pp/tg без снижения качества.
- source: `engine/docs/profile-q36.md:101-112` — освобождение 336 MiB дало +6 слотов, +8% pp и +28% tg; текущая qwen35 allocation/placement логика.
- expected_effect: оценка +5–15% end-to-end; приёмка обязана подтвердить ≥5%.
- base_sha: `5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a`.
- branch: `task/Q35-VRAM-RECLAIM`.

## Алгоритм

1. H строит VRAM waterfall: KV, attention, activation, staging, MMQ arenas, expert slots, reserve.
2. Найти неиспользуемые MMQ/staging allocations при `use_mmq=false` и безопасно убрать их.
3. Оценить host KV offload как отдельный option, если audit покажет дефицит slots.
4. Сохранить fallback и текущий memory budget.

## Приёмка

- Slots/VRAM peaks до/после, 160k/200k pp/tg, quality/MTP2, fallback и cancel.
- Обязательный минимум +5% end-to-end; иначе архив.
""",
    "Q35-MTP-LONG": """# TASK_IDEA Q35-MTP-LONG

- goal: измерить MTP1/2/3 и draft-vocab на длинном decode 160k/200k, где текущий performance profile использует MTP0.
- source: исторические 16k MTP2 42.1 tg против 35.3 без MTP; текущий MTP2 smoke drafts 2/4.
- expected_effect: оценка +5–20% tg; приёмка обязана подтвердить ≥5% без регресса pp/quality.
- base_sha: `5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a`.
- branch: `task/Q35-MTP-LONG`.

## Алгоритм

1. H описывает матрицу MTP0/1/2/3 и draft-vocab без изменения code defaults.
2. Отдельно измерить draft cost, verify cost, accepted/offered и token diff.
3. A после утверждения запускает длинные пары на одном build/profile.

## Приёмка

- 160k/200k, graph on, q4_0, super-chunk8, att256, reserve512, FA v2/tile4.
- tg/pp/TTFT, accept-rate, quality, MTP2 route, resources.
- Выигрыш <5% tg или quality regression — архив.
""",
    "Q35-ADAPT-SUPER": """# TASK_IDEA Q35-ADAPT-SUPER

- goal: подбирать super-chunk N по ctx, VRAM, expert slots и staging вместо фиксированного 8.
- source: `engine/src/qwen35/q36_engine.cu:3670-3707`; `engine/docs/profile-q36.md:171-190`, исторические N=4 дали +21–28% pp на 64k/96k/128k.
- expected_effect: оценка +5–15% pp на 160k/200k; приёмка обязана подтвердить ≥5%.
- base_sha: `5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a`.
- branch: `task/Q35-ADAPT-SUPER`.

## Алгоритм

1. H предлагает policy выбора N и отдельный diagnostic grid N=4/8/12/16.
2. Сохранить текущий N=8 как fallback и не менять default до зелёного A/B.
3. Учесть MTP overhead, cancellation, staging и expert slots.

## Приёмка

- 160k/200k, KAT IQ4_XS, graph on, q4_0, MTP0, att256, reserve512, FA v2/tile4.
- pp/tg/TTFT, VRAM/RAM, quality/MTP2, cancel.
- Выигрыш <5% pp — архив.
""",
    "Q35-PREFIX-CACHE": """# TASK_IDEA Q35-PREFIX-CACHE

- goal: перенести/адаптировать upstream q36 GDN checkpoints и resume-prefix для длинных многоходовых диалогов.
- source: upstream q36 `1687-1764,2274-2335,4952-4983,5092-5119`; текущий fork q36 этих путей не имеет.
- expected_effect: оценка +20–80% TTFT на повторном prefix; отдельный long-dialog сценарий обязателен.
- base_sha: `5fb5f913dd7f63b6b09b5ef9a3e1db9c8414833a`.
- branch: `task/Q35-PREFIX-CACHE`.

## Алгоритм

1. H читает upstream checkpoint/resume contract, текущий session/KV/GDN state и server RESUME protocol.
2. Предложить минимальный перенос без изменения single-prompt 160k/200k path.
3. Сохранить fallback на полный prefill и корректную инвалидацию suffix state.
4. A после утверждения создаёт candidate; N проверяет ownership, lifetime, images/MTP и fallback.

## Приёмка

- Многоходовый диалог с общим system/tools/document prefix, edit/regenerate и branch.
- reused tokens, TTFT, pp/tg, quality, RAM/VRAM, MTP2 и cancel.
- Single-prompt 160k/200k regression gate обязателен.
""",
}


def run(args: list[str]) -> None:
    subprocess.run(args, cwd=REPO, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True, choices=sorted(TASKS))
    args = parser.parse_args()
    task_id = args.task_id
    run([str(PYTHON), "-X", "utf8", str(WORKFLOW), "init", "--repo", str(REPO), "--task-id", task_id, "--base-sha", BASE, "--branch", f"task/{task_id}"])
    task_dir = REPO / "docs/workflow/tasks" / task_id
    (task_dir / "TASK_IDEA.md").write_text(TASKS[task_id], encoding="utf-8")
    run([str(PYTHON), "-X", "utf8", str(WORKFLOW), "record", "--repo", str(REPO), "--task-id", task_id, "--name", "TASK_IDEA", "--path", f"docs/workflow/tasks/{task_id}/TASK_IDEA.md", "--author", "A"])
    run([str(PYTHON), "-X", "utf8", str(WORKFLOW), "transition", "--repo", str(REPO), "--task-id", task_id, "--to", "G1"])
    run([str(PYTHON), "-X", "utf8", str(WORKFLOW), "validate", "--repo", str(REPO), "--task-id", task_id])
    print(f"opened {task_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
