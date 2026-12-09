"""Сводка репетиции compile-ног: cold-меры, доказательства архитектур, гейт маркеров.

    python kit381_report.py [корень_прогона]

Читает только носители прогона (build-measure*.json, elf-proof*.json, markers-*.json) и печатает
таблицу. Пустой или отсутствующий носитель печатается как «НЕТ», а не как ноль: молчание меры
читается как «проверка не состоялась».
"""
from __future__ import annotations

import json
import os
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else r"C:\tmp\kit378"
ENGINES = ("strata", "llama")


def load(path: str):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    for eng in ENGINES:
        out = os.path.join(ROOT, "kit-" + eng)
        m = load(os.path.join(out, "build-measure.partial.json")) or load(os.path.join(out, "build-measure.json"))
        print("== %s: %s" % (eng, "build-measure" if m else "НЕТ build-measure"))
        if m:
            print("   archs=%s portable=%s started=%s result=%s" % (
                ",".join(m.get("archs") or []), m.get("portable"), m.get("started"), m.get("result")))
            for e, d in (m.get("engines") or {}).items():
                if not isinstance(d, dict):
                    continue
                print("   %-7s cfg %7.1f s rc=%s | build %8.1f s rc=%s | %s | компиляций=%s линковок=%s" % (
                    e, d.get("configure_s", -1), d.get("configure_rc"), d.get("build_s", -1),
                    d.get("build_rc"), d.get("build_kind", "?"), d.get("build_compiles"), d.get("build_links")))
                for k in ("commit", "dirty_paths", "build_dir"):
                    if k in d:
                        print("           %s = %s" % (k, d[k]))
            for e, d in (m.get("arch_probe") or {}).items():
                print("   probe %-7s %s" % (e, json.dumps(d, ensure_ascii=False)[:200]))
        elf = load(os.path.join(out, "elf-proof.partial.json")) or load(os.path.join(out, "elf-proof.json"))
        if elf is None:
            print("   elf-proof: НЕТ")
        else:
            items = elf if isinstance(elf, list) else (elf.get("binaries") or elf.get("proof") or [])
            print("   elf-proof: записей %d" % len(items))
            for it in items[:6]:
                if isinstance(it, dict):
                    print("      %-42s archs=%s" % (os.path.basename(str(it.get("path") or it.get("binary") or "?")),
                                                    it.get("archs") or it.get("cubin_archs")))
        mk = load(os.path.join(out, ("markers-strata.json" if eng == "strata" else "markers-llama.json")))
        if mk is None:
            print("   markers: НЕТ")
        else:
            keys = list(mk)
            print("   markers: ключи %s" % keys[:8])
            print(json.dumps(mk, ensure_ascii=False)[:900])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
