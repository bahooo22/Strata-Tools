"""Вердикт по коду: что из НАШИХ правок уже есть в апстримных деревьях.

    python check_upstream_took_our_prs_2026_11-12.py

Мерка — не статус PR и не память, а дерево апстрима:
  1) `git grep -c -F` маркера по upstream-рефу (Strata `upstream/main`, llama.cpp `origin/master`)
     и по НАШЕЙ ветке: маркер, которого нет у нас, не доказывает ничего, и такая строка
     печатается отдельным вердиктом, а итоговый код = 2 («мера не состоялась»);
  2) `git log <ref> --grep=#<номер>` — упоминание номера в заголовках апстрим-коммитов
     (апстрим пишет «... (#5044)», поэтому метка вида «Strata#5044» не матчилась никогда);
  3) для llama.cpp — ещё поиск по ключевым словам идеи (кто-то мог сделать своё).

Идентификаторы ищутся по границам слова (`-w`): без этого `n_refused` ловит `acquisition_refused`.
Печатает по строке на маркер: «у нас N, в апстриме M -> вердикт», плюс коммиты с номером.
"""
from __future__ import annotations

import re
import subprocess
import sys

# идентификатор (а не фраза) ищем по границам слова - иначе `n_refused` ловит `acquisition_refused`
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
LLAMA = r"C:\Projects\Strata-3060Ti\llama.cpp"

# (репа, наша ветка или None для issue без патча, ref апстрима, метка PR, [(маркер, glob)])
# Маркер обязан находиться в НАШЕЙ ветке: ноль в апстриме против маркера, которого нет у нас,
# ничего не доказывает. Прежний маркер #5044 (`n_refused`) был подстрокой чужого
# `acquisition_refused` и ловил только его; настоящий идентификатор патча -
# `admission_rejected`, и он в апстриме ЕСТЬ (коммит b3c633868 с (#5044) в заголовке).
# Имена сняты с диффов патчей: `q36_fa_launch` из pr-fa-mma (src/qwen35/q36_fa.cuh),
# `upload_stream_enabled` из kit-all-sync, `xsuper`/`hsuper` из main.
MARKERS = [
    (ENGINE, "refs/heads/main", "upstream/main", "Strata#5044 (refused batch accounting)",
     [("admission_rejected", "*.py")]),
    (ENGINE, "refs/heads/main", "upstream/main", "Strata#5466 (need/free MiB on OOM)",
     [("need %.1f MiB, free %.1f MiB", "src/qwen35/q36_engine.cu")]),
    (ENGINE, "pr-fa-mma", "upstream/main", "Strata#5467 (FA mma.m16n8k16 prompt)",
     [("q36_fa_launch", "*.cu|*.cuh"), ("q36_fa_geometry", "*.cu|*.cuh")]),
    (ENGINE, "refs/heads/main", "upstream/main", "Strata#5468 (layer-major prefill / super-chunk)",
     [("xsuper", "*.cu|*.cuh|*.py"), ("hsuper", "*.cu|*.cuh")]),
    (ENGINE, "refs/heads/main", "upstream/main", "Strata#5595 (down-experts Q4_K, fmt 12)",
     [("X(6) X(12)", "*.cu")]),
    (LLAMA, "kit-all-sync", "origin/master", "llama#31850 (H2D upload on separate stream)",
     [("GGML_CUDA_UPLOAD_STREAM", "*.cpp|*.h|*.cu"),
      ("ggml_cuda_upload_stream_enabled", "*.cpp|*.h|*.cu")]),
    (LLAMA, None, "origin/master", "llama#29941 (MMQ fault n_expert >> n_ubatch)", []),
    (LLAMA, None, "origin/master", "llama#30449 (pinned host buffer 4 GB cap)", []),
]

# идеи, которые апстрим мог закрыть СВОИМ кодом — искать по словам, не по номеру
WORDSCAN = [
    (LLAMA, "origin/master", "expert weights prefetch / overlap (их #21067 am17an)",
     ["prefetch", "H2D", "expert cache"]),
]


def git(cwd: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return f"!! git {' '.join(args)} rc={r.returncode}: {(r.stderr or '').strip()[:160]}"
    return (r.stdout or "").strip()


def grep_count(repopath: str, ref: str, marker: str, spec: str | None) -> tuple[int, str]:
    """Файлов с маркером + срез вывода. spec=None -> ВСЁ дерево апстрима.

    Имя-идентификер ищется по границам слова: `n_refused` без `-w` ловит чужое
    `acquisition_refused`, и вердикт «апстрим взял наш счётчик» рождается из подстроки.
    """
    args = ["grep", "-c", "-F"] + (["-w"] if IDENT.fullmatch(marker) else []) + [marker, ref]
    args += ["--", *spec.split("|")] if spec else []
    out = git(repopath, *args)
    hits = [l for l in out.splitlines() if l and not l.startswith("!!")]
    return len(hits), out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    flawed = 0
    for repopath, ours, ref, label, markers in MARKERS:
        print(f"\n=== {label}  [{ref}]")
        tip = git(repopath, "rev-parse", "--short", ref)
        print(f"    апстрим tip: {tip}  ({git(repopath, 'log', '-1', '--format=%ad %s', '--date=short', ref)[:90]})")
        for marker, globs in markers:
            # Ограничение путём само по себе даёт ложный ноль: если файл в апстриме переименован
            # или переехал, то «маркера нет» означает лишь «нет этого пути». Поэтому меряем ДВАЖДЫ -
            # по указанному пути и по всему дереву - и вердикт берём по дереву, а расхождение печатаем.
            n_ours, _ = grep_count(repopath, ours, marker, None)
            n_path, _ = grep_count(repopath, ref, marker, globs)
            n_all, hits_all = grep_count(repopath, ref, marker, None)
            if not n_ours:
                print(f"    маркер {marker!r}: НЕ ОПОЗНАН В НАШЕЙ ВЕТКЕ {ours} - мера по нему ничего не доказывает")
                flawed += 1
                continue
            note = ""
            if not n_path and n_all:
                note = f" !! по {globs} 0, по дереву {n_all} - вердикт по дереву :: {hits_all[:150]}"
            verdict = ("ЕСТЬ В АПСТРИМЕ - сверять код" if n_all else "в апстриме нет - наш патч нужен")
            print(f"    маркер {marker!r}: у нас файлов {n_ours}, в апстриме {n_all} -> {verdict}"
                  + (note or (f" :: {hits_all[:150]}" if n_all else "")))
        # Номер ищется как `#5044`: апстримный заголовок звучит как «... (#5044)», а прежнее
        # искажение метки («Strata#5044») не матчилось НИ РАЗУ и молча выдавало «0 коммитов».
        num = re.search(r"#\d+", label)
        found = git(repopath, "log", ref, f"--grep={num.group(0)}", "--oneline") if num else ""
        hits = [l for l in found.splitlines() if l]
        print(f"    {num.group(0) if num else '?'} в лог-сообщениях апстрима: коммитов {len(hits)}")
        for l in hits[:3]:
            print(f"      {l[:150]}")
        if ours is None:
            print("    это issue без нашего патча: вердикт только по строкам выше")

    print("\n=== ключевые слова идей в llama upstream (могли сделать своим кодом) ===")
    for repopath, ref, label, words in WORDSCAN:
        print(f"\n--- {label}")
        for w in words:
            out = git(repopath, "log", ref, "-i", f"--grep={w}", "--oneline", "--max-count=8")
            lines = [l for l in out.splitlines() if l]
            print(f"    слово {w!r}: коммитов {len(lines)}")
            for l in lines[:5]:
                print(f"      {l[:140]}")
    print(f"\nитог: маркеров, не опознанных в нашей ветке - {flawed} (rc=2 значит «мера по ним не состоялась», а не «не взяли»)")
    return 0 if not flawed else 2


if __name__ == "__main__":
    raise SystemExit(main())
