import subprocess, sys

"""Проверка каждого буллета из xsw_pr_bodies_slim_2026-11-26.py по фактическому дереву слоя.

Каждая находка - либо git grep по конкретному ref, либо git log по диапазону слоя. Ничего не
доказывается «по памяти»: если носитель не найден в этом слое, буллет враньё.
"""

REPO = r'E:/eXample/Documents/Source/Github/Fork/xswitcher'
TIPS = {'p1': 'rebase/pr/1', 'p2': 'rebase/pr/2', 'p3': 'rebase/pr/3',
        'p4': 'rebase/pr/4', 'p5': 'rebase/pr/5'}
BASE = '34b0f04'


def git(*a):
    r = subprocess.run(['git', '-c', 'core.quotepath=false', '-C', REPO] + list(a),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout, r.stderr


def hit(ref, pat, paths=None):
    # `--` обязателен: без него git пытается разобрать путь как ревизию и падает молча, если этого
    # файла нет в рабочем дереве main (а rc там не ноль, и пустой вывод = не «не найдено», а «не запустилось»).
    args = ['grep', '-l', '-E', pat, ref] + (['--', paths] if paths else [])
    rc, out, err = git(*args)
    if rc > 1:
        raise SystemExit('git grep %s %s упал rc=%d: %s' % (ref, paths, rc, err.strip()[:200]))
    return [l.split(':', 1)[1] for l in out.split('\n') if l]


def exists(ref, path):
    rc, out, _ = git('cat-file', '-e', '%s:%s' % (ref, path))
    return rc == 0


def in_layer(layer_from, layer_to, pathglob):
    rc, out, _ = git('log', '--oneline', '%s..%s' % (layer_from, layer_to), '--', pathglob)
    return [l for l in out.split('\n') if l]


print('=== слой pr/1 (база %s -> tip %s) ===' % (BASE, TIPS['p1']))
print('stand/apt-deps.txt в дереве:', exists(TIPS['p1'], 'stand/apt-deps.txt'))
print('bridge.c:', exists(TIPS['p1'], 'stand/bridge.c'))
print('err.Error():', hit(TIPS['p1'], r'err\.Error\(\)', 'src/xswitcher.go'))
print('watcher error: %v:', hit(TIPS['p1'], r'watcher error: %v', 'src/xswitcher.go'))
print('default:"8":', hit(TIPS['p1'], r'default:"8"', 'src/xswitcher.go'))
print('return после LookupGroup (блок):', hit(TIPS['p1'], r'LookupGroup', 'src/xswitcher.go'))
print('SYSLOG в слое pr/1:', len(hit(TIPS['p1'], r'SYSLOG|log/syslog', 'src/')))
print('logwriter_test.go:', exists(TIPS['p1'], 'src/logwriter_test.go'))
print('счётчик клавиатур стенда:', hit(TIPS['p1'], r'rig|virtual|RIG_', 'src/xswitcher.go')[:3])

print()
print('=== слой pr/2 (%s -> %s) ===' % (TIPS['p1'], TIPS['p2']))
for p in ['packaging/systemd/user/xswitcher.service', 'cmd/gui/main.go', 'src/handover.go']:
    print('%s в дереве:' % p, exists(TIPS['p2'], p))
print('fyne в go.mod слоя pr/2:', hit(TIPS['p2'], r'fyne\.io/fyne', 'go.mod'))
print('ipc_*_syslog в handover.go:', hit(TIPS['p2'], r'ipc_[a-z_]*syslog', 'src/handover.go'))

print()
print('=== слой pr/3 (%s -> %s) ===' % (TIPS['p2'], TIPS['p3']))
for p in ['internal/l10n/l10n.go', 'internal/l10n/locales/en.json', 'cmd/gui/theme.go']:
    print('%s в дереве:' % p, exists(TIPS['p3'], p))
print('cmd/daemon/main.go в дереве pr/3 (должно быть False):', exists(TIPS['p3'], 'cmd/daemon/main.go'))
print('коммиты слоя, трогавшие cmd/daemon:', in_layer(TIPS['p2'], TIPS['p3'], 'cmd/daemon/*')[:3])
print('daemon.ipc_shutting_down в каталогах pr/3:', hit(TIPS['p3'], r'ipc_shutting_down', 'internal/l10n/locales/en.json'))
print('Language в конфиге:', len(hit(TIPS['p3'], r'Language', 'internal/')))

print()
print('=== слой pr/4 (%s -> %s) ===' % (TIPS['p3'], TIPS['p4']))
for p in ['.github/workflows/ci.yml', '.github/workflows/release.yml',
          '.github/workflows/stand.yml', '.goreleaser.yaml']:
    print('%s в дереве:' % p, exists(TIPS['p4'], p))
print('upload-artifact в release.yml:', hit(TIPS['p4'], r'upload-artifact@v4', '.github/workflows/release.yml'))
print('bin/xswitcher в дереве pr/4 (должно быть False):', exists(TIPS['p4'], 'bin/xswitcher'))
print('govulncheck в ci.yml:', hit(TIPS['p4'], r'govulncheck', '.github/workflows/ci.yml'))
print('toolchain в go.mod:', hit(TIPS['p4'], r'^toolchain', 'go.mod'))
print('go 1.26 в go.mod:', hit(TIPS['p4'], r'^go 1\.26', 'go.mod'))
print('Restart=always в юните:', hit(TIPS['p4'], r'^Restart=always', 'packaging/systemd/user/xswitcher.service'))
print('Restart=on-failure в юните (должно быть пусто):',
      hit(TIPS['p4'], r'^Restart=on-failure', 'packaging/systemd/user/xswitcher.service'))
print('ноль-выходы демона в src/:', git('grep', '-c', 'os.Exit(0)', TIPS['p4'], '--', 'src/')[1].strip().replace('\n', ' | '))

print()
print('=== слой pr/5 (%s -> %s) ===' % (TIPS['p4'], TIPS['p5']))
rc77, out77, err77 = git('grep', '-n', '-E', r'^github:', TIPS['p5'], '--', '.github/FUNDING.yml')
print('FUNDING.yml github-строка:', out77.strip() if rc77 == 0 else 'rc=%d %s' % (rc77, err77.strip()[:120]))
for p in ['.github/wallets.md']:
    print('%s в дереве:' % p, exists(TIPS['p5'], p))
print('DonateURL:', hit(TIPS['p5'], r'DonateURL', 'internal/about/info.go'))
print('about.donate в каталогах:', hit(TIPS['p5'], r'"about\.donate"', 'internal/l10n/locales/'))
print('journalctl в SECURITY.md:', hit(TIPS['p5'], r'journalctl --user -u xswitcher', 'SECURITY.md'))
print('syslog в SECURITY.md (упоминание только как отрицание «has no syslog»):',
      hit(TIPS['p5'], r'syslog|/dev/log', 'SECURITY.md'))
# после складки SECURITY.md принадлежит слою pr/4, а не pr/5: буллет в теле #19 стоит проверять по
# диффу своего слоя, а не по дереву tip - в дереве он есть у обоих.
print('коммиты слоя pr/4, трогавшие SECURITY.md:', in_layer(TIPS['p3'], TIPS['p4'], 'SECURITY.md')[:3])
print('коммиты слоя pr/5, трогавшие SECURITY.md (после складки пусто):',
      in_layer(TIPS['p4'], TIPS['p5'], 'SECURITY.md')[:3])
print('обещание syslog в SECURITY.md слоя pr/4 (должно быть пусто):',
      hit(TIPS['p4'], r'goes to syslog|falls back to stderr', 'SECURITY.md'))
print('## Support в README:', hit(TIPS['p5'], r'^## Support', 'README.md'))
