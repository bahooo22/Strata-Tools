#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Архивация 23 перенесённых нарезок §2.6: копия в glm, затем удаление из docs.

Перед удалением каждый файл проверяется дважды: он обязан нести штамп переноса и его тело
обязано восстанавливаться до sha1, записанного при переносе (значит файл не правили после).
Архив пишется в glm/2026-11-11_session/legacy-23/ вместе с журналом relabels-archive.json.
Копия проверяется побайтово до удаления; при любом расхождении удаление не выполняется.

Запуск: python -X utf8 archive_relabels_2026-11-11.py [--apply]
Без --apply только проверка и список. Код 0 успех, 1 расхождения, 2 журнал пуст.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/legacy-23")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ia  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    root = ia.Root()
    adopted = ia.load_json(root.adopted, {})
    relabels = adopted.get("relabels") or {}
    if not relabels:
        print("ПРОВАЛ МЕРЫ: adopted['relabels'] пуст — архивация не состоялась")
        return 2
    rows, bad = [], []
    for src, rec in sorted(relabels.items()):
        dst = pathlib.Path(rec.get("to") or "")
        sha = rec.get("sha1") or ""
        data = dst.read_bytes() if dst.is_file() else None
        body = ia.unstamp_relabel(data, sha) if data is not None else None
        if data is None or body is None:
            bad.append((str(dst), "нет файла" if data is None else "тело не сходится с sha1"))
            continue
        rows.append({"src": src, "to": str(dst), "sha1": sha, "bytes": len(data),
                     "archive": dst.name})
    print("к архивации: %d; расхождений: %d" % (len(rows), len(bad)))
    for path, why in bad:
        print("  НЕ АРХИВИРУЕТСЯ (%s): %s" % (why, path))
    if bad:
        return 1
    if not a.apply:
        for r in rows:
            print("  %8d Б  %s -> %s" % (r["bytes"], r["to"].split("\\docs\\")[-1], r["archive"]))
        print("проверка пройдена; для записи архива и удаления добавьте --apply")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for r in rows:
        data = pathlib.Path(r["to"]).read_bytes()
        (OUT / r["archive"]).write_bytes(data)
        if (OUT / r["archive"]).read_bytes() != data:
            print("ПРОВАЛ: копия не совпала побайтово: %s" % r["archive"])
            return 1
    journal = [{"src": r["src"], "to": r["to"], "sha1": r["sha1"],
                "archive": str(OUT / r["archive"]), "bytes": r["bytes"]} for r in rows]
    (OUT.parent / "relabels-archive.json").write_text(
        json.dumps(journal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    for r in rows:
        pathlib.Path(r["to"]).unlink()
    adopted.pop("relabels", None)
    ia.save_json(root.adopted, adopted)
    print("архивировано и удалено из docs: %d; журнал переносов очищен" % len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
