# -*- coding: utf-8 -*-
"""Манифест удаления Qoder logs по свежему снимку: четыре корзины с байтами и причинами.

Читает базу канона (per-object inventory 30.11) и пересъёмку (rows с классами файлов),
сопоставляет по objectId, относит каждый объект к одной корзине и пишет JSON + Markdown.
Ничего не удаляет: список — вход в отдельное подтверждение пользователя.

Запуск: python build_delete_manifest_2026-12-02.py [--basis B] [--reshoot R] [--out-dir D]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib

BASIS = r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs-all-2026-11-30.files.json"
RESHOOT = (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
           r"2026-12-02_session/qoder-logs-reshoot/reshoot-2026-12-02.files.json")
OUT = (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
       r"2026-12-02_session/qoder-logs-reshoot")

# Живые сеансы 02.12: их объекты растут прямо во время съёмки, удалять нельзя.
LIVE_HINTS = ("9ba7a8a6", "443fddf1", "b8bd12b8")


def load(p: str):
    return json.load(open(pathlib.Path(p), encoding="utf-8"))


def classify(basis_row, shot_row):
    """Одна корзина на объект: reason, ok_to_delete."""
    drive = (basis_row.get("drive") or "").upper()
    if drive not in ("C:", "G:"):
        return "OUT_OF_SCOPE_DRIVE", False
    if shot_row is None:
        return "NOT_RESHOT_ROOT_GONE", False
    cl = shot_row.get("classes") or {}
    live = any(h in json.dumps(shot_row, ensure_ascii=False) for h in LIVE_HINTS)
    if cl.get("grown") or cl.get("new") or cl.get("changed_other"):
        return "LIVE_OR_CHANGED", False
    if cl.get("gone"):
        return "SOURCE_PARTIALLY_LOST", False
    if not shot_row.get("objectShaReproduced"):
        return "OBJECT_SHA_NOT_REPRODUCED", False
    if live:
        return "LIVE_SESSION_OBJECT", False
    return "DELETE_CANDIDATE", True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basis", default=BASIS)
    ap.add_argument("--reshoot", default=RESHOOT)
    ap.add_argument("--out-dir", default=OUT)
    a = ap.parse_args()

    basis = load(a.basis)
    shot = load(a.reshoot)
    rows_by_id = {r["objectId"]: r for r in shot.get("rows", [])}
    buckets, tot_bytes, tot_files = {}, 0, 0
    for b in basis["rows"]:
        oid = b["objectId"]
        reason, ok = classify(b, rows_by_id.get(oid))
        size = int(b.get("bytes") or 0)
        e = buckets.setdefault(reason, {"objects": 0, "bytes": 0, "fileRecords": 0, "ids": []})
        e["objects"] += 1
        e["bytes"] += size
        e["fileRecords"] += int(b.get("files") or 0)
        e["ids"].append(oid)
        if ok:
            tot_bytes += size
            tot_files += int(b.get("files") or 0)

    out_dir = pathlib.Path(a.out_dir)
    payload = {
        "schemaVersion": 1,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "basis": a.basis,
        "reshoot": a.reshoot,
        "basisCounts": basis.get("counts"),
        "reshootCounts": shot.get("counts"),
        "deleteTotal": {"objects": sum(1 for b in basis["rows"]
                                       if classify(b, rows_by_id.get(b["objectId"]))[1]),
                        "bytes": tot_bytes, "fileRecords": tot_files},
        "buckets": {k: v for k, v in sorted(buckets.items())},
    }
    jp = out_dir / "delete-manifest-2026-12-02.json"
    json.dump(payload, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    md = [
        "# Манифест удаления Qoder logs (пересъёмка 02.12 08:09Z)",
        "",
        f"База: `{a.basis}`; пересъёмка: `{a.reshoot}`.",
        f"Объектов в базе: {basis['counts']['total']}, байт: {basis['counts']['bytes']}.",
        f"Переснято: {shot['counts']['reshot']}, пропущено по недоступному тому: "
        f"{shot['counts']['skipped_drive']}, исчезнувший корень: {shot['counts']['root_gone']}.",
        "",
        "| корзина | объектов | байт | файловых записей |",
        "|---|---:|---:|---:|",
    ]
    for k in sorted(buckets, key=lambda x: (-buckets[x]["objects"], x)):
        e = buckets[k]
        md.append(f"| `{k}` | {e['objects']} | {e['bytes']} | {e['fileRecords']} |")
    bucket_total = sum(e["objects"] for e in buckets.values())
    md += [
        "",
        f"Проверка полноты: сумма объектов по корзинам = **{bucket_total}**, в базе = "
        f"**{basis['counts']['total']}**{' (совпало)' if bucket_total == basis['counts']['total'] else ' (РАСХОЖДЕНИЕ)'}; "
        f"полные списки `objectId` — в ключе `buckets[<корзина>].ids` файла "
        f"`delete-manifest-2026-12-02.json`.",
        "",
        f"**Итого кандидатов на удаление: {payload['deleteTotal']['objects']} объекта, "
        f"{payload['deleteTotal']['bytes']} байт, {payload['deleteTotal']['fileRecords']} файловых записей.**",
        "",
        "Корзина `OUT_OF_SCOPE_DRIVE` — объекты на томах, которые приказом не открываются: их состояние "
        "не измерено, удаление недоказуемо. `LIVE_OR_CHANGED` и `LIVE_SESSION_OBJECT` — растущие логи "
        "живых сеансов. `SOURCE_PARTIALLY_LOST` — часть записанных файлов уже отсутствует на диске. "
        "`OBJECT_SHA_NOT_REPRODUCED` — объектный SHA не совпал. `NOT_RESHOT_ROOT_GONE` — корень объекта "
        "исчез между 30.11 и пересъёмкой, удалять нечего.",
        "",
        f"Пустые корзины на этом снимке: "
        f"{', '.join('`' + k + '`' for k in ('LIVE_SESSION_OBJECT', 'OBJECT_SHA_NOT_REPRODUCED', 'NOT_RESHOT_ROOT_GONE') if k not in buckets)}"
        " — живые объекты опознаны по признаку `LIVE_OR_CHANGED`, а не по id сеанса.",
        "",
    ]
    mp = out_dir / "delete-manifest-2026-12-02.md"
    open(mp, "w", encoding="utf-8", newline="\r\n").write("\r\n".join(md) + "\r\n")
    print(json.dumps(payload["buckets"], ensure_ascii=False, indent=1))
    print("deleteTotal=", json.dumps(payload["deleteTotal"], ensure_ascii=False))
    print("written=", jp, mp, sep="\n  ")


if __name__ == "__main__":
    main()
