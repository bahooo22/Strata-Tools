"""Страховки живого журнала реестра: какие копии являются префиксом текущего носителя.

Read-only. Печатает для каждого events-backup-*.jsonl в glm: записи, байты, sha12,
а отдельным блоком - копии events-backup-*.jsonl.rename-safety (шаблон снимков их
не захватывает, без этого инвентарь неполный).
и является ли файл точным префиксом живого events.jsonl трека. Дополнительно меряет
правило имени снимка: у файлов вида events-backup-<ACTOR><число>.jsonl число в имени
обязано равняться числу записей внутри; дорегульные имена (b5..b21) в нарушение не считаются.

Вызов: python -X utf8 backups_prefix_check.py [--live ПУТЬ] [--root ПУТЬ]
"""
import argparse
import hashlib
import pathlib
import re

# Правило имени снимка, принятое после записи 359: events-backup-<ACTOR><число записей>.jsonl
# С записью 373 имя может нести суффикс -pre или -post; число по-прежнему обязано равняться записям внутри.
NAME_RULE = re.compile(r"^events-backup-([A-Z]+)(\d+)(?:-(pre|post))?$")

DEFAULT_LIVE = pathlib.Path(
    r"C:/Projects/Strata-3060Ti/tmp/docs-workflow-sandbox/docs/workflow/events.jsonl"
)
DEFAULT_ROOT = pathlib.Path(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
)


def count_records(raw: bytes) -> int:
    return len([line for line in raw.decode("utf-8", "replace").splitlines() if line.strip()])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", type=pathlib.Path, default=DEFAULT_LIVE)
    ap.add_argument("--root", type=pathlib.Path, default=DEFAULT_ROOT)
    args = ap.parse_args()

    live = args.live.read_bytes()
    print(
        "живой журнал:", args.live, count_records(live), "зап. /", len(live), "Б /",
        hashlib.sha256(live).hexdigest()[:12],
    )

    copies = sorted(args.root.rglob("events-backup-*.jsonl"))
    print("копий events-backup-*.jsonl в", args.root, ":", len(copies))
    rule_names = set()
    bad_names = []
    pre_rule = []
    for path in copies:
        raw = path.read_bytes()
        rel = path.relative_to(args.root).as_posix()
        is_prefix = len(raw) <= len(live) and live[: len(raw)] == raw
        recs = count_records(raw)
        m = NAME_RULE.match(path.stem)
        if m is None:
            tag = "ДОРегульное имя"
            pre_rule.append(rel)
        elif int(m.group(2)) == recs:
            tag = "имя==содержимое"
            if m.group(3):
                tag += f" | суффикс: {m.group(3)}"
            rule_names.add(rel)
        else:
            tag = f"НАРУШЕНИЕ: в имени {m.group(2)}, внутри {recs}"
            bad_names.append(f"{rel} (в имени {m.group(2)}, внутри {recs})")
        print(
            "   ", rel, recs, "зап. /", len(raw), "Б /",
            hashlib.sha256(raw).hexdigest()[:12], "| префикс живого:", is_prefix, "|", tag,
        )
    unique = {p.name for p in copies}
    print()
    print("уникальных имён:", len(unique), "| дублей имён:", len(copies) - len(unique))
    for name in sorted({p.name for p in copies}, key=lambda n: [x.name for x in copies].count(n), reverse=True):
        hits = [p.relative_to(args.root).as_posix() for p in copies if p.name == name]
        if len(hits) > 1:
            print("   дубль имени:", name, "->", hits)
    print("файлов, созданных по правилу имени и без нарушений:", len(rule_names))
    print("дорегульных имён (не претендуют на число записей):", len(pre_rule))
    print("нарушений правила:", len(bad_names))
    for line in bad_names:
        print("   -", line)
    safety = sorted(args.root.rglob("events-backup-*.jsonl.rename-safety"))
    print()
    print("копий .rename-safety (вне шаблона снимков, их не считали):", len(safety))
    for path in safety:
        raw = path.read_bytes()
        rel = path.relative_to(args.root).as_posix()
        base = path.with_name(path.name[: -len(".rename-safety")])
        if not base.is_file():
            print("   -", rel, "| носителя", base.name,
                  "нет (переименован; страховка единственная)")
            continue
        print("   -", rel, "| побайтовом равен носителю:", base.read_bytes() == raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
