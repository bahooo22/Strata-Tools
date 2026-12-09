"""«Нужны ли ещё наши патчи» после третьего мержа - только чтение git, движки не запускаются.

Зачем: план 1, шаг 1.5 и 0.6. В 02:42 в `master` llama влились 9 коммитов апстрима (`032cfaa97`),
а комплект собирается из `llama-kit` (ветка `kit-all-sync`) и пина GGML `llama-3cf` - то есть
решение о пересборке `kit-all-sync` принимается по ТЕКУЩЕМУ head апстрима, а не по снимку 16.11.

Что меряет (пункты независимы, отказ пункта не обрывает прогон):
  1) `git fetch` апстримов (только remote-tracking refs, дерево и ветки не трогает) и пины до/после;
  2) отставание рабочих веток от head апстрима (`rev-list --left-right --count`);
  3) дельта апстрима по компилируемым путям и по `.github/workflows` (`diff --numstat` тремя точками);
  4) предсказание слияния `kit-all-sync` <- `origin/master` (`merge-tree --write-tree`, дерево не
     трогаем) с разбивкой конфликтов: код против workflow-файлов;
  5) живой ли ещё реверт unbuffered load (#26014): маркеры отменённого механизма ищутся в ДЕРЕВЕ
     head апстрима, а не в статусе PR;
  5b) живость llama-рычагов по маркеру: наш ref против дерева head (`git grep -c`), вердикт на
     каждый рычаг - «нужен» / «уже в апстриме» / «мёртв»;
  6) два готовых носителя: покрытие go-наборов по patch-id и гейт маркеров комплекта в engine.

Чего здесь НЕТ сознательно: секция F меры `our_patches_still_apply_2026_11-12.py` запускает движок,
и одна её строка ждёт rc=0 - то есть поднимает сервер. Поднимать сервер на GPU во время чужой съёмки
нельзя, поэтому этот носитель здесь не вызывается.

Коды: 0 - все пункты состоялись, 1 - хотя бы один пункт не состоялся, 2 - нет репозиториев.
"""
from __future__ import annotations

import datetime as dt
import os
import pathlib
import re
import subprocess
import sys

# идентификатор (а не фраза) ищется по границам слова - иначе маркером становится подстрока
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "2026-11-17_session" / "patch_relevance_2026-11-17.out"

ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
KIT = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama-kit")
MASTER = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\llama-master")

# компилируемые пути llama (те же, что у прежней меры «живы ли рычаги»)
LLAMA_CODE = ["ggml", "src", "common", "tools", "tests", "CMakeLists.txt"]
# маркеры отменённого механизма: если они есть в дереве head апстрима - реверт всё ещё нужен
UNBUFFERED_MARKERS = ["init_buffered_io", "init_direct_io", "fp_win32_direct", "use_direct_io"]
UNBUFFERED_TEST = "tests/test-llama-mmap.cpp"

# llama-рычаги: имена маркеров сняты кодом 12.11 (lever_marker_names), не по памяти
LLAMA_LEVERS = [
    ("upload-стрим H2D", "GGML_CUDA_UPLOAD_STREAM"),
    ("событийное время жизни копий", "up_wait_event"),
    ("фикс двойного счёта moe-cache-tune", "marks[-1]"),
    ("n_copies планировщика", "GGML_SCHED_COPIES"),
    ("счётчик узлов графа", "GGML_CUDA_GRAPH_NODES"),
]
# Strata-рычаги: тот же принцип - различает ПАРА имён, а не одно вписание. «STRATA_D_FMTS» сюда не
# входит: префикс STRATA_ носит и их код, по одному имени вердикт был бы ложным.
ENGINE_LEVERS = [
    ("FA по слоям (переключатель среды)", "STRATA_Q36_FA_LAYER"),
    ("super-chunk: слой-мажорный промпт", "xsuper"),
    ("super-chunk: арена hsuper", "hsuper"),
    ("down-эксперты Q4_K (fmt 12 в D_FMTS)", "X(6) X(12)"),
    ("need/free MiB при OOM", "need %.1f MiB"),
    ("наш квант-фик гейта окна", "kv_tok_f32"),
    ("флаги KV как у llama", "--cache-type-k"),
]

_lines: list[str] = []


def emit(text: str = "") -> None:
    _lines.append(text)
    sys.__stdout__.write(text + "\n")
    sys.__stdout__.flush()


def git(repo: pathlib.Path, *args: str, timeout: int = 300) -> tuple[int, str, str]:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
    return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()


def run(argv: list[str], timeout: int = 600, cwd: pathlib.Path | None = None) -> tuple[int, str]:
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=str(cwd) if cwd else None,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
    return proc.returncode, ((proc.stdout or "") + ((("\n[stderr] " + proc.stderr) if proc.stderr.strip() else ""))).strip()


def head(repo: pathlib.Path, ref: str) -> str:
    rc, out, _ = git(repo, "rev-parse", "--short", ref)
    return out if rc == 0 and out else "нет"


def has_ref(repo: pathlib.Path, ref: str) -> bool:
    rc, out, _ = git(repo, "rev-parse", "--verify", "--quiet", ref)
    return rc == 0 and bool(out)


def local_branches(repo: pathlib.Path) -> list[str]:
    rc, out, _ = git(repo, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads")
    return sorted(out.splitlines()) if rc == 0 else []


def mtime(path: pathlib.Path) -> str:
    return f"{dt.datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M}" if path.is_file() else "НЕТ ФАЙЛА"


def patchid_leg(repo: pathlib.Path, up: str, ours: str, label: str) -> int:
    """Одна нога: `git cherry` умеет только `-`/`+`, счёт ведётся здесь."""
    rc, out, err = git(repo, "cherry", "-v", up, ours, timeout=900)
    if rc:
        emit(f"  {label}: НЕ СНЯТО rc={rc} {err[:160]}")
        return 1
    marks = [ln[:1] for ln in out.splitlines() if ln[:1] in ("+", "-")]
    emit(f"  {label} ({ours} против {up}): наших коммитов {len(marks)}, из них "
         f"`-` (патч уже в апстриме один в один) {marks.count('-')}, "
         f"`+` (в апстриме отсутствует) {marks.count('+')}")
    return 0


def section_patchid() -> int:
    emit("\n### 5c) покрытие наших коммитов по patch-id (git cherry апстрим наша_ветка)")
    return patchid_leg(KIT, "origin/master", "kit-all-sync", "llama-нога") \
        + patchid_leg(ENGINE, "upstream/main", "refs/heads/main", "Strata-нога")


def refs_of(repo: pathlib.Path, names: list[str]) -> dict[str, str]:
    return {n: head(repo, n) for n in names}


def section_fetch() -> int:
    emit("\n### 1) fetch апстримов (обновляются только remote-tracking refs, дерево не трогаем)")
    bad = 0
    for repo, remote, branch, label in ((KIT, "origin", "master", "llama.cpp (ggml-org)"),
                                        (ENGINE, "upstream", "main", "Strata (Niko1221)")):
        ref = f"refs/remotes/{remote}/{branch}"
        before = head(repo, ref)
        # fetch без имени ветки: `fetch <remote> <branch>` обновляет remote-tracking ref по воле
        # случая, а нужен именно refs/remotes/..., на который потом смотрит мерж.
        rc, _, err = git(repo, "-c", "credential.helper=", "fetch", "--no-tags", remote, timeout=900)
        after = head(repo, ref)
        note = err[:160] if rc else ("без изменений" if before == after else f"head стал {after}")
        emit(f"  {label:22} {ref}: до {before} -> после {after} | rc={rc} {note}")
        bad += 0 if rc == 0 else 1
    return bad


def section_pins() -> int:
    emit("\n### 2) пины веток и отставание от head апстрима")
    bad = 0
    emit("  llama-kit:  " + ", ".join(f"{k}={v}" for k, v in refs_of(
        KIT, ["kit-all-sync", "origin/master", "fork/kit-all-sync", "fork/master", "HEAD"]).items()))
    emit("  llama-master: " + ", ".join(f"{k}={v}" for k, v in refs_of(
        MASTER, ["master", "origin/master", "fork/master"]).items()))
    emit("  engine:     " + ", ".join(f"{k}={v}" for k, v in refs_of(
        ENGINE, ["main", "upstream/main", "origin/main"]).items()))
    for repo, base, ours, label in ((KIT, "origin/master", "kit-all-sync", "kit-all-sync <- origin/master"),
                                    (ENGINE, "upstream/main", "main", "main <- upstream/main")):
        rc, out, err = git(repo, "rev-list", "--left-right", "--count", f"{base}...{ours}")
        if rc:
            emit(f"  {label}: НЕ СНЯТО rc={rc} {err[:120]}")
            bad += 1
            continue
        ahead_behind = out.split()
        emit(f"  {label}: у апстрима без нас {ahead_behind[0]}, у нас без апстрима {ahead_behind[1]}")
    for repo, label in ((ENGINE, "engine"), (KIT, "llama-kit")):
        br = local_branches(repo)
        emit(f"  локальные ветки {label} ({len(br)}): {', '.join(br)}")
    return bad


def section_delta() -> int:
    emit("\n### 3) дельта апстрима по компилируемым путям и по workflow (три точки = от merge-base)")
    rc, out, err = git(KIT, "diff", "--numstat", "kit-all-sync...origin/master", "--", *LLAMA_CODE)
    if rc:
        emit(f"  НЕ СНЯТО: {err[:160]}")
        return 1
    rows = [ln.split("\t") for ln in out.splitlines() if ln.strip()]
    add = sum(int(r[0]) for r in rows if r[0].isdigit())
    rem = sum(int(r[1]) for r in rows if r[1].isdigit())
    # база = merge-base: без неё число файлов неоткуда сравнить с прежним снимком, а удалённые
    # строки без топ-списка читаются как «апстрим всё сломал».
    rc3, base, _ = git(KIT, "merge-base", "kit-all-sync", "origin/master")
    rc4, cnt, _ = git(KIT, "rev-list", "--count", f"{base}..origin/master")
    emit(f"  база сравнения {base[:9] if rc3 == 0 else '?'}, коммитов апстрима от неё {cnt if rc4 == 0 else '?'}")
    emit(f"  компилируемые пути: файлов {len(rows)}, +{add}/-{rem}")

    # Разбивка по верхним каталогам: общая сумма обманчива - `tools/ui` это JS-витрина, она в
    # бинарники комплекта не входит, а в 16.11 апстрим переезжал именно каталог ui.
    def group(path: str) -> str:
        return "tools/ui (витрина, не бинарники)" if path.startswith("tools/ui/") else path.split("/", 1)[0]

    agg: dict[str, list[int]] = {}
    for r in rows:
        g = agg.setdefault(group(r[2]), [0, 0, 0])
        g[0] += 1
        g[1] += int(r[0]) if r[0].isdigit() else 0
        g[2] += int(r[1]) if r[1].isdigit() else 0
    for name, (nf, ga, gr) in sorted(agg.items(), key=lambda kv: -kv[1][0]):
        emit(f"    {name}: файлов {nf}, +{ga}/-{gr}")

    big = sorted(rows, key=lambda r: -(int(r[1]) if r[1].isdigit() else 0))[:5]
    for r in big:
        emit(f"    максимум удалений: {r[0]}/{r[1]}  {r[2]}")
    for r in rows[:12]:
        emit(f"    {r[0]}/{r[1]}  {r[2]}")
    if len(rows) > 12:
        emit(f"    ещё {len(rows) - 12} файлов")
    rc, out2, _ = git(KIT, "diff", "--name-only", "kit-all-sync...origin/master", "--", ".github/workflows")
    wf = [ln for ln in out2.splitlines() if ln.strip()]
    emit(f"  .github/workflows: файлов {len(wf)}" + ("".join(f"\n    {f}" for f in wf[:8])))
    return 0


def conflicted_paths(out_lines: list[str]) -> list[str]:
    """Пути из merge-tree: после строки-дерева идёт блок `ls-files -u` (`<mode> <obj> <stage>\t<путь>`),
    затем пустая строка и информационные сообщения. Строки «Auto-merging» путём не являются."""
    paths: list[str] = []
    for ln in out_lines[1:]:
        if not ln.strip():
            break
        left, sep, path = ln.partition("\t")
        if sep and path and len(left.split()) == 3 and path not in paths:
            paths.append(path)
    return paths


def section_mergetree() -> int:
    emit("\n### 4) предсказание слияния kit-all-sync <- origin/master (merge-tree, дерево не трогаем)")
    rc, out, err = git(KIT, "merge-tree", "--write-tree", "kit-all-sync", "origin/master", timeout=600)
    if rc not in (0, 1):
        emit(f"  НЕ СНЯТО: rc={rc} {err[:200]}")
        return 1
    lines = out.splitlines()
    tree = lines[0] if lines else "?"
    paths = conflicted_paths(lines)
    nmsg = sum(1 for ln in lines if "CONFLICT" in ln)
    emit(f"  дерево-предсказание {tree} | rc={rc} (0 = чисто, 1 = есть конфликты)")
    emit(f"  конфликтов: файлов {len(paths)}, сообщений CONFLICT {nmsg}")
    wf_c = [p for p in paths if p.startswith(".github/")]
    doc_c = [p for p in paths if p.startswith("docs/")]
    code_c = [p for p in paths if p not in wf_c and p not in doc_c]
    emit(f"  разбивка: компилируемый код {len(code_c)}, .github {len(wf_c)}, docs {len(doc_c)}")
    for p in (code_c + wf_c + doc_c)[:16]:
        emit(f"    {p}")
    if len(paths) > 16:
        emit(f"    ещё {len(paths) - 16}")
    return 0


def section_revert() -> int:
    emit("\n### 5) нужен ли ещё реверт unbuffered load (#26014)")
    rc, blob, err = git(KIT, "show", "origin/master:src/llama-mmap.cpp", timeout=120)
    if rc:
        emit(f"  НЕ СНЯТО: файла нет в дереве head ({err[:120]})")
        return 1
    found = [m for m in UNBUFFERED_MARKERS if m in blob]
    rc2, lst, _ = git(KIT, "ls-tree", "-r", "--name-only", "origin/master", "--", UNBUFFERED_TEST)
    test_present = bool(lst.strip())
    verdict = ("реверт НУЖЕН: апстрим не убрал механизм" if found
               else "реверт БОЛЬШЕ НЕ НУЖЕН: маркеров в head нет")
    emit(f"  маркеров в origin/master:src/llama-mmap.cpp: {found or 'нет'} | "
         f"тест {UNBUFFERED_TEST}: {'есть' if test_present else 'нет'}")
    emit(f"  вердикт: {verdict}")
    return 0


def lever_scan(repo: pathlib.Path, ours: str, up: str, levers: list[tuple[str, str]]) -> int:
    """Для каждого маркера - число файлов в нашей ветке и в дереве head. Отказ строки не обрывает список.

    Имя-идентификер ищется по границам слова: без `-w` `hsuper` ловит любое имя, где он
    подстрока, и «только у нас - нужен» рождается из совпадения букв, а не из кода.
    """
    bad = 0
    for label, marker in levers:
        word = ["-w"] if IDENT.fullmatch(marker) else []
        rc1, o1, _ = git(repo, "grep", "-c", "-F", *word, "-e", marker, ours)
        rc2, o2, _ = git(repo, "grep", "-c", "-F", *word, "-e", marker, up)
        if rc1 not in (0, 1) or rc2 not in (0, 1):
            emit(f"  {label}: НЕ СНЯТО (rc ours={rc1}, rc up={rc2})")
            bad += 1
            continue
        n1 = len([x for x in o1.splitlines() if x.strip()])
        n2 = len([x for x in o2.splitlines() if x.strip()])
        verdict = ("нет ни там ни там" if not n1 and not n2 else
                   "есть и у нас и у апстрима - сверять код, а не имя" if n1 and n2 else
                   "только у нас - нужен" if n1 else "только у апстрима - наш путь мёртв")
        emit(f"  {label:38} `{marker}`: ours {n1} файл(ов) | up {n2} -> {verdict}")
    return bad


def section_levers() -> int:
    """Живость рычагов по маркеру в двух ногах: наша ветка против дерева head апстрима.

    Только `git grep` по ref - без сборки и без запуска движка. Это секция C меры
    `our_patches_still_apply_2026_11-12.py`, но без её секции F, которая поднимает сервер."""
    emit("\n### 5b) рычаги по маркеру: llama-нога (kit-all-sync против origin/master)")
    bad = lever_scan(KIT, "kit-all-sync", "origin/master", LLAMA_LEVERS)
    emit("  Strata-нога (main против upstream/main):")
    return bad + lever_scan(ENGINE, "refs/heads/main", "upstream/main", ENGINE_LEVERS)


def section_existing() -> int:
    emit("\n### 6) готовые носители")
    bad = 0
    carrier = HERE / "coverage_kitall_patchid_2026-11-11.py"
    # набор GO_SETS живёт в engine (его ветки fa-mma, q36-oom-diagnostics, ...), поэтому связка
    # engine <- kit-all идёт первой; llama-kit проверяется только если носитель умеет и там.
    ran = False
    for repo, target in ((ENGINE, "kit-all"), (KIT, "kit-all-sync")):
        if not has_ref(repo, target):
            emit(f"  покрытие по patch-id: в {repo.name} нет ветки {target} - связка пропущена")
            continue
        rc, out = run([sys.executable, "-X", "utf8", str(carrier),
                       "--repo", str(repo), "--target", target], timeout=900, cwd=repo)
        emit(f"  покрытие go-наборов по patch-id ({repo.name} <- {target}): rc={rc}")
        emit("    " + "\n    ".join(out.splitlines()[-12:]))
        ran = True
        bad += 1 if rc != 0 else 0
        break
    if not ran:
        bad += 1
    markers = ENGINE / "packaging" / "kit" / "ci" / "patch_markers.py"
    if not markers.is_file():
        emit(f"  гейт маркеров: НЕ СНЯТО, нет файла {markers}")
        return bad + 1
    rc, out = run([sys.executable, "-X", "utf8", str(markers), "--selftest"], timeout=600, cwd=ENGINE)
    emit(f"  patch_markers --selftest (целостность реестра): rc={rc}")
    emit("    " + "\n    ".join(out.splitlines()[-6:]))
    bad += 1 if rc != 0 else 0
    for engine, bins in (("strata", [ENGINE / "build-kit-portable" / "strata-q36.exe",
                                     ENGINE / "build-kit-portable" / "strata.exe"]),
                         ("llama", [KIT / "build-kit-cold" / "bin" / "ggml-base.dll",
                                    KIT / "build-kit-cold" / "bin" / "ggml-cuda.dll",
                                    KIT / "build-kit-cold" / "bin" / "llama.dll"])):
        present = [b for b in bins if b.is_file()]
        if len(present) != len(bins):
            emit(f"  patch_markers --engine {engine}: ПРОПУСК, нет носителей "
                 f"{[b.name for b in bins if not b.is_file()]} (проверка по бинарникам не состоялась)")
            continue
        argv = [sys.executable, "-X", "utf8", str(markers), "--engine", engine]
        argv += sum((["--bin", str(b)] for b in present), [])
        rc, out = run(argv, timeout=900, cwd=ENGINE)
        stamps = ", ".join(f"{b.name} {mtime(b)}" for b in present)
        emit(f"  patch_markers --engine {engine}: rc={rc} | носители: {stamps}")
        emit("    " + "\n    ".join(out.splitlines()[-8:]))
        bad += 1 if rc != 0 else 0
    return bad


def main() -> int:
    started = dt.datetime.now()
    emit(f"актуальность патчей против head апстрима | снято {started:%Y-%m-%d %H:%M:%S} | "
         f"каталоги: kit={KIT} master={MASTER} engine={ENGINE}")
    missing = [str(p) for p in (KIT, ENGINE) if not p.is_dir()]
    if missing:
        emit("ПРОВЕРКА НЕ СОСТОЯЛАСЬ, нет каталогов: " + ", ".join(missing))
        return 2
    bad = 0
    for fn in (section_fetch, section_pins, section_delta, section_mergetree,
               section_revert, section_levers, section_patchid, section_existing):
        try:
            bad += fn()
        except (OSError, subprocess.SubprocessError) as exc:
            emit(f"  ПУНКТ НЕ СОСТОЯЛСЯ ({fn.__name__}): {exc}")
            bad += 1
    emit(f"\nитог: пунктов с отказом меры или находкой {bad}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(_lines) + "\n", encoding="utf-8")
    print(f"\nартефакт: {OUT}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
