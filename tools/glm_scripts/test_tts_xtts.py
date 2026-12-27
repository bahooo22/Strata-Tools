"""Integration check: serve.tts.TTS speaks Russian through the XTTS subprocess (voice ru_xtts)."""
import sys

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/terminal")
from serve.tts import TTS, parse_speech_request  # noqa: E402

cfg = {"engine": "kokoro", "model_name": "Kokoro-82M",
       "xtts": {"python": r"C:/Strata/tts-xtts/Scripts/python.exe",
                "script": r"C:/Projects/Strata-3060Ti/engine/terminal/tools/audio/xtts_say.py",
                "language": "ru", "speaker": "Daisy Studious", "timeout_s": 900}}
t = TTS(cfg)
job = parse_speech_request({"input": "Привет! Это Страта. Русская озвучка работает.", "voice": "ru_xtts"})
data = t.synth(job)
out = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-12_session/video/xtts-via-serve.wav"
open(out, "wb").write(data)
print("XTTS via serve.tts:", len(data), "B ->", out)
