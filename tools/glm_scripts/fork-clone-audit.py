"""Идемпотентная загрузка кандидатов на аудит + первичная сводка против апстрима.
Ничего из скачанного не исполняется: только git clone/fetch/log/diff и чтение файлов."""
import re
import subprocess
from pathlib import Path

WORK = Path(r"E:\tmp\gpu-unlock-forks")
UPSTREAM = "https://github.com/Zagitta/gpu-unlock"
REPORT = Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-10-24_session"
              r"\fork-audit-raw.md")

# (репозиторий, ветка, что это)
TARGETS = [
    ("Zagitta/gpu-unlock", "main", "апстрим (точка отсчёта)"),
    ("sammcj/gpu-unlock", "fix-docs-install", "свои коммиты"),
    ("dmitry-sukhoruchkin/gpu-unlock", "main", "свои коммиты"),
    ("elias-gaeros/gpu-unlock", "rtx4090", "попытка порта на RTX 4090 (AD102)"),
    ("AppMana/forks-fp32-bf16-speed-sm80", "main", "заявка на sm_80 / GA100"),
    ("axelolmos/gpu-unlock", "main", "автор RPM PR #8"),
    ("RESMP-DEV/gpu-unlock", "agent/b550-dracut", "dracut под плату B550"),
    ("Kz2g1ew-commits/rtx3080-egpu-unlock", "rtx3080-egpu", "порт под eGPU 3080"),
    ("applepines/gpu-unlock", "experimental-rtx3090ti", "ветка из issue #1 (3090 Ti)"),
    ("impacifist/Windows-GPU-UNLOCK", "main", "Windows/UEFI порт"),
    ("impacifist/Windows-GPU-UNLOCK", "research/single-gpu-headless", "headless-исследование"),
    ("bjrasmussen-jpg/windows_rtx3090_unlock", "main", "форк UEFI-порта"),
    ("rough2515-hub/rtx3080-unlock-public", "main", "исходный UEFI-порт MSI 3080"),
    ("WildFlash1st/cmp90hx-unlock-for-windows", "main", "CMP 90HX EFI-загрузчик"),
    ("amoghmunikote/cmpunlocker", "main", "оригинальный CMP-разблок (база V67)"),
]

GIT = ["-c", "core.fsmonitor=false", "-c", "protocol.file.allow=never"]
PCI_TOKEN = re.compile(r"0x2[0-9a-fA-F]{3}\b")
LOCK_TOKENS = ("GU_TARGET_PCI_ID", "GU_BOARD_ID", "SUBSYSTEM", "PROM", "board_id",
               "PMC_BOOT_0", "chip", "resume", "targets")


def run(args, cwd=None, timeout=600):
    res = subprocess.run(["git", *GIT] + args, cwd=cwd, capture_output=True, text=True,
                         timeout=timeout)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def human_mb(path):
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return round(total / 1024 / 1024, 1)


lines = ["# Первичный снимок по форкам (получен скриптом, код не исполнялся)", ""]
WORK.mkdir(parents=True, exist_ok=True)

for i, (slug, branch, note) in enumerate(TARGETS):
    owner_repo, _, rest = slug.partition("/")
    name = f"{i:02d}-{rest.replace('/', '_')}-{branch.replace('/', '_')}"
    dest = WORK / name
    print(f"-> {slug} @ {branch}")

    if not dest.exists():
        rc, out, err = run(["clone", "--depth", "60", "--branch", branch,
                            f"https://github.com/{slug}", str(dest)], timeout=900)
        if rc != 0:
            lines.append(f"## {slug} @ {branch} — КЛОН НЕ УДАЛСЯ: {err[:200]}\n")
            print("   ошибка:", err[:200])
            continue
    if slug != UPSTREAM:
        run(["remote", "add", "upstream", UPSTREAM], cwd=dest)
        run(["fetch", "--depth", "60", "upstream", "main"], cwd=dest)

    _, base, _ = run(["merge-base", "HEAD", "upstream/main"], cwd=dest)
    base = base or "(нет общего предка в глубине 60)"
    rc, own, _ = run(["log", "--oneline", f"upstream/main..HEAD"], cwd=dest)
    rc2, stat, _ = run(["diff", "--stat", f"{base}...HEAD"], cwd=dest)
    rc3, files, _ = run(["ls-files"], cwd=dest)
    src = [f for f in files.split() if f.endswith((".c", ".h", ".py", ".ps1", ".md", ".json"))]

    ids, locks = set(), []
    for f in src:
        try:
            text = (dest / f).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        ids.update(t.lower() for t in PCI_TOKEN.findall(text))
        for tok in LOCK_TOKENS:
            if tok.lower() in text.lower():
                locks.append(f"{f}: {tok}")

    lines.append(f"## {slug} @ {branch}")
    lines.append(f"принадлежность: {note}")
    lines.append(f"размер: {human_mb(dest)} MiB, файлов исходников: {len(src)}")
    lines.append(f"общий предок с апстримом: {base[:8]}")
    lines.append(f"своих коммитов поверх апстрима: {len(own.splitlines()) if own else 0}")
    if own:
        lines.append("```")
        lines += ["  " + l for l in own.splitlines()[:20]]
        lines.append("```")
    lines.append("дифф против предка:")
    lines.append("```")
    lines += (stat.splitlines() or ["(пусто)"])[:25]
    lines.append("```")
    lines.append("PCI-идентификаторы в коде: " + (", ".join(sorted(ids)) or "нет"))
    lines.append("маркеры привязки/конфигурации: " + (", ".join(locks[:14]) or "нет"))
    lines.append("")
    print("   своих коммитов:", len(own.splitlines()) if own else 0,
          "| идентификаторов в коде:", len(ids), "| размер", human_mb(dest), "MiB")

REPORT.write_text("\n".join(lines), encoding="utf-8")
print("\nотчёт:", REPORT)
