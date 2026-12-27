"""FORK-GUIDE.en.md: the video + speech sections (anchors checked exactly once)."""
import io
import sys

EN = r"C:/Projects/Strata-3060Ti/engine/docs/FORK-GUIDE.en.md"

VIDEO_SPEECH = """## 8. Video: MiniMax-H3 and LTX-2.5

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

EDITS = [
("""- Image profiles (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) and the server
  bridge `terminal/serve/images.py`.""",
"""- Image profiles (`quality`, `viggle4`/`viggle4_q8`, `chatr_bf16`, opt-in `viggle4_q5`) and the server
  bridge `terminal/serve/images.py`.
- A video runner: a separate `sd-cli.exe` from upstream stable-diffusion.cpp (the `sd.cpp/` tree is not in
  git; build with `glm/scripts/sdcpp-video-build.bat`). MiniMax-H3 — video plus stereo sound in 4 steps;
  LTX-2.5 — opt-in maximum quality. Bridge `terminal/serve/videos.py`, `POST /v1/videos`, a Video tab.
- Speech: Kokoro-82M on the CPU (`terminal/serve/tts.py`) — `POST /v1/audio/speech` (wav/mp3) and muxing
  the speech onto a clip with `POST /v1/videos/mux` through FFmpeg."""),
("""- Python 3.10+ — `START-HERE.bat` installs 3.12 into the user profile when missing.""",
"""- Python 3.12 — the recommended, tested version (3.12.9 from python.org). Python 3.15 does not work for
  speech: torch/kokoro have no wheels. `START-HERE.bat` installs 3.12 into the user profile when missing."""),
("""  Disk: ~17 GB for the Q8+ image models and ~50 GB for the chat models.""",
"""  Disk: ~17 GB for the Q8+ image models, ~50 GB for the chat models, ~24 GB for MiniMax-H3 and ~38 GB
  for LTX-2.5.
- FFmpeg (`C:/ffmpeg/bin/ffmpeg.exe`) for sound in webm, mp3 speech and muxing."""),
("""5. Image generation: `--images auto|on|off` (auto enables when the exe and the files are there) and the
   `--images-profile quality|viggle4|viggle4_q8|chatr_bf16` profile.""",
"""5. Image generation: `--images auto|on|off` (auto enables when the exe and the files are there) and the
   `--images-profile quality|viggle4|viggle4_q8|chatr_bf16` profile.
6. Video and speech: `--video auto|on|off` and `--tts auto|on|off` (auto when sd-cli/weights and the
   kokoro packages are there); the Video tab in the web UI."""),
("""6. Open `http://127.0.0.1:8080` (web UI) — the API is OpenAI-compatible: `http://127.0.0.1:8080/v1`.""",
"""7. Open `http://127.0.0.1:8080` (web UI) — the API is OpenAI-compatible: `http://127.0.0.1:8080/v1`."""),
("""  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer
```""",
"""  packs/qwen4-abiray-iq4/tokenizer, packs/qwen36-iq4xs/tokenizer

C:/Strata/video/minimax/  Sakura-MiniMax-H3-TextEncoder-Uncensored-Q4_K_M-14.05GiB.gguf   # TE (15.1 GB)
D:/Strata/video/minimax/  minimax_h3_fl2va_pruned-Q4_K_M.gguf (11.4 GB) + vae/*.safetensors
C:/Strata/video/ltx/      ltx25_uncensored_v1.1-Q8_0.gguf (22.3 GB) + conv/audio VAE
D:/Strata/video/ltx/      gemma4_12b_ltx25_uncensored-Q4_K_M.gguf (7.5 GB)   # the LTX TE
```

Video paths live in `fork_setup.py` (`VIDEO_EXE`, `VIDEO_DIR`, `VIDEO_TE_DIR`) and can be overridden with
`STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR`."""),
("""- VAE: **Wan-layout** safetensors (`qwen_image_2.1_vae_bf16`, the Unsloth copy). The Comfy-Org file with
  diffusers names does not fit.""",
"""- VAE: **Wan-layout** safetensors (`qwen_image_2.1_vae_bf16`, the Unsloth copy). The Comfy-Org file with
  diffusers names does not fit.
- Video: MiniMax-H3 — GGUF Q4_K_M (4 steps, the uncensored MobiusDevelopment card) plus an audio VAE;
  LTX-2.5 — GGUF Q8_0 (Q4_K_M as the economy option), gemma4 Q4/Q8 TE, and the video VAE must be the
  **conv** variant (sd.cpp rejects the diffusion decoder; the conv one is in `unsloth/LTX-2.5-GGUF`)."""),
("""| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 GB | — | HF, the KAT-Coder provider (i1) | not stated |""",
"""| `KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf` | ~18 GB | — | HF, the KAT-Coder provider (i1) | not stated |
| `minimax_h3_fl2va_pruned-Q4_K_M.gguf` | 11 420 663 904 | — | [MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M](https://huggingface.co/MobiusDevelopment/MiniMax-H3-Uncensored-Q4_K_M) | **yes** |
| `Sakura-MiniMax-H3-TextEncoder-…-14.05GiB.gguf` | 15 084 123 104 | — | same repo (text encoder) | **yes** |
| `minimax_h3_video_vae_fp16` / `minimax_h3_audio_vae_fp32` | 5 207 808 496 / 605 254 808 | — | same repo (vae/) | not about censorship |
| `ltx25_uncensored_v1.1-Q8_0.gguf` | 22 334 842 304 | — | [ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8](https://huggingface.co/ChrisColeTech/LTX-2.5-uncensored-v1.1-FP8) (split/) | **yes** |
| `gemma4_12b_ltx25_uncensored-Q4_K_M.gguf` | 7 509 634 752 | — | same repo (split/text_encoders/gguf/) | **yes** |
| `ltx-2.5-video-vae-conv-bf16.safetensors` | 1 452 269 922 | — | [unsloth/LTX-2.5-GGUF](https://huggingface.co/unsloth/LTX-2.5-GGUF) (vae/) + audio VAE | not about censorship |"""),
("## 11. Appendix: smoke checks", "## 13. Appendix: smoke checks"),
("## 10. Diagnostics", "## 12. Diagnostics"),
("## 9. Settings", "## 11. Settings"),
("## 8. Chat q36/q4", VIDEO_SPEECH),
("""- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —
  q36 speed-ups (see `LOCAL.en.md` and `docs/research/`).""",
"""- `STRATA_Q36_SUPER_CHUNK`, `STRATA_Q36_NO_MMQ`, `--fa`, `--kv-type`, `--att-mb`, `--vram-reserve-mib` —
  q36 speed-ups (see `LOCAL.en.md` and `docs/research/`).
- `STRATA_VIDEO_EXE`, `STRATA_VIDEO_DIR`, `STRATA_VIDEO_TE_DIR` — the video exe and weight directories;
  `SD_FFMPEG_PATH` — FFmpeg for webm audio, mp3 and muxing."""),
("""- A repeated prompt is slow: enable `--cond-cache` (0.3 MB per prompt).""",
"""- A repeated prompt is slow: enable `--cond-cache` (0.3 MB per prompt).
- Video: "WebM audio encoding requires FFmpeg" — set `SD_FFMPEG_PATH`; slow weight loading — the TE on a HDD
  or swapping (keep the TE on an SSD and use the Q4 TE for LTX on 32 GiB RAM); "cannot load component" for
  the LTX VAE — a diffusion decoder was used instead of the **conv** variant."""),
("""strata-image ... --cond-cache DIR -o a.png              # the first run writes the cache, a repeat reads it
```""",
"""strata-image ... --cond-cache DIR -o a.png              # the first run writes the cache, a repeat reads it
sd.cpp/build/bin/sd-cli.exe --version                    # the video exe: commit 571e42f
curl -s localhost:8080/health                            # video_generation/tts: true
curl -s -X POST localhost:8080/v1/audio/speech -H "Content-Type: application/json" \\
  -d '{"input":"Hello from Strata"}' -o hello.wav
```"""),
]


def main():
    s = io.open(EN, encoding="utf-8").read()
    for anchor, new in EDITS:
        n = s.count(anchor)
        if n != 1:
            print(f"ANCHOR x{n}: {anchor[:60]!r}")
            return 2
        s = s.replace(anchor, new)
    io.open(EN, "w", encoding="utf-8", newline="\n").write(s)
    print("EN GUIDE UPDATED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
