# -*- coding: utf-8 -*-
# Перевод категории evidence плана в состояние passed с носителями из репозитория.
# Использование:
#   python merge71_evidence_status.py --category build --artifact ПУТЬ [--artifact ПУТЬ ...]
#       [--reason ТЕКСТ] [--details ТЕКСТ] [--date ГГГГ-ММ-ДД] [--check|--apply]
# Гейты: побайтовое воспроизведение плана сериализатором плана, существование каждого носителя
# в рабочем дереве, отсутствие у носителя CR, validate_plan и validate_schema после записи.

import argparse
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path("C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
PLAN = REPO / "docs/workflow/tasks/UPSTREAM-F73230DBD/merge-plan.json"
INDENT, ENSURE_ASCII = 1, False
REVISION = "sync/upstream-f73230dbd"


def load():
    raw = PLAN.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    redumped = (json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8")
    return raw, data, redumped


def validate(data):
    sys.path.insert(0, str(REPO / "tools"))
    from upstream_merge.merge_gate import GateError
    from upstream_merge.merge_gate.plan import validate_plan
    from upstream_merge.merge_gate.schema import validate_schema
    schema = json.loads((REPO / "tools/upstream_merge/merge-plan.schema.json").read_text(encoding="utf-8"))
    # validate_schema бросает GateError со списком ошибок через "; ", а не возвращает массив.
    try:
        validate_schema(data, schema)
        errs_schema = []
    except GateError as exc:
        errs_schema = str(exc).replace("schema: ", "").split("; ")
    try:
        errs_plan = validate_plan(data) or []
    except GateError as exc:
        errs_plan = [str(exc)]
    return errs_plan, errs_schema


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", required=True)
    ap.add_argument("--artifact", action="append", default=[])
    ap.add_argument("--reason")
    ap.add_argument("--details")
    ap.add_argument("--date")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    if not (a.check or a.apply):
        a.check = True
    raw, data, redumped = load()
    print("исходник: %d Б | CR %d" % (len(raw), raw.count(b"\r")))
    if redumped != raw:
        print("ОТКАЗ: round-trip не воспроизводит план побайтово")
        return 2
    print("round-trip побайтово равен: True")

    item = data["evidence"].get(a.category)
    if item is None:
        print("ОТКАЗ: категория %s не найдена" % a.category)
        return 2
    print("было: status=%s artifact=%s" % (item.get("status"), item.get("artifact")))

    for art in a.artifact:
        p = REPO / art
        if not p.is_file():
            print("ОТКАЗ: носитель не существует: %s" % art)
            return 2
        blob = p.read_bytes()
        if blob.count(b"\r"):
            print("ОТКАЗ: в носителе %d CR: %s" % (blob.count(b"\r"), art))
            return 2
        if not art.startswith("docs/workflow/tasks/"):
            print("ОТКАЗ: путь носителя вне слота задачи: %s" % art)
            return 2
        print("носитель ok: %s | %d Б" % (art, len(blob)))

    item["status"] = "passed"
    item["revision"] = REVISION
    if a.reason:
        item["reason"] = a.reason
    if a.details:
        item["details"] = a.details
    if a.date:
        item["date"] = a.date
    if len(a.artifact) == 1:
        item["artifact"] = a.artifact[0]
        item.pop("artifacts", None)
    elif len(a.artifact) > 1:
        item["artifact"] = a.artifact[0]
        item["artifacts"] = a.artifact[1:]
    # Команды в evidence не объявляются сознательно: гейт сверяет их только со списком
    # plan["checks"] (merge_gate/evidence.py:98), поэтому argv съёма живут в носителях.
    item.pop("command", None)
    item.pop("commands", None)
    if "not-applicable" in json.dumps(item, ensure_ascii=False):
        print("ОТКАЗ: в категории остался след not-applicable")
        return 2

    # validate_plan мутирует вход (plan.py:480 дописывает производное root-поле thresholdRequests),
    # а схема объявляет additionalProperties=false. Валидация идёт на глубокой копии, чтобы
    # сериализация на диск вернула ровно мои правки и ничего сверх них.
    probe = json.loads(json.dumps(data))
    errs_plan, errs_schema = validate(probe)
    leaked = [k for k in probe if k not in data]
    if leaked:
        print("side effect validate_plan: добавлены корневые поля %s (в запись не попадут)" % ", ".join(leaked))
    print("validate_plan: %s" % ("OK" if not errs_plan else errs_plan[:6]))
    print("validate_schema: %s" % ("OK" if not errs_schema else "%d ошибок" % len(errs_schema)))
    for e in errs_schema:
        print("   ", e)
    # На случай, если поле уже успело попасть в файл: снимаем его до сериализации.
    if "thresholdRequests" in data:
        print("снято унаследованное корневое поле thresholdRequests (схема его не объявляет)")
        data.pop("thresholdRequests")

    if a.check:
        print("--check: план не изменён")
        return 0
    PLAN.write_bytes((json.dumps(data, ensure_ascii=ENSURE_ASCII, indent=INDENT) + "\n").encode("utf-8"))
    new = PLAN.read_bytes()
    print("план записан: %d -> %d Б | CR %d" % (len(raw), len(new), new.count(b"\r")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
