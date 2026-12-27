"""newton_post.py - склейка трёх шотов, формула, XTTS-озвучка и финальный mp4.

Запуск: python newton_post.py [--voice "текст"]
Вход: glm/2026-12-13_session/newton/video/shot*/out.webm
Выход: glm/2026-12-13_session/newton/final/newton.mp4 + кадры проверки.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

ENGINE = Path(r"C:/Projects/Strata-3060Ti/engine")
ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
FFPROBE = r"C:/ffmpeg/bin/ffprobe.exe"
XPY = r"C:/Strata/tts-xtts/Scripts/python.exe"
XSAY = ENGINE / "terminal" / "tools" / "audio" / "xtts_say.py"
DEFAULT_VOICE = ("Яблоко упало — и Ньютон замер. Земля притягивает каждое тело. "
                 "Так родился закон всемирного тяготения.")


def run(cmd: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env)
    if r.returncode:
        raise RuntimeError(" ".join(cmd) + "\n" + (r.stderr or r.stdout)[-600:])
    return r


def probe(path: Path) -> dict:
    r = run([FFPROBE, "-v", "error", "-show_entries",
             "stream=codec_type,duration:format=duration", "-of", "json", str(path)])
    return json.loads(r.stdout)


def duration_of(path: Path) -> float:
    p = probe(path)
    d = p.get("format", {}).get("duration")
    if d:
        return float(d)
    for s in p.get("streams", []):
        if s.get("duration"):
            return float(s["duration"])
    return 0.0


def has_audio(path: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def concat(clips: list[Path], out: Path, ambient: bool) -> None:
    cmd = [FFMPEG, "-y", "-v", "error"]
    for c in clips:
        cmd += ["-i", str(c)]
    parts = [f"[{i}:v]scale=640:352,setsar=1[v{i}]" for i in range(len(clips))]
    if ambient:
        chain = "".join(f"[v{i}][{i}:a]" for i in range(len(clips)))
        fc = ";".join(parts) + f";{chain}concat=n={len(clips)}:v=1:a=1[v][a]"
        maps = ["-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    else:
        chain = "".join(f"[v{i}]" for i in range(len(clips)))
        fc = ";".join(parts) + f";{chain}concat=n={len(clips)}:v=1:a=0[v]"
        maps = ["-map", "[v]"]
    cmd += ["-filter_complex", fc, *maps, "-c:v", "libx264", "-crf", "16", "-preset", "medium",
            "-pix_fmt", "yuv420p", str(out)]
    run(cmd)


def voice(text: str, out: Path) -> float:
    out.parent.mkdir(parents=True, exist_ok=True)
    tf = out.with_suffix(".txt")
    tf.write_text(text, encoding="utf-8")
    env = dict(os.environ, COQUI_TOS_AGREED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    run([XPY, str(XSAY), "--text-file", str(tf), "--out", str(out),
         "--language", "ru", "--speaker", "Daisy Studious"], env=env)
    return duration_of(out)


def finalize(concat_mp4: Path, voice_wav: Path, out: Path, start_formula: float) -> None:
    formula = ROOT / "final" / "formula.txt"
    formula.parent.mkdir(parents=True, exist_ok=True)
    formula.write_text("F = G · m1 · m2 / r²", encoding="utf-8")
    tpath = formula.as_posix().replace(":", "\\:")
    draw = (f"drawtext=textfile='{tpath}':"
            f"fontfile='C\\:/Windows/Fonts/arial.ttf':fontsize=46:fontcolor=white:"
            f"borderw=2:bordercolor=black@0.85:x=(w-text_w)/2:y=h*0.79:"
            f"alpha='min(1\\,max(0\\,(t-{start_formula:.2f})/0.6))':"
            f"enable='gte(t\\,{start_formula:.2f})'")
    audio_in = has_audio(concat_mp4)
    cmd = [FFMPEG, "-y", "-v", "error", "-i", str(concat_mp4), "-i", str(voice_wav)]
    if audio_in:
        fc = f"[0:v]{draw}[v];[0:a]volume=0.25[bg];[bg][1:a]amix=inputs=2:duration=first:dropout_transition=2[a]"
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        fc = f"[0:v]{draw}[v]"
        maps = ["-map", "[v]", "-map", "1:a"]
    cmd += ["-filter_complex", fc, *maps, "-c:v", "libx264", "-crf", "16", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out)]
    run(cmd)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    a = ap.parse_args()
    clips = sorted((ROOT / "video").glob("shot*/out.webm"))
    if len(clips) != 3:
        print(f"нужно 3 клипа, найдено {len(clips)}: {[c.name for c in clips]}")
        return 1
    amb = all(has_audio(c) for c in clips)
    raw = ROOT / "final" / "concat.mp4"
    raw.parent.mkdir(parents=True, exist_ok=True)
    concat(clips, raw, amb)
    vdur = duration_of(raw)
    voice_wav = ROOT / "audio" / "voice.wav"
    vlen = voice(a.voice, voice_wav)
    print(f"видео {vdur:.2f} с, голос {vlen:.2f} с, ambient={amb}", flush=True)
    start = max(0.0, vdur - 2.2)
    final = ROOT / "final" / "newton.mp4"
    if vlen > vdur + 0.15:
        atempo = min(1.3, vlen / max(vdur, 0.1)) * 0.999
        fixed = ROOT / "audio" / "voice_fit.wav"
        run([FFMPEG, "-y", "-v", "error", "-i", str(voice_wav), "-filter:a", f"atempo={atempo:.3f}", str(fixed)])
        voice_wav = fixed
        print(f"голос подогнан atempo={atempo:.3f}", flush=True)
    finalize(raw, voice_wav, final, start)
    fdur = duration_of(final)
    print(f"итог: {final} {fdur:.2f} с", flush=True)
    frames = ROOT / "final" / "check"
    frames.mkdir(exist_ok=True)
    for t in (0.4, vdur / 2, max(0.0, vdur - 0.5)):
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(final),
             "-frames:v", "1", str(frames / f"t{t:.2f}.png")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
