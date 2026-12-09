import subprocess, sys, os, json

REPO = r'E:/tmp/xsw_rebase5'
BASE = '34b0f04'
LAYERS = [
    ('pr/1-daemon-rig', 'rebase/pr/1'),
    ('pr/2-packages-gui', 'rebase/pr/2'),
    ('pr/3-i18n-themes', 'rebase/pr/3'),
    ('pr/4-rig-ci-release', 'rebase/pr/4'),
    ('pr/5-donations', 'rebase/pr/5'),
]
SIBLINGS = {
    'pr/2-packages-gui': 'rebase/pr/1',
    'pr/3-i18n-themes': 'rebase/pr/2',
    'pr/4-rig-ci-release': 'rebase/pr/3',
    'pr/5-donations': 'rebase/pr/4',
}


def git(*a):
    return subprocess.run(['git', '-C', REPO] + list(a), capture_output=True).stdout.decode('utf-8', 'replace')


def numstat(rng):
    out = git('diff', '--numstat', *rng)
    add = dele = 0
    bins = []
    for line in out.splitlines():
        a, d, path = line.split('\t', 2)
        if a == '-' and d == '-':
            bins.append(path)
        else:
            add += int(a)
            dele += int(d)
    return len(out.splitlines()), add, dele, bins


rows = []
for name, branch in LAYERS:
    tip = git('rev-parse', branch).strip()
    short = git('rev-parse', '--short', tip).strip()
    prev = SIBLINGS.get(name)
    layer = numstat([prev, tip]) if prev else numstat([BASE, tip])
    cum = numstat([BASE, tip])
    commits_cum = int(git('rev-list', '--count', f'{BASE}..{tip}').strip())
    commits_layer = int(git('rev-list', '--count', f'{prev}..{tip}').strip()) if prev else commits_cum
    raw = git('log', f'--format=%x1e%ae%x1f%GS%x1f%B', f'{BASE}..{tip}')
    recs = [r for r in raw.split('\x1e') if r.strip()]
    sob = sum(1 for r in recs if 'Signed-off-by:' in r)
    author = sorted({r.split('\x1f')[0] for r in recs})
    gpg = sorted({r.split('\x1f')[1] for r in recs})
    rows.append(dict(name=name, branch=branch, tip=tip, short=short,
                     commits_layer=commits_layer, layer=layer,
                     commits_cum=commits_cum, cum=cum,
                     author=author, gpg=gpg, signed=f'{sob}/{len(recs)}',
                     ancestor=0 == subprocess.run(['git', '-C', REPO, 'merge-base', '--is-ancestor', BASE, tip]).returncode))
    print('%-20s tip %s  слой %3d комм %2dф +%5d/-%5d  кумул %3d комм %3dф +%6d/-%5d  SOB %s  base-ancestor=%s' % (
        name, short, commits_layer, layer[0], layer[1], layer[2],
        commits_cum, cum[0], cum[1], cum[2], rows[-1]['signed'], rows[-1]['ancestor']))
    if layer[3] or cum[3]:
        print('   бинарные пути: слой %s | кумулятив %s' % (layer[3] or '-', cum[3] or '-'))
    print('   author: %s ; %%G?=%s' % (','.join(author), ','.join(gpg)))

DEFAULT_OUT = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/measures/D35-cumulative-after-rebase.json'
out = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUT
json.dump(rows, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('записано:', out)
