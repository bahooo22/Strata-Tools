"""Снимок журнала трека LOG-DISTILL-94 + страховка перед записью ноты."""
import hashlib
import pathlib
import shutil
import sys

D = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow")
EV = D / "events.jsonl"


def agg(data: bytes) -> tuple:
    # Границы записей — только по LF (CR даёт терминатор "}\r\n", а не ноту).
    lines = data.split(b"\n")
    records = len(lines) - (1 if lines and lines[-1] == b"" else 0)
    return records, len(data), data.count(b"\r"), hashlib.sha256(data).hexdigest()[:12]


def main() -> int:
    stage = sys.argv[1] if len(sys.argv) > 1 else "pre"
    tag = sys.argv[2] if len(sys.argv) > 2 else "478"
    raw = EV.read_bytes()
    print("журнал: записей %d | байт %d | CR %d | sha256 %s" % agg(raw))
    bak = D / ("events-backup-A%s-%s.jsonl" % (tag, stage))
    if bak.exists():
        old = bak.read_bytes()
        print("страховка уже есть: %s | байт %d | равна журналу: %s" % (bak.name, len(old), old == raw))
        print("префикс журнала: %s" % (raw[: len(old)] == old))
        return 0
    shutil.copyfile(EV, bak)
    new = bak.read_bytes()
    print("страховка: записей %d | байт %d | CR %d | sha256 %s" % agg(new))
    print("точное совпадение с журналом: %s" % (new == raw))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
