# -*- coding: utf-8 -*-
"""Одна цепочка после пула: состояние remote -> прогоны гейтов -> тела PR -> приёмка.

Зачем: существование шагов не равно их исполнимости. Инструмент PATCH тел появился только этим вечером
(`xsw_pr_body_patch_2026-11-27.py`), опрашиватель прогонов был сломан по двум причинам, а порядок шагов и
условия отказа держались в голове и в журнале. Правильный порядок здесь критичен: PATCH тела, сделанный
до того как `head` PR равен tip слоя, описывал бы sha, которых нет на remote, а зелёный прогон старой версии
ветки сошёл бы за прогон нового дерева.

Каждый шаг только читает (кроме `--send-bodies`, который явно вызывается) и делегирует существующим меркам;
сам этот скрипт не дублирует ни одну сверку.

Запуск (из каталога glm/scripts):
    python xsw_after_push_chain_2026-11-27.py --stage push        # только remote против канона
    python xsw_after_push_chain_2026-11-27.py                     # вся цепочка, тела в dry
    python xsw_after_push_chain_2026-11-27.py --send-bodies       # цепочка с PATCH тел
    python xsw_after_push_chain_2026-11-27.py --selftest          # саботаж двух классов входа
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time

GLM = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"
SES = os.path.join(GLM, "2026-11-26_session")
RUNS = os.path.join(SES, "runs")
HASHES = os.path.join(SES, "hashes.txt")
REPO = r"E:/eXample/Documents/Source/Github/Fork/xswitcher"
POLL = os.path.join(GLM, "2026-11-22_session", "scripts", "xsw_pr_poll_runs.py")
PATCH = os.path.join(GLM, "scripts", "xsw_pr_body_patch_2026-11-27.py")
ACCEPT = os.path.join(GLM, "scripts", "xsw_post_push_accept_2026-11-27.py")
FAKE = "0000000000000000000000000000000000000000"
STAGES = ["push", "runs", "bodies", "accept"]


def canon():
    """Слои и их гейты из hashes.txt: {имя ветки на remote: полный sha} и номера PR.

    Ключом обязано быть полное имя ветки (`pr/1-daemon-rig`), а не слой `pr/1`: `git ls-remote` ищет
    ref по имени, и короткое ключевое имя давало бы «нет ветки» на пяти живых ветках. Имена берутся из
    той же строки, что и sha, а не собираются конкатенацией.
    """
    refs, prs, layer, gate = {}, {}, None, None
    for line in open(HASHES, encoding="utf-8").read().splitlines():
        m = re.match(r"^(\S+)\s+tip\s+[0-9a-f]{7}\s+\(([0-9a-f]{40})\)", line)
        if m:
            layer = m.group(1)
            refs[layer] = m.group(2)
            continue
        m = re.search(r"(feature/pr-\d-verify)", line)
        if m:
            gate = m.group(1)
            continue
        m = re.match(r"^\s*tip verify-ветки = ([0-9a-f]{40})\s*$", line)
        if m and gate:
            refs[gate] = m.group(1)
            continue
        m = re.match(r"^#(\d+) \w+ \(было [0-9a-f]{7} до перебазы; .*-pr(\d)\)", line.strip())
        if m and layer:
            prs[layer] = int(m.group(1))
    if len(refs) != 10 or len(prs) != 5:
        raise SystemExit("ОТКАЗ: из hashes.txt разобрано %d refs и %d PR, а нужно 10 и 5"
                         % (len(refs), len(prs)))
    return refs, prs


def git_out(args):
    p = subprocess.run(["git"] + args, cwd=REPO, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise SystemExit("ОТКАЗ: git %s вернул rc=%d: %s"
                         % (" ".join(args), p.returncode, p.stderr.strip()[:200]))
    return p.stdout


def remote_heads(refs):
    out = git_out(["ls-remote", "origin"] + ["refs/heads/" + r for r in sorted(refs)])
    return {line.split("\t", 1)[1].replace("refs/heads/", ""): line.split()[0]
            for line in out.splitlines() if "\t" in line}


def judge_push(refs, have):
    """rc=0 только когда все десять refs на remote равны канону. Отделено от сети ради selftest."""
    finds = []
    for ref, sha in refs.items():
        got = have.get(ref)
        if got != sha:
            finds.append("%s: remote %s != канон %s" % (ref, (got or "нет ветки")[:7], sha[:7]))
    print("=== шаг push: %d refs сверено, находков %d ===" % (len(refs), len(finds)))
    for f in finds:
        print("  НАХОДКА:", f)
    return len(finds), finds


def stage_push(refs):
    return judge_push(refs, remote_heads(refs))


def run_child(script, extra=()):
    cmd = [sys.executable, "-X", "utf8", script] + list(extra)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=3600)
    for line in (p.stdout or "").splitlines():
        print("   |", line)
    if p.returncode != 0:
        for line in (p.stderr or "").splitlines()[-6:]:
            print("   !", line)
    return p.returncode, p.stdout or ""


def stage_runs(refs, minutes, summary_path=None, started=None):
    """Прогоны обязаны быть на новом sha и завершёнными success, иначе цепочка встаёт здесь."""
    path = summary_path or os.path.join(RUNS, "poll-summary.json")
    rc, _ = run_child(POLL, [str(minutes), "--out", RUNS])
    if rc != 0:
        return 1, ["опрашиватель вернул rc=%d" % rc]
    return judge_runs(refs, path, started if started is not None else 0.0)


def judge_runs(refs, path, started):
    finds = []
    if not os.path.isfile(path):
        return 1, ["нет журнала %s - зелёного доказать нечем" % path]
    if os.path.getmtime(path) < started - 5:
        finds.append("журнал %s старее начала цепочки - его написал прошлый цикл" % os.path.basename(path))
    data = json.load(open(path, encoding="utf-8"))
    for ref, sha in refs.items():
        if "-verify" not in ref:
            continue
        row = data.get(ref) or {}
        if row.get("expected_sha") != sha:
            finds.append("%s: опрашиватель ждал %s, канон требует %s"
                         % (ref, str(row.get("expected_sha"))[:7], sha[:7]))
        if not row.get("sha_match"):
            finds.append("%s: прогон на head %s, а не на каноне" % (ref, str(row.get("head_sha"))[:7]))
        if row.get("conclusion") != "success":
            finds.append("%s: conclusion=%s run=%s" % (ref, row.get("conclusion"), row.get("run_id")))
        if row.get("failed_steps"):
            finds.append("%s: шаги в отказе: %s" % (ref, ", ".join(row["failed_steps"])))
    print("=== шаг runs: журналов 1, гейтов 5, находков %d ===" % len(finds))
    for f in finds:
        print("  НАХОДКА:", f)
    return len(finds), finds


def stage_bodies(prs, send):
    """Сначала dry: PATCH без прочтения того, что он собрался писать, недопустим."""
    finds = []
    rc, out = run_child(PATCH, [])
    if "режим: dry" not in out:
        finds.append("dry-прогон не дошёл до итога (rc=%d)" % rc)
    todo = re.search(r"тел к обновлению: (\d+), находков: (\d+)", out)
    if not todo:
        finds.append("в выводе dry нет итоговой строки - сверять нечего")
    elif int(todo.group(2)) != 0:
        finds.append("dry даёт находков %s - PATCH отклоняется, записи не будет" % todo.group(2))
    print("=== шаг bodies: dry rc=%d, находков %d, режим %s ==="
          % (rc, len(finds), "send" if send else "dry"))
    for f in finds:
        print("  НАХОДКА:", f)
    if finds or not send:
        return len(finds), finds
    rc2, out2 = run_child(PATCH, ["--send"])
    sent = len(re.findall(r"^PR #\d+ updated_at=", out2, re.M))
    if rc2 != 0 or sent != 5:
        return 1, ["--send дал rc=%d и обновлённых PR %d, а нужно 5" % (rc2, sent)]
    return 0, []


def stage_accept():
    rc, out = run_child(ACCEPT, [])
    m = re.search(r"итог: расхождений (\d+)", out)
    if not m:
        return 1, ["в выводе приёмки нет итога (rc=%d)" % rc]
    bad = int(m.group(1))
    print("=== шаг accept: расхождений %d (rc=%d) ===" % (bad, rc))
    return (0 if bad == 0 and rc == 0 else 1), ([] if bad == 0 and rc == 0
                                                else ["приёмка красная: расхождений %d, rc=%d" % (bad, rc)])


def selftest():
    """Саботаж обязана ловить именно та сверка, которая им управляет, а не случайный шаг."""
    refs, prs = canon()
    n0, _ = judge_push(refs, dict(refs))
    stale = dict(refs)
    key = "pr/3-i18n-themes" if "pr/3-i18n-themes" in refs else sorted(refs)[2]
    stale[key] = FAKE
    n1, _ = judge_push(refs, stale)
    print("--- контрпроверка 1: remote = канон -> находков %d (нужно 0)" % n0)
    print("--- контрпроверка 2: один ref подменён -> находков %d (нужно 1)" % n1)
    stale_dir = os.path.join(SES, "measures", "_selftest-runs")
    os.makedirs(stale_dir, exist_ok=True)
    path = os.path.join(stale_dir, "poll-summary.json")
    good = {ref: {"expected_sha": sha, "sha_match": True, "conclusion": "success",
                  "failed_steps": [], "run_id": 1, "head_sha": sha}
            for ref, sha in refs.items() if "-verify" in ref}
    json.dump(good, open(path, "w", encoding="utf-8"))
    n0r, _ = judge_runs(refs, path, started=0.0)
    sab = json.loads(json.dumps(good))
    key = sorted(sab)[0]
    sab[key]["conclusion"] = "failure"
    sab[key]["failed_steps"] = ["go test ./..."]
    json.dump(sab, open(path, "w", encoding="utf-8"))
    n2, _ = judge_runs(refs, path, started=0.0)
    old = time.time() - 3600
    os.utime(path, (old, old))
    n3, _ = judge_runs(refs, path, started=time.time())
    os.remove(path)
    os.rmdir(stale_dir)
    print("--- контрпроверка 3: чистый журнал -> находков %d (нужно 0)" % n0r)
    print("--- контрпроверка 4: прогон не success + failed_step -> находков %d (нужно >=2)" % n2)
    print("--- контрпроверка 5: журнал стареет начала цепочки -> находков %d (нужно >=1)" % n3)
    ok = (n0 == 0 and n1 == 1 and n0r == 0 and n2 >= 2 and n3 >= 1)
    print("итог: %s" % ("гейты цепочки живые" if ok else "цепочка молчит на испорченном входе"))
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    refs, prs = canon()
    minutes = float(args[args.index("--minutes") + 1]) if "--minutes" in args else 45.0
    only = args[args.index("--stage") + 1] if "--stage" in args else None
    send = "--send-bodies" in args
    started = time.time()
    if only and only not in STAGES:
        raise SystemExit("ОТКАЗ: шага %s нет, есть %s" % (only, ", ".join(STAGES)))
    todo = [s for s in STAGES if not only or s == only]
    for stage in todo:
        if stage == "push":
            bad, _ = stage_push(refs)
        elif stage == "runs":
            bad, _ = stage_runs(refs, minutes, started=started)
        elif stage == "bodies":
            bad, _ = stage_bodies(prs, send)
        else:
            bad, _ = stage_accept()
        if bad:
            print("итог: цепочка встала на шаге %s (находков %d), дальше не идём" % (stage, bad))
            return 1
        print("шаг %s: чисто" % stage)
    print("итог: цепочка %s пройдена целиком" % ("/".join(todo)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
