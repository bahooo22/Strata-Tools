"""Регистрирует слот PATCH раунда r42 в треке LOG-DISTILL-94 (носитель == срез из коммита `55950d4`).

Порядок: кладёт побайтовый срез в трек -> снимает число записей журнала -> пишет страховку `-pre` ->
`workflow.py record --name PATCH --author H` -> пересчитывает журнал по ФАКТИЧЕСКОму числу -> пишет
страховку `-post` и сверяет, что `-pre` является её точным префиксом -> проверяет, что запись журнала
держит тот же sha256, что файл на диске, -> `validate`.

`--check` ничего не пишет: печатает отпечатки, число записей и состояние слота.
Запуск: python -X utf8 plan94_r42_patch_slot.py [--apply]
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path("C:/Projects/Strata-3060Ti")
TRACK = ROOT / "tmp" / "docs-workflow-sandbox"
WF = ROOT / "engine" / "tools" / "workflow" / "workflow.py"
TASK = "LOG-DISTILL-94"
REL = "docs/workflow/tasks/%s/PATCH-r42-canonical.diff" % TASK
LEDGER = TRACK / "docs" / "workflow" / "events.jsonl"
CARRIER = ROOT / "tmp" / "r42w0" / "PATCH-r42-preflight-sections.diff"
PY = sys.executable


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fp(b):
    return "%d Б, sha12 %s, CR %d, LF %d" % (len(b), sha(b)[:12], b.count(b"\r"), b.count(b"\n"))


def records():
    raw = LEDGER.read_bytes()
    return [json.loads(x) for x in raw.split(b"\n") if x.strip()], raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    carrier = CARRIER.read_bytes()
    dst = TRACK / REL
    print("носитель H          : %s" % fp(carrier))
    same = dst.is_file() and dst.read_bytes() == carrier
    print("копия в треке       : %s | побайтово равна носителю: %s"
          % (fp(dst.read_bytes()) if dst.is_file() else "нет файла", same))
    rows, raw = records()
    print("журнал до           : %d записей | %s" % (len(rows), fp(raw)))
    state = json.loads((TRACK / "docs" / "workflow" / "state.json").read_bytes().decode("utf-8"))
    slot = state["tasks"][TASK]["artifacts"].get("PATCH")
    print("слот PATCH сейчас   : %s" % json.dumps(slot, ensure_ascii=False)[:220])
    if not args.apply:
        return 0
    if not same:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(carrier)
        print("копия положена      : %s | равна: %s"
              % (fp(dst.read_bytes()), dst.read_bytes() == carrier))
    pre = TRACK / "docs" / "workflow" / ("events-backup-H%d-pre.jsonl" % len(rows))
    shutil.copyfile(LEDGER, pre)
    r = subprocess.run([PY, "-X", "utf8", str(WF), "record", "--repo", str(TRACK), "--task-id", TASK,
                        "--name", "PATCH", "--path", REL, "--author", "H"],
                       capture_output=True)
    print("record rc=%d | %s" % (r.returncode, (r.stdout.decode("utf-8", "replace")
                                                + r.stderr.decode("utf-8", "replace")).strip()[:300]))
    rows2, raw2 = records()
    post = TRACK / "docs" / "workflow" / ("events-backup-H%d-post.jsonl" % len(rows2))
    shutil.copyfile(LEDGER, post)
    print("журнал после        : %d записей | %s" % (len(rows2), fp(raw2)))
    print("страховки           : %s (%s) / %s (%s)"
          % (pre.name, fp(pre.read_bytes()), post.name, fp(post.read_bytes())))
    print("префикс-инвариант   : %s | post == журнал: %s"
          % (raw2.startswith(pre.read_bytes()), raw2 == post.read_bytes()))
    last = [x for x in rows2 if isinstance(x, dict) and "PATCH" in json.dumps(x, ensure_ascii=False)]
    hit = last[-1] if last else {}
    rec_sha = json.dumps(hit, ensure_ascii=False)
    print("запись PATCH        : %s" % rec_sha[:300])
    print("запись==файл (sha256): %s" % (sha(carrier) in rec_sha))
    v = subprocess.run([PY, "-X", "utf8", str(WF), "validate", "--repo", str(TRACK)],
                       capture_output=True)
    print("validate rc=%d | %s" % (v.returncode, v.stdout.decode("utf-8", "replace").strip()[-260:]))
    st = json.loads((TRACK / "docs" / "workflow" / "state.json").read_bytes().decode("utf-8"))
    print("слот PATCH после    : %s" % json.dumps(st["tasks"][TASK]["artifacts"].get("PATCH"),
                                                  ensure_ascii=False)[:260])
    return v.returncode


if __name__ == "__main__":
    sys.exit(main())
