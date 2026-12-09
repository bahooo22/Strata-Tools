import json, os, re, subprocess, sys

"""Сжатые тела PR для серии после перебазы на 34b0f04.

Все числа читаются из JSON-меры `xsw_series_measures_after_rebase_2026-11-26.py`, ни одного числа с
памяти. Каждый буллет предварительно сверен с деревом своего слоя меркой
xsw_bullets_verify_2026-11-26.py + D40-layer-paths.txt; то, что та мерка не подтвердила, в
тела не попадает. Режимы:
  python xsw_pr_bodies_slim_2026-11-26.py --meas <json> --write -- записать pr-bodies/pr1..pr5.md
  python xsw_pr_bodies_slim_2026-11-26.py --meas <json> --check -- сверить с диском, ничего не писать
--meas обязателен: зашитый путь указывал на снимок D93 (tips до складки SECURITY.md), и прогон после
очередной складки молча вернул бы в тела старые sha слоёв и старое число файлов pr/5. Tip каждой строки
меры сверяется с живой веткой; при расхождении скрипт падает до записи.
Гейт длины: каждая строка тела обязана уложиться в LIMIT строк, иначе скрипт падает.
"""

REPO = r'E:/eXample/Documents/Source/Github/Fork/xswitcher'
MEAS = None
OUT = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/pr-bodies'
FORK = 'bahooo22/xswitcher'
BASE = '34b0f04'
LIMIT = 30
HASHES = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt'


def gate_run(name):
    """Строка гейта этого слоя из канона: (ветка, run id, workflow, url).

    Тело PR обязано ссылаться на уже существующий прогон: до пула в нём была фраза-обещание «run link is
    added after the push», и после пула она превратилась бы в утверждение, которое автор ревью не может
    проверить. Если строки run в каноне нет, генератор падает, а не пишет обещание.
    """
    layer = name.split('/')[1][0]
    branch = 'feature/pr-%s-verify' % layer
    for line in open(HASHES, encoding='utf-8'):
        m = re.match(r'^\s+%s run (\d+) workflow=(\S+); head_sha=[0-9a-f]{7}; (\S+)\s*$' % branch, line)
        if m:
            return branch, m.group(1), m.group(2), m.group(3)
    raise SystemExit('ПРЕКРАТИНО: в %s нет строки run для %s - тело ссылалось бы на несуществующий прогон'
                     % (HASHES, branch))



def git(*a):
    r = subprocess.run(['git', '-c', 'core.quotepath=false', '-C', REPO] + list(a),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('git %s -> rc=%d %s' % (' '.join(a), r.returncode, r.stderr[:300]))
    return r.stdout


WRITE = '--write' in sys.argv
CHECK = '--check' in sys.argv
if WRITE == CHECK:
    raise SystemExit('ПРЕКРАТИНО: нужен ровно один режим - --write или --check')
if '--meas' not in sys.argv:
    raise SystemExit('ПРЕКРАТИНО: нужен --meas <json> с живой мерой')
MEAS = sys.argv[sys.argv.index('--meas') + 1]
if not os.path.exists(MEAS):
    raise SystemExit('ПРЕКРАТИНО: файла меры нет: %s' % MEAS)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

_rows = json.load(open(MEAS, encoding='utf-8'))
stale = ['%s: мера %s, живая ветка %s' % (r['name'], r['short'],
                                          git('rev-parse', r['branch']).strip()[:7])
         for r in _rows if git('rev-parse', r['branch']).strip() != r['tip']]
if stale:
    raise SystemExit('ПРЕКРАТИНО: мера %s отстаёт от веток:\n  %s' % (MEAS, '\n  '.join(stale)))
rows = {r['name']: r for r in _rows}

LAYERS = [
    ('pr/1-daemon-rig', '#16', 'ready'),
    ('pr/2-packages-gui', '#17', 'draft'),
    ('pr/3-i18n-themes', '#18', 'draft'),
    ('pr/4-rig-ci-release', '#19', 'draft'),
    ('pr/5-donations', '#20', 'draft'),
]

TITLES = {
    'pr/1-daemon-rig': 'Fix the daemon switch/retype path and add an evdev+X11 test rig',
    'pr/2-packages-gui': 'Add the Fyne GUI over the daemon IPC and split config, hotkeys, autoreplace out of main',
    'pr/3-i18n-themes': 'Localise the GUI and the daemon answers, and add a custom theme system',
    'pr/4-rig-ci-release': 'Add CI, goreleaser packaging and a GUI stand, and scrub the shipped ownership metadata',
    'pr/5-donations': 'Donation links only - a request, nothing depends on it',
}

BULLETS = {
    'pr/1-daemon-rig': [
        '`src/xswitcher.go`: one reader per `/dev/input` node path - a recreated node left two readers alive, so every key reached the state machine twice and `RetypeWord` leaked its own trigger.',
        '`wordLayout` records the XKB group the last word character was typed in, so the replay uses the layout the text actually came from (issue #14) instead of whatever group is active at replay time.',
        'four stdout fixes `34b0f04` did not cover: `err.Error()` used as a value, the `LookupGroup` error branch falling through with a nil group, a `Printf` with no verb, and an unparseable `SeqLength` struct tag.',
        '`stand/`: the container rig - Dockerfile, host setup, `run-stand.sh`, `sniff.py`, `source_key.py`, `mkwin.c`/`xgroup.c` - and `exec/exec_test.go`.',
        'nine new `src/*_test.go` over the switch, retype, action-cap and sequence-tail paths.',
    ],
    'pr/2-packages-gui': [
        '`cmd/gui/`: the Fyne window, tray, status line, About tab and the editors for actions, action keys, templates, auto-replace, autodetect, sounds, diary, window classes and hotkeys.',
        '`internal/`: `config` (parse/write with a round-trip test), `ipc` (client, protocol, server), `autodetect` with an en/ru corpus, `diary`, `sounds`, `about`.',
        'extracted out of `src/xswitcher.go` into their own files: `hotkeys.go`, `autoreplace.go`, `autodetect.go`, `handover.go`, `notify.go`.',
        'this is the branch that adds a dependency: `fyne.io/fyne/v2` enters `go.mod` here.',
    ],
    'pr/3-i18n-themes': [
        '`internal/l10n`: a resolver over `go-i18n` with no Fyne import, so the daemon localises its own answers; `completeness_test.go` guards the en/ru key sets, the plural forms and the placeholders.',
        '`watchInputDevices` returns when the watcher channel is closed instead of spinning and printing while `main()` unwinds; covered by `src/watchdevices_test.go`.',
        'every `cmd/gui/` editor and `src/` message goes through a key; the interface language is persisted as `[GUI] Language` with the OS locale as default.',
        '`internal/theme`: user themes and the palette the README describes.',
        'removes the dead `cmd/daemon/main.go` stub together with the catalogue key it orphaned.',
    ],
    'pr/4-rig-ci-release': [
        '`.github/workflows/`: `ci.yml` (gofmt, build, `go vet`, tests, govulncheck, a YAML parse step, a build-stamp check), `release.yml` and `stand.yml`.',
        '`.goreleaser.yaml`: deb, rpm and tar.gz for amd64/arm64; `packaging/` brings the post-install script and the systemd user unit.',
        'The unit restarts on success (`Restart=always`): `Respawn()` and the IPC reload hand the socket to a child and exit 0, so with `Restart=on-failure` a reload leaves the unit inactive and the control-group kill takes the child it just handed the socket to - read from the code, not reproduced under a live systemd.',
        '`release.yml` ends with an `upload-artifact@v4` step over `dist/**` and `if-no-files-found: error`, so a `--skip=publish` dry-run still leaves something to look at.',
        'the GUI stand: `stand/bridge.c`, `Dockerfile.gui`, `gui-stand.sh`, `apt-deps.txt`, `tests/physical_input_test.py` and `tests/gui_xdotool_test.py`.',
        'ownership scrub of what ships in the packages: no `vendor` person, `homepage` and `Documentation=` on `ds-voix/xswitcher`, reports routed through `SECURITY.md`, and the tracked `bin/xswitcher` binary removed.',
        'the log paragraph of `SECURITY.md` matches the tree it ships in: the daemon has no syslog backend since `34b0f04`, so the packaged unit is read with `journalctl --user -u xswitcher`.',
        '`go.mod` gets `go 1.26.0` and `toolchain go1.26.11`, because govulncheck was red on this tree before the pin (GO-2026-6859, fixed in `net/http` 1.26.11).',
    ],
    'pr/5-donations': [
        '`.github/FUNDING.yml`: `github: [ds-voix]` stays, so the Sponsor button still points at the project; our channels are only added under `custom:`.',
        '`.github/wallets.md`, `DonateURL` in `internal/about/info.go`, the Donate row in the About tab, one `about.donate` key per catalogue, a `## Support` section in the README.',
    ],
}

WHY = {
    'pr/1-daemon-rig': 'Why: the double-switch failure needs a real evdev device to reproduce, so the rig and the fix arrive together.',
    'pr/2-packages-gui': 'Why: the daemon had no way to edit its own config; the IPC boundary keeps the two halves separable.',
    'pr/3-i18n-themes': 'Why: strings were hard-coded in English, which also blocked localising the answers the daemon sends back.',
    'pr/4-rig-ci-release': 'Why: the repository has no workflow at all, so none of the above is checkable without a runner definition.',
    'pr/5-donations': 'Why: a request, not a condition - merge the four under it and drop this one, everything still builds.',
}


def bullet_lines(name):
    return ['- ' + b for b in BULLETS[name]]


def body(name, pr, state, pos):
    r = rows[name]
    a = []
    a.append('# ' + TITLES[name])
    a.append('')
    a.append('Stack position %d of 5 (%s), rebased onto `ds-voix/xswitcher` `main` at `%s`: every commit here'
             % (pos, state, BASE))
    a.append('descends from it, so the branch merges without a manual rebase.')
    a.append('')
    a.append('Layer `%s...%s` ([diff](https://github.com/%s/compare/%s...%s)): %d %s, %d %s, +%d/-%d.'
             % (r['layer_base_short'], r['short'], FORK, r['layer_base_short'], r['short'],
                r['commits_layer'], 'commit' if r['commits_layer'] == 1 else 'commits',
                r['layer'][0], 'file' if r['layer'][0] == 1 else 'files',
                r['layer'][1], r['layer'][2]))
    a.append('Cumulative against `main`: %d %s, %d %s, +%d/-%d.'
             % (r['commits_cum'], 'commit' if r['commits_cum'] == 1 else 'commits',
                r['cum'][0], 'file' if r['cum'][0] == 1 else 'files', r['cum'][1], r['cum'][2]))
    a.append('')
    a.append('## What is in here')
    a.append('')
    a.extend(bullet_lines(name))
    a.append('')
    a.append(WHY[name])
    a.append('')
    a.append('## Checks')
    a.append('')
    if name == 'pr/1-daemon-rig':
        a.append('- The syslog wrapper is gone with this rebase: the layer carries no `/dev/log` code, no')
        a.append('  breadcrumb calls and no catalogue keys for them.')
    a.append('- Every commit in the range carries `Signed-off-by` (%s), same author address as the tip.' % r['signed'])
    branch, run, workflow, url = gate_run(name)
    a.append('- Fork runs of `%s` are the only green here: `main` upstream has no workflows.' % workflow)
    a.append('- Gate run for this head: [%s run %s](%s).' % (branch, run, url))
    a.append('')
    a.append('One stack, five branches: the diff of a draft above another includes the layers below until they')
    a.append('merge, so review the range in the compare link above - that is the part belonging to this branch.')
    return '\n'.join(a) + '\n'


def enrich():
    prev = BASE
    for name, _, _ in LAYERS:
        rows[name]['layer_base_short'] = prev
        prev = rows[name]['short']


def main():
    enrich()
    check = '--check' in sys.argv
    if not check:
        os.makedirs(OUT, exist_ok=True)
    bad = 0
    for i, (name, pr, state) in enumerate(LAYERS, 1):
        text = body(name, pr, state, i)
        n = len(text.rstrip('\n').split('\n'))
        longest = max(len(l) for l in text.split('\n'))
        path = os.path.join(OUT, 'pr%d.md' % i)
        if check:
            disk = open(path, encoding='utf-8').read() if os.path.exists(path) else ''
            status = 'совпало' if disk == text else 'РАСХОЖДЕНИЕ'
            bad += disk != text
        else:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
            status = 'записано'
        print('%s (%s): строк %d/%d, самая длинная %d, %s' % (path, pr, n, LIMIT, longest, status))
        if n > LIMIT:
            print('   ПРЕВЫШЕН ЛИМИТ')
            bad += 1
    print('итог:', 'чисто' if not bad else 'проблем %d' % bad)
    return 1 if bad else 0


sys.exit(main())
