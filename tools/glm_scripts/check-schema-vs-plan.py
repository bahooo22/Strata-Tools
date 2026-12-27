#!/usr/bin/env python3
"""Сверка формы плана: merge-plan.schema.json против merge_gate.plan.validate_plan.

usage: python -X utf8 check-schema-vs-plan.py <plugin_dir> [plan.json]
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


def plan_verdict(validate, doc):
    try:
        validate(doc)
        return True, ""
    except Exception as exc:
        return False, str(exc)[:120]


def main() -> int:
    plugin = Path(sys.argv[1]).resolve()
    skill = plugin / "skills" / "merge-with-evidence"
    sys.path.insert(0, str(skill / "scripts"))
    from merge_gate.plan import validate_plan

    schema = json.loads((skill / "references" / "merge-plan.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    if len(sys.argv) > 2:
        doc = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        ok_schema, _ = validator.is_valid(doc), None
        ok_plan, err = plan_verdict(validate_plan, doc)
        print(f"{sys.argv[2]}: schema={'ok' if ok_schema else 'reject'} plan.py={'ok' if ok_plan else 'reject'} {err}")
        return 0

    base = json.loads((skill / "references" / "merge-plan.example.json").read_text(encoding="utf-8"))

    def queued_no_owner(d):
        a = d["acceptance"]["postMergeRefactor"]
        a["status"] = "queued"
        for key in ("owner", "waveCommitRef", "manifestRegenArtifact"):
            a.pop(key, None)

    def no_rule(d):
        d["acceptance"]["postMergeRefactor"].pop("ruleReview")

    def changed_no_diff(d):
        d["acceptance"]["postMergeRefactor"]["ruleReview"]["verdict"] = "changed"

    def bad_status(d):
        d["acceptance"]["postMergeRefactor"]["status"] = "shipped"

    def waived_full(d):
        a = d["acceptance"]["postMergeRefactor"]
        a["status"] = "waived"
        a.pop("waveCommitRef", None)
        a.pop("manifestRegenArtifact", None)
        a.update({"reason": "волна запланирована отдельно", "reviewer": "edge", "date": "2026-12-19"})

    cases = [
        ("queued-no-owner", queued_no_owner),
        ("no-ruleReview", no_rule),
        ("changed-no-policyDiffRef", changed_no_diff),
        ("unknown-status", bad_status),
        ("waived-full", waived_full),
    ]
    bad = 0
    for name, mutate in cases:
        doc = copy.deepcopy(base)
        mutate(doc)
        ok_schema = validator.is_valid(doc)
        ok_plan, err = plan_verdict(validate_plan, doc)
        agree = ok_schema == ok_plan
        bad += 0 if agree else 1
        print(f"{name}: schema={'ok' if ok_schema else 'reject'} plan.py={'ok' if ok_plan else 'reject'} agree={agree} {err}")
    print(f"Расхождений схемы и plan.py: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
