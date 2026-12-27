"""FORK-GUIDE: add the video (MiniMax-H3/LTX-2.5) and speech (Kokoro) sections to both guides.
Anchored inserts: every anchor must occur exactly once, else the script stops before writing."""
import io
import sys

RU = r"C:/Projects/Strata-3060Ti/engine/docs/FORK-GUIDE.ru.md"
EN = r"C:/Projects/Strata-3060Ti/engine/docs/FORK-GUIDE.en.md"

RU_VIDEO_SPEECH = """## 8. Видео: MiniMax-H3 и LTX-2.5

Движок — upstream stable-diffusion.cpp @571e42f, собранный **отдельным** `sd-cli.exe` (дерево `sd.cpp/`,
в git не входит): пин Qwen-Image (`terminal/tools/image/qimage.py`) и `engine-image/strata-image.exe`
не затрагиваются. Сборка (CUDA 13.3, sm_86, webm/webp):

```
cmake -G Ninja -S sd.cpp/src -B sd.cpp/build -DCMAKE_BUILD_TYPE=Release -DSD_CUDA=ON \\
  -DCMAKE_CUDA_ARCHITECTURES=86 -DSD_BUILD_EXAMPLES=ON -DSD_BUILD_SHARED_LIBS=OFF \\
  -DGGML_NATIVE=ON -DSD_WEBM=ON -DSD_WEBP=ON
cmake --build sd.cpp/build --target sd-cli -j 6
```

Профиль `video_minimax` (fork_setup `--video auto|on|off`): MiniMax-H3 `640x384`, 25 кадров, 24 fps,
4 шага, CFG 1.0, `--backend te=cpu` (TE 15 ГиБ на CPU — в 8 ГиБ не влезает), `--diffusion-fa`,
`SD_FFMPEG_PATH=C:/ffmpeg/bin/ffmpeg.exe` (webm-аудио кодирует только FFmpeg).

| Что | Замер (RTX 3060 Ti, 8 ГиБ) |
| --- | --- |
| загрузка весов (SSD) | ~2 мин (TE 67 с + диффузия/VAE) |
| генерация 640x384x25, 4 шага | 136 с |
| пик VRAM | 6148 МиБ |
| файл | VP9 + Opus 48 кГц stereo, ~150 КБ–0.7 МБ |

API: `POST /v1/videos` `{"prompt": "...", "size": "640x384", "frames": 25, "fps": 24, "seed": 7}`
→ `{"data": [{"url": ".../v1/videos/files/<32hex>.webm", ...}]}`; `GET /health` отдаёт
`video_generation: true`. В веб-морде — вкладка **Video** (Size/Frames/FPS/Seed, справка «что быстрее»).

LTX-2.5 (opt-in, максимум качества): модель Q8 (C:) + TE Q4 (D:) + **conv** VAE + audio VAE; DGL-скрипт
`sd.cpp/src/dgl-templates/ltx2/ltx-2-5-dev-txt2video.dgl` с путями через `--dgl-arg` (пример полной
команды — `docs/workflow/tasks/VIDEO-MINIMAX/V2_LTX_REPORT.md`). Замеры: 512x288x25/8 шагов — 185–190 с;
640x352x49/8 шагов — 206 с, пик VRAM 6214 МиБ, 49 кадров, PCM 48 кГц. В UI не выведен: запуск DGL-командой.

Ограничения: на 32 ГиБ RAM модель Q8 (22.3 ГБ) и TE Q8 (15.3 ГБ) вместе не живут — своп; рабочая пара —
Q8-модель + TE Q4 (7.5 ГБ). Первый прогон читает веса с диска и потому медленный.

## 9. Озвучка и склейка (Kokoro)

Kokoro-82M крутится на CPU (`torch 2.15.0+cpu`), модель догружается при первом запросе.

```
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install kokoro soundfile loguru "misaki[en]" phonemizer espeakng-loader spacy addict attrs
```

API: `POST /v1/audio/speech` `{"input": "Hello", "voice": "af_heart", "speed": 1.0, "response_format": "wav"}`
→ `audio/wav` 24 кГц моно (`mp3` — через FFmpeg; `SD_FFMPEG_PATH` или ffmpeg в PATH). Голоса:
`af_heart/af_bella/am_michael/bf_emma/ff_siwis/jf_alpha/zf_xiaoxiao` и др. (список — `VOICES` в
`terminal/serve/tts.py`). Языки: en/es/fr/hi/it/ja/pt/zh; **русского в Kokoro v1.0 нет** (в UI это сказано).

Склейка: `POST /v1/videos/mux` `{"video": "<имя клипа>", "audio_b64": "<wav в base64>"}` → mp4
(FFmpeg `-c:v copy -c:a aac -shortest`). В веб-морде вкладки Video — блок Speech: Speak (плеер) и
Mux into the last video.

`fork_setup.py --tts auto|on|off` включает секцию `tts` в конфиге; `GET /health` — `tts: true`.

## 10. Чат q36/q4"""

EN_VIDEO_SPEECH = """## 8. Video: MiniMax-H3 and LTX-2.5

The engine is upstream stable-diffusion.cpp @571e42f built as a **separate** `sd-cli.exe` (the `sd.cpp/`
tree is not in git): the Qwen-Image pin (`terminal/tools/image/qimage.py`) and `engine-image/strata-image.exe`
are untouched. Build (CUDA 13.3, sm_86, webm/webp): the same cmake command as in the Russian guide
(`-DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 ... -DSD_WEBM=ON -DSD_WEBP=ON`, target `sd-cli`).

The `video_minimax` profile (fork_setup `--video auto|on|off`): MiniMax-H3 `640x384`, 25 frames, 24 fps,
4 steps, CFG 1.0, `--backend te=cpu` (the 15 GiB TE does not fit 8 GiB), `--diffusion-fa`,
`SD_FFMPEG_PATH=C:/ffmpeg/bin/ffmpeg.exe` (webm audio is encoded only through FFmpeg).

| Item | Measured (RTX 3060 Ti, 8 GiB) |
| --- | --- |
| weight loading (SSD) | ~2 min (TE 67 s + diffusion/VAE) |
| 640x384x25, 4 steps | 136 s |
| VRAM peak | 6148 MiB |
| file | VP9 + Opus 48 kHz stereo, ~150 KB-0.7 MB |

API: `POST /v1/videos` `{"prompt": "...", "size": "640x384", "frames": 25, "fps": 24, "seed": 7}`
-> `{"data": [{"url": ".../v1/videos/files/<32hex>.webm", ...}]}`; `GET /health` reports
`video_generation: true`. The web UI has a **Video** tab (Size/Frames/FPS/Seed and a faster-or-better help).

LTX-2.5 (opt-in, maximum quality): Q8 model (C:) + Q4 TE (D:) + the **conv** VAE + audio VAE; the DGL
script `sd.cpp/src/dgl-templates/ltx2/ltx-2-5-dev-txt2video.dgl` with `--dgl-arg` paths (the full command
is in `docs/workflow/tasks/VIDEO-MINIMAX/V2_LTX_REPORT.md`). Numbers: 512x288x25/8 steps — 185-190 s;
640x352x49/8 steps — 206 s, VRAM peak 6214 MiB, 49 frames, PCM 48 kHz. Not wired into the UI.

Limits: on 32 GiB RAM the Q8 model (22.3 GB) and the Q8 TE (15.3 GB) do not coexist — swap; the working
pair is the Q8 model plus the Q4 TE (7.5 GB). The first run reads the weights from disk and is slow.

## 9. Speech and muxing (Kokoro)

Kokoro-82M runs on the CPU (`torch 2.15.0+cpu`); the model loads on the first request.

```
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
python -m pip install kokoro soundfile loguru "misaki[en]" phonemizer espeakng-loader spacy addict attrs
```

API: `POST /v1/audio/speech` `{"input": "Hello", "voice": "af_heart", "speed": 1.0, "response_format": "wav"}`
-> `audio/wav` 24 kHz mono (`mp3` through FFmpeg; `SD_FFMPEG_PATH` or ffmpeg on PATH). Voices:
`af_heart/af_bella/am_michael/bf_emma/ff_siwis/jf_alpha/zf_xiaoxiao` and more (`VOICES` in
`terminal/serve/tts.py`). Languages: en/es/fr/hi/it/ja/pt/zh; **Kokoro v1.0 has no Russian** (the UI says so).

Mux: `POST /v1/videos/mux` `{"video": "<clip name>", "audio_b64": "<base64 wav>"}` -> mp4 (FFmpeg
`-c:v copy -c:a aac -shortest`). The Video tab has a Speech block: Speak (a player) and Mux into the last video.

`fork_setup.py --tts auto|on|off` adds the `tts` config section; `GET /health` — `tts: true`.

## 10. q36/q4 chat"""

RU_EDITS = [
("- Профили image (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) и серверный\n  мост `terminal/serve/images.py`.",
 "- Профили image (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) и серверный\n  мост `terminal/serve/images.py`.\n- Видео-раннер: отдельный `sd-cli.exe` из upstream stable-diffusion.cpp (дерево `sd.cpp/`, в git не входит;\n  сборка — `glm/scripts/sdcpp-video-build.bat`). MiniMax-H3 — видео+стерео-звук за 4 шага; LTX-2.5 —\n  opt-in максимум качества. Мост `terminal/serve/videos.py`, `POST /v1/videos`, вкладка Video.\n- Озвучка: Kokoro-82M на CPU (`terminal/serve/tts.py`) — `POST /v1/audio/speech` (wav/mp3) и склейка\n  речи с клипом `POST /v1/videos/mux` через FFmpeg."),
("- Python 3.10+ — `START-HERE.bat` сам поставит 3.12 в профиль пользователя, если его нет.",
 "- Python 3.12 — рекомендуемая и проверенная версия (3.12.9 с python.org). Python 3.15 не подходит для\n  озвучки: у torch/kokoro нет колёс. `START-HERE.bat` сам поставит 3.12 в профиль пользователя, если его нет."),
("  Диск: ~17 ГБ на image-модели Q8+ и ~50 ГБ на чат-модели.",
 "  Диск: ~17 ГБ на image-модели Q8+, ~50 ГБ на чат-модели, ~24 ГБ на MiniMax-H3 и ~38 ГБ на LTX-2.5.\n- FFmpeg (`C:/ffmpeg/bin/ffmpeg.exe`): нужен для звука в webm, mp3-озвучки и склейки клипа."),
("5. Image-генерация: `--images auto|on|off` (auto включает, когда exe и файлы на месте) и профиль\n   `--images-profile quality|viggle4|viggle4_q8|chatr_bf16`.",
 "5. Image-генерация: `--images auto|on|off` (auto включает, когда exe и файлы на месте) и профиль\n   `--images-profile quality|viggle4|viggle4_q8|chatr_bf16`.\n6. Видео и озвучка: `--video auto|on|off` и `--tts auto|on|off` (auto — когда sd-cli/веса и пакеты\n   kokoro на месте); вкладка Video в веб-морде."),
("6. Откройте `http://127.0.0.1:8080` (веб-морда) — API OpenAI-совместимый: `http://127.0.0.1:8080/v1`.",
 "7. Откройте `http://127.0.0.1:8080` (веб-морда) — API OpenAI-совместимый: `http://127.0.0.1:8080/v1`."),
("  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer\n```",
 "  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer\n\nC:/Strata/video/minimax/  Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf   # TE (15.1 ГБ)\nD:/Strata/video/minimax/  minimax_h3_fl2va_pruned-Q4_K_M.gguf (11.4 ГБ) + vae/*.safetensors\nC:/Strata/video/ltx/      ltx25_uncensored_v1.1-Q8_0.gguf (22.3 ГБ) + conv/audio VAE\nD:/Strata/video/ltx/      gemma4_12b_ltx25_uncensored-Q4_K_M.gguf (7.5 ГБ)   # TE для LTX\n```\n\nПути видео задаются в `fork_setup.py` (`VIDEO_EXE`, `VIDEO_DIR`, `VIDEO_TE_DIR`) и переопределяются\nenv `STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR`."),
("- VAE: safetensors **Wan-layout** (`qwen_image_2.1_vae_bf16`, копия Unsloth). Файл Comfy-Org с\n  diffusers-именами не подходит.",
 "- VAE: safetensors **Wan-layout** (`qwen_image_2.1_vae_bf16`, копия Unsloth). Файл Comfy-Org с\n  diffusers-именами не подходит.\n- Видео: MiniMax-H3 — GGUF Q4_K_M (4 шага, uncensored-карточка MobiusDevelopment) + audio VAE; LTX-2.5 —\n  GGUF Q8_0 (Q4_K_M как экономный вариант), TE gemma4 Q4/Q8, видео-VAE **только conv** (diffusion-декодер\n  sd.cpp не принимает; conv берётся из `unsloth/LTX-2.5-GGUF`)."),
("| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 ГБ | — | HF провайдера KAT-Coder (i1) | нет пометки |",
 "| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 ГБ | — | HF провайдера KAT-Coder (i1) | нет пометки |\n| `minimax_h3_fl2va_pruned-Q4_K_M.gguf` | 11 420 663 904 | — | [MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M](https://huggingface.co/MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M) | **да** |\n| `Sakura-MiniMax-H3-TextEncoder-…-14.05GiB.gguf` | 15 084 123 104 | — | там же (text encoder) | **да** |\n| `minimax_h3_video_vae_fp16` / `minimax_h3_audio_vae_fp32` | 5 207 808 496 / 605 254 808 | — | там же (vae/) | к цензуре не относится |\n| `ltx25_uncensored_v1.1-Q8_0.gguf` | 22 334 842 304 | — | [ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8](https://huggingface.co/ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8) (split/) | **да** |\n| `gemma4_12b_ltx25_uncensored-Q4_K_M.gguf` | 7 509 634 752 | — | там же (split/text_encoders/gguf/) | **да** |\n| `ltx-2.5-video-vae-conv-bf16.safetensors` | 1 452 269 922 | — | [unsloth/LTX-2.5-GGUF](https://huggingface.co/unsloth/LTX-2.5-GGUF) (vae/) + audio VAE | к цензуре не относится |"),
("## 11. Приложение: смоук-проверки", "## 13. Приложение: смоук-проверки"),
("## 10. Диагностика", "## 12. Диагностика"),
("## 9. Настройки", "## 11. Настройки"),
("## 8. Чат q36/q4", RU_VIDEO_SPEECH),
("- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —\n  ускорения q36 (см. `LOCAL.ru.md` и `docs/research/`).",
 "- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —\n  ускорения q36 (см. `LOCAL.ru.md` и `docs/research/`).\n- `STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR` — exe и каталоги видео-весов;\n  `SD_FFMPEG_PATH` — FFmpeg для webm-аудио, mp3 и склейки."),
("- Медленный повтор того же промпта: включите `--cond-cache` (кэш 0.3 МБ на промпт).",
 "- Медленный повтор того же промпта: включите `--cond-cache` (кэш 0.3 МБ на промпт).\n- Видео: «WebM audio encoding requires FFmpeg» — задайте `SD_FFMPEG_PATH`; медленная загрузка видео-весов —\n  TE на HDD/своп (держите TE на SSD и берите Q4 для LTX на 32 ГиБ RAM); «cannot load component» для LTX\n  VAE — взят diffusion-декодер вместо **conv**-варианта."),
("strata-image ... --cond-cache DIR -o a.png              # первый прогон пишет кэш, повтор читает\n```",
 "strata-image ... --cond-cache DIR -o a.png              # первый прогон пишет кэш, повтор читает\nsd.cpp/build/bin/sd-cli.exe --version                    # видео-exe: commit 571e42f\ncurl -s localhost:8080/health                            # video_generation/tts: true\ncurl -s -X POST localhost:8080/v1/audio/speech -H \"Content-Type: application/json\" \\\n  -d '{\"input\":\"Hello from Strata\"}' -o hello.wav\n```"),
]

EN_EDITS = [
("- Image profiles (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) and the server\n  bridge `terminal/serve/images.py`.",
 "- Image profiles (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) and the server\n  bridge `terminal/serve/images.py`.\n- A video runner: a separate `sd-cli.exe` from upstream stable-diffusion.cpp (the `sd.cpp/` tree is not in\n  git; build with `glm/scripts/sdcpp-video-build.bat`). MiniMax-H3 — video plus stereo sound in 4 steps;\n  LTX-2.5 — opt-in maximum quality. Bridge `terminal/serve/videos.py`, `POST /v1/videos`, a Video tab.\n- Speech: Kokoro-82M on the CPU (`terminal/serve/tts.py`) — `POST /v1/audio/speech` (wav/mp3) and muxing\n  the speech onto a clip with `POST /v1/videos/mux` through FFmpeg."),
("- Python 3.10+ — `START-HERE.bat` installs 3.12 into the user profile when missing.",
 "- Python 3.12 — the recommended, tested version (3.12.9 from python.org). Python 3.15 does not work for\n  speech: torch/kokoro have no wheels. `START-HERE.bat` installs 3.12 into the user profile when missing."),
("  Disk: ~17 GB for the Q8+ image models and ~50 GB for the chat models.",
 "  Disk: ~17 GB for the Q8+ image models, ~50 GB for the chat models, ~24 GB for MiniMax-H3 and ~38 GB\n  for LTX-2.5.\n- FFmpeg (`C:/ffmpeg/bin/ffmpeg.exe`) for sound in webm, mp3 speech and muxing."),
("5. Image generation: `--images auto|on|off` (auto turns it on when the exe and the files are there) and\n   the profile `--images-profile quality|viggle4|viggle4_q8|chatr_bf16`.",
 "5. Image generation: `--images auto|on|off` (auto turns it on when the exe and the files are there) and\n   the profile `--images-profile quality|viggle4|viggle4_q8|chatr_bf16`.\n6. Video and speech: `--video auto|on|off` and `--tts auto|on|off` (auto when sd-cli/weights and the\n   kokoro packages are there); the Video tab in the web UI."),
("6. Open `http://127.0.0.1:8080` (web UI) — the API is OpenAI-compatible: `http://127.0.0.1:8080/v1`.",
 "7. Open `http://127.0.0.1:8080` (the web UI) — an OpenAI-compatible API at `http://127.0.0.1:8080/v1`."),
("  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer\n```",
 "  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer\n\nC:/Strata/video/minimax/  Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf   # TE (15.1 GB)\nD:/Strata/video/minimax/  minimax_h3_fl2va_pruned-Q4_K_M.gguf (11.4 GB) + vae/*.safetensors\nC:/Strata/video/ltx/      ltx25_uncensored_v1.1-Q8_0.gguf (22.3 GB) + conv/audio VAE\nD:/Strata/video/ltx/      gemma4_12b_ltx25_uncensored-Q4_K_M.gguf (7.5 GB)   # the LTX TE\n```\n\nVideo paths live in `fork_setup.py` (`VIDEO_EXE`, `VIDEO_DIR`, `VIDEO_TE_DIR`) and can be overridden with\n`STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR`."),
("- VAE: safetensors in the **Wan layout** (`qwen_image_2.1_vae_bf16`, the Unsloth copy). The Comfy-Org file\n  with diffusers names does not fit.",
 "- VAE: safetensors in the **Wan layout** (`qwen_image_2.1_vae_bf16`, the Unsloth copy). The Comfy-Org file\n  with diffusers names does not fit.\n- Video: MiniMax-H3 — GGUF Q4_K_M (4 steps, the uncensored MobiusDevelopment card) plus an audio VAE;\n  LTX-2.5 — GGUF Q8_0 (Q4_K_M as the economy option), gemma4 Q4/Q8 TE, and the video VAE must be the\n  **conv** variant (sd.cpp rejects the diffusion decoder; the conv one is in `unsloth/LTX-2.5-GGUF`)."),
("| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 GB | — | the KAT-Coder provider's HF (i1) | no note |",
 "| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 GB | — | the KAT-Coder provider's HF (i1) | no note |\n| `minimax_h3_fl2va_pruned-Q4_K_M.gguf` | 11 420 663 904 | — | [MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M](https://huggingface.co/MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M) | **yes** |\n| `Sakura-MiniMax-H3-TextEncoder-…-14.05GiB.gguf` | 15 084 123 104 | — | same repo (text encoder) | **yes** |\n| `minimax_h3_video_vae_fp16` / `minimax_h3_audio_vae_fp32` | 5 207 808 496 / 605 254 808 | — | same repo (vae/) | not about censorship |\n| `ltx25_uncensored_v1.1-Q8_0.gguf` | 22 334 842 304 | — | [ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8](https://huggingface.co/ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8) (split/) | **yes** |\n| `gemma4_12b_ltx25_uncensored-Q4_K_M.gguf` | 7 509 634 752 | — | same repo (split/text_encoders/gguf/) | **yes** |\n| `ltx-2.5-video-vae-conv-bf16.safetensors` | 1 452 269 922 | — | [unsloth/LTX-2.5-GGUF](https://huggingface.co/unsloth/LTX-2.5-GGUF) (vae/) + audio VAE | not about censorship |"),
("## 11. Appendix: smoke checks", "## 13. Appendix: smoke checks"),
("## 10. Diagnostics", "## 12. Diagnostics"),
("## 9. Settings", "## 11. Settings"),
("## 8. Chat q36/q4", EN_VIDEO_SPEECH),
("- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —\n  q36 speed-ups (see `LOCAL.ru.md` and `docs/research/`).",
 "- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —\n  q36 speed-ups (see `LOCAL.ru.md` and `docs/research/`).\n- `STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR` — the video exe and weight directories;\n  `SD_FFMPEG_PATH` — FFmpeg for webm audio, mp3 and muxing."),
("- A slow repeat of the same prompt: turn on `--cond-cache` (a 0.3 MB cache per prompt).",
 "- A slow repeat of the same prompt: turn on `--cond-cache` (a 0.3 MB cache per prompt).\n- Video: \"WebM audio encoding requires FFmpeg\" — set `SD_FFMPEG_PATH`; slow weight loading — the TE on a HDD\n  or swapping (keep the TE on an SSD and use the Q4 TE for LTX on 32 GiB RAM); \"cannot load component\" for\n  the LTX VAE — a diffusion decoder was used instead of the **conv** variant."),
("strata-image ... --cond-cache DIR -o a.png              # the first run writes the cache, repeats read it\n```",
 "strata-image ... --cond-cache DIR -o a.png              # the first run writes the cache, repeats read it\nsd.cpp/build/bin/sd-cli.exe --version                    # the video exe: commit 571e42f\ncurl -s localhost:8080/health                            # video_generation/tts: true\ncurl -s -X POST localhost:8080/v1/audio/speech -H \"Content-Type: application/json\" \\\n  -d '{\"input\":\"Hello from Strata\"}' -o hello.wav\n```"),
]


RU_VIDEO_SPEECH = RU_VIDEO_SPEECH.replace("\\\\", "\\")


def patch(path, edits):
    s = io.open(path, encoding="utf-8").read()
    for anchor, new in edits:
        n = s.count(anchor)
        if n != 1:
            print(f"ANCHOR x{n}: {anchor[:60]!r} in {path}")
            sys.exit(2)
        s = s.replace(anchor, new)
    io.open(path, "w", encoding="utf-8", newline="\n").write(s)


if "## 8. Видео" not in io.open(RU, encoding="utf-8").read():
    patch(RU, RU_EDITS)
patch(EN, EN_EDITS)
print("GUIDES UPDATED")
