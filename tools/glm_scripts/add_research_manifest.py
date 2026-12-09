"""Добавить секцию research и записи docs/research/*.md в manifest.js каталога."""
import pathlib

DOCS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\docs")
MAN = DOCS / "manifest.js"
t = MAN.read_text(encoding="utf-8")

if 'key: "research"' not in t:
    anchor = '  { key: "reports", label: "Отчёты вне docs/"'
    add = ('  { key: "research", label: "Исследования", note: "Идеи, не применимые к 8 ГБ, '
           'дизайн overlap H2D и отклонённые рычаги; EN/RU." },\n')
    t = t.replace(anchor, add + anchor, 1)

rows = [
    ("README.md", 22, 1732, "Research notes index (EN)",
     "Index of unapplied designs and rejected levers with links; measurement conventions."),
    ("README.ru.md", 20, 2418, "Research notes index (RU)",
     "Указатель неприменённых идей и отклонённых рычагов; методика замеров."),
    ("routing-sync.md", 48, 2344, "Remove the per-layer rmax wait (EN)",
     "Idea: drop the per-layer D2H+sync for rmax; why hybrid needs it; design for all-in-VRAM."),
    ("routing-sync.ru.md", 48, 3371, "Убрать ожидание rmax на слое (RU)",
     "Идея: убрать D2H+sync ради rmax; почему hybrid без него не может; дизайн для all-in-VRAM."),
    ("mtp-only-prompt.md", 47, 2282, "MTP-only prompt through MMQ + staging (EN)",
     "Idea: run the MTP block's prompt on MMQ+staging instead of the CPU pool; design and tests."),
    ("mtp-only-prompt.ru.md", 46, 3186, "Промпт MTP-блока через MMQ + staging (RU)",
     "Идея: промпт MTP-блока на MMQ+staging вместо CPU-пула; дизайн и тесты."),
    ("llama-h2d-overlap.md", 54, 2777, "Overlap expert H2D copies with compute (EN)",
     "Design: separate copy stream, double buffer, events in llama.cpp; +15-35% pp; risks."),
    ("llama-h2d-overlap.ru.md", 54, 4019, "Перекрыть H2D экспертов с вычислениями (RU)",
     "Дизайн: отдельный copy-stream, двойной буфер, events в llama.cpp; +15-35% pp; риски."),
    ("rejected-levers.md", 22, 2733, "Levers tested and rejected (EN)",
     "Table of rejected levers with numbers: quantize_scatter, OFFLOAD_MIN_BATCH, small ub, ext T>8, pool workers."),
    ("rejected-levers.ru.md", 22, 3866, "Отклонённые рычаги (RU)",
     "Таблица отклонённых рычагов с числами: quantize_scatter, OFFLOAD_MIN_BATCH, малые ub, ext T>8, воркеры пула."),
]
lines = []
for path, ln, bts, title, summary in rows:
    lines.append(
        '  { path: "../engine/docs/research/%s", title: "%s", section: "research", date: "2026-11-03", '
        'kind: "md", lines: %d, bytes: %d, summary: "%s", headings: ["%s"], topics: ["speed", "experts"] },'
        % (path, title, ln, bts, summary, title))
block = "\n".join(lines) + "\n"
t = t.replace("];", block + "];", 1)
MAN.write_text(t, encoding="utf-8", newline="")
print("ok")
