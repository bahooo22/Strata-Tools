#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/architecture")
FILES = [
    "engine/src/qwen35/q36_engine.cu",
    "engine/src/qwen35/q36_main.cpp",
    "engine/src/qwen35/q36_kernels.cuh",
    "engine/src/qwen35/q36_fa.cuh",
    "engine/src/qwen35/q36_fdec_decode.cuh",
    "engine/src/qwen35/q36ref.cu",
    "engine/include/strata/qwen35/engine.hpp",
    "engine/include/strata/qwen35/sampling.hpp",
]
CONTROL = {"if", "for", "while", "switch", "catch", "sizeof", "alignof", "decltype", "static_assert", "return", "throw", "new", "constexpr", "else", "do", "goto", "case", "default", "noexcept", "requires"}


def sanitize(line: str) -> str:
    line = re.sub(r"//.*$", "", line)
    line = re.sub(r"/\*.*?\*/", "", line)
    line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
    line = re.sub(r"'(?:\\.|[^'\\])*'", "''", line)
    return line


def brace_delta(line: str) -> int:
    return sanitize(line).count("{") - sanitize(line).count("}")


def match_brace(lines: list[str], start: int) -> int:
    depth = 0
    for i in range(start, len(lines)):
        depth += brace_delta(lines[i])
        if depth == 0:
            return i + 1
    return len(lines)


def extract_classes(rel: str, lines: list[str]) -> list[dict[str, object]]:
    result = []
    pending = None
    for index, line in enumerate(lines):
        if pending is None:
            match = re.search(r"\b(class|struct)\s+([A-Za-z_]\w*)(?:\s*:\s*[^\{]+)?\s*\{", line)
            if match:
                start = index
                end = match_brace(lines, start)
                result.append({"id": f"{rel}:class:{match.group(2)}:{start + 1}", "name": match.group(2), "kind": match.group(1), "file": rel, "line": start + 1, "endLine": end, "sourceRef": f"{rel}:{start + 1}", "confidence": "high"})
        else:
            if "{" in line:
                kind, name, start = pending
                end = match_brace(lines, start)
                result.append({"id": f"{rel}:class:{name}:{start + 1}", "name": name, "kind": kind, "file": rel, "line": start + 1, "endLine": end, "sourceRef": f"{rel}:{start + 1}", "confidence": "high"})
                pending = None
    return result


def owner_for(classes: list[dict[str, object]], line: int) -> dict[str, object] | None:
    owners = [item for item in classes if int(item["line"]) <= line <= int(item["endLine"])]
    return min(owners, key=lambda item: int(item["endLine"]) - int(item["line"])) if owners else None


def extract_functions(rel: str, lines: list[str], classes: list[dict[str, object]]) -> list[dict[str, object]]:
    result = []
    i = 0
    while i < len(lines):
        code = sanitize(lines[i])
        if not code.strip() or code.lstrip().startswith("#") or "(" not in code:
            i += 1
            continue
        if re.search(r"\b(?:if|for|while|switch|catch)\s*\(", code):
            i += 1
            continue
        start = i
        signature = lines[i]
        joined = sanitize(signature)
        depth = joined.count("(") - joined.count(")")
        j = i
        while j + 1 < len(lines) and (depth > 0 or ("{" not in joined and ";" not in joined)):
            j += 1
            signature += " " + lines[j].strip()
            joined += " " + sanitize(lines[j])
            depth += sanitize(lines[j]).count("(") - sanitize(lines[j]).count(")")
            if j - start > 20:
                break
        if "{" not in joined or ";" in joined.split("{", 1)[0] or re.search(r"\[[^\]]*\]\s*(?:\([^)]*\))?\s*(?:mutable\s*)?(?:->[^\{]+)?\{", joined.split("{", 1)[0]):
            i = j + 1
            continue
        names = re.findall(r"([~A-Za-z_]\w*)\s*\([^;{}]*\)", joined.split("{", 1)[0], re.S)
        if not names:
            i = j + 1
            continue
        name = names[-1]
        if name in CONTROL:
            i = j + 1
            continue
        prefix = joined.split("{", 1)[0][:joined.split("{", 1)[0].rfind(name)].strip()
        if not name.startswith("~") and (not prefix or prefix[0] in "(=&|.+-*/%<>!?:" or re.search(r"\b(?:else|return|case|do|throw|new|delete)\b", prefix)):
            i = j + 1
            continue
        end = match_brace(lines, j)
        owner = owner_for(classes, start + 1)
        if owner and name == owner["name"]:
            kind = "constructor"
        elif owner and name == "~" + str(owner["name"]):
            kind = "destructor"
        elif owner:
            kind = "method"
        elif "__global__" in joined:
            kind = "kernel"
        else:
            kind = "function"
        signature = re.sub(r"\s+", " ", signature).strip()
        result.append({"id": f"{rel}:symbol:{name}:{start + 1}", "name": name, "kind": kind, "owner": owner["name"] if owner else None, "file": rel, "line": start + 1, "endLine": end, "signature": signature, "sourceRef": f"{rel}:{start + 1}", "confidence": "high"})
        i = max(j + 1, start + 1)
    return result


def build_calls(symbols: list[dict[str, object]]) -> list[dict[str, object]]:
    by_name: dict[str, list[dict[str, object]]] = {}
    for symbol in symbols:
        by_name.setdefault(str(symbol["name"]), []).append(symbol)
    edges = []
    for symbol in symbols:
        if symbol["kind"] in {"constructor", "destructor"}:
            continue
        lines = (REPO / str(symbol["file"])).read_text(encoding="utf-8", errors="replace").splitlines()
        body = "\n".join(lines[int(symbol["line"]) - 1:int(symbol["endLine"])])
        seen = set()
        for name, candidates in by_name.items():
            if name == symbol["name"] or len(name) < 3:
                continue
            for match in re.finditer(rf"\b{re.escape(name)}\s*\(", body):
                line = int(symbol["line"]) + body[:match.start()].count("\n")
                same_owner = [item for item in candidates if item["owner"] == symbol["owner"]]
                same_file = [item for item in candidates if item["file"] == symbol["file"]]
                target = (same_owner or same_file or candidates)[0]
                key = (symbol["id"], target["id"])
                if key in seen:
                    continue
                seen.add(key)
                edges.append({"id": f"call:{len(edges) + 1}", "from": symbol["id"], "to": target["id"], "type": "calls", "line": line, "sourceRef": f"{symbol['file']}:{line}", "confidence": "medium"})
    return edges


def write_class_diagram(classes: list[dict[str, object]], symbols: list[dict[str, object]], calls: list[dict[str, object]]) -> None:
    used: set[str] = set()
    class_ids: dict[tuple[str, str], str] = {}
    for item in classes:
        base = re.sub(r"\W+", "_", str(item["name"]))
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        class_ids[(str(item["file"]), str(item["name"]))] = candidate
    lines = ["classDiagram", "  direction LR"]
    for item in classes:
        cid = class_ids[(str(item["file"]), str(item["name"]))]
        lines.append(f"  class {cid}[\"{item['name']}<br/>{item['file']}:{item['line']}\"]")
        methods = [symbol for symbol in symbols if symbol.get("owner") == item["name"] and symbol["file"] == item["file"]]
        if methods:
            lines.append(f"  class {cid} {{")
            for symbol in methods:
                lines.append(f"    +{symbol['name']}()")
            lines.append("  }")
    symbols_by_id = {str(symbol["id"]): symbol for symbol in symbols}
    edge_counts: dict[tuple[str, str, str], int] = {}
    for call in calls:
        source = symbols_by_id.get(str(call["from"]), {})
        target = symbols_by_id.get(str(call["to"]), {})
        if not source.get("owner") or not target.get("owner"):
            continue
        source_id = class_ids.get((str(source["file"]), str(source["owner"])))
        target_id = class_ids.get((str(target["file"]), str(target["owner"])))
        if not source_id or not target_id or source_id == target_id:
            continue
        key = (source_id, target_id, str(source["name"]))
        edge_counts[key] = edge_counts.get(key, 0) + 1
    for (source_id, target_id, method), count in sorted(edge_counts.items(), key=lambda item: (-item[1], item[0]))[:60]:
        lines.append(f"  {source_id} --> {target_id} : {method}() x{count}")
    (OUT / "core-classes.mmd").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    classes = []
    symbols = []
    for rel in FILES:
        path = REPO / rel
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        found = extract_classes(rel, lines)
        classes.extend(found)
        symbols.extend(extract_functions(rel, lines, found))
    calls = build_calls(symbols)
    write_class_diagram(classes, symbols, calls)
    report = {"date": "2026-11-25", "baseSha": "996eb9195b1790f954dd48f50be27893cae93937", "files": FILES, "classes": classes, "symbols": symbols, "calls": calls, "counts": {"classes": len(classes), "symbols": len(symbols), "calls": len(calls)}, "limitations": ["Regex inventory; signatures and overload resolution require manual verification.", "Call edges are lexical and medium-confidence until checked against tests/runtime."]}
    (OUT / "symbol-index.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
