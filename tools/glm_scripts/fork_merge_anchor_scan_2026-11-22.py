#!/usr/bin/env python3
"""Контроль того, что мерж апстрима не съел форковый слой локализации.

Ни одна CI-мера этого не проверяет: `l10n:parity` сверяет каталоги между собой и
не видит, что вызов `t()` исчез из источника, — ключ остаётся живым в семи
каталогах, и все гейты зелёные. Проверка идёт по площади мержа: для каждого
`.ts`/`.tsx`, который он тронул, сравнивается число форковых якорей в базе и в
результате.

Якоря три: вызов `t('…'`, компонент `<Trans` и аннотация `// l10n-ignore`.
Взятие по числу, а не по множеству строк, — сознательное упрощение: оно ловит
только потерю, а прирост переводов не мешает.

Исхода четыре, и смешивать их нельзя:

- `regressed` — файл жив, якорей стало меньше: локализация потеряна при резолве.
  Только это валит код возврата.
- `removed` — файла нет в результате, а якоря были: апстрим удалил экран,
  переводить нечего (правило резолва).
- `added`/`kept` — якорей столько же или больше.

Отдельно ищется незакрытый маркер конфликта: строка, НАЧИНАЮЩАЯСЯ с `<<<<<<<`.
По голому подстроке мера даёт ложные срабатывания — апстрим приносит файлы про
разрешение конфликтов (`app/src/lib/copilot-conflict-*.ts` и их тесты), где
`<<<<<<<` лежит внутри строковых литералов и является данными.

Режимы: `--selftest` (проверка самой меры) и боевой прогон
`--base <rev-до-мержа> [--head HEAD]`.
"""

import argparse
import io
import os
import re
import subprocess

ANCHORS = re.compile(r"(?<![A-Za-z0-9_$.])t\('|<Trans\b|//\s*l10n-ignore")
CONFLICT_MARKER = re.compile(r'^<{7}(?:\s|$)')


def anchors(text):
    """Число форковых якорей в тексте файла."""
    return len(ANCHORS.findall(text))


def conflict_lines(text):
    """Номера строк, начинающихся с маркера конфликта (только их и ищем)."""
    return [n for n, line in enumerate(text.splitlines(), 1) if CONFLICT_MARKER.match(line)]


def verdict(base_count, head_count, exists):
    """Классификация одного файла по паре счётчиков и факту бытия в HEAD."""
    if base_count == 0:
        return 'none'
    if not exists:
        return 'removed'
    if head_count < base_count:
        return 'regressed'
    return 'added' if head_count > base_count else 'kept'


def git(root, *args):
    return subprocess.run(
        ['git'] + list(args), cwd=root, capture_output=True, text=True, check=True,
        encoding='utf-8', errors='replace',
    ).stdout


def show(root, rev, path):
    """Содержимое файла в ревизии или None, если файла там нет.

    Кодировка задана явно: на Windows без неё текст дешифруется в cp1251, и файл
    с тире или нерусской буквой роняет чтение во вспомогательном потоке. Исключение
    там печатается, но не всплывает, а stdout становится None — файл просто
    недосчитывается, и сводка выглядит как потеря якорей (замер 26.11.2026)."""
    probe = subprocess.run(
        ['git', 'cat-file', '-e', f'{rev}:{path}'], cwd=root, capture_output=True,
        text=True, encoding='utf-8', errors='replace',
    )
    return None if probe.returncode else git(root, 'show', f'{rev}:{path}')


def area(base, head, root):
    """.ts/.tsx, изменённые между ревизиями (слэши, как печатает git)."""
    out = git(root, 'diff', '--name-only', f'{base}..{head}')
    return [line for line in out.splitlines() if line.endswith(('.ts', '.tsx'))]


def scan(base, head, root, quiet=False):
    counts = {'none': 0, 'kept': 0, 'added': 0, 'regressed': 0, 'removed': 0}
    total_base = total_head = 0
    for path in area(base, head, root):
        head_text = show(root, head, path)
        b = anchors(show(root, base, path) or '')
        h = anchors(head_text) if head_text is not None else 0
        total_base += b
        total_head += h
        kind = verdict(b, h, head_text is not None)
        counts[kind] += 1
        if kind in ('regressed', 'removed') and not quiet:
            where = 'удалён апстримом' if kind == 'removed' else f'было {b} -> стало {h}'
            print(f'{kind.upper()} {path}: {where}')
    markers = _marker_hits(head, root)
    for path, line in markers:
        if not quiet:
            print(f'МАРКЕР КОНФЛИКТА {path}:{line}')
    if not quiet:
        print(
            f'площадь: {sum(counts.values())} файлов (.ts/.tsx), якорей {total_base} -> {total_head}; '
            f'без потерь: {counts["kept"]}, прирост: {counts["added"]}, '
            f'потерь: {counts["regressed"]}, удалено апстримом: {counts["removed"]}, '
            f'без якорей: {counts["none"]}; маркеров конфликта: {len(markers)}'
        )
    return counts, len(markers)


def _marker_hits(head, root):
    """(файл, строка) для строк, начинающихся с `<<<<<<<`. Вывод `git grep -n`
    с ревизией имеет вид `ревизия:путь:номер:текст`, поэтому разбиение идёт с
    лимитом 3, а нечисловые номера отбрасываются.

    `check` здесь выключён намеренно: rc=1 у grep означает «совпадений нет», то
    есть чистый результат меры, а не отказ. Отказом являются только rc>=2
    (битая ревизия, не в git-дереве) — они поднимаются отдельно, иначе «пусто» и
    «не проверилось» сливаются в один зелёный прогон."""
    probe = subprocess.run(
        ['git', 'grep', '-n', '--no-color', '-e', '^<<<<<<<', head],
        cwd=root, capture_output=True, text=True,
        encoding='utf-8', errors='replace',
    )
    if probe.returncode > 1:
        raise RuntimeError(f'git grep не состоялся (rc={probe.returncode}): {probe.stderr.strip()}')
    hits = []
    for line in probe.stdout.splitlines():
        parts = line.split(':', 3)
        if len(parts) == 4 and parts[2].isdigit():
            hits.append((parts[1], int(parts[2])))
    return hits


def selftest(root):
    """Самопроверка: классификация, ловля маркера в начале строки и его же
    отбраковка в середине строки, плюс зелёный контрольный прогон на реальном
    дереве (база зафиксирована мержем 22.11)."""
    cases = [
        ((5, 5, True), 'kept', 'якорей столько же'),
        ((5, 7, True), 'added', 'локализации стало больше'),
        ((5, 2, True), 'regressed', 'часть вызовов потеряна'),
        ((5, 0, False), 'removed', 'файл удалён апстримом'),
        ((0, 0, True), 'none', 'форковых якорей не было'),
    ]
    failed = 0
    for args, want, label in cases:
        got = verdict(*args)
        if got != want:
            failed += 1
        print(f'selftest: {label:32} ждём {want:10} получено {got:10} {"ok" if got == want else "МЕРА ВРЁТ"}')
    marker_cases = [
        ('<<<<<<< HEAD\n', [1], 'маркер в начале строки'),
        ('const x = "<<<<<<< HEAD"\n', [], 'маркер внутри литерала — данные'),
        ('a\n=======\nb\n', [], 'разделитель `=======` мера не ищет'),
    ]
    for text, want, label in marker_cases:
        got = conflict_lines(text)
        if got != want:
            failed += 1
        print(f'selftest: {label:32} ждём {want} получено {got} {"ok" if got == want else "МЕРА ВРЁТ"}')
    anchor_cases = [
        ("const x = t('menu.save')", 1, 'вызов t()'),
        ("it('does a thing', async () => {})", 0, 'it() не является якорем'),
        ('render(<Trans i18nKey="a">x</Trans>)', 1, 'компонент Trans'),
        ('// l10n-ignore: имя процесса', 1, 'аннотация'),
        ('d.split(x)', 0, 'окончание .split( не является якорем'),
    ]
    for text, want, label in anchor_cases:
        got = anchors(text)
        if got != want:
            failed += 1
        print(f'selftest: {label:32} ждём {want} получено {got} {"ok" if got == want else "МЕРА ВРЁТ"}')
    real, marks = scan('d215cb8055', 'HEAD', root, quiet=True)
    ok = real['regressed'] == 0 and marks == 0
    if not ok:
        failed += 1
    print(
        f'selftest: контрольный прогон на дереве  regressed={real["regressed"]} '
        f'маркеры={marks} {"ok" if ok else "МЕРА ВРЁТ"}'
    )
    print(f'SELFTEST {"FAIL" if failed else "PASS"}')
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.')
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('--base', default='d215cb8055')
    parser.add_argument('--head', default='HEAD')
    args = parser.parse_args()
    root = os.path.abspath(args.root)
    if args.selftest:
        raise SystemExit(selftest(root))
    counts, markers = scan(args.base, args.head, root)
    raise SystemExit(1 if counts['regressed'] or markers else 0)


if __name__ == '__main__':
    main()
