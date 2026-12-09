"""Пофайловый снимок семьи tmp/log2md* для гейта удаления #93.

Различает площади обхода: файлы, каталоги, файлы+каталоги (узлы), и печатает
итог по каждой подсемье. Read-only.

Запуск:
    python n144_log2md_family.py [--root C:/Projects/Strata-3060Ti/tmp] [--selftest]
"""

import argparse
import json
import pathlib
import re

CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def measure(root):
    root = pathlib.Path(root)
    families = {}
    tops = sorted(p for p in root.glob("log2md*") if p.is_dir())
    for top in tops:
        files = dirs = 0
        total = 0
        for p in top.rglob("*"):
            if p.is_dir():
                dirs += 1
            else:
                files += 1
                try:
                    total += p.stat().st_size
                except OSError:
                    total += -1
        families[top.name] = {"files": files, "dirs": dirs, "nodes": files + dirs, "bytes": total}
    agg = {k: sum(f[k] for f in families.values()) for k in ("files", "dirs", "nodes", "bytes")}
    return {"root": str(root), "families": families, "family_total": agg,
            "tops": len(tops), "nodes_incl_tops": agg["nodes"] + len(tops),
            "gib": round(agg["bytes"] / 1024 ** 3, 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/Projects/Strata-3060Ti/tmp")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        tmp = pathlib.Path("__n144_selftest")
        (tmp / "log2md-a" / "sub").mkdir(parents=True, exist_ok=True)
        (tmp / "log2md-a" / "f1.bin").write_bytes(b"x" * 7)
        (tmp / "log2md-a" / "sub" / "f2.bin").write_bytes(b"y" * 5)
        (tmp / "log2md-b").mkdir()
        (tmp / "log2md-b" / "f3.bin").write_bytes(b"z")
        got = measure(tmp)
        ok = (got["family_total"] == {"files": 3, "dirs": 1, "nodes": 4, "bytes": 13}
              and got["families"]["log2md-a"]["nodes"] == 3
              and got["tops"] == 2 and got["nodes_incl_tops"] == 6)
        for p in sorted(tmp.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        tmp.rmdir()
        print("selftest", "OK" if ok else "FAIL", got["family_total"], "tops", got["tops"])
        return 0 if ok else 1
    res = measure(pathlib.Path(args.root))
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if not CJK.search(json.dumps(res, ensure_ascii=False)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
