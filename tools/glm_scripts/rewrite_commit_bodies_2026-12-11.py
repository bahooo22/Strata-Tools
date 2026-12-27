"""Rewrite this session's commit bodies to the RU+EN reference (russian-commit-body-ritual).

For each commit in 0e9d64b19..699104692: same tree, same parent chain (new), same author/committer and dates,
a new message built from the reference format with per-file (+N/-M) from git show --numstat; then
check_body.py, leakcheck --prose, a msg-<hash>.txt artifact, and finally git update-ref main.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path("C:/Projects/Strata-3060Ti/engine")
SKILL = Path("C:/Users/eXample/.qoder/skills/russian-commit-body-ritual/scripts/check_body.py")
LEAK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
ART = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-11_session")
GIT = ["git", "-C", str(REPO)]

COMMITS = [  # oldest first
    "0e9d64b19", "08c5cf4ad", "c2aa89f3f", "1c63d1472", "e28b540c4", "82d2bbfa5", "8733269f1",
    "4aacdcc85", "699104692",
]

# per-commit text: title, lead, why, measures, remainder (optional), result; RU and EN
T = {
"0e9d64b19": dict(
 ru_title="fork_setup: токенизатор qwen4 из пака — EOS останавливает ответ",
 en_title="fork_setup: the pack's qwen4 tokenizer — EOS ends the reply",
 ru_lead="Усечённый tmp-токенизатор кодировал <|im_end|> шестью обычными токенами, поэтому ни сервер, ни\nдвижок не видели конец хода: на «привет» ответ уходил в самодиалог пустых <|im_end|> до 38 тыс.\nтокенов и ронял движок.",
 en_lead="The truncated tmp tokenizer encoded <|im_end|> as six ordinary tokens, so neither the server nor\nthe engine ever saw the end of a turn: «привет» fell into a self-dialogue of empty <|im_end|> up to\n38k tokens and killed the engine.",
 ru_why="Без EOS сервер не может завершить ответ: веб не задаёт max_tokens, и сервер отдавал до ctx.",
 en_why="Without an EOS the server cannot end a reply: the web client sends no max_tokens, so the cap was the ctx.",
 ru_meas="32k и авто-204800: «привет» → finish=stop, 41 токен, 0.6–1.4 с; движок `done: 41 tokens (stop)`.",
 en_meas="32k and auto-204800: «привет» → finish=stop, 41 tokens, 0.6–1.4 s; engine `done: 41 tokens (stop)`.",
 ru_rem="Старый tmp-каталог остаётся на диске; --check теперь бракует vocab без <|im_end|>.",
 en_rem="The old tmp folder stays on disk; --check now rejects a vocab without <|im_end|>.",
 ru_res="Ответ теперь завершается по EOS, а не по лимиту контекста.",
 en_res="A reply now ends on EOS, not on the context cap.",
),
"08c5cf4ad": dict(
 ru_title="image: DiT-стриминг Q8 на 8 ГиБ (GPU+RAM+SSD)",
 en_title="image: Q8 DiT streaming on 8 GiB (GPU+RAM+SSD)",
 ru_lead="Q8 DiT 7.59 ГБ не влезает резидентно в 8 ГиБ; блоки повезли в слоты из mmap (RAM/SSD), как TE.",
 en_lead="A Q8 DiT of 7.59 GB does not fit resident in 8 GiB; the blocks travel through slots from the mmap\n(RAM/SSD), as the text encoder already did.",
 ru_why="Это даёт серверу полный Qwen-Image-2.1 на 8 ГиБ вместо sd-cli, который держит всё в VRAM.",
 en_why="It gives the server a full Qwen-Image-2.1 on 8 GiB instead of sd-cli, which keeps everything in VRAM.",
 ru_meas="512² 16.6 с, 768×1152 22.0 с, 1024² 26.4 с (8 шагов); streamed == resident бит-в-бит (PNG и vel);\nсерверный API: `image done in 36.1 s (unload)`.",
 en_meas="512² 16.6 s, 768×1152 22.0 s, 1024² 26.4 s (8 steps); streamed == resident bit for bit (PNG and vel);\nthe server API: `image done in 36.1 s (unload)`.",
 ru_rem="TE4 в этом профиле; раскладка 297/265 и VAE-раскладки описаны в DOC_IMPL.",
 en_rem="TE4 in this profile; the 297/265 layouts and the VAE layouts are described in DOC_IMPL.",
 ru_res="Q8-веса 7.59 ГБ идут при own-памяти 1.1–2.1 ГБ и пике драйвера ≤4.82 ГБ.",
 en_res="7.59 GB of Q8 weights run at 1.1–2.1 GB of own memory and ≤4.82 GB of driver peak.",
),
"c2aa89f3f": dict(
 ru_title="workflow: DIT-DEQ1 в архив — декант в слот не ускорил",
 en_title="workflow: DIT-DEQ1 archived — the slot decode did not speed up",
 ru_lead="Декант блока в f16 один раз при загрузке слота (raw+decode stream) дал эквивалентность, но не скорость.",
 en_lead="Decoding a block to f16 once per slot load (raw + decode stream) gave equivalence but no speed.",
 ru_why="Деквант и так перекрывался с копированием; полный блок в prefetch не успевает за 2–3 слотами.",
 en_why="The decode was already overlapped with copying; a whole block in the prefetch does not keep up with 2–3 slots.",
 ru_meas="Q5 1036→1064 мс/шаг (+2.6 %), Q8 1446→1580 (+9.3 %), own-память +1.75 ГБ; vel бит-в-бит.",
 en_meas="Q5 1036→1064 ms/step (+2.6 %), Q8 1446→1580 (+9.3 %), own memory +1.75 GB; vel bit for bit.",
 ru_rem="Код откатан, main не тронут; артефакты и PATCH.diff — в задаче.",
 en_rem="The code was reverted, main untouched; artifacts and PATCH.diff live in the task.",
 ru_res="Решение зафиксировано как regress; кэш шагов применим к 35-шаговым моделям, не к 8-шаговому Turbo.",
 en_res="Recorded as regress; step caching belongs to 35-step models, not to the 8-step Turbo.",
),
"1c63d1472": dict(
 ru_title="workflow: состояние DIT-DEQ1 (ARCHIVED)",
 en_title="workflow: DIT-DEQ1 state (ARCHIVED)",
 ru_lead="Переход ARCHIVED записал состояние задачи в docs/workflow/state.json.",
 en_lead="The ARCHIVED transition wrote the task state into docs/workflow/state.json.",
 ru_why="Состояние workflow — часть репозитория; без него validate/status не воспроизводятся.",
 en_why="The workflow state is part of the repository; without it validate/status do not reproduce.",
 ru_meas="state.json: 374 строки, задача DIT-DEQ1 = ARCHIVED.",
 en_meas="state.json: 374 lines, task DIT-DEQ1 = ARCHIVED.",
 ru_rem="", en_rem="",
 ru_res="Состояние гейтов сохранено в истории.",
 en_res="The gate state is kept in history.",
),
"e28b540c4": dict(
 ru_title="workflow: IMG-FBC в архив — кэш шагов ломает качество",
 en_title="workflow: IMG-FBC archived — step caching breaks the picture",
 ru_lead="Шаговый кэш (TeaCache-класс) на 8-шаговом Turbo: ускорение появляется только там, где PSNR падает до ~15 дБ.",
 en_lead="A step cache (TeaCache class) on the 8-step Turbo: the speed-up appears only where PSNR drops to ~15 dB.",
 ru_why="Порог 0.02 ничего не пропускает, 0.05/0.1 дают −11.5/−32.6 % времени ценой качества.",
 en_why="A 0.02 threshold skips nothing; 0.05/0.1 give −11.5/−32.6 % of the time at the cost of quality.",
 ru_meas="off 13.5 с; 0.05 11.96 с и PSNR 14.96 дБ; 0.1 9.12 с и 15.37 дБ.",
 en_meas="off 13.5 s; 0.05 11.96 s and PSNR 14.96 dB; 0.1 9.12 s and 15.37 dB.",
 ru_rem="Код (--fcache, qi21_step_cache.hpp) откатан; main не тронут.",
 en_rem="The code (--fcache, qi21_step_cache.hpp) was reverted; main untouched.",
 ru_res="Кэш шагов отклонён для 8-шаговых моделей; зафиксирован regress по качеству.",
 en_res="Step caching is rejected for 8-step models; a quality regress is recorded.",
),
"82d2bbfa5": dict(
 ru_title="workflow: IMG-Q4FAST в архив — Q4/Q5 не храним, качество падает",
 en_title="workflow: IMG-Q4FAST archived — Q4/Q5 are not kept, quality drops",
 ru_lead="Q4 resident быстрее Q8 streamed (512² 8.16 против 16.6 с), но PSNR к Q8 всего 13.39 дБ; Q4/Q5\nхозяин удаляет с диска.",
 en_lead="Q4 resident is faster than Q8 streamed (512² 8.16 vs 16.6 s), but PSNR to Q8 is only 13.39 dB; the\nowner removes Q4/Q5 from the disk.",
 ru_why="Постоянный fast-профиль на файлах, которые не хранятся, невозможен; качество важнее.",
 en_why="A permanent fast profile on files that are not kept is impossible; quality wins.",
 ru_meas="Q4: 531/1741/2131 мс/шаг (512/768/1024), driver 5.23/5.73/5.86 ГБ; Q5 resident 535 мс на 512.",
 en_meas="Q4: 531/1741/2131 ms/step (512/768/1024), driver 5.23/5.73/5.86 GB; Q5 resident 535 ms at 512.",
 ru_rem="Код не менялся; Q4/Q5 удалены по слову хозяина, SHA сохранены в evidence.",
 en_rem="No code change; Q4/Q5 removed by the owner's word, their SHA kept in evidence.",
 ru_res="Профиль качества (Q8 streamed) остаётся; fast на Q4/Q5 закрыт.",
 en_res="The quality profile (Q8 streamed) stays; fast on Q4/Q5 is closed.",
),
"8733269f1": dict(
 ru_title="image: профиль viggle4 — 4-шаговый DMD на раннере",
 en_title="image: the viggle4 profile — 4-step DMD on the runner",
 ru_lead="Viggle/Qwen-Image-2.1-viggle-turbo (4-step DMD, Q4 GGUF) через strata-image: `--steps N`,\n`--sigmas dynamic` (FlowMatchEuler, use_dynamic_shifting) и автоопределение namespace-префикса.",
 en_lead="Viggle/Qwen-Image-2.1-viggle-turbo (4-step DMD, Q4 GGUF) through strata-image: `--steps N`,\n`--sigmas dynamic` (FlowMatchEuler, use_dynamic_shifting) and the tensor namespace prefix detected\nfrom the file.",
 ru_why="4 прохода вместо 8 — почти вдвое быстрее Sakura при том же VAE/TE; opt-in, quality остаётся default.",
 en_why="4 passes instead of 8 — almost twice as fast as Sakura at the same VAE/TE; opt-in, quality stays default.",
 ru_meas="512² 6.15 с (16.6 у Sakura), 768×1152 11.82 с (22.0); resident==streamed PNG; API 200 (28.5 с, unload).",
 en_meas="512² 6.15 s (16.6 for Sakura), 768×1152 11.82 s (22.0); resident==streamed PNG; API 200 (28.5 s, unload).",
 ru_rem="PSNR 4 vs 8 шагов 19.06 дБ — визуальная приёмка за хозяином; Q4-файл тестовый, будет заменён Q5/Q8.",
 en_rem="PSNR 4 vs 8 steps is 19.06 dB — the owner judges the look; the Q4 file is for tests and will be replaced by Q5/Q8.",
 ru_res="Быстрый 4-step профиль доступен через `--images-profile viggle4`.",
 en_res="A fast 4-step profile is available via `--images-profile viggle4`.",
),
"4aacdcc85": dict(
 ru_title="image: профиль chatr_bf16 — BF16 14.2 ГБ на 8 ГиБ с CFG",
 en_title="image: the chatr_bf16 profile — BF16 14.2 GB on 8 GiB with CFG",
 ru_lead="CFG в пайплайне (`--cfg-scale`/`--negative`, два прохода) и два prefix-кэша в qi21_dit\n(`qi21_dit_step_slot`) дают base-модели работать без пересчёта текстового префикса на каждом проходе.",
 en_lead="CFG in the pipeline (`--cfg-scale`/`--negative`, two passes) and two prefix caches in qi21_dit\n(`qi21_dit_step_slot`) let a base model run without re-reading a text prefix on every pass.",
 ru_why="ChatR Qwen-Image-2.1 Uncensored base (step 90000) требует CFG 5; без него картинка не та.",
 en_why="ChatR Qwen-Image-2.1 Uncensored base (step 90000) needs CFG 5; without it the picture is wrong.",
 ru_meas="BF16 14.23 ГБ streamed: 512² 220.6 с (35 шагов ×2, GPU 96.8 с), driver 3.88 ГБ, host 14.9 ГБ;\nсерверный API 200 (234.3 с, unload).",
 en_meas="BF16 14.23 GB streamed: 512² 220.6 s (35 steps ×2, GPU 96.8 s), driver 3.88 GB, host 14.9 GB;\nthe server API 200 (234.3 s, unload).",
 ru_rem="Медленно (~3.7 мин/512²) — opt-in как «максимум качества»; default остаётся quality.",
 en_rem="Slow (~3.7 min per 512²) — opt-in as the maximum-quality mode; quality stays default.",
 ru_res="BF16 14.2 ГБ впервые работает на 8 ГиБ: стриминг + CFG.",
 en_res="BF16 14.2 GB works on 8 GiB for the first time: streaming + CFG.",
),
"699104692": dict(
 ru_title="image: аниматор кадров в APNG/GIF (--frames/--fps)",
 en_title="image: a frame animator into APNG/GIF (--frames/--fps)",
 ru_lead="Новый `animate.py`: кадр = запуск strata-image (профиль quality/viggle4/chatr_bf16), сборка APNG\n(Pillow save_all) и GIF; режимы vary, blend, zoompan.",
 en_lead="A new `animate.py`: a frame is a strata-image run (quality/viggle4/chatr_bf16 profile), packed into\nAPNG (Pillow save_all) and GIF; modes vary, blend, zoompan.",
 ru_why="Видео-модели в форке нет; кадровая анимация закрывает «оживить картинку» без нового рантайма.",
 en_why="The fork has no video model; frame animation covers «bring the picture to life» without a new runtime.",
 ru_meas="blend 8 кадров/4 fps — 23.8 с (2 генерации); vary 4/2 — 26.9 с; APNG/GIF читаются Pillow (8/4 кадра,\n250/500 мс).",
 en_meas="blend 8 frames/4 fps — 23.8 s (2 generations); vary 4/2 — 26.9 s; APNG/GIF open in Pillow (8/4 frames,\n250/500 ms).",
 ru_rem="Не видео: движение объекта не генерируется; для него нужна отдельная модель (Wan/LTX).",
 en_rem="Not video: object motion is not generated; that needs a separate model (Wan/LTX).",
 ru_res="Аниматор доступен из terminal/tools/image/animate.py.",
 en_res="The animator is available at terminal/tools/image/animate.py.",
),
}

# code-file descriptions; other paths get the task-artifact wording
CODE = {
 "terminal/fork_setup.py": ("токенизатор пака и проверка vocab; профили images", "the pack tokenizer and the vocab check; the image profiles"),
 "engine/include/strata/image/qi21_dit_stream.hpp": ("API стримера: элементы блоков, issue/wait/done, счётчики", "the streamer API: block items, issue/wait/done, counters"),
 "engine/src/image/dit/qi21_dit_stream.cu": ("слоты блоков, prefetch на copy-stream, mmap-источник", "block slots, prefetch on the copy stream, the mmap source"),
 "engine/src/image/dit/qi21_dit.cu": ("подключение стримера, раскладки 297/265, namespace-префикс, два prefix-кэша", "the streamer connection, 297/265 layouts, the namespace prefix, two prefix caches"),
 "engine/include/strata/image/qi21_dit.hpp": ("статы стриминга, флаги режима, qi21_dit_step_slot", "streaming stats, mode flags, qi21_dit_step_slot"),
 "engine/src/image/qi21_image_main.cpp": ("--dit-mode/--steps/--sigmas/--cfg-scale/--negative/--prompt-file, отчёты", "--dit-mode/--steps/--sigmas/--cfg-scale/--negative/--prompt-file, reports"),
 "terminal/serve/images.py": ("runner strata, --sigmas/--cfg-scale/--negative, фигуры из report", "the strata runner, --sigmas/--cfg-scale/--negative, figures from the report"),
 "terminal/tools/image/sakura.py": ("пути/SHA/кванты и профили quality/viggle4/chatr_bf16", "paths/SHA/quants and the quality/viggle4/chatr_bf16 profiles"),
 "terminal/tools/image/animate.py": ("кадры strata-image -> APNG/GIF (--frames/--fps)", "strata-image frames -> APNG/GIF (--frames/--fps)"),
 "docs/IMAGES.md": ("описание профилей и аниматора", "the profiles and the animator"),
}


def sh(args, **kw):
    return subprocess.run(args, cwd=REPO, capture_output=True, text=True, encoding="utf-8", **kw)


def numstat(sha):
    out = sh(["git", "show", "--numstat", "--format=", sha]).stdout
    rows = []
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[2]:
            rows.append((p[2], p[0], p[1]))
    return rows


def desc(path):
    if path in CODE:
        return CODE[path]
    m = re.match(r"docs/workflow/tasks/([^/]+)/(.+)$", path)
    if m:
        task, name = m.group(1), m.group(2)
        if name == "PATCH.diff":
            return (f"патч задачи {task}", f"the {task} patch")
        return (f"артефакт {name} задачи {task}", f"the {task} artifact {name}")
    if path == "docs/workflow/state.json":
        return ("состояние гейтов workflow", "the workflow gate state")
    return ("файл задачи", "a task file")


def body(sha, key):
    t = T[key]
    rows = numstat(sha)
    ru = [f"RU: {t['ru_title']}", "", t["ru_lead"], "", "Что изменено?"]
    en = [f"EN: {t['en_title']}", "", t["en_lead"], "", "What changed?"]
    for path, a, d in rows:
        dru, den = desc(path)
        ru.append(f"- `{path}` (+{a}/-{d}): {dru}")
        en.append(f"- `{path}` (+{a}/-{d}): {den}")
    ru += ["", "Зачем?", t["ru_why"], "", "Замеры?", t["ru_meas"]]
    en += ["", "Why?", t["en_why"], "", "Verified", t["en_meas"]]
    if t.get("ru_rem"):
        ru += ["", "Принятый остаток?", t["ru_rem"]]
        en += ["", "Accepted remainder", t["en_rem"]]
    ru += ["", "Итог", t["ru_res"]]
    en += ["", "Result", t["en_res"]]
    return "\n".join(ru) + "\n\n---\n\n" + "\n".join(en) + "\n"


def main():
    old_head = sh(["git", "rev-parse", "HEAD"]).stdout.strip()
    if old_head.startswith("699104692") is False and not old_head.startswith("6991046"):
        print("HEAD is not the expected 699104692:", old_head)
        return 2
    sh(["git", "update-ref", "refs/backup/main-before-ru-msgs", old_head])
    base_parent = sh(["git", "rev-parse", "0e9d64b19^"]).stdout.strip()
    parent = base_parent
    mapping = {}
    for short in COMMITS:
        sha = sh(["git", "rev-parse", short]).stdout.strip()
        tree = sh(["git", "rev-parse", f"{sha}^{{tree}}"]).stdout.strip()
        meta = sh(["git", "show", "-s", "--format=%an%x00%ae%x00%ad%x00%cn%x00%ce%x00%cd", "--date=raw", sha]).stdout.strip().split("\0")
        msg_path = REPO / ".git" / f"MSG_rw_{short}"
        text = body(sha, short)
        msg_path.write_text(text, encoding="utf-8", newline="\n")
        env = dict(os.environ, GIT_AUTHOR_NAME=meta[0], GIT_AUTHOR_EMAIL=meta[1], GIT_AUTHOR_DATE=meta[2],
                   GIT_COMMITTER_NAME=meta[3], GIT_COMMITTER_EMAIL=meta[4], GIT_COMMITTER_DATE=meta[5])
        new = sh(["git", "commit-tree", tree, "-p", parent, "-F", str(msg_path)], env=env).stdout.strip()
        # gates: leak scan, body numstat, artifact
        leak = subprocess.run([sys.executable, "-X", "utf8", str(LEAK), "--prose", str(msg_path)], capture_output=True, text=True, encoding="utf-8")
        chk = subprocess.run([sys.executable, "-X", "utf8", str(SKILL), str(msg_path), "--head", new], capture_output=True, text=True, encoding="utf-8")
        art = ART / f"msg-{new[:9]}.txt"
        art.write_text(text, encoding="utf-8")
        print(f"{short} -> {new[:9]} leak_rc={leak.returncode} check={chk.stdout.strip().splitlines()[-1] if chk.stdout.strip() else chk.returncode} art={art.name}")
        if leak.returncode != 0 or chk.returncode != 0:
            print(leak.stdout, chk.stdout)
            return 1
        msg_path.unlink()
        mapping[short] = new[:9]
        parent = new
    sh(["git", "update-ref", "refs/heads/main", parent, old_head])
    # trees must be identical
    d = sh(["git", "diff", "--stat", old_head, parent])
    print("tree diff old->new:", repr(d.stdout.strip()), "new tip", parent[:9])
    print("BACKUP refs/backup/main-before-ru-msgs ->", old_head[:9])
    print(mapping)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
