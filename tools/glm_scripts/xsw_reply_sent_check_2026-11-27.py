# -*- coding: utf-8 -*-
"""Проверка того, что две сетевые записи этого хода легли на GitHub именно носителем.

Отправка (`xsw_send_reply_2026-11-27.py`) печатает id и url, но не доказывает, что сохранённый текст равен
отправленному: GitHub нормализует перевод строки в конце и умеет резать табы в markdown. Мера читает живые
объекты и сравнивает их с файлами в `outbox/` побайтно, а не по длине: длина 1565 символа совпадает и у
обрезанного тела.

Контрпроверка обязательна: при снятом носителе или подменённом тексте мера обязана дать НАРУШЕНИЕ, иначе
зелёный прогон ничего не значит.

Запуск: python -X utf8 xsw_reply_sent_check_2026-11-27.py [--selftest]
Только чтение API; токен из `git credential fill`, никогда не печатается.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import urllib.request

SES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session"
OUTBOX = os.path.join(SES, "outbox")
API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
COMMENT_ID = "7214191788"
ISSUE_NUMBER = "21"
CARRIERS = {"комментарий к #16": os.path.join(OUTBOX, "pr16-comment.md"),
            "issue #%s" % ISSUE_NUMBER: os.path.join(OUTBOX, "regex-default-issue.md")}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ОТКАЗ: git credential fill не вернул password")


def get(path: str, tok: str) -> dict:
    req = urllib.request.Request(API + "/repos/" + UPSTREAM + path,
                                 headers={"User-Agent": "xsw-verify/1.0", "Accept": "application/vnd.github+json",
                                          "Authorization": "token " + tok})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "{}")


def same(live: str, disk: str) -> bool:
    """GitHub оставляет завершающий перевод строки у тела в целости, а умеет и снять его - поэтому
    нормализация только по нему. Первая редакция мерки сравнивала с обрезанным носителем и краснела при
    равной длине (3046 против 3046), то есть ровно на том случае, который обязана была пропускать.
    """
    return live == disk or live == disk.rstrip("\n")


def first_diff(live: str, disk: str) -> str:
    for i, (a, b) in enumerate(zip(live, disk)):
        if a != b:
            return "первое расхождение в %d: живой %r против носителя %r" % (i, a, b)
    return "общий префикс %d символов, разная длина: живой %d, носитель %d" % (min(len(live), len(disk)),
                                                                              len(live), len(disk))


def judge(live_comment: str, live_issue: str, disks: dict) -> list:
    fails = []
    if not same(live_comment, disks["комментарий к #16"]):
        fails.append("комментарий #%s в #16 отличается от носителя: %s"
                     % (COMMENT_ID, first_diff(live_comment, disks["комментарий к #16"])))
    if not same(live_issue, disks["issue #%s" % ISSUE_NUMBER]):
        fails.append("тело issue #%s отличается от носителя: %s"
                     % (ISSUE_NUMBER, first_diff(live_issue, disks["issue #%s" % ISSUE_NUMBER])))
    for needle, where in (("cd41554", "комментарий"), ("VirtualBox", "issue")):
        if needle not in (live_comment if where == "комментарий" else live_issue):
            fails.append("%s: в живом тексте нет якоря %s - запись усечена" % (where, needle))
    return fails


def main() -> int:
    disks = {}
    for name, path in CARRIERS.items():
        if not os.path.isfile(path):
            print("ОТКАЗ: носитель %s (%s) отсутствует" % (name, path))
            return 2
        disks[name] = io.open(path, encoding="utf-8").read()

    if "--selftest" in sys.argv:
        good_c, good_i = disks["комментарий к #16"].rstrip("\n"), disks["issue #%s" % ISSUE_NUMBER].rstrip("\n")
        clean = judge(good_c, good_i, disks)
        print("контрпроверка A: живые тексты = носители -> находок %d (ожидалось 0)" % len(clean))
        bad = judge(good_c[:400], good_i.replace("VirtualBox", "VirtaulBox"), disks)
        print("контрпроверка B: усечённый комментарий и испорченный якорь -> находок %d (ожидалось 3)" % len(bad))
        for f in bad:
            print("  НАХОДКА: %s" % f)
        ok = not clean and len(bad) == 3
        print("итог: %s" % ("мера живая" if ok else "МЕРКА ПУСТАЯ"))
        return 0 if ok else 1

    tok = token()
    rows = get("/issues/16/comments?per_page=100", tok)
    mine = [c for c in rows if str(c["id"]) == COMMENT_ID]
    if not mine:
        print("ОТКАЗ: комментария id=%s в #16 нет (записей %d)" % (COMMENT_ID, len(rows)))
        return 2
    iss = get("/issues/%s" % ISSUE_NUMBER, tok)
    fails = judge(mine[0]["body"], iss.get("body") or "", disks)
    print("=== живые записи против носителей outbox/ ===")
    print("  комментарий id=%s автор=%s created=%s символов %d"
          % (mine[0]["id"], mine[0]["user"]["login"], mine[0]["created_at"], len(mine[0]["body"])))
    print("  issue #%s state=%s created=%s символов %d, %s"
          % (iss["number"], iss["state"], iss["created_at"], len(iss.get("body") or ""), iss["html_url"]))
    print("  заголовок: %r" % iss["title"])
    print("итог: расходствий %d" % len(fails))
    for f in fails:
        print("  НАРУШЕНО: %s" % f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
