"""Контроль для тембровой меры: тот же голос на том же тексте, но второй независимый прогон.

Метка файла в voice_lab зависит только от пары голосов, поэтому каждый вход идёт в свой
каталог: /tmp/vm4/same-text-repeat и /tmp/vm4/other-text-repeat. Оригинальные прогоны
остаются в /tmp/vm3 и не перезаписываются.
"""
import os
import sys

sys.path.insert(0, "/app/skills/aidemy/scripts")
import voice_lab  # noqa: E402

VOICES = [
    ("piper", "ru_RU-denis-medium"),
    ("piper", "ru_RU-irina-medium"),
    ("silero", "aidar"),
    ("silero", "baya"),
]
TEXTS = ["same-text", "other-text"]

for text in TEXTS:
    out = "/tmp/vm4/%s-repeat" % text
    os.makedirs(out, exist_ok=True)
    for engine, voice in VOICES:
        spec = "%s:%s" % (engine, voice)
        argv = ["--pairs", "%s+%s" % (spec, spec),
                "--script", "/tmp/vm2/%s.txt" % text, "--out", out]
        print("###", text, spec, flush=True)
        try:
            voice_lab.main(argv)
        except SystemExit as refusal:
            print("  skip:", refusal, flush=True)

print("=== снято ===")
import hashlib  # noqa: E402
for text in TEXTS:
    d = "/tmp/vm4/%s-repeat" % text
    for f in sorted(os.listdir(d)):
        if f.endswith(".mp3"):
            b = open(os.path.join(d, f), "rb").read()
            print(" ", text, f, len(b), hashlib.md5(b).hexdigest()[:12], flush=True)
