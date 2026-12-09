#!/usr/bin/env python3
"""Извлекает публичную часть черновиков (между первыми двумя ---) в publish/.
Для 31911 заменяет абзац про report-level на подтверждённые мониторы серии K.
Для 30250 чинит версию драйвера."""
import pathlib
import re

D = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session/drafts/comments")
P = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-09_session/publish")

OLD_31911 = """We can share the ncmoe sweep (per-window pp/tg for 64k-160k at 30/33/36), the nvidia-smi monitor CSV at
2 s resolution, and the two runs of the identical prompt. The 36 series has a raw monitor; the 30 and
33 VRAM figures are currently report-level and we would re-measure them with a monitor before they are
used as a threshold."""
NEW_31911 = """We can share the ncmoe sweep (per-window pp/tg for 64k-160k at 30/33/36), the nvidia-smi monitor CSV at
2 s resolution, and the two runs of the identical prompt. The VRAM figures are now monitor-backed:
33 -> 6985 MiB and 36 -> 5515 MiB (2 s monitors); 30 -> 7738 MiB spot check, with 7827 MiB on a
heavier quant of the same family under a 2 s monitor. A later sweep also showed the remainder alone
does not predict the spill: at 31 the card holds 7867 MiB (325 free) and still gives 794 pp, so the
trigger is the allocation layout a given offload setting produces, not a free-MiB threshold."""

for name, out in [("llama-31911-free-vram-compute-buffer.md", "llama-31911-comment.md"),
                  ("llama-30250-windows-spill.md", "llama-30250-comment.md"),
                  ("llama-29949-moe-expert-cache-lru.md", "llama-29949-comment.md")]:
    text = (D / name).read_text(encoding="utf-8")
    parts = text.split("\n---\n")
    if len(parts) < 2:
        raise SystemExit("нет разделителя в " + name)
    pub = parts[1].strip() + "\n"
    if "30250" in name:
        pub = pub.replace("driver 617.42", "driver 621.14")
    (P / out).write_text(pub, encoding="utf-8")
    print(out, len(pub), "bytes")
