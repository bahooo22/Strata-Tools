"""Съём N, часть 3: контроли потерь против СВЕЖЕГО скана и проверка блоба реестра."""
import io
import os
import subprocess
import sys

DOCS = "C:/Projects/Strata-3060Ti/docs"
sys.path.insert(0, DOCS)
os.chdir(DOCS)
import distill_jsonl as dj  # noqa: E402


class A1:
    logs = dj.DEFAULT_LOGS


got_cats = dj.inventory(A1.logs)
with_jsonl = [c for c in got_cats if c["jsonlFiles"]]
got = {"catalogs": len(got_cats), "with_jsonl": len(with_jsonl),
       "without_jsonl": len(got_cats) - len(with_jsonl),
       "files": sum(c["jsonlFiles"] for c in got_cats),
       "bytes": sum(c["jsonlBytes"] for c in got_cats)}
print("снято тем же сканом: файлов %d | байт %d" % (got["files"], got["bytes"]))

data, counts = dj.ledger_control()
real = (data, counts)


def probe(label, key, value):
    c = dict(real[1])
    c[key] = str(value)

    def fake(path=None):
        return real[0], c
    orig = dj.ledger_control
    dj.ledger_control = fake
    out = io.StringIO()
    old, sys.stdout = sys.stdout, out
    try:
        rc = dj.cmd_preflight(A1())
    finally:
        sys.stdout = old
        dj.ledger_control = orig
    print("\n### %s -> rc=%d" % (label, rc))
    for l in out.getvalue().splitlines():
        if "РАСХОЖДЕНИЕ" in l or "СБОЙ" in l or l.startswith("files") or l.startswith("bytes"):
            print("   " + l[:170])
    return rc


probe("jsonlFiles = снято + 1 (потеря одного носителя)", "jsonlFiles", got["files"] + 1)
probe("jsonlBytes = снято + 1", "jsonlBytes", got["bytes"] + 1)
probe("jsonlBytes = снято + 1 000 000", "jsonlBytes", got["bytes"] + 1000000)
probe("jsonlFiles = снято (совпадение, контрольная проба)", "jsonlFiles", got["files"])
sys.exit(0)
