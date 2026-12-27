# Patch merge-plan.schema.json with the post-merge refactoring contract.
# Round-trip is byte-exact for this file (indent=2, ensure_ascii=False, LF, final \n).
import json
import io
import sys

REF = r"C:\Projects\Strata-3060Ti\qoder-plugins\strata-merge-policy\skills\merge-with-evidence\references"
SCHEMA = REF + r"\merge-plan.schema.json"
APPLY = "--apply" in sys.argv

with io.open(SCHEMA, encoding="utf-8", newline="") as fh:
    raw = fh.read()
schema = json.loads(raw)
defs = schema["$defs"]

rule_review = {
    "type": "object",
    "additionalProperties": False,
    "required": ["date", "verdict", "reviewer"],
    "properties": {
        "date": {"type": "string", "format": "date"},
        "verdict": {
            "type": "string",
            "enum": ["unchanged", "changed"],
            "description": "unchanged - политика не менялась после волны; changed - менялась.",
        },
        "reviewer": {"type": "string", "minLength": 1},
        "policyDiffRef": {
            "$ref": "#/$defs/gitRef",
            "description": "Обязателен при verdict=changed: коммит или diff политики.",
        },
        "artifact": {
            "type": "string",
            "minLength": 1,
            "description": "Артефакт пересмотра (секция «Изменения правила», отчёт волны).",
        },
    },
    "allOf": [
        {
            "if": {
                "properties": {"verdict": {"const": "changed"}},
                "required": ["verdict"],
            },
            "then": {"required": ["policyDiffRef"]},
        }
    ],
}

post_merge = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "ruleReview"],
    "properties": {
        "status": {
            "type": "string",
            "enum": ["done", "queued", "waived"],
            "description": "done - волна выноса закоммичена; queued - в очереди; waived - отложена явно.",
        },
        "waveCommitRef": {
            "$ref": "#/$defs/gitRef",
            "description": "Коммит волны; обязан быть потомком candidateRef.",
        },
        "manifestRegenArtifact": {
            "type": "string",
            "minLength": 1,
            "description": "Артефакт перегенерации MIGRATION-MANIFEST.json.",
        },
        "layoutArtifact": {
            "type": "string",
            "minLength": 1,
            "description": "Артефакт layout-audit после волны.",
        },
        "queueStep": {"type": "string", "minLength": 1},
        "owner": {"type": "string", "minLength": 1},
        "unblockCondition": {"type": "string", "minLength": 1},
        "reason": {"type": "string", "minLength": 1},
        "reviewer": {"type": "string", "minLength": 1},
        "date": {"type": "string", "format": "date"},
        "ruleReview": {"$ref": "#/$defs/ruleReview"},
    },
    "allOf": [
        {
            "if": {"properties": {"status": {"const": "done"}}, "required": ["status"]},
            "then": {"required": ["waveCommitRef", "manifestRegenArtifact"]},
        },
        {
            "if": {"properties": {"status": {"const": "queued"}}, "required": ["status"]},
            "then": {"required": ["queueStep", "owner", "unblockCondition"]},
        },
        {
            "if": {"properties": {"status": {"const": "waived"}}, "required": ["status"]},
            "then": {"required": ["reason", "reviewer", "date"]},
        },
    ],
}

defs["ruleReview"] = rule_review
defs["postMergeRefactor"] = post_merge

acc = defs["acceptance"]
acc["properties"]["postMergeRefactor"] = {"$ref": "#/$defs/postMergeRefactor"}
acc["allOf"].append({
    "if": {"properties": {"status": {"const": "accepted"}}, "required": ["status"]},
    "then": {"required": ["postMergeRefactor"]},
})

thr = defs["thresholds"]
thr.setdefault("properties", {})
thr["properties"]["maxFileLines"] = {
    "type": "integer",
    "minimum": 0,
    "description": "Порог LAYOUT для entry-файла и части; layout-audit флагует файлы длиннее.",
}
thr["properties"]["minOurRegionLines"] = {
    "type": "integer",
    "minimum": 0,
    "description": "Минимальная длина непрерывного региона, попадающего в волну выноса.",
}
for key in ("maxFileLines", "minOurRegionLines"):
    thr["properties"][key]["default"] = 600 if key == "maxFileLines" else 100
    if key not in thr["required"]:
        thr["required"].append(key)

out = json.dumps(schema, ensure_ascii=False, indent=2) + "\n"
if APPLY:
    with io.open(SCHEMA, "w", encoding="utf-8", newline="") as fh:
        fh.write(out)
print(("APPLIED " if APPLY else "DRY ") + f"{len(out)} bytes, delta {len(out) - len(raw)}")
