# -*- coding: utf-8 -*-
"""gofmt-мера по канону серии (носитель канона - hashes.txt).

Повод: перенос выравнивания `src/actionscap_test.go` из слоя pr/3 в коммит, который этот файл создаёт,
должен дать чистый `gofmt -l` уже в pr/1, а не в pr/3. Прошлые редакции меры (D149/D150/D151) были
одноразовыми shell-цепочками с sha в тексте и дважды дали ложный результат: CRLF от хостового
`core.autocrlf=true` заставлял gofmt требовать переписать весь файл.

Два тулчейна берутся потому, что класс веток разный: pr/1-pr/3 пинят go 1.22.4, pr/4-pr/5 - go 1.26.x,
и расхождение формата между ними само по себе было бы находкой.

Контрпроверка обязательна: база серии `34b0f04` обязана давать непустой список, иначе мера молчит на
всём.
"""

import os
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO = "E:/eXample/Documents/Source/Github/Fork/xswitcher"
HASHES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt"
CONTAINER = os.environ.get("XSW_CONTAINER", "xswitcher-gui-stand")
WORK = "/tmp/gofmt-canon"
GO = {
    "go1.22.4": "/go/pkg/mod/golang.org/toolchain@v0.0.1-go1.22.4.linux-amd64/bin/gofmt",
    "go1.26.10": "/usr/local/go/bin/gofmt",
}
PROBE = "embeddedConfig/config.go"   # текстовый файл, по которому видно, не приехал ли CR


def canon():
    """База и пять tips - из hashes.txt; зашитые sha measure проверяли бы замещённый канон."""
    base = None
    tips = {}
    for line in open(HASHES, encoding="utf-8"):
        m = re.match(r"^база серии\s*:\s*([0-9a-f]{7})", line)
        if m:
            base = m.group(1)
        m = re.match(r"^pr/(\d)-[a-z0-9-]+\s+tip\s+([0-9a-f]{7})\s+\(([0-9a-f]{40})\)", line)
        if m:
            tips["pr/" + m.group(1)] = m.group(2)
    if not base or len(tips) != 5:
        raise SystemExit("ПРЕКРАТИНО: из hashes.txt разобрано база=%s tips=%d" % (base, len(tips)))
    return base, [(n, tips[n]) for n in ("pr/1", "pr/2", "pr/3", "pr/4", "pr/5")]


def sh(args, **kw):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def extract(ref, slug):
    """Распаковка дерева так же, как его видит раннер: archive с autocrlf=false, tar внутрь контейнера."""
    remote = "mkdir -p %s/%s && rm -rf %s/%s/* && tar -x -C %s/%s" % (WORK, slug, WORK, slug, WORK, slug)
    git = subprocess.Popen(["git", "-C", REPO, "-c", "core.autocrlf=false", "archive", ref],
                           stdout=subprocess.PIPE)
    docker = subprocess.Popen(["docker", "exec", "-i", CONTAINER, "bash", "-lc", remote],
                              stdin=git.stdout, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    git.stdout.close()
    out = docker.communicate()[0].decode("utf-8", "replace")
    rc_git = git.wait()
    return docker.returncode, rc_git, out


def measure(slug):
    rc, cr_out = sh(["docker", "exec", CONTAINER, "bash", "-lc",
                     "head -c 4000 %s/%s/%s | tr -cd '\\r' | wc -c" % (WORK, slug, PROBE)])
    cr = cr_out.strip().splitlines()[-1] if cr_out.strip() else "?"
    res = {}
    for label, binpath in GO.items():
        rc2, out = sh(["docker", "exec", CONTAINER, "bash", "-lc",
                       "%s -l %s/%s 2>/dev/null | sed 's|.*/%s/||'" % (binpath, WORK, slug, slug)])
        res[label] = sorted(l.strip() for l in out.split("\n") if l.strip().endswith(".go"))
    return cr, res


def main():
    base, tips = canon()
    print("=== канон из hashes.txt ===")
    print("  база %s; %s" % (base, ", ".join("%s %s" % t for t in tips)))
    rc, cfg = sh(["git", "-C", REPO, "config", "core.autocrlf"])
    print("  host git config core.autocrlf: %s" % cfg.strip())
    sh(["docker", "exec", CONTAINER, "bash", "-lc", "mkdir -p %s" % WORK])

    # Контракт взят из самого носителя, а не выдуман: шаг gofmt в .github/workflows/ci-verify.yml идёт с
    # continue-on-error и пояснением "tree-wide formatting is a commit inside pr/3, so pr/1 and pr/2
    # cannot be clean here". Значит для pr/1-pr/2 проверяется другое: ни один НАШ файл не должен попасть
    # в список (множество грязных обязано совпасть с множеством базы), а pr/3-pr/5 обязаны быть чисты.
    rows = [("base", "base", base)] + [("pr%d" % i, "pr/%d" % i, sha)
                                       for i, (_, sha) in enumerate(tips, 1)]
    rows.append(("prefold", "pr/1 до переноса", "backup/pre-gofmt-move-2026-11-27/pr1^{commit}"))
    findings = []
    base_set = None
    for slug, label, ref in rows:
        rcx, rcg, err = extract(ref, slug)
        if rcx or rcg:
            findings.append("%s: распаковка не удалась rc_tar=%s rc_git=%s %s"
                            % (ref, rcx, rcg, err.strip()[:120]))
            continue
        cr, res = measure(slug)
        counts = ", ".join("%s: %d" % (k, len(v)) for k, v in res.items())
        print("  %-14s %-8s CR в %s: %s | %s" % (label, ref[:7], PROBE, cr, counts))
        for k, v in res.items():
            if slug in ("base", "prefold"):
                for f in v:
                    print("      %s %s" % (k, f))
        if cr != "0":
            findings.append("%s: в дереве распакованного %s есть CR (%s) - распаковка не как на раннере"
                            % (ref, PROBE, cr))
        if slug == "base":
            base_set = set(res["go1.22.4"])
            print("      контроль: база серии грязная (%d файлов) - мерка различает формат"
                  % len(base_set))
            if not base_set:
                findings.append("контроль на базе зелёный - паттерны gofmt мёртвы, мера пуста")
        elif slug == "prefold":
            hit = [f for f in res["go1.22.4"] if f.startswith("src/actionscap_test.go")]
            print("      контроль: до переноса наш файл был грязным - %s" % ("да" if hit else "НЕТ"))
            if not hit:
                findings.append("на дереве до переноса наш файл не помечен - мерка не различает "
                                "перенос, вывод про чистоту ничего не стоит")
        else:
            layer = slug
            if layer in ("pr3", "pr4", "pr5"):
                for k, v in res.items():
                    if v:
                        findings.append("%s (%s): %s вне gofmt - %s, а ci.yml держит гейт блокирующим"
                                        % (label, ref, k, ", ".join(v)))
            else:
                for k, v in res.items():
                    new = sorted(set(v) - base_set)
                    print("      %s против базы: +%d (%s)" % (k, len(new), ", ".join(new) or "нет"))
                    if new:
                        findings.append("%s (%s): %s добавил в грязные файлы %s - слой публикует "
                                        "неформатированный код" % (label, ref, k, ", ".join(new)))

    if findings:
        for f in findings:
            print("НАХОДКА: %s" % f)
        print("итог: находок %d" % len(findings))
        return 1
    print("итог: находок 0 - pr/3-pr/5 чисты обоими gofmt, pr/1-pr/2 не добавляют наших грязных файлов, "
          "база и пре-складочное дерево краснеют")
    return 0


if __name__ == "__main__":
    sys.exit(main())
