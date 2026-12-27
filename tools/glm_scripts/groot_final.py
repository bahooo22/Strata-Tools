"""groot_final.py - два ролика по 10 с: три клипа + XTTS-голос + мягкая фоновая музыка."""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/groot")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
FFPROBE = r"C:/ffmpeg/bin/ffprobe.exe"
XPY = r"C:/Strata/tts-xtts/Scripts/python.exe"
XSAY = Path(r"C:/Projects/Strata-3060Ti/engine/terminal/tools/audio/xtts_say.py")
SPEAKER_WAV = ROOT / "refs" / "groot_voice8.wav"
SR = 24000

FILMS = {
    "morning": {
        "clips": ["m1_smile_wave", "m2_closeup_speaks", "m3_cassette_hug"],
        "voice": "Доброе утро, Анечка!",
        "out": "groot_morning.mp4",
    },
    "xmas": {
        "clips": ["x1_santa_wave", "x2_closeup_speaks", "x3_tree_hug"],
        "voice": "Весёлого Рождества и счастливого Нового года! Мама и папа тебя очень сильно любят!",
        "out": "groot_xmas.mp4",
    },
}


def run(cmd: list[str], env: dict | None = None) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env)
    if r.returncode:
        raise RuntimeError(" ".join(cmd) + "\n" + (r.stderr or r.stdout)[-900:])


def duration(path: Path) -> float:
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def voice(text: str, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    tf = out.with_suffix(".txt")
    tf.write_text(text, encoding="utf-8")
    env = dict(os.environ, COQUI_TOS_AGREED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    run([XPY, str(XSAY), "--text-file", str(tf), "--out", str(out),
         "--language", "ru", "--speaker-wav", str(SPEAKER_WAV)], env=env)


def music(kind: str, out: Path, seconds: float = 10.4) -> None:
    n = int(SR * seconds)
    t = np.arange(n) / SR
    sig = np.zeros(n, dtype=np.float64)
    if kind == "morning":
        chords = [
            [261.63, 329.63, 392.00, 493.88],
            [220.00, 261.63, 329.63, 392.00],
            [174.61, 220.00, 261.63, 329.63],
            [196.00, 246.94, 293.66, 349.23],
        ]
        step = seconds / len(chords)
        for idx, chord in enumerate(chords):
            start = int(idx * step * SR)
            for j, f in enumerate(chord):
                tone = 0.16 * np.sin(2 * math.pi * f * t[start:] + j)
                env = np.exp(-np.linspace(0, 5, len(tone)))
                sig[start:start + len(tone)] += tone * env
    else:
        bells = [(659.25, 0.0, 0.4), (659.25, 0.45, 0.4), (659.25, 0.9, 0.4),
                 (659.25, 1.4, 0.4), (659.25, 1.85, 0.4), (659.25, 2.3, 0.4),
                 (783.99, 2.8, 0.8), (523.25, 3.7, 0.8), (587.33, 4.6, 0.8), (659.25, 5.5, 1.4),
                 (698.46, 7.0, 0.4), (698.46, 7.45, 0.4), (698.46, 7.9, 0.4), (698.46, 8.35, 0.4),
                 (698.46, 8.8, 0.4), (659.25, 9.25, 0.4), (659.25, 9.7, 0.4)]
        for f, start, length in bells:
            i0 = int(start * SR)
            i1 = min(n, i0 + int(length * SR))
            if i1 <= i0:
                continue
            tt = t[i0:i1] - t[i0]
            tone = np.sin(2 * math.pi * f * tt) + 0.5 * np.sin(4 * math.pi * f * tt) + \
                0.22 * np.sin(6 * math.pi * f * tt)
            env = np.exp(-4.0 * tt / max(length, 0.1))
            sig[i0:i1] += 0.14 * tone * env
    fade = np.ones(n)
    k = int(0.5 * SR)
    fade[:k] = np.linspace(0, 1, k)
    fade[-k:] = np.linspace(1, 0, k)
    sig *= fade
    sf.write(str(out), np.clip(sig, -1, 1).astype(np.float32), SR, subtype="PCM_16")


def film(name: str, spec: dict) -> Path:
    clips = [ROOT / "video" / c / "out.avi" for c in spec["clips"]]
    for p in clips:
        if not p.is_file():
            raise FileNotFoundError(p)
    vdir = ROOT / "audio"
    vdir.mkdir(parents=True, exist_ok=True)
    voice_wav = vdir / f"{name}_voice_raw.wav"
    voice(spec["voice"], voice_wav)
    vd = duration(voice_wav)
    tempo = max(1.0, min(1.35, vd / 9.7))
    voice_fit = vdir / f"{name}_voice.wav"
    run([FFMPEG, "-y", "-v", "error", "-i", str(voice_wav), "-filter:a", f"atempo={tempo:.3f}", str(voice_fit)])
    mus = vdir / f"{name}_music.wav"
    music("morning" if name == "morning" else "xmas", mus)
    lf = 2.0417 * (10.6 / (3 * 2.0417))
    seg = f"setpts=PTS*{lf / 2.0417:.5f},scale=640:352,setsar=1,fps=24,trim=duration={lf:.4f},setpts=PTS-STARTPTS"
    o1 = lf - 0.3
    o2 = 2 * lf - 0.6
    fc = (f"[0:v]{seg}[v0];[1:v]{seg}[v1];[2:v]{seg}[v2];"
          f"[v0][v1]xfade=transition=fade:duration=0.3:offset={o1:.4f}[x1];"
          f"[x1][v2]xfade=transition=fade:duration=0.3:offset={o2:.4f},trim=duration=10.0,setpts=PTS-STARTPTS[v];"
          f"[0:a]aloop=loop=-1:size=2147483647,atrim=0:10.0,volume=0.06[amb];"
          f"[4:a]volume=0.18[mus];"
          f"[amb][mus][3:a]amix=inputs=3:duration=first:dropout_transition=2[a]")
    out = ROOT / "final" / spec["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    run([FFMPEG, "-y", "-v", "error", "-i", str(clips[0]), "-i", str(clips[1]), "-i", str(clips[2]),
         "-i", str(voice_fit), "-i", str(mus),
         "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-t", "10.0", str(out)])
    print(f"готово: {out} (голос {vd:.2f} с, tempo {tempo:.3f})", flush=True)
    chk = ROOT / "final" / f"check_{name}"
    chk.mkdir(exist_ok=True)
    for tt in (0.6, 3.5, 6.4, 9.4):
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{tt}", "-i", str(out), "-frames:v", "1",
             str(chk / f"t{tt:.1f}.png")])
    return out


def main() -> int:
    for name, spec in FILMS.items():
        film(name, spec)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
