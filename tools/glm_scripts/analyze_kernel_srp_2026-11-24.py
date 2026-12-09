#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def strip_comments_and_strings(text: str) -> str:
    text = re.sub(r'/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), text, flags=re.S)
    text = re.sub(r'//[^\n]*', '', text)
    text = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    text = re.sub(r"'(?:\\.|[^'\\])*'", "''", text)
    return text


def matching_brace(text: str, start: int) -> int:
    depth = 0
    for index in range(start, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                return index
    return -1


def analyze_file(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding='utf-8', errors='replace')
    clean = strip_comments_and_strings(raw)
    lines = raw.splitlines()
    declarations = []
    pattern = re.compile(r'\b(class|struct|union)\s+([A-Za-z_]\w*)(?:\s+final)?\s*\{')
    for match in pattern.finditer(clean):
        start_line = clean.count('\n', 0, match.start()) + 1
        brace = clean.find('{', match.start())
        end = matching_brace(clean, brace)
        end_line = clean.count('\n', 0, end) + 1 if end >= 0 else None
        declarations.append({
            'kind': match.group(1),
            'name': match.group(2),
            'line': start_line,
            'endLine': end_line,
            'lines': (end_line - start_line + 1) if end_line else None,
        })

    includes = []
    for match in re.finditer(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', raw, re.M):
        includes.append({'target': match.group(1), 'line': raw.count('\n', 0, match.start()) + 1})

    functions = []
    function_pattern = re.compile(
        r'(?m)^[ \t]*(?:[A-Za-z_]\w*[\w:<>,*&\[\]\s]+?)'
        r'([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?\{'
    )
    for match in function_pattern.finditer(clean):
        start_line = clean.count('\n', 0, match.start()) + 1
        brace = clean.find('{', match.start())
        end = matching_brace(clean, brace)
        end_line = clean.count('\n', 0, end) + 1 if end >= 0 else None
        functions.append({
            'name': match.group(1),
            'line': start_line,
            'endLine': end_line,
            'lines': (end_line - start_line + 1) if end_line else None,
        })

    return {
        'path': str(path),
        'bytes': path.stat().st_size,
        'lines': len(lines),
        'includes': includes,
        'declarations': sorted(declarations, key=lambda x: x['line']),
        'functions': sorted(functions, key=lambda x: x['line']),
        'largestDeclarations': sorted(
            [x for x in declarations if x['lines'] is not None],
            key=lambda x: x['lines'],
            reverse=True,
        )[:20],
        'largestFunctions': sorted(
            [x for x in functions if x['lines'] is not None],
            key=lambda x: x['lines'],
            reverse=True,
        )[:20],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='Предварительный read-only SRP-анализ ядра Страты')
    parser.add_argument('--repo', type=Path, default=Path(r'C:\Projects\Strata-3060Ti\engine'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    root = args.repo.resolve()
    candidates = [
        root / 'engine/src/qwen35/q36_engine.cu',
        root / 'engine/src/qwen35/q36_fa.cuh',
        root / 'engine/src/qwen35/q36_fdec_decode.cuh',
    ]
    files = [analyze_file(path) for path in candidates if path.is_file()]
    if not files:
        raise SystemExit('Не найдены файлы ядра для анализа')

    report = {
        'kind': 'preliminary-static-analysis',
        'repo': str(root),
        'files': files,
        'summary': {
            'files': len(files),
            'lines': sum(item['lines'] for item in files),
            'declarations': sum(len(item['declarations']) for item in files),
            'functions': sum(len(item['functions']) for item in files),
        },
        'limits': [
            'Это предварительный статический разбор, а не архитектурный вердикт.',
            'Парсер не понимает полностью макросы, перегрузки и шаблонные выражения.',
            'Разделение на файлы требует ручной проверки инвариантов и сборки.',
        ],
    }
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
