#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""prepush_acceptance_raw: приёмка пуша ветки форка побайтовым равенством живой копии.

Носитель куска 2 плана `jagged-cove-robin.md`. Отличается от прежней меры
(`kit488_push_acceptance_bytes_2026-11-13.py`) тем, что список путей не задан руками, а
снимается диффом `OLD..NEW`, и что не трогает slice о workflow-прогонах (это приёмка
публикации, не пуша). Три среза по первичнику:

1) `ls-remote` == локальная голова (пуш дошёл);
2) для каждого пути диффа sha256(blob коммита) == sha256(живого raw по тому же ref);
3) саботаж-контроль: заведомо неверный ref обязан дать расхождение, иначе мерка пуста.

Коды: 0 - принято, 1 - находки, 2 - проверка не состоялась.
"""
import hashlib
import os
import subprocess
import sys
import urllib.error
import urllib.request

UA = {"User-Agent": "prepush-acceptance-raw-2026-11-18"}
STAND = r"C:\Projects\Strata-3060Ti"
MIN_BYTES = 1


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def bad(msg):
    print("  НАХОДКА: %s" % msg)
    return 1


def http(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200].decode("utf-8", "replace").encode()
    except Exception as e:
        die("сбой запроса %s: %s" % (url.split("?")[0], e))


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), capture_output=True)
    if p.returncode != 0:
        die("git -C %s %s отказал (rc=%d): %s"
            % (os.path.basename(repo), " ".join(args), p.returncode,
               p.stderr.decode("utf-8", "replace").strip()[:200]))
    return p.stdout


def ls_remote_head(repo, branch):
    out = git(repo, "ls-remote", "--heads", "origin").decode("utf-8", "replace")
    for line in out.splitlines():
        sha, _, ref = line.partition("\t")
        if ref == "refs/heads/" + branch:
            return sha.strip()
    die("в ls-remote %s нет refs/heads/%s" % (os.path.basename(repo), branch))


def diff_paths(repo, old, new):
    """Пути и статусы реального диффа - из git, не из памяти."""
    out = git(repo, "diff", "--name-status", old, new).decode("utf-8", "replace")
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        rows.append((parts[0], parts[-1]))
    return rows


def compare(repo, host_repo, blob_ref, raw_ref, rows, expect_same):
    """Сверка blob(blob_ref) против raw(raw_ref).
    expect_same=True - ждём равенства; False - саботаж: blob принятой головы против
    живой копии заведомо чужой ревизии, совпадение означает слепую мерку."""
    findings = 0
    n = 0
    for status, path in rows:
        if status.startswith("D"):
            print("  %s [%s]: путь удалён в %s - raw не сверяется" % (path, status, blob_ref[:8]))
            continue
        blob = git(repo, "cat-file", "blob", "%s:%s" % (blob_ref, path))
        st, live = http("https://raw.githubusercontent.com/%s/%s/%s" % (host_repo, raw_ref, path))
        if st != 200:
            die("raw %s отдал HTTP %s - живую копию не прочитать" % (path, st))
        h_blob = hashlib.sha256(blob).hexdigest()
        h_live = hashlib.sha256(live).hexdigest()
        equal = h_blob == h_live
        n += 1
        print("  %s [%s]: blob=%d Б sha=%s | raw=%d Б sha=%s | равны=%s"
              % (path, status, len(blob), h_blob[:12], len(live), h_live[:12],
                 "да" if equal else "НЕТ"))
        if len(blob) < MIN_BYTES:
            findings += bad("%s: blob пуст - сверка на этом пути ничего не доказывает" % path)
        if expect_same and not equal:
            findings += bad("живая копия %s не равна blob коммита (raw=%s blob=%s)"
                            % (path, h_live[:12], h_blob[:12]))
        if (not expect_same) and equal:
            findings += bad("саботаж не сработал: %s совпал и на неверном ref %s - "
                            "мерка не различает ревизии" % (path, raw_ref[:8]))
    if n == 0:
        die("ни одного пути для сверки - проверка пуста")
    return findings, n


def one_repo(name, host_repo, branch, old, sabotage_path):
    repo = os.path.join(STAND, name)
    print("=== %s (прежняя удалённая голова %s, branch %s)" % (name, old[:8], branch))
    local_head = git(repo, "rev-parse", "HEAD").decode().strip()
    remote = ls_remote_head(repo, branch)
    findings = 0
    print("  ls-remote %s = %s | локальная HEAD = %s" % (branch, remote[:12], local_head[:12]))
    if remote != local_head:
        findings += bad("удалённая голова %s не равна локальной %s - пуш не дошёл"
                        % (remote[:8], local_head[:8]))
    rows = diff_paths(repo, old, local_head)
    print("  путей в диффе %s..%s: %d" % (old[:8], local_head[:8], len(rows)))
    f, n = compare(repo, host_repo, local_head, remote, rows, True)
    findings += f
    print("  сверено путей: %d" % n)
    sab = [("M", sabotage_path)]
    f2, n2 = compare(repo, host_repo, local_head, old, sab, False)
    findings += f2
    print("  саботаж (blob HEAD против raw %s): %d путь(ей), находок %d" % (old[:8], n2, f2))
    return findings


def main():
    total = 0
    total += one_repo("engine", "bahooo22/Strata", "main",
                      "ad6796a77e7dd286f296354c6edeb18c70fb3038",
                      "docs/research/super-chunk.md")
    print()
    print("ИТОГ: находок=%d" % total)
    raise SystemExit(1 if total else 0)


if __name__ == "__main__":
    main()
