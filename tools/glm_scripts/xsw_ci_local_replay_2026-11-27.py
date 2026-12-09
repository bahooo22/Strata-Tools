# -*- coding: utf-8 -*-
"""Локальный прогон шагов ci.yml на деревьях серии (носитель D121).

Вопрос владельца: «проверь, чтобы ci.yml в actions github работало». Actions после пула запускает этот
же набор команд, но по одному ref'у за раз; здесь те же команды идут по всем пяти новым tips и по базе
34b0f04 в контейнере стенда (go1.26.10), поэтому находка видна ДО пула, а не после красного галочника.

Что именно повторяется из `.github/workflows/ci.yml`:
  - «workflow files parse as YAML»  -> yaml.safe_load по всем workflow-файлам дерева + .goreleaser.yaml;
  - «System dependencies»           -> список stand/apt-deps.txt сверяется с хардкод-копией в
                                       ci-verify.yml (носители pr/1..pr/3), расхождение = дрейф;
  - «gofmt»                          -> gofmt -l по тому же списку путей (git ls-tree .go), на точных
                                       байтах коммита (в блобах CR нет, eol=lf - проверено префлайтом);
  - «go build / vet / test»          -> те же три команды;
  - «build stamp matches this commit»-> та же команда сборки с -ldflags и чтение --version.

Режимы:
  --quick  префлайт + YAML + дрейф зависимостей + gofmt + контрпроверка (без компиляции)
  --full   то же плюс build/vet/test/штамп для ref'ов из --refs (по умолчанию pr/2 и pr/4)
  --selftest контрпроверка: испорченный файл обязан дать находку, иначе мерка пуста

Канон ref'ов читается из hashes.txt, а не зашит: зашитые sha переживали складки молча.
"""
import os
import re
import subprocess
import sys

REPO = 'E:/eXample/Documents/Source/Github/Fork/xswitcher'
HASHES = r'E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt'
GATE = 'E:/tmp/xsw-gate-2026-11-27/d121'
CACHE = 'E:/tmp/xsw-gate-2026-11-27/d121-cache'
IMAGE = 'xswitcher-stand:latest'
BASE = '34b0f04'
MODE = [a for a in sys.argv[1:] if a in ('--quick', '--full', '--selftest', '--vuln', '--harness')]

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if len(MODE) != 1:
    raise SystemExit('ПРЕКРАТИНО: нужен ровно один режим - --quick, --full, --vuln, --harness '
                     'или --selftest')


def git(*a):
    r = subprocess.run(['git', '-C', REPO] + list(a), capture_output=True)
    if r.returncode:
        raise SystemExit('git %s -> rc=%d %s' % (' '.join(a), r.returncode,
                                                 r.stderr.decode('utf-8', 'replace')[:200]))
    return r.stdout.decode('utf-8', 'replace')


HARNESS = 'E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/ci-run-blocks-harness.py'
# Шаги, неотделимые от раннера: apt и python3-yaml ставятся на ubuntu-24.04, а в образе стенда их
# уже нет в том же виде. YAML-шаг закрыт меркой D121 на хосте, «System dependencies» - сверкой
# apt-deps.txt с хардкод-копией в том же D121.
SKIP_STEPS = 'System dependencies,system dependencies,workflow files parse as YAML'


def docker(cmd, timeout=3600, mounts=None, env=None):
    os.makedirs(GATE, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    vols = ['-v', '%s:/work' % GATE, '-v', '%s:/gocache' % CACHE]
    for host, inside in (mounts or []):
        vols += ['-v', '%s:%s' % (host, inside)]
    p = subprocess.run(['docker', 'run', '--rm'] + vols +
                       ['-w', '/work'] + ['-e', 'HOME=/gocache'] +
                       sum([['-e', kv] for kv in (env or [])], []) +
                       [IMAGE, 'bash', '-lc',
                        'export PATH=$PATH:/usr/local/go/bin; ' + cmd],
                       capture_output=True, timeout=timeout)
    out = p.stdout.decode('utf-8', 'replace') + p.stderr.decode('utf-8', 'replace')
    return p.returncode, out


def harness_gate(ref, wf, toolchain):
    """Исполнить `run:`-блоки настоящего workflow-файла ровно тем способом, каким их запускает Actions.

    Дерево materialize()-ом (байты коммита) монтируется в /w, поверх него заводится временный git-реп:
    блок gofmt берёт список из `git ls-files`, а блок штампа - из `git rev-parse HEAD`, и без репа оба
    мерили бы пустоту вместо гейта. Тулчейн берётся тот, который ставит setup-go по go.mod этого ref'а.
    """
    d, _ = materialize(ref)
    gotool = [l for l in git('show', '%s:go.mod' % ref).splitlines() if l.startswith('go ')]
    print('  ref %s: workflow %s, go.mod требует %s, прогон с GOTOOLCHAIN=%s'
          % (ref, wf, gotool or 'НЕТ СТРОКИ go', toolchain or 'auto (унаследован от образа)'))
    cmd = ("git -C /w init -q && git -C /w add -A && "
           "git -C /w -c user.email=h@l -c user.name=h commit -qm harness >/dev/null && "
           "{ python3 /scripts/ci-run-blocks-harness.py /w/%s '%s'; } > /tmp/h.log 2>&1; rc=$?; "
           "cat /tmp/h.log; echo \"HRC=$rc\"" % (wf, SKIP_STEPS))
    env = ['GOTOOLCHAIN=%s' % toolchain] if toolchain else []
    rc, out = docker(cmd, timeout=5400,
                     mounts=[(d, '/w'), (os.path.dirname(HARNESS), '/scripts')], env=env)
    for line in out.splitlines():
        print('    ', line[:200].encode('ascii', 'backslashreplace').decode('ascii'))
    mark = [l for l in out.splitlines() if l.startswith('HRC=')]
    return (mark[-1][4:] if mark else 'НЕТ МЕТКИ (docker rc=%d)' % rc), out


def sha_of(ref):
    out = git('rev-parse', '%s^{commit}' % ref).strip()
    if len(out) != 40:
        raise SystemExit('ПРЕКРАТИНО: %s не разрешается в коммит (git rev-parse отдал %r) - шаг мерял бы '
                         'не то дерево' % (ref, out[:60]))
    return out[:7]


def slug(ref):
    """Имя каталога дерева. Суффикс с коммитом обязателен: до правки 2026-11-27 ключом было голое имя
    ref'а, и после того как ветки pr/* сдвинулись на новый канон, шаг «gofmt» читал распакованное РАНЬШЕ
    дерево (12 файлов вместо 11 в замере D162) - stamp по имени совпадал, и переразпаковки не случалось.
    """
    base = ref.replace('/', '_').replace('#', '')
    return base if re.fullmatch(r'[0-9a-f]{7,40}', ref) else '%s-%s' % (base, sha_of(ref))


def materialize(ref):
    """Дерево ref'а ТОЧНЫМИ байтами коммита; возвращает (каталог, список .go-путей).

    git archive не годится: под core.autocrlf=true он применяет eol-конверсию, и в pr/1..pr/3, где *.go
    ещё не закреплены в .gitattributes, на диск ложатся CRLF - мерка тогда показывает «весь дерево не по
    gofmt» (замеры 25/25, 72/72, 82/82), чего на linux-раннере нет. Берём blob'ы напрямую и проверяем,
    что CR в дереве нуля, иначе прогон не считается.
    """
    d = os.path.join(GATE, slug(ref))
    names = [x for x in git('ls-tree', '-r', '--name-only', ref).splitlines() if x.endswith('.go')]
    allp = [x for x in git('ls-tree', '-r', '--name-only', ref).splitlines() if x]
    stamp = os.path.join(d, '.d121-ok')
    want = sha_of(ref)
    if os.path.exists(stamp) and open(stamp).read().strip() == want:
        return d, names
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    for path in allp:
        r = subprocess.run(['git', '-C', REPO, 'cat-file', 'blob', '%s:%s' % (ref, path)], capture_output=True)
        if r.returncode:
            raise SystemExit('git cat-file blob %s:%s упал' % (ref, path))
        full = os.path.join(d, path.replace('/', os.sep))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'wb') as f:
            f.write(r.stdout)
    cr = sum(open(os.path.join(root, f), 'rb').read().count(bytes([13]))
             for root, _, fs in os.walk(d) for f in fs if f.endswith('.go'))
    if cr:
        raise SystemExit('ПРЕКРАТИНО: в распакованном дереве %s есть %d CR - байты не из коммита' % (ref, cr))
    on_disk = sum(1 for root, _, fs in os.walk(d) for f in fs if f.endswith('.go'))
    if on_disk != len(names):
        raise SystemExit('ПРЕКРАТИНО: распаковано .go-файлов %d, а в дереве %d - носитель неполный'
                         % (on_disk, len(names)))
    open(stamp, 'w').write(want)
    return d, names


def canon():
    tips, gates = {}, {}
    cur = None
    for line in open(HASHES, encoding='utf-8'):
        m = line.strip().split()
        if len(m) >= 3 and m[1] == 'tip' and len(m[2]) == 7:
            cur = m[0]
            live = git('rev-parse', cur).strip()[:7]
            if live != m[2]:
                raise SystemExit('ПРЕКРАТИНО: hashes.txt %s = %s, живая ветка %s - канон устарел'
                                 % (cur, m[2], live))
            tips[cur] = m[2]
        elif cur and 'head_sha' in line:
            gates[cur] = line.split()[-1][:7]
    if len(tips) != 5 or len(gates) != 5:
        raise SystemExit('ПРЕКРАТИНО: из hashes.txt прочитано tips %d, гейтов %d (надо 5 и 5)'
                         % (len(tips), len(gates)))
    return tips, gates


def gofmt_list(ref):
    _, names = materialize(ref)
    rc, out = docker('cd %s && bad=$(gofmt -l %s); echo "RC=$?"; [ -n "$bad" ] && echo "$bad"'
                     % (slug(ref), ' '.join("'" + n + "'" for n in names)))
    lines = [l for l in out.split('\n') if l.strip()]
    rc_line = [l for l in lines if l.startswith('RC=')]
    if not rc_line:
        raise SystemExit('ПРЕКРАТИНО: gofmt по %s не вернул метку RC - прогон не состоялся:\n%s' % (ref, out[:300]))
    bad = [l.strip() for l in lines if not l.startswith('RC=') and l.endswith('.go')]
    return rc_line[0][3:] == '0', bad, len(names)


def yaml_step(ref):
    d, _ = materialize(ref)
    import yaml
    files = []
    wdir = os.path.join(d, '.github', 'workflows')
    if os.path.isdir(wdir):
        files += [os.path.join(wdir, f) for f in sorted(os.listdir(wdir)) if f.endswith(('.yml', '.yaml'))]
    gr = os.path.join(d, '.goreleaser.yaml')
    if os.path.exists(gr):
        files.append(gr)
    bad = []
    for f in files:
        try:
            yaml.safe_load(open(f, encoding='utf-8'))
        except Exception as e:
            bad.append('%s: %s' % (os.path.basename(f), str(e).split('\n')[0][:90]))
    return len(files), bad


def deps_drift(ref):
    d, _ = materialize(ref)
    deps_path = os.path.join(d, 'stand', 'apt-deps.txt')
    ci = os.path.join(d, '.github', 'workflows', 'ci.yml')
    out = []
    if os.path.exists(deps_path):
        entries = [l.strip() for l in open(deps_path, encoding='utf-8')
                   if l.strip() and not l.startswith('#')]
        out.append('apt-deps.txt: %d непустых непарных строк' % len(entries))
    else:
        out.append('apt-deps.txt: в дереве отсутствует')
    if os.path.exists(ci):
        text = open(ci, encoding='utf-8').read()
        out.append('ci.yml читает apt-deps.txt: %s' % ('да' if 'stand/apt-deps.txt' in text else 'НЕТ'))
    return out


def full_gate(ref):
    # Команды ci.yml идут одна за другой, но rc каждой снимается ДО хвоста вывода: `cmd | tail; echo $?`
    # вернул бы код tail, и красное стало бы зелёным.
    # Дерево обязано быть распакованным именно под этим именем: в первом прогоне D123 шаг шёл по
    # sha-имени, которого в GATE не было (материализация вызывается только YAML- и gofmt-шагами по
    # именам веток), и четыре шага слоя pr/4 отчитались как cd: No such file or directory.
    materialize(ref)
    has_stamp = '--version' in git('show', '%s:src/xswitcher.go' % ref)
    cmds = [
        ('go build ./src', 'go build -o /tmp/xswitcher ./src/'),
        ('go vet ./...', 'go vet ./...'),
        ('go test -count=1 ./...', 'go test -count=1 ./...'),
    ]
    if has_stamp:
        cmds.append(('stamp', 'go build -ldflags "-s -w -X xswitcher/internal/about.Version=v -X '
                              'xswitcher/internal/about.Commit=%s" -o /tmp/xs-stamped ./src/ && '
                              '/tmp/xs-stamped --version' % ref))
    else:
        print('  stamp: ПРОПУЩЕН по той же причине, что и в ci-verify.yml - в этом дереве нет '
              '--version (флаг появляется в слое pr/4), прогон под тем же guard')
    res = []
    for label, cmd in cmds:
        rc, out = docker('cd %s && { %s ; } > /tmp/step.log 2>&1; rc=$?; tail -20 /tmp/step.log; '
                         'echo "RC=$rc"' % (slug(ref), cmd), timeout=5400)
        mark = [l for l in out.split('\n') if l.startswith('RC=')]
        res.append((label, mark[-1][3:] if mark else 'НЕТ МЕТКИ (rc=%d)' % rc, out.strip()[-400:]))
        print('  %-24s rc=%s' % (label, res[-1][1]))
        if res[-1][1] != '0':
            print('     ', res[-1][2].replace('\n', '\n      ')[:400])
    return res


def countercheck():
    """Мерка обязана уметь падать: портим один файл, требуем ровно эту находку."""
    ref = 'pr/5-donations'
    d, names = materialize(ref)
    target = os.path.join(d, 'src', 'keys.go')
    if not os.path.exists(target):
        raise SystemExit('ПРЕКРАТИНО: нет файла %s для контрпроверки' % target)
    orig = open(target, encoding='utf-8').read()
    try:
        open(target, 'w', encoding='utf-8', newline='\n').write('package src\nfunc  D121sabotage( ){}\n')
        ok_gofmt, bad, _ = gofmt_list(ref)
        print('  саботаж src/keys.go -> gofmt находит %d файлов (ожидается >=1): %s'
              % (len(bad), 'да' if bad else 'НЕТ - мерка пуста'))
    finally:
        open(target, 'w', encoding='utf-8', newline='\n').write(orig)
    ok_after, bad_after, _ = gofmt_list(ref)
    print('  после восстановления -> файлов не по gofmt: %d' % len(bad_after))
    wf = os.path.join(d, '.github', 'workflows', 'ci.yml')
    if os.path.exists(wf):
        orig = open(wf, encoding='utf-8').read()
        try:
            open(wf, 'w', encoding='utf-8', newline='\n').write(orig + '\n\tbad: [unclosed\n')
            n, bad_yaml = yaml_step(ref)
            print('  саботаж ci.yml -> YAML падает на %d файлах из %d: %s'
                  % (len(bad_yaml), n, 'да' if bad_yaml else 'НЕТ - мерка пуста'))
        finally:
            open(wf, 'w', encoding='utf-8', newline='\n').write(orig)
    return bool(bad) and not bad_after


def hardcoded_pkgs(text):
    """Пакеты из блока `apt-get install ...` с переносами обратным слэшем: строки до первой без обратного слэша в конце."""
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if 'apt-get install' in line:
            out, j = set(), i
            while j < len(lines):
                cur = lines[j].strip()
                cont = cur.endswith('\\')
                for tok in cur.rstrip('\\').split():
                    if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]*', tok) and '-' not in tok[:2]:
                        out.add(tok)
                if not cont:
                    break
                j += 1
            return {x for x in out if x not in ('install', 'apt-get')} - {'sudo'}
    return set()


def vuln_scan(ref):
    """Шаг `govulncheck` ci.yml, но без ad-hoc docker-команды: из Git Bash путь /work... портится в
    C:/Program Files/Git/work..., поэтому прогон идёт тем же docker(), что и остальные шаги."""
    # rc снимается ДО tail: `cmd | tail; echo $?` вернул бы код tail и спрятал падение govulncheck.
    materialize(ref)
    rc, out = docker('cd %s && go install golang.org/x/vuln/cmd/govulncheck@v1.9.0 > /tmp/gi.log 2>&1; '
                     'echo "INSTALL_RC=$?"; tail -3 /tmp/gi.log; '
                     '"$(go env GOPATH)/bin/govulncheck" ./... > /tmp/gv.log 2>&1; rc=$?; '
                     'tail -40 /tmp/gv.log; echo "RC=$rc"' % slug(ref),
                     timeout=5400)
    # Сырой прогон ложится в файл ДО всякой печати: если вывод заставит печать упасть, находка
    # не подменится пустотой (в первом прогоне D122 так и случилось - вердикт есть, хвоста нет).
    raw = os.path.join(GATE, 'vuln-%s.raw' % slug(ref))
    with open(raw, 'w', encoding='utf-8', errors='replace') as f:
        f.write('rc=%d\n%s' % (rc, out))
    fin = [l for l in out.split('\n') if l.startswith('RC=')]
    inst = [l for l in out.split('\n') if l.startswith('INSTALL_RC=')]
    verdict = ('нет уязвимостей' if 'No vulnerabilities found' in out else
               'есть находки' if 'Your code is affected' in out else 'МЕРКА НЕ ТОЧНА')
    print('  govulncheck %s: %s, метка %s, строк вывода %d, сырой прогон %s'
          % (ref, (inst[-1] if inst else 'НЕТ МЕТКИ INSTALL_RC'),
             fin[-1][3:] if fin else 'НЕТ МЕТКИ', len(out.split('\n')), raw))
    if verdict != 'нет уязвимостей':
        print('     хвост прогона, чтобы вердикт не оставался голом:')
        for line in out.strip().split('\n')[-15:]:
            print('      |', line[:170].encode('ascii', 'backslashreplace').decode('ascii'))
    for line in out.split('\n'):
        if 'Fix available' in line or 'found in' in line.lower() or 'GO-' in line:
            print('     ', line.strip()[:160].encode('ascii', 'backslashreplace').decode('ascii'))
    return (fin[-1][3:] if fin else 'x'), verdict


def toolchain_of(ref):
    """Версия, которую на этом ref'е получит раннер: setup-go ставит строку `go`, а дальше go сам
    переключается на `toolchain`, если он указан. Один GOTOOLCHAIN закрывает оба шага."""
    lines = git('show', '%s:go.mod' % ref).splitlines()
    for pref in ('toolchain ', 'go '):
        for l in lines:
            if l.startswith(pref):
                v = l.split()[1]
                return v if v.startswith('go') else 'go' + v
    raise SystemExit('ПРЕКРАТИНО: в go.mod %s нет ни строки go, ни строки toolchain' % ref)


def main():
    tips, gates = canon()
    order = list(tips)
    print('канон из hashes.txt: tips %s' % ', '.join('%s=%s' % (n.split('-')[0], tips[n]) for n in order))
    print('гейты (verify)      : %s' % ', '.join('%s=%s' % (n.split('-')[0], gates[n]) for n in order))
    rc, out = docker('go version; git --version')
    print('префлайт контейнера : %s' % out.strip().replace('\n', ' | '))

    if MODE == ['--vuln']:
        refs = sys.argv[sys.argv.index('--refs') + 1].split(',') if '--refs' in sys.argv else             [tips['pr/4-rig-ci-release']]
        print('=== шаг govulncheck (советники скачиваются в момент прогона) ===')
        bad = 0
        for ref in refs:
            rcx, verdict = vuln_scan(ref)
            if rcx != '0' or verdict == 'МЕРКА НЕ ТОЧНА':
                bad += 1
        print('итог: находок %d' % bad)
        return 1 if bad else 0

    if MODE == ['--harness']:
        print('=== исполнение настоящих run-блоков тем же способом, каким их вызывает Actions ===')
        blobs = {}
        for n in order[:3]:
            out = subprocess.run(['git', '-C', REPO, 'rev-parse',
                                  '%s:.github/workflows/ci-verify.yml' % gates[n]],
                                 capture_output=True, text=True).stdout.strip()
            blobs[n] = out
            print('  ci-verify.yml в гейте %s: blob %s' % (gates[n], out[:7]))
        same = len(set(blobs.values())) == 1
        print('  три харнес-файла идентичны: %s' % ('да' if same else 'НЕТ'))
        pr4 = next(k for k in order if k.startswith('pr/4'))
        plan = [(gates[order[0]], '.github/workflows/ci-verify.yml'),
                (tips[pr4], '.github/workflows/ci.yml')]
        if '--refs' in sys.argv:
            wanted = sys.argv[sys.argv.index('--refs') + 1].split(',')
            plan = [(r, wf) for r, wf in plan if r in wanted] or \
                   [(r, '.github/workflows/ci.yml' if r in tips.values()
                     else '.github/workflows/ci-verify.yml') for r in wanted]
        bad = 0
        for ref, wf in plan:
            mark, out = harness_gate(ref, wf, toolchain_of(ref))
            if mark != '0' or 'шагов с run:' not in out:
                bad += 1
        print('итог: красных прогонов %d' % bad)
        return 1 if bad else 0

    if MODE == ['--selftest']:
        print('=== контрпроверка ===')
        return 0 if countercheck() else 1

    findings = 0
    print('=== шаг «workflow files parse as YAML» ===')
    for ref in [BASE] + order:
        n, bad = yaml_step(ref)
        print('  %-18s файлов %d, не парсятся: %s' % (ref, n, '; '.join(bad) or 'нет'))
        findings += len(bad)

    print('=== шаг «System dependencies»: носитель списка и его копия в харнес-файле ===')
    for ref in order:
        print('  %-18s %s' % (ref, '; '.join(deps_drift(ref))))
    verify = [gates[n] for n in order[:3]]
    hard = set()
    for v in verify:
        pkgs = hardcoded_pkgs(git('show', '%s:.github/workflows/ci-verify.yml' % v))
        print('  ci-verify.yml %s: пакетов в хардкод-списке %d' % (v, len(pkgs)))
        hard |= pkgs
    d5, _ = materialize(order[-1])
    deps = [l.strip() for l in open(os.path.join(d5, 'stand', 'apt-deps.txt'), encoding='utf-8')
            if l.strip() and not l.startswith('#')]
    missing_in_hard = [x for x in deps if x not in hard]
    print('  пакетов в apt-deps.txt: %d ; отсутствующих в хардкод-копии ci-verify: %d -> %s'
          % (len(deps), len(missing_in_hard), ', '.join(missing_in_hard) or 'нет дрейфа'))

    print('=== шаг «gofmt» (блокирующий там, где в дереве есть ci.yml) ===')
    for ref in [BASE] + order + verify:
        ok, bad, total = gofmt_list(ref)
        blocking = ref in order[-2:]
        verdict = 'ЧИСТО' if not bad else ('БАЛО (блок. гейт)' if blocking and bad else 'есть %d (в харнесе continue-on-error)' % len(bad))
        print('  %-10s %s файлов %3d, не по gofmt %2d -> %s'
              % (ref, sha_of(ref), total, len(bad), verdict))
        if blocking and bad:
            findings += len(bad)
            print('     ', ', '.join(bad))

    if MODE == ['--full']:
        refs = sys.argv[sys.argv.index('--refs') + 1].split(',') if '--refs' in sys.argv else \
            [tips['pr/2-packages-gui'], tips['pr/4-rig-ci-release']]
        print('=== шаги build / vet / test / штамп ===')
        for ref in refs:
            print(' ref %s' % ref)
            for label, rcx, _ in full_gate(ref):
                if rcx != '0':
                    findings += 1

    print('=== контрпроверка мерки (саботаж gofmt и YAML) ===')
    cc = countercheck()
    print('итог: находок %d, контрпроверка %s' % (findings, 'пройдена' if cc else 'ПРОВАЛЕНА'))
    return 1 if (findings or not cc) else 0


sys.exit(main())
