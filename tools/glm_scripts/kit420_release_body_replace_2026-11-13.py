"""Тело релиза kit-2026-11-13: заменить блок «меры прогона» на числа нового прогона.

Зачем: после перезаписи ассета прогоном 12 прежний блок врёт - в нём стоят вес и номер
прогона 11, которых на релизе уже нет. Переписывается ровно этот блок: префикс (первые
абзацы витрины) обязан остаться дословно, иначе правка превращается в пересказ.

Режимы:
    --probe           только разобрать живое тело: показать префикс, границу блока и размеры;
                      файл новой добавки не нужен, на GitHub не пишется ничего;
    без флага         собрать новое тело из BODY_FILE, сохранить проект, PATCH не отправлять;
    --apply           отправить PATCH и перечитать тело тем же GET.

Мерка различает причины отказа: 2 - токена нет, тело не прочитано, граница блока не найдена,
файл добавки пуст или не читается, прежний текст не узнаётся в новом (запись не состоялась);
1 - запись прошла, но сверка после GET не сошлась; 0 - тело заменено и проверено чтением.
Отсекается всё от начала блока до конца тела, поэтому до любой записи прежнее тело сохраняется
файлом в STORE_BEFORE - правка остаётся обратимой даже если в отсекаемой части что-то потеряется.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"
BODY_FILE = r"E:/tmp/kit420_run_block_new.md"
AFTER = r"E:/tmp/kit420_release_body_after.md"
STORE_BEFORE = (r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
                r"2026-11-13_session/release-body-before-run12.txt")
# Начало блока прогона в RU-части: по нему режем старый блок.
RU_MARK = "Меры прогона"

def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None

def request(tok, method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": "kit-body-replace",
        "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read() or b"{}"
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:400]}
    except Exception as e:
        return None, {"_error": repr(e)}

def split_body(old):
    lines = old.split("\n")
    idx = None
    for i, ln in enumerate(lines):
        if RU_MARK in ln:
            idx = i
            break
    if idx is None:
        return None, None
    prefix = "\n".join(lines[:idx]).rstrip("\n")
    block = "\n".join(lines[idx:])
    return prefix, block

def main():
    mode = "probe" if "--probe" in sys.argv[1:] else ("apply" if "--apply" in sys.argv[1:] else "build")
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    status, j = request(tok, "GET", "%s/repos/%s/releases/tags/%s" % (API, REPO, TAG))
    if status != 200 or "id" not in j:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: тело релиза не прочитано (status=%s %s)"
              % (status, j.get("_error", "")))
        return 2
    old = j.get("body") or ""
    if not old.strip():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустое тело релиза - менять нечего")
        return 2
    assets = j.get("assets") or []
    print("живое тело: id=%s строк=%d байт=%d ассетов=%d"
          % (j["id"], old.count("\n") + 1, len(old.encode("utf-8")), len(assets)))
    for a in assets:
        print("  ассет id=%s %s size=%s state=%s обновлён=%s"
              % (a.get("id"), a.get("name"), a.get("size"), a.get("state"), a.get("updated_at")))

    prefix, block = split_body(old)
    if prefix is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: граница блока (%r) в теле не найдена" % RU_MARK)
        return 2
    try:
        with open(STORE_BEFORE, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(old)
        print("снимок прежнего тела до любой записи: %s (%d байт)"
              % (STORE_BEFORE, len(old.encode("utf-8"))))
    except OSError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: снимок прежнего тела не сохранён (%s)" % e)
        return 2
    print("разбор: строк до блока=%d (%d байт), строк блока=%d (%d байт)"
          % (prefix.count("\n") + 1, len(prefix.encode("utf-8")),
             block.count("\n") + 1, len(block.encode("utf-8"))))
    print("--- ПРЕФИКС (остаётся дословно) ---")
    for i, ln in enumerate(prefix.split("\n"), 1):
        print("%3d|%s" % (i, ln))
    if mode == "probe":
        print("ИТОГ: граница найдена, запись не выполнялась (режим --probe)")
        return 0

    try:
        with open(BODY_FILE, encoding="utf-8", newline="\n") as fh:
            add = fh.read()
    except OSError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: файл добавки %s не прочитан (%s)" % (BODY_FILE, e))
        return 2
    if not add.strip():
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: файл добавки %s пуст" % BODY_FILE)
        return 2
    print("файл добавки: байт=%d строк=%d" % (len(add.encode("utf-8")), add.count("\n") + 1))

    new = prefix + "\n\n" + add
    if not new.startswith(prefix):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прежний текст не узнаётся в новом - запись отменена")
        return 2
    for needle in (RU_MARK,):
        if new.count(needle) != 1:
            print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в новом теле вхождений %r = %d, ожидался 1"
                  % (needle, new.count(needle)))
            return 2
    with open(AFTER, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    print("новое тело (проект): байт=%d строк=%d - сохранено %s"
          % (len(new.encode("utf-8")), new.count("\n") + 1, AFTER))
    if mode == "build":
        print("режим проверки: PATCH не отправлен")
        return 0

    status, j2 = request(tok, "PATCH", "%s/repos/%s/releases/%s" % (API, REPO, j["id"]),
                         {"body": new})
    if status not in (200, 201):
        print("ЗАПИСЬ НЕ СОСТОЯЛАСЬ: status=%s %s" % (status, j2.get("_error", "")))
        return 2
    status, j3 = request(tok, "GET", "%s/repos/%s/releases/tags/%s" % (API, REPO, TAG))
    if status != 200:
        print("ЗАПИСЬ ОТПРАВЛЕНА, НО НЕ ПРОВЕРЕНА: повторный GET status=%s" % status)
        return 2
    got = j3.get("body") or ""
    print("новое тело (чтение): байт=%d строк=%d" % (len(got.encode("utf-8")), got.count("\n") + 1))
    fails = []
    if got != new:
        fails.append("тело после GET не равно отправленному побайтно")
    if not got.startswith(prefix):
        fails.append("префикс (абзацы витрины) изменён")
    if old.strip() and old.rstrip("\n")[:200] not in got:
        fails.append("первые 200 байт прежнего тела не найдены в новом")
    print("сверка: находитесь в чтении старые числа? %s"
          % ("да, прогон 11 ещё в теле" if "43422717479" in got else "нет, старых чисел нет"))
    if fails:
        print("РАСХОЖДЕНИЕ: " + "; ".join(fails))
        return 1
    print("блок прогона заменён, префикс дословно сохранён, прочитано обратно побайтно равным")
    return 0

if __name__ == "__main__":
    sys.exit(main())
