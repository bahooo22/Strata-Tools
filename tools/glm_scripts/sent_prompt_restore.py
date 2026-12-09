"""Приведение файла-носителя письма к фактической доставке (payload из журнала отправителя).

Назначение: если `prompt` ушёл не дословно, архив врёт о том, что получил адресат.
Мера берёт payload из журнала отправителя по уникальному якорю и (в режиме --apply)
перезаписывает носитель ровно этими байтами, предварительно сняв страховку
`НОСИТЕЛЬ.pre-as-sent`. Копия `-AS-SENT.txt` не создаётся: носитель и есть доставка.

Вызов:
    python -X utf8 sent_prompt_restore.py --session 443fddf1 --needle "РЕДКИЙ ОБОРОТ ТЕЛА" \
        --carrier PATH [--apply]
    python -X utf8 sent_prompt_restore.py --selftest

Отказ различается: якорь не найден / якорь найден только в отклонённых вызовах (доставок 0) /
якорей несколько среди доставленных / журнал не найден / файл не найден. Вызов, чей
`tool_result` помечен `is_error`, доставкой не считается, но его число печатается строкой
«отклонённых попыток с этим якорем» — иначе «не найдено» и «неоднозначен» неразличимы.
"""

import argparse
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile

LOG_ROOT = pathlib.Path(
    "C:/Users/eXample/.qoder/projects/E--eXample-Documents-Source-Github-Strata-3060Ti"
)
BACKUP_SUFFIX = ".pre-as-sent"


def sha12(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def sent_prompts(path: pathlib.Path) -> tuple:
    """Каждый tool_use с payload и множество id, чей tool_result помечен ошибкой."""
    matched, rejected = [], set()
    for line_no, raw in enumerate(open(path, "rb"), 1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") or {}
        body = msg.get("content")
        parts = [{"type": "text", "text": body}] if isinstance(body, str) else (body or [])
        for part in parts:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_result" and part.get("is_error"):
                tid = part.get("tool_use_id")
                if tid:
                    rejected.add(tid)
            if msg.get("role") != "assistant" or part.get("type") != "tool_use":
                continue
            inp = part.get("input") or {}
            prompt = inp.get("prompt")
            if not isinstance(prompt, str) and isinstance(inp.get("arguments"), dict):
                prompt = inp["arguments"].get("prompt")
            if isinstance(prompt, str):
                matched.append((line_no, rec.get("timestamp", "?"), prompt, part.get("id")))
    return matched, rejected


def find_prompt(session: str, needle: str) -> tuple:
    hits = sorted(LOG_ROOT.glob(f"{session}*.jsonl"))
    if len(hits) != 1:
        raise SystemExit(f"ОТКАЗ: журнал для {session}: найдено {len(hits)}")
    matched, rejected = sent_prompts(hits[0])
    found = [(n, s, p.encode("utf-8")) for n, s, p, tid in matched if needle in p and tid not in rejected]
    dropped = sum(1 for n, s, p, tid in matched if needle in p and tid in rejected)
    if dropped:
        # Отклонённый схемой вызов не доставка, но число обязано быть напечатано,
        # иначе «неоднозначен» и «не найдено» неразличимы для читателя меры.
        print(f"отклонённых попыток с этим якорем: {dropped} (в знаменатель не входят)")
    if not found:
        if dropped:
            raise SystemExit(f"ОТКАЗ: якорь найден только в отклонённых вызовах ({needle!r}), доставок 0")
        raise SystemExit(f"ОТКАЗ: якорь не найден ни в одной отправке ({needle!r})")
    if len(found) > 1:
        where = ", ".join(f"line {n} {s}" for n, s, _ in found)
        raise SystemExit(f"ОТКАЗ: якорь неоднозначен, отправок: {len(found)} -> {where}")
    return found[0]


def first_diff(a: bytes, b: bytes) -> int:
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n if len(a) != len(b) else -1


def restore(carrier: pathlib.Path, payload: bytes, apply_changes: bool) -> int:
    if not carrier.is_file():
        raise SystemExit(f"ОТКАЗ: носитель не найден: {carrier}")
    before = carrier.read_bytes()
    same = before == payload
    print(f"носитель: {len(before)} Б / {sha12(before)}")
    print(f"доставка: {len(payload)} Б / {sha12(payload)}")
    print("побайтово равны:", same, "| первое различие:", first_diff(before, payload),
          "| финальный LF:", before.endswith(b"\n"), "/", payload.endswith(b"\n"))
    if same:
        print("приведение не требуется")
        return 0
    if not apply_changes:
        print("режим --check: файл не тронут")
        return 1
    backup = carrier.with_name(carrier.name + BACKUP_SUFFIX)
    shutil.copy2(carrier, backup)
    carrier.write_bytes(payload)
    after = carrier.read_bytes()
    print(f"страховка: {backup.name} {len(backup.read_bytes())} Б / {sha12(backup.read_bytes())}")
    print("после перезаписи побайтово равна доставке:", after == payload)
    return 0 if after == payload else 2


def selftest() -> int:
    checks = []
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        log = root / "s.jsonl"
        sent = "# заголовок\n\nпобайтовое совпали с прогоном"
        rec = {"timestamp": "T1", "message": {"role": "assistant",
               "content": [{"type": "tool_use", "input": {"arguments": {"prompt": sent}}}]}}
        log.write_bytes(json.dumps(rec, ensure_ascii=False).encode("utf-8") + b"\n")
        carrier = root / "letter.md"
        carrier.write_bytes("# заголовок\n\nпобайтово совпали с прогоном\n".encode("utf-8"))
        real_root = globals()["LOG_ROOT"]
        globals()["LOG_ROOT"] = root
        try:
            _line, _stamp, payload = find_prompt("s", "совпали с прогоном")
            checks.append(("--check при расхождении даёт 1", restore(carrier, payload, apply_changes=False) == 1))
            checks.append(("--apply даёт 0", restore(carrier, payload, apply_changes=True) == 0))
            checks.append(("носитель стал равен доставке", carrier.read_bytes() == payload))
            bak = carrier.with_name(carrier.name + BACKUP_SUFFIX)
            checks.append(("страховка существует", bak.is_file()))
            checks.append(("страховка равна исходнику",
                           bak.read_bytes() == "# заголовок\n\nпобайтово совпали с прогоном\n".encode("utf-8")))
            checks.append(("идемпотентность: повтор даёт 0",
                           restore(carrier, payload, apply_changes=True) == 0))
            try:
                find_prompt("s", "нет такого якоря")
                checks.append(("отказ: якорь не найден", False))
            except SystemExit as exc:
                checks.append(("отказ: якорь не найден", "не найден" in str(exc)))
            dup = {"timestamp": "T2", "message": {"role": "assistant",
                   "content": [{"type": "tool_use", "input": {"prompt": sent}}]}}
            log.write_bytes(log.read_bytes() + json.dumps(dup, ensure_ascii=False).encode("utf-8") + b"\n")
            try:
                find_prompt("s", "совпали с прогоном")
                checks.append(("отказ: якорь неоднозначен", False))
            except SystemExit as exc:
                checks.append(("отказ: якорь неоднозначен", "неоднозначен" in str(exc)))
            # Канарейка 04.12: отклонённый схемой вызов не вправе добавлять «доставку».
            only_bad = {"timestamp": "T3", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "tu_bad2", "input": {"prompt": "СОБЕРИ ХВОСТ"}}]}}
            only_bad_res = {"timestamp": "T4", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "tu_bad2", "is_error": True,
                 "content": "validation failed"}]}}
            log.write_bytes(log.read_bytes()
                            + json.dumps(only_bad, ensure_ascii=False).encode("utf-8") + b"\n"
                            + json.dumps(only_bad_res, ensure_ascii=False).encode("utf-8") + b"\n")
            try:
                find_prompt("s", "СОБЕРИ ХВОСТ")
                checks.append(("отказ: только отклонённые вызовы", False))
            except SystemExit as exc:
                checks.append(("отказ: только отклонённые вызовы", "доставок 0" in str(exc)))
            # Отдельный журнал: один доставленный и один отклонённый вызов одного письма.
            log2 = root / "s2.jsonl"
            rec_ok = {"timestamp": "U1", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "tu_ok", "input": {"arguments": {"prompt": sent}}}]}}
            res_ok = {"timestamp": "U2", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "tu_ok", "content": "messageSent"}]}}
            res_bad = {"timestamp": "U3", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "tu_bad", "is_error": True,
                 "content": "validation failed"}]}}
            rec_bad = {"timestamp": "U4", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "tu_bad", "input": {"arguments": {"prompt": sent}}}]}}
            log2.write_bytes(b"".join(json.dumps(x, ensure_ascii=False).encode("utf-8") + b"\n"
                                      for x in (rec_ok, res_bad, rec_bad, res_ok)))
            try:
                n5, _s5, p5 = find_prompt("s2", "совпали с прогоном")
                checks.append(("отклонённый дубль не портит однозначную доставку",
                               n5 == 1 and p5 == sent.encode("utf-8")))
            except SystemExit as exc:
                checks.append(("отклонённый дубль не портит однозначную доставку",
                               f"исключена прозой: {exc}"))
        finally:
            globals()["LOG_ROOT"] = real_root
    for name, passed in checks:
        print(f"  {'ok' if passed else 'FAIL'}  {name}")
    bad = [n for n, p in checks if not p]
    print("SELFTEST:", "PASS" if not bad else f"FAIL: {', '.join(bad)}")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session")
    ap.add_argument("--needle")
    ap.add_argument("--carrier")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not (args.session and args.needle and args.carrier):
        raise SystemExit("ОТКАЗ: нужны --session, --needle, --carrier (или --selftest)")
    line_no, stamp, payload = find_prompt(args.session, args.needle)
    print(f"отправка: line {line_no} {stamp} payload {len(payload)} Б / {sha12(payload)}")
    return restore(pathlib.Path(args.carrier), payload, args.apply)


if __name__ == "__main__":
    sys.exit(main())
