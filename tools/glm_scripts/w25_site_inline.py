"""Собирает самодостаточный HTML-фрагмент статус-борда из файлов сайта.

usage: w25_site_inline.py <SITE_DIR> <OUT_HTML>

Инлайнит styles.css, data/registry.js и app.js в body-разметку index.html,
убирает внешние ссылки и оборачивает всё в один корневой div с префиксом
классов, чтобы фрагмент можно было показать как визуализацию диалога.
"""
import io
import os
import re
import sys


def read(path):
    return io.open(path, encoding='utf-8').read()


def scope(css):
    """Prefix every selector block with .freg so the fragment cannot style the host chat."""
    lines = []
    for raw in css.split('\n'):
        stripped = raw.strip()
        if not stripped or stripped.startswith('@') or not stripped.endswith('{'):
            lines.append(raw.rstrip())
            continue
        base = stripped[:-1].strip()
        if base == ':root' or base == 'body':
            lines.append('.freg {')
        elif base == '*':
            lines.append('.freg, .freg * {')
        else:
            prefixed = ', '.join(sel.strip() if sel.strip().startswith('.freg')
                                 else '.freg ' + sel.strip() for sel in base.split(','))
            lines.append(prefixed + ' {')
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    site, out = sys.argv[1], sys.argv[2]
    html = read(os.path.join(site, 'index.html'))
    css = read(os.path.join(site, 'styles.css'))
    data = read(os.path.join(site, 'data', 'registry.js'))
    app = read(os.path.join(site, 'app.js'))

    body = html[html.index('<body>') + len('<body>'):html.rindex('</body>')]
    body = re.sub(r'<a class="skip".*?</a>\s*', '', body, flags=re.S)
    body = re.sub(r'<script src="[^"]+"></script>\s*', '', body)
    body = re.sub(r'href="styles.css"', 'href="#"', body)

    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    fragment = (
        '<div class="freg">\n<style>\n' + scope(css) + '\n'
        '.freg { display: block; max-height: 78vh; overflow: auto;'
        ' border: 1px solid #263241; border-radius: 12px; }\n'
        '.freg .masthead, .freg main, .freg .colophon { max-width: none; }\n'
        '.freg .masthead { padding-top: var(--gap); }\n'
        '</style>\n' + body +
        '\n<script>\n' + data + '\n' + app + '\n</script>\n</div>\n')
    io.open(out, 'w', encoding='utf-8').write(fragment)
    print('WROTE %s bytes=%d' % (out.replace('\\', '/'), len(fragment.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
