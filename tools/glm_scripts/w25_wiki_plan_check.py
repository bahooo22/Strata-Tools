"""Проверяет .qoder/repowiki/wiki_plan.yaml: схема, лимиты и существование упомянутых путей.

usage: w25_wiki_plan_check.py <PROJECT_ROOT> <PLAN_YAML>

Мерки: version == 1; notes <= 50 на домен; documents <= 500; title/author <= 100;
hints/template <= 5000; text/goal <= 10000. Каждый токен пути в тексте плана
(содержит '/' и не начинается с http) проверяется на существование под PROJECT_ROOT.
Вердикт: PLAN OK (paths=N) или PLAN FAIL с перечнем нарушений.
"""
import io
import os
import re
import sys

LIMITS = {'title': 100, 'author': 100, 'hints': 5000, 'template': 5000,
          'text': 10000, 'goal': 10000}
TOKEN = re.compile(r'[\w./-]*[\w-]/[\w./-]*')
# путь плана = токен с расширением исходника/документа, начинающийся с корневого каталога проекта
ROOT_DIRS = ('feature-registry-site', 'tmp', 'engine', 'docs', 'tools', 'artifacts',
             'harness', 'tests', 'third_party')
EXTENSIONS = ('.py', '.md', '.json', '.js', '.html', '.css', '.hpp', '.h', '.cpp',
              '.cu', '.yaml', '.yml', '.mjs', '.sh', '.bat')


def looks_like_path(token):
    return token.split('/')[0] in ROOT_DIRS and token.endswith(EXTENSIONS)


def flatten(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [x for v in value.values() for x in flatten(v)]
    if isinstance(value, list):
        return [x for v in value for x in flatten(v)]
    return []


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    root, plan = sys.argv[1], sys.argv[2]
    try:
        import yaml
    except ImportError:
        print('PLAN FAIL: PyYAML недоступен - структура плана не проверена')
        return 2
    raw = io.open(plan, encoding='utf-8').read()
    try:
        data = yaml.safe_load(raw)
    except Exception as err:
        print('PLAN FAIL: YAML не читается: %s' % err)
        return 1
    problems = []
    if not isinstance(data, dict):
        print('PLAN FAIL: корневой узел не mapping')
        return 1
    if data.get('version') != 1:
        problems.append('version != 1 (%r)' % data.get('version'))

    for domain in ('repowiki', 'knowledgecard'):
        block = data.get(domain) or {}
        notes = block.get('notes') or []
        if len(notes) > 50:
            problems.append('%s.notes: %s > 50' % (domain, len(notes)))
        for idx, note in enumerate(notes):
            if not isinstance(note, dict) or not str(note.get('text', '')).strip():
                problems.append('%s.notes[%d]: пусто или не mapping' % (domain, idx))
                continue
            for field, limit in LIMITS.items():
                if field in note and len(str(note[field])) > limit:
                    problems.append('%s.notes[%d].%s: %d > %d'
                                    % (domain, idx, field, len(str(note[field])), limit))

    documents = (data.get('repowiki') or {}).get('documents') or []
    if len(documents) > 500:
        problems.append('documents: %d > 500' % len(documents))
    titles = set()
    for doc in documents:
        title = str(doc.get('title', ''))
        titles.add(title)
        if not title:
            problems.append('documents: пустой title')
        if not str(doc.get('goal', '')).strip():
            problems.append('documents[%s]: пустой goal' % title)
        for field, limit in LIMITS.items():
            if field in doc and len(str(doc[field])) > limit:
                problems.append('documents[%s].%s: %d > %d'
                                % (title, field, len(str(doc[field])), limit))
        parent = doc.get('parent')
        if parent and parent not in titles:
            problems.append('documents[%s]: parent %r объявлен позже или отсутствует' % (title, parent))

    paths = set()
    for token in flatten([v for k, v in data.items() if k != 'version']):
        for cand in TOKEN.findall(token):
            cand = cand.strip('.,;:')
            if cand.startswith(('http', 'www.')) or cand.startswith('-'):
                continue
            if looks_like_path(cand):
                paths.add(cand)
    missing = sorted(p for p in paths if not os.path.exists(os.path.join(root, p.replace('/', os.sep))))
    return finish(problems, paths, missing)


def finish(problems, paths, missing):
    for path in sorted(missing):
        problems.append('путь не найден: %s' % path)
    if problems:
        print('PLAN FAIL (%d)' % len(problems))
        for problem in problems:
            print(' - %s' % problem)
        return 1
    print('PLAN OK (paths=%d, notes in range, documents in range)' % len(paths))
    return 0


if __name__ == '__main__':
    sys.exit(main())
