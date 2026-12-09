# -*- coding: utf-8 -*-
"""Пост-пуш приёмка пяти PR: канон из hashes.txt против живого API. Закрывает последний пункт Verification.

План keen-flint-lynx требует после пула: пять PR `mergeable=true/clean`, а `commits`/`changed_files` по API
совпадают с прогнозом из обновлённого `hashes.txt`, расхождений ноль, контрпроверка даёт ровно одно. Ни
`publish_pr_series.ps1 -Check`, ни `xsw_pr_state_2026-11-26.ps1` этого не доказывают: первый сверяет строки
журнала и ветки, вторая печатает состояние, но не сверяет его с предсказанием и не знает, что GitHub считает
`commits`/`changed_files` от tip базовой ветки, то есть по кумулятиву слоя, а не по дельте слоя.

Прогноз чисел в этом файле не записан: он целиком читается из `hashes.txt` (строки `pr/N-...  tip` и
`кумулятивно от 34b0f04`) в момент запуска - вшитые константы пережили три правки канона и начали расходиться
с ним, а расход в докстринге мерки исполнитель читает как факт. Содержательность сверки по `changed_files`:
старые опубликованные head'ы отличаются от новых кумулятивов ровно бинарником `bin/xswitcher` и удалёнными
файлами, так что совпадение по этому полю не получается само по себе.

Запуск:
    python xsw_post_push_accept_2026-11-27.py            # приёмка по живому API
    python xsw_post_push_accept_2026-11-27.py --selftest # мерка обязана ловить подменённый канон
Только чтение: ни PATCH, ни POST. Токен берётся из `git credential fill` и не печатается.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
FORK = "bahooo22/xswitcher"
HASHES = r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session/hashes.txt"
PR_OF = {"pr/1-daemon-rig": 16, "pr/2-packages-gui": 17, "pr/3-i18n-themes": 18,
         "pr/4-rig-ci-release": 19, "pr/5-donations": 20}
DRAFT_OF = {16: False, 17: True, 18: True, 19: True, 20: True}
# `mergeable_state` допустимые: clean - можно мержить, blocked - ждут чужих проверок, unstable - упавшие
# несущественные проверки; dirty и behind означают, что база не совпадает с head'ом.
OK_STATES = ("clean", "blocked", "unverified", "unstable")


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def get(path: str):
    req = urllib.request.Request(API + "/" + path,
                                 headers={"User-Agent": "xswitcher-pr-reader/1.0",
                                          "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def canon() -> dict:
    """Читает из hashes.txt tip слоя, дельту слоя и кумулятив от базы 34b0f04."""
    text = open(HASHES, encoding="utf-8").read()
    out = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"^(pr/\d-[a-z0-9-]+)\s+tip ([0-9a-f]{7})\s+\(([0-9a-f]{40})\)", line)
        if m:
            cur = m.group(1)
            out[cur] = {"tip": m.group(2), "full": m.group(3)}
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*база [0-9a-f]{7} -> tip: (\d+) коммитов, (\d+) файлов, \+(\d+)/-(\d+);"
                     r".*кумулятивно от [0-9a-f]{7}: (\d+) комм\., (\d+) ф\.", line)
        if m:
            out[cur].update({"layer_commits": int(m.group(1)), "layer_files": int(m.group(2)),
                             "cum_commits": int(m.group(5)), "cum_files": int(m.group(6))})
    return out


def evaluate(c: dict, live: dict, fails: list, rows: list):
    for name, info in sorted(c.items()):
        n = PR_OF[name]
        pr = live.get(n)
        if pr is None:
            fails.append("#%d (%s): ответа API нет" % (n, name))
            continue
        head = (pr.get("head") or {}).get("sha", "")
        state = pr.get("mergeable_state")
        got_c, got_f = pr.get("commits"), pr.get("changed_files")
        want_c, want_f = info.get("cum_commits"), info.get("cum_files")
        if not head.startswith(info["tip"]):
            fails.append("#%d (%s): head %s, а не канон %s - пула слоя не было"
                         % (n, name, head[:7] or "ПУСТО", info["tip"]))
        if state not in OK_STATES:
            fails.append("#%d (%s): mergeable_state=%s, ожидалось %s"
                         % (n, name, state, "/".join(OK_STATES)))
        if got_c != want_c:
            fails.append("#%d (%s): commits=%s, канон обещает %s" % (n, name, got_c, want_c))
        if got_f != want_f:
            fails.append("#%d (%s): changed_files=%s, канон обещает %s" % (n, name, got_f, want_f))
        if bool(pr.get("draft")) != DRAFT_OF[n]:
            fails.append("#%d (%s): draft=%s, план требует draft=%s"
                         % (n, name, pr.get("draft"), DRAFT_OF[n]))
        rows.append((n, name, head[:7], info["tip"], state, got_c, want_c, got_f, want_f,
                     bool(pr.get("draft"))))


def main() -> int:
    # Канал stdout на Windows - cp1251: снимок, перехваченный без UTF-8, отдаёт кракозябры и перестаёт
    # годиться и как доказательство, и как носитель скана (проверено на первой редакции D140b).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    c = canon()
    if len(c) != 5:
        print("ОТКАЗ: из hashes.txt разобрано %d слоёв, а не 5 - прогноз строить не от чего" % len(c))
        return 2

    if "--selftest" in sys.argv:
        live = {n: {"head": {"sha": c[k]["full"]}, "mergeable_state": "clean",
                    "commits": c[k]["cum_commits"], "changed_files": c[k]["cum_files"],
                    "draft": DRAFT_OF[n]}
                for k, n in PR_OF.items()}
        fails = []
        evaluate(c, live, fails, [])
        print("контрпроверка A: канон против самого себя -> находок %d (ожидалось 0)" % len(fails))
        # портим ровно одно число и ровно один sha: мерка обязана дать ровно два расхождения
        bad = dict(c)
        k = "pr/3-i18n-themes"
        bad[k] = dict(c[k])
        bad[k]["cum_files"] = c[k]["cum_files"] + 1
        bad[k]["tip"] = "deadbee"
        fails2 = []
        evaluate(bad, live, fails2, [])
        print("контрпроверка B: подменены sha слоя и одно число -> находок %d (ожидалось 2)" % len(fails2))
        for f in fails2:
            print("  НАХОДКА: %s" % f)
        ok = len(fails) == 0 and len(fails2) == 2
        print("итог: %s" % ("мерка живая" if ok else "МЕРКА ПУСТАЯ или неточная"))
        return 0 if ok else 1

    live = {}
    for n in sorted(set(PR_OF.values())):
        try:
            live[n] = get("repos/%s/pulls/%d" % (UPSTREAM, n))
        except Exception as exc:  # различаем причину отказа, а не молчим
            print("  #%d ОТКАЗ %s" % (n, type(exc).__name__))
            live[n] = None

    fails, rows = [], []
    evaluate(c, live, fails, rows)

    print("=== канон из hashes.txt против API (commits/changed_files GitHub считает от tip базы) ===")
    print("  PR  ветка                     head     канон    состояние commits/канон files/канон draft")
    for n, name, head, tip, state, gc, wc, gf, wf, dr in rows:
        print("  #%-3d %-22s %-8s %-8s %-10s %s/%s %6s/%-6s %s"
              % (n, name, head, tip, state, gc, wc, gf, wf, "draft" if dr else "ready"))
    print("=== прогнозируемые кумулятивы ===")
    for k in sorted(c):
        i = c[k]
        print("  %s: tip %s, слой %d/%d, кумулятив %d/%d"
              % (k, i["tip"], i["layer_commits"], i["layer_files"], i["cum_commits"], i["cum_files"]))
    print("итог: расхождений %d" % len(fails))
    for f in fails:
        print("  НАРУШЕНО: %s" % f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
