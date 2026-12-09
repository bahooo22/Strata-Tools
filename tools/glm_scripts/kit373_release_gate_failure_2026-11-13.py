#!/usr/bin/env python3
"""Две мерки по упавшему релизному прогону 43415264688 (событие release).

1) Аннотации прогона - там текст ::error::, поставленный шагом. Логи job недоступны
   (403 - нужны права администратора), поэтому аннотации остаются единственным
   носителем причины.
2) Шаг «Релиз под ассет существует» в двух редакциях: на коммите тега 370c93fad и на
   нынешнем main. Прогон события release исполняет код ТОЙ ревизии, на которую указывает
   тег, - без сверки легко решить, что гейт починен, хотя тег указывает на старое дерево.

Коды: 0 - аннотации сняты и блок найден в обеих ревизиях; 2 - проверка не состоялась.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
RUN = 43415264688
WF = ".github/workflows/kit-release.yml"
NEEDLE = "Релиз под ассет существует"
REFS = ["370c93fad", "main"]


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "User-Agent": "release-run-diag", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def block(txt):
    lines = txt.splitlines()
    try:
        at = next(i for i, l in enumerate(lines) if NEEDLE in l)
    except StopIteration:
        return None
    out = [lines[at]]
    for l in lines[at + 1:]:
        if l.strip().startswith("- name:"):
            break
        out.append(l)
    return "\n".join(out)


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, body = get("%s/repos/%s/actions/runs/%s/annotations" % (API, REPO, RUN), tok)
    if st != 200:
        # 404 у аннотаций - то же ограничение прав, что и у логов job. Это не «ошибки не
        # было», а отсутствие носителя: переходим к сравнению кодов гейта и помечаем находку.
        print("аннотации: HTTP %s - носитель недоступен, причина падения остаётся неизвестной" % st)
    else:
        ann = json.loads(body)
        print("аннотаций=%d" % len(ann))
        for a in ann:
            print("  [%s] %s:%s  %s" % (a.get("annotation_level"), a.get("path"),
                                        a.get("start_line"), (a.get("message") or "")[:400]))
    texts = {}
    for ref in REFS:
        u = "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, ref, WF)
        req = urllib.request.Request(u, headers={"User-Agent": "release-run-diag"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                texts[ref] = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: raw %s HTTP %s" % (ref, e.code))
            return 2
        print("\n== %s: байт=%d" % (ref, len(texts[ref].encode())))
        b = block(texts[ref])
        print(b if b else "  (шага с таким именем нет - гейт добавлен позже)")
    same = block(texts[REFS[0]]) == block(texts[REFS[1]])
    print("\nИТОГ: шаг 7 идентичен в %s и main = %s" % (REFS[0], same))
    return 0


if __name__ == "__main__":
    sys.exit(main())
