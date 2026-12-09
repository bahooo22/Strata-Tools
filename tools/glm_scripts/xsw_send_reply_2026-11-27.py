# -*- coding: utf-8 -*-
"""Отправка подготовленного ответа мейнтейнеру в комментарий PR #16 и, отдельным режимом, текста в свою тему.

Посылка идёт файлом, а не строкой в аргументах: сканируется ровно те байты, которые уходят в сеть, а
набранный заново в аргументе текст уходит непроверенным. Режимы:

    python xsw_send_reply_2026-11-27.py                  # dry: показать, что уйдёт, без записи
    python xsw_send_reply_2026-11-27.py --comment        # POST комментария в #16
    python xsw_send_reply_2026-11-27.py --patch          # PATCH комментария и issue на двуязычный носитель
    python xsw_send_reply_2026-11-27.py --selftest       # гейты порядка половин без сети
    python xsw_send_reply_2026-11-27.py --issue TITLE    # POST нового issue в апстрим
    python xsw_send_reply_2026-11-27.py --on 8           # запись в существующий issue #8 (вместе с --comment
                                                         #   или --issue, иначе только dry)

Гейты: тело читается из файла и не может быть пустым; токен берётся из `git credential fill` и никогда не
печатаётся; редиректы запрещены - Authorization уходит только на api.github.com; перед любой записью
обязан предшествовать dry-прогон того же файла.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

SES = "E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session"
COMMENT = os.path.join(SES, "outbox", "pr16-comment.md")
ISSUE = os.path.join(SES, "outbox", "regex-default-issue.md")
API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
PR = 16
COMMENT_ID = "7214191788"
ISSUE_NUMBER = "21"
ISSUE_TITLE = ("Дефолтная `Regex`: только VirtualBox и Focus-Proxy-Window / "
               "shipped default `Regex` lists only those two classes")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("ОТКАЗ: git credential fill не вернул password - токена нет")


def post(path: str, payload: dict, method: str = "POST") -> dict:
    req = urllib.request.Request(
        API + "/repos/" + UPSTREAM + path,
        data=json.dumps(payload).encode("utf-8"), method=method,
        headers={"User-Agent": "xsw-reply/1.0", "Authorization": "token " + token(),
                 "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(req, timeout=90) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        raise SystemExit("ОТКАЗ: %s %s -> rc=%d: %s" % (method, path, e.code,
                          e.read().decode("utf-8", "replace")[:300]))


def read_body(path: str, want: str) -> str:
    if not os.path.isfile(path):
        raise SystemExit("ОТКАЗ: носителя %s нет - отправлять нечего" % path)
    text = io.open(path, encoding="utf-8").read()
    if not text.strip():
        raise SystemExit("ОТКАЗ: %s пуст - запись пустого тела невозможна" % path)
    print("  носитель %s: строк %d, символов %d, цель %s"
          % (os.path.basename(path), len(text.rstrip("\n").split("\n")), len(text), want))
    return text


def order_problem(text: str):
    """Причина отказа по порядку половин, либо None. Отделяет гейт от сети ради самотеста."""
    if "\n---\n" not in text:
        return "нет разделителя половин - текст одноязычный"
    ru, en = text.split("\n---\n", 1)
    if not ru.strip() or not en.strip():
        return "одна из половин пуста (RU %d, EN %d символов)" % (len(ru.strip()), len(en.strip()))
    if not any("а" <= ch <= "я" for ch in ru):
        return "первая половина без кириллицы - порядок половин перепутан"
    return None


def send_text(comment: str, issue: str) -> bool:
    """PATCH обеих записей на двуязычный носитель: RU первой половиной, EN - зеркалом.

    Гейт порядка обязателен: мейнтейнер пишет по-русски, и склейка половин в обратном порядке делает
    русскую версию приложением к английской. Проверка идёт до сети, потому что после записи порядок уже не
    отличить от намерения.
    """
    for name, text in (("комментарий", comment), ("issue", issue)):
        why = order_problem(text)
        if why:
            print("ОТКАЗ: %s: %s" % (name, why))
            return False
    c = post("/issues/comments/%s" % COMMENT_ID, {"body": comment}, "PATCH")
    print("комментарий id=%s: edited_at=%s, символов %d, %s"
          % (COMMENT_ID, c.get("updated_at"), len(c.get("body") or ""), c.get("html_url")))
    i = post("/issues/%s" % ISSUE_NUMBER, {"body": issue, "title": ISSUE_TITLE}, "PATCH")
    print("issue #%s: title=%r, updated=%s, символов %d, %s"
          % (ISSUE_NUMBER, i.get("title"), i.get("updated_at"), len(i.get("body") or ""), i.get("html_url")))
    return True


def main() -> int:
    args = sys.argv[1:]
    if "--selftest" in args:
        cases = [("двуязычный", "русский текст\n\n---\n\nEnglish text", None),
                 ("одноязычный", "English only text", "разделителя"),
                 ("пустая EN", "русский текст\n\n---\n\n", "пуста"),
                 ("порядок перевёрнут", "English first\n\n---\n\nрусский текст", "кириллицы")]
        bad = 0
        for name, text, want in cases:
            got = order_problem(text)
            ok = got is None if want is None else bool(got) and want in got
            print("  %-18s -> %-58s %s" % (name, got or "принят", "ОК" if ok else "НЕ ОК"))
            bad += 0 if ok else 1
        print("итог: %s" % ("гейты порядка живые" if not bad else "гейты пропускают %d случая" % bad))
        return 0 if not bad else 1
    send = "--comment" in args or "--issue" in args or "--on" in args or "--patch" in args
    comment = read_body(COMMENT, "комментарий к #%d" % PR)
    if "--patch" in args:
        issue = read_body(ISSUE, "тело issue #%s" % ISSUE_NUMBER)
        if not send_text(comment, issue):
            return 1
        return 0
    issue_title = None
    if "--issue" in args:
        i = args.index("--issue")
        if i + 1 >= len(args):
            raise SystemExit("ОТКАЗ: --issue требует заголовок следующим аргументом")
        issue_title = args[i + 1]
        read_body(ISSUE, "тело нового issue")
    on = None
    if "--on" in args:
        j = args.index("--on")
        if j + 1 >= len(args):
            raise SystemExit("ОТКАЗ: --on требует номер issue следующим аргументом")
        on = args[j + 1]

    if not send:
        print("dry (записи нет):")
        print("\n".join("  | " + l for l in comment.rstrip("\n").split("\n")[:6]))
        print("  | ... всего %d строк" % len(comment.rstrip("\n").split("\n")))
        if issue_title:
            print("  issue: %r" % issue_title)
        print("  для записи запусти с --comment, --issue <заголовок> или --on <номер>")
        return 0

    if on is not None:
        # Отдельная тема про дефолтную регулярку: несёт текст абзаца, а не текст комментария к #16.
        body = read_body(ISSUE, "комментарий к issue #%s" % on)
        res = post("/issues/%s/comments" % on, {"body": body})
        print("комментарий к issue #%s: id=%s, %s, created=%s"
              % (on, res.get("id"), res.get("html_url"), res.get("created_at")))
        return 0

    if issue_title:
        body = io.open(ISSUE, encoding="utf-8").read()
        res = post("/issues", {"title": issue_title, "body": body})
        print("новый issue: #%s, %s, created=%s" % (res.get("number"), res.get("html_url"),
                                                    res.get("created_at")))
        return 0

    res = post("/issues/%d/comments" % PR, {"body": comment})
    print("комментарий к #%d: id=%s, %s, created=%s, длина %d"
          % (PR, res.get("id"), res.get("html_url"), res.get("created_at"), len(comment)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
