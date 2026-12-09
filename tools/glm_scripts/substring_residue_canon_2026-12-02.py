"""Остаток подстрочных следов после фикса границы (канон, полное тело).

Вопрос N: сколько назначений в боевом реестре держится на ветке подстроки `phrase_hit`
(`tag_migrate.py:216`) и что останется, если границу ставить на тех буквенно-цифровых краях,
которые у алиаса есть.

Атрибуция: для каждого алиаса словаря определяется ветка предиката
  - wordy  : `^[0-9a-z]+$` -> двусторонняя ASCII-граница (`:214`);
  - edge   : первый/последний символ буквенно-цифровой -> левая граница (`:217`);
  - substr : хотя бы один край не-буквенно-цифровой -> голая подстрока (`:216`).
Мера считает (документ, ключ) боевого реестра, у которых ВСЕ подтверждённые алиасы из substr,
и отдельно прогоняет вариант `edges`: подстрока заменена границей по имеющимся краям.
"""
import json
import os
import re
import sys

DOCS = r"C:\Projects\Strata-3060Ti\docs"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "substring-residue-2026-12-02.txt")
sys.path.insert(0, DOCS)
os.chdir(DOCS)
import tag_migrate as tm  # noqa: E402

ORIG = tm.phrase_hit


def branch(alias):
    a = alias.lower()
    if tm.WORDY.match(a):
        return "wordy"
    if not a:
        return "substr"
    first, last = a[0].isalnum(), a[-1].isalnum()
    if first and last:
        return "edge"
    return "substr"


def edges_hit(low, phrase):
    """Граница по тем краям алиаса, которые буквенно-цифровые; остальное как в каноне."""
    p = phrase.lower()
    if tm.WORDY.match(p):
        return re.search(r"(?<![0-9a-z])" + re.escape(p) + r"(?![0-9a-z])", low) is not None
    pre = r"(?<![^\W_])" if p[0].isalnum() else ""
    post = r"(?![^\W_])" if p[-1].isalnum() else ""
    return re.search(pre + re.escape(p) + post, low) is not None


def main():
    cat = tm.load_catalog(os.path.join(DOCS, "tag-catalog.json"))
    reg = json.load(open(os.path.join(DOCS, "article-tags.json"), encoding="utf-8"))
    records, origin = tm.corpus_records(type("A", (), {"corpus": None})())
    by_path = {r["path"]: r for r in records}
    lines = ["носитель: %s, записей %d; реестр строк %d"
             % (origin, len(records), len(reg.get("tags") or {}))]

    alias_branch = {}
    for key, meta in cat.items():
        for a in list(meta.get("aliases") or []) + [key]:
            if a:
                alias_branch[a] = branch(a)
    by_kind = {}
    for a, k in alias_branch.items():
        by_kind[k] = by_kind.get(k, 0) + 1
    lines.append("алиасов словаря: %d ; по веткам: %s" % (len(alias_branch), by_kind))

    residue = []
    detail_fail = 0
    for path, tags in sorted((reg.get("tags") or {}).items()):
        rec = by_path.get(path)
        if not rec:
            detail_fail += 1
            continue
        _auto, _rev, _sc, det = tm.classify_scored(rec, cat, True, with_details=True,
                                                   limit=None)
        for key in tags:
            matched = (det.get(key) or {}).get("matched") or []
            if not matched:
                detail_fail += 1
                continue
            if all(alias_branch.get(a, "substr") == "substr" for a in matched):
                residue.append((path, key, sorted(matched)))
    lines.append("назначений боевого реестра: %d"
                 % sum(len(v) for v in (reg.get("tags") or {}).values()))
    lines.append("назначений без деталей скоринга: %d" % detail_fail)
    lines.append("держатся ТОЛЬКО на ветке подстроки: %d (в %d документах)"
                 % (len(residue), len({p for p, _k, _m in residue})))
    per_key = {}
    per_alias = {}
    for _p, k, ms in residue:
        per_key[k] = per_key.get(k, 0) + 1
        for m in ms:
            per_alias[m] = per_alias.get(m, 0) + 1
    lines.append("по ключам: %s" % sorted(per_key.items(), key=lambda x: -x[1]))
    lines.append("по алиасам: %s" % sorted(per_alias.items(), key=lambda x: -x[1])[:20])
    for p, k, ms in residue[:25]:
        lines.append("   %s <- %s : %s" % (k, ",".join(ms), p))

    def variant(fn):
        rows = {}
        for rec in records:
            auto = tm.classify_scored(rec, cat, use_body=True, limit=None)[0]
            rows[rec["path"]] = sorted(auto)
        return rows

    tm.phrase_hit = ORIG
    base = variant(None)
    tm.phrase_hit = edges_hit
    try:
        edges = variant(None)
    finally:
        tm.phrase_hit = ORIG
    removed = added = changed = 0
    logs_base = logs_edges = 0
    for path, keys in base.items():
        cur = edges.get(path, [])
        removed += len(set(keys) - set(cur))
        added += len(set(cur) - set(keys))
        changed += 1 if sorted(keys) != sorted(cur) else 0
        logs_base += 1 if "topic:logs" in keys else 0
        logs_edges += 1 if "topic:logs" in cur else 0
    lines.append("контроль канона: назначений %d, документов %d, docs с topic:logs %d"
                 % (sum(len(v) for v in base.values()), len(base), logs_base))
    lines.append("вариант edges: назначений %d, docs с topic:logs %d ; снято %d, добавлено %d, "
                 "наборов изменено %d"
                 % (sum(len(v) for v in edges.values()), logs_edges, removed, added, changed))
    text = "\n".join(lines) + "\n"
    open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
