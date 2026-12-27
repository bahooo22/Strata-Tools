"""newton_final.py - финальный ролик: Q8-шот 1 + Q8-кадр 2 с движением камеры, формула, XTTS-голос.

Почему так: повторные LTX-шоты Q8+Q8 упираются в RAM стенда (TE 15.3 + DiT 22.3 > 32 ГиБ),
поэтому вторая сцена собрана из Q8-кадра с Ken Burns; первый шот - настоящий LTX Q8 i2v.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-13_session/newton")
FFMPEG = r"C:/ffmpeg/bin/ffmpeg.exe"
XPY = r"C:/Strata/tts-xtts/Scripts/python.exe"
XSAY = Path(r"C:/Projects/Strata-3060Ti/engine/terminal/tools/audio/xtts_say.py")
VOICE = ("Яблоко упало — и Ньютон замер. Земля притягивает каждое тело. "
         "Так родился закон всемирного тяготения.")


def run(cmd: list[str], env: dict | None = None) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env)
    if r.returncode:
        raise RuntimeError(" ".join(cmd) + "\n" + (r.stderr or r.stdout)[-800:])


def voice() -> Path:
    out = ROOT / "audio" / "voice.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    tf = ROOT / "audio" / "voice.txt"
    tf.write_text(VOICE, encoding="utf-8")
    env = dict(os.environ, COQUI_TOS_AGREED="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    run([XPY, str(XSAY), "--text-file", str(tf), "--out", str(out),
         "--language", "ru", "--speaker", "Daisy Studious"], env=env)
    return out


def main() -> int:
    a = ROOT / "video" / "shot1_apple_falls" / "out.avi"
    b = ROOT / "video" / "shot1_apple_falls_last.png"
    for p in (a, b):
        if not p.is_file():
            print(f"нет файла: {p}")
            return 1
    v = voice()
    formula = ROOT / "final" / "formula.txt"
    formula.parent.mkdir(parents=True, exist_ok=True)
    formula.write_text("F = G · m1 · m2 / r²", encoding="utf-8")
    tpath = formula.as_posix().replace(":", "\\:")
    draw = (f"drawtext=textfile='{tpath}':fontfile='C\\:/Windows/Fonts/arial.ttf':"
            f"fontsize=46:fontcolor=white:borderw=2:bordercolor=black@0.85:"
            f"x=(w-text_w)/2:y=h*0.79:"
            f"alpha='min(1\\,max(0\\,(t-1.6)/0.6))':enable='gte(t\\,1.6)'")
    filt = (
        "[0:v]setpts=PTS*1.57,scale=640:352,setsar=1,fps=24,trim=duration=3.2,setpts=PTS-STARTPTS[vA];"
        "[1:v]scale=640:352,zoompan=z='min(1.12,1+0.12*on/75)':"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=75:s=640x352:fps=24,"
        f"trim=duration=3.125,setpts=PTS-STARTPTS,{draw}[vB];"
        "[vA][vB]xfade=transition=fade:duration=0.5:offset=2.7[v];"
        "[0:a]aloop=loop=-1:size=2147483647,atrim=0:5.9,volume=0.12[amb];"
        "[amb][2:a]amix=inputs=2:duration=longest:dropout_transition=2[a]"
    )
    final = ROOT / "final" / "newton.mp4"
    run([FFMPEG, "-y", "-v", "error", "-i", str(a), "-loop", "1", "-i", str(b), "-i", str(v),
         "-filter_complex", filt, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16",
         "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", str(final)])
    print(f"готово: {final}", flush=True)
    check = ROOT / "final" / "check"
    check.mkdir(exist_ok=True)
    for t in (0.6, 2.9, 4.6, 5.5):
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{t}", "-i", str(final), "-frames:v", "1",
             str(check / f"t{t:.1f}.png")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
