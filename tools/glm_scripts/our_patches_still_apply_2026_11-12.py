"""Живы ли ещё НАШИ оптимизации движков и не закрыл ли апстрим то же самое своим кодом.

    python our_patches_still_apply_2026_11-12.py [--since 2026-11-09]

Мерки (первичник git, ничего не отправляет):
  A. Кодовая дельта нашей рабочей ветки против апстрима: `git diff --numstat <up>...<ours>`
     по кодовым путям И, отдельно, по всему дереву. Если дельта по файлу ноль — наш путь уже
     совпал с апстримом. Дельта по всему дереву обязана быть рядом: кодовые пути были ложным
     фильтром для bench-3060ti (её правки в packaging/kit и bench-3060ti/** давали «0 файлов»).
  B. Пересечение этой дельты с новыми коммитами апстрима: `git log --since <since> <up> -- <файлы>`
     — по какой земле апстрим идёт прямо сейчас (конфликты и риск обесценивания).
  C. Живость каждого рычага по маркеру: есть ли маркер в нашей ветке и есть ли он в дереве апстрима
     (git grep -c -F -e по ref) — то есть «наше» это или уже их.
  D. Для llama отдельно — есть ли у апстрима эквивалент нашего механизма (отдельный upload-стрим,
     событийное время жизни копий, счётчик узлов графа, CPU-доля MoE-кэша) по имени в их дереве.
  E. Для каждого собранного бинарника — те же маркеры по байтам файла: код в ветке ещё не значит,
     что патч попал в тот exe/dll, который стоит в комплекте.
  F. Прогон движка с неподъёмным --max-context (строки сняты отдельным скриптом, здесь — дословно)
     плюс blame по фактическим номерам строк: какое сообщение отвечает на отказ и кто его автор.

Пишет выжимку в glm/<сегодня>_session/our-patches-still-apply-<сегодня>.md, сырое — E:\tmp.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import subprocess
import sys

ENGINE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine")
LLAMA = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama.cpp")
KIT = pathlib.Path(r"C:\Projects\Strata-3060Ti\llama-kit")

# кодовые пути (документация и ассеты не считаем «патчем движка»)
ENGINE_CODE = ["src", "serve", "include", "CMakeLists.txt", "scripts"]
LLAMA_CODE = ["ggml", "src", "common", "tools", "tests", "scripts", "CMakeLists.txt"]

# C. рычаг: (метка, носитель, маркер-строка, glob, апстрим-ref)
#    Имена маркеров сняты кодом (lever_marker_names / event_marker_names 12.11), а не по памяти:
#    прежние «fa_mma» и «stream_base» были ложными — первый не существует в ветке, второй живёт
#    в дереве апстрима (main=10 / upstream=5), то есть мерил чужое. «gdn_scan» убран: рычаг
#    отклонён по скорости, а его имя в main принадлежит пути metal/ из апстрима (main=61 / upstream=57).
#    «kv_alias» убран 12.11: такого идентификатора в дереве нет, а коммит 9ecacd60 («флаги KV как у
#    llama») добавляет --cache-type-k/-v - его меряет отдельная строка ниже. «X(12») тоже заменён:
#    одно это вписание есть и у апстрима (2/2, в других перечислениях), различает пара «X(6) X(12)».
LEVERS = [
    ("Страта: FA по слоям (ENV-переключатель)", ENGINE, "refs/heads/main", "STRATA_Q36_FA_LAYER", "upstream/main"),
    ("Страта: super-chunk (слой-мажорный промпт)", ENGINE, "refs/heads/main", "xsuper", "upstream/main"),
    ("Страта: super-chunk арена hsuper", ENGINE, "refs/heads/main", "hsuper", "upstream/main"),
    ("Страта: down-эксперты Q4_K (fmt 12 в списке D_FMTS)", ENGINE, "refs/heads/main", "X(6) X(12)", "upstream/main"),
    ("Страта: need/free MiB при OOM (alloc_vram, наш 2033a9dca)", ENGINE, "refs/heads/main", "need %.1f MiB", "upstream/main"),
    ("Страта: гейт неподъёмного окна #5715 - ИХ код (Niko1221 794092c4)", ENGINE, "refs/heads/main", "does not fit on this graphics card", "upstream/main"),
    ("Страта: наш квант-фик этого гейта (c1b9c1a7a)", ENGINE, "refs/heads/main", "kv_tok_f32", "upstream/main"),
    ("Страта: флаги KV как у llama (--cache-type-k)", ENGINE, "refs/heads/main", "--cache-type-k", "upstream/main"),
    ("llama: upload-стрим H2D", KIT, "refs/heads/kit-all-sync", "GGML_CUDA_UPLOAD_STREAM", "origin/master"),
    ("llama: событийное время жизни копий", KIT, "refs/heads/kit-all-sync", "up_wait_event", "origin/master"),
    ("llama: фикс двойного счёта в moe-cache-tune", KIT, "refs/heads/kit-all-sync", "marks[-1]", "origin/master"),
    ("llama: n_copies планировщика", LLAMA, "refs/heads/bench-3060ti", "GGML_SCHED_COPIES", "origin/master"),
    ("llama: счётчик узлов графа", LLAMA, "refs/heads/h2d-hooks-head", "GGML_CUDA_GRAPH_NODES", "origin/master"),
]

# F. дословные строки живого прогона (patch_probe_huge_ctx3_2026_11-12.sh, 12.11, GPU свободна 8024 MiB):
#    что реально печатает движок на неподъёмное окно - мера «чьё сообщение», а не чей PR по статусу.
RUN_PROBE = [
    ("--max-context 1000000 --kv-type q4_0", 1,
     "strata-q36: a context of 1000000 tokens does not fit on this graphics card: its conversation memory needs "
     "7.87 GiB and only 3.03 GiB is free after the model. Start it again with a shorter context (379904 tokens fit here)."),
    ("--max-context 400000 --kv-type f16 (у движка fp16-кэша нет, :4455 -> fp32)", 1,
     "strata-q36: a context of 400000 tokens does not fit on this graphics card: its conversation memory needs "
     "17.61 GiB and only 3.32 GiB is free after the model. Start it again with a shorter context (73728 tokens fit here)."),
    ("--max-context 400000 --kv-type q4_0", 0,
     "strata-q36: context 400000 cells, prompt chunk 128, MTP block loaded, 0.94 GiB of VRAM free  -> READY 400000 stop"),
]

# E. те же механизмы по байтам СОБРАННОГО: носитель комплекта, метка, что искать в файле
BINARIES = [
    ("strata-q36.exe (engine/build-kit, main)",
     ENGINE / "build-kit" / "strata-q36.exe",
     ["STRATA_Q36_SUPER_CHUNK", "STRATA_Q36_FA_LAYER", b"need %.1f MiB, free %.1f MiB".decode()]),
    ("ggml-cuda.dll (llama-kit/build-kit-cold, kit-all-sync)",
     KIT / "build-kit-cold" / "bin" / "ggml-cuda.dll",
     ["GGML_CUDA_UPLOAD_STREAM", "up_wait_event", "n_copies"]),
]

# D. эквиваленты у апстрима llama: ищем ИХ имена в ИХ дереве
UPSTREAM_EQUIV = [
    ("отдельный стрим для копий (наш upload-стрим)", "origin/master",
     ["cudaStreamCreate", "set_tensor_async", "ggml_backend_sched"]),
    ("prefetch весей / разделение сплитов (#32100)", "origin/master", ["prefetch"]),
    ("CPU-доля MoE-кэша (#30966)", "origin/master", ["moe_cache_cpu_share", "--moe-cache-cpu-share"]),
    ("VRAM-кэш горячих экспертов", "origin/master", ["moe_cache", "expert_cache"]),
    ("GDN без fusion (#32078)", "origin/master", ["GATED_DELTA_NET", "gdn"]),
]


def git(repo: pathlib.Path, *args: str, stdin: str | None = None) -> tuple[int, str]:
    r = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=600)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def numstat(repo: pathlib.Path, spec: str, paths: list[str]) -> list[tuple[str, int, int]]:
    rc, out = git(repo, "diff", "--numstat", spec, "--", *paths)
    rows = []
    for line in out.splitlines():
        f = line.split("\t")
        if len(f) == 3:
            rows.append((f[2], 0 if f[0] == "-" else int(f[0]), 0 if f[1] == "-" else int(f[1])))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-09")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    L: list[str] = [f"# Живы ли наши патчи-оптимизации движков (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]

    for label, repo, ours, up, paths in [
        ("Strata: main против upstream/main", ENGINE, "refs/heads/main", "upstream/main", ENGINE_CODE),
        ("llama: kit-all-sync против origin/master", KIT, "refs/heads/kit-all-sync", "origin/master", LLAMA_CODE),
        ("llama: bench-3060ti против origin/master", LLAMA, "refs/heads/bench-3060ti", "origin/master", LLAMA_CODE),
    ]:
        rc, tip_o = git(repo, "log", "-1", "--format=%h %ad %s", "--date=short", ours)
        rc, tip_u = git(repo, "log", "-1", "--format=%h %ad %s", "--date=short", up)
        rows = numstat(repo, f"{up}...{ours}", paths)
        whole = numstat(repo, f"{up}...{ours}", [])
        L.append(f"## {label}")
        L.append(f"- наша ветка: {tip_o}")
        L.append(f"- апстрим: {tip_u}")
        L.append(f"- кодовая дельта: {len(rows)} файлов, "
                 f"+{sum(r[1] for r in rows)} / -{sum(r[2] for r in rows)}")
        # дельта по ВСЕМУ дереву: кодовые пути были ложным фильтром для bench-3060ti - его правки
        # живут в packaging/kit и bench-3060ti/**, и по кодовым путям выходило «0 файлов», хотя
        # ветка несёт 54 файла +8650/−0 (замер 12.11).
        L.append(f"- дельта по всему дереву: {len(whole)} файлов, "
                 f"+{sum(r[1] for r in whole)} / -{sum(r[2] for r in whole)}")
        for p, add, dele in sorted(rows, key=lambda x: -(x[1] + x[2]))[:24]:
            L.append(f"  - {p} +{add}/-{dele}")
        files = [p for p, _, _ in rows if "/" in p]
        if files:
            rc, out = git(repo, "log", "--format=%h %ad %s", "--date=short",
                          f"--since={a.since}", up, "--", *files)
            hits = out.strip().splitlines()
            L.append(f"- новых коммитов апстрима с {a.since}, задевающих ЭТИ ЖЕ файлы: {len(hits)}")
            for h in hits[:14]:
                L.append(f"  - {h}")
        L.append("")

    L.append("## C. Живость рычагов по маркеру (наше vs уже их)")
    L.append("")
    L.append("| рычаг | в нашей ветке | в дереве апстрима |")
    L.append("|---|---|---|")
    for label, repo, ref, marker, upref in LEVERS:
        # -e обязателен: маркер "--cache-type-k" иначе читается git'ом как собственная опция
        rc1, o1 = git(repo, "grep", "-c", "-F", "-e", marker, ref)
        rc2, o2 = git(repo, "grep", "-c", "-F", "-e", marker, upref)
        n1 = len([x for x in o1.splitlines() if x.strip()]) if rc1 == 0 else 0
        n2 = len([x for x in o2.splitlines() if x.strip()]) if rc2 == 0 else 0
        L.append(f"| {label} | {n1} файл(ов) | {n2} файл(ов) |")
    L.append("")

    L.append("## D. Есть ли у апстрима llama эквивалент нашего механизма")
    for label, ref, names in UPSTREAM_EQUIV:
        found = []
        for n in names:
            rc, out = git(LLAMA, "grep", "-c", "-F", n, ref)
            if rc == 0 and out.strip():
                found.append(f"{n} ({len(out.splitlines())} файл.)")
        L.append(f"- {label}: {'; '.join(found) if found else 'в дереве апстрима не найдено'}")
    L.append("")

    L.append("## E. Те же механизмы по байтам собранного (носитель комплекта)")
    L.append("")
    L.append("| бинарник | байт | маркер | вхождений |")
    L.append("|---|---|---|---|")
    for label, path, needles in BINARIES:
        if not path.exists():
            L.append(f"| {label} | — | {', '.join(needles)} | НЕТ ФАЙЛА |")
            continue
        blob = path.read_bytes()
        L.append(f"| {label} | {len(blob)} | — | — |")
        for n in needles:
            L.append(f"|  |  | `{n}` | {blob.count(n.encode('utf-8', 'replace'))} |")
    L.append("")

    L.append("## F. Прогон движка: чьё сообщение отвечает на неподъёмное окно")
    L.append("")
    L.append("Снято 12.11 скриптом patch_probe_huge_ctx3_2026_11-12.sh на свободной карте (8024 MiB free),")
    L.append("модель KAT-Coder V2.5 IQ4_XS, --serve --batch 1 --mtp 0 --no-graph. Строки дословные:")
    L.append("")
    for args, rc, line in RUN_PROBE:
        L.append(f"- `{args}` -> rc={rc}")
        L.append(f"  > {line}")
    L.append("")
    # автор спорных строк - blame по фактическому номеру, а не по памяти о PR
    L.append("Авторство строк (git blame по refs/heads/main):")
    L.append("")
    for label, needle in [("текст alloc_vram need/free MiB", "need %.1f MiB"),
                          ("текст гейта окна", "does not fit on this graphics card"),
                          ("наш квант-фик этого гейта", "kv_tok_f32")]:
        # путь не ограничиваем src: гейт окна живёт в include/strata/qwen35/context_fit.hpp,
        # и с "-- src" blame выходил пустым (rc=1) - проверка не состоялась, а не "строки нет"
        rc, out = git(ENGINE, "grep", "-n", "-F", "-e", needle, "refs/heads/main")
        first = next((x for x in out.splitlines() if x.strip()), "")
        loc = first.split(":")
        if rc != 0 or len(loc) < 3:
            L.append(f"- {label}: строка не найдена (rc={rc})")
            continue
        path, ln = loc[1], loc[2]
        rc2, b = git(ENGINE, "blame", "-L", f"{ln},{ln}", "--date=short", "refs/heads/main", "--", path)
        L.append(f"- {label}: {path}:{ln} -> {b.strip()[:96] if rc2 == 0 else 'blame не удался'}")
    L.append("")
    L.append("Вывод прогона (он же ответ на «чьё сообщение срабатывает»): на неподъёмное окно отвечает "
             "гейт #5715 - его строки принадлежат апстриму (Niko1221, 794092c4 от 11.11), а НЕ наш "
             "alloc_vram: до аллокаций экспертных буферов движок уже отказал по окну, а на гибридном "
             "пути те буферы живут в host-памяти. Наш поверх их гейта - квант-фик c1b9c1a7a (12.11), и "
             "прогон меряет именно его: 400 000 на q4_0 стартует (READY, 0.94 GiB free), те же 400 000 "
             "на fp32 требуют 17.61 GiB - разница в 5.6 раза, т.е. запрос считается по kv_type, а не по "
             "fp32. Без этого фикса их гейт завышал запрос ровно во столько раз (комментарий :1803-1805) "
             "и отказывал на подъёмном окне.")
    L.append("")

    txt = "\n".join(L) + "\n"
    pathlib.Path(r"E:\tmp\our-patches-still-apply-raw.txt").write_text(txt, encoding="utf-8")
    out_dir = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm") / f"{dt.date.today():%Y-%m-%d}_session"
    out_dir.mkdir(parents=True, exist_ok=True)
    dig = out_dir / f"our-patches-still-apply-{dt.date.today():%Y-%m-%d}.md"
    dig.write_text(txt, encoding="utf-8")
    print(txt)
    print(f"digest: {dig} байт {dig.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
