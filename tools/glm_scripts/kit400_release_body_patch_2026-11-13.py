"""Тело релиза kit-2026-11-13: добавить меры прогона 11, не трогая прежние абзацы.

Тело витрины уже обещает «архив собирается в GitHub Actions и проходит формат-гейт по байтам», но
чисел, которые это доказывают, в нём нет: вес архива, длительность обеих сборок с нуля, маркеры
патчей в бинарниках.
Правка точечная - прежний текст вставляется дословно, добавка идёт в конец, поэтому ни одно уже
прочитанное пользователем предложение не меняется на пересказ.

Режимы: без флага - собрать тело, сохранить на носитель для leakcheck и НИЧЕГО не писать на GitHub;
с --apply - отправить PATCH и перечитать тело тем же GET. Мерка обязана различать причины отказа,
поэтому коды: 2 - токен не получен, тело не прочитано, прежний текст не узнан в новом или ответ
API не разобран (запись не состоялась); 1 - запись прошла, но сверка после GET не сошлась;
0 - тело дополнено и проверено чтением (либо добавка уже была - идемпотентность).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"
BEFORE = r"E:/tmp/kit386_release_body.md"
AFTER = r"E:/tmp/kit400_release_body_after.md"
# По одному подстроку из каждого блока: они же служат признаком уже внесённой добавки.
MARK_RU = "43422717479"
ADDITION = """Меры прогона, собравшего именно этот архив (прогон 43422717479 от 13.11): 852 112 426 байт,
26 записей, из них 516 353 248 байт занимает CUDA-рантайм. Обе сборки - с нуля, без перенесённого
кэша: Strata 5db1fd6 (main) - настройка 33.9 с и компиляция 2113.8 с, 160 вызовов компилятора и 14
вызовов компоновщика; llama.cpp b206f72 (kit-all-sync) - 12.9 с и 3710.3 с, 315 и 14 соответственно;
вместе 5824.1 с, то есть 97.1 минуты. Проверка, что наши патчи попали в собранные бинарники:
маркеры Strata - 24 совпадения из 24 при полном покрытии 12 из 12 проверяемых коммитов, llama.cpp -
5 из 5 при 3 из 3. cubin есть для всех трёх архитектур: 84, 213 и 447 записей в strata-q36.exe,
strata.exe и ggml-cuda.dll. llama-server.exe - 11 264 байта и без CUDA-кода: этот код лежит
в ggml-cuda.dll, а не в самом сервере. Формат архива проверен по байтам: заголовок и EOCD на месте,
все 12 обязательных записей найдены.

Measures of the run that built this exact archive (run 43422717479, 13.11): 852 112 426 bytes over
26 entries, 516 353 248 of them being the CUDA runtime. Both builds are cold, with no transferred
cache: Strata 5db1fd6 (main) - configure 33.9 s and build 2113.8 s, 160 compiler invocations and 14
linker invocations; llama.cpp b206f72 (kit-all-sync) - 12.9 s and 3710.3 s, 315 and 14 respectively;
5824.1 s together, that is 97.1 minutes. Proof that our patches are inside the built binaries:
Strata markers 24 out of 24 with all 12 of 12 checked commits covered, llama.cpp 5 out of 5 over 3
of 3. cubin is present for all three architectures: 84, 213 and 447 entries in strata-q36.exe,
strata.exe and ggml-cuda.dll. llama-server.exe is 11 264 bytes with no CUDA code - that code lives
in ggml-cuda.dll, not in the server itself. The archive format was checked by bytes: header and EOCD
present, all 12 mandatory entries found.
"""


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def request(tok, method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": "kit-body-patch",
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


def main():
    apply = "--apply" in sys.argv[1:]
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
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: пустое тело релиза - добавлять не к чему")
        return 2
    print("до: id=%s ассетов=%d байт=%d строк=%d"
          % (j["id"], len(j.get("assets") or []), len(old.encode()), old.count("\n") + 1))
    if MARK_RU in old:
        print("добавка уже внесена (в теле есть прогон %s) - запись не нужна" % MARK_RU)
        return 0
    new = old.rstrip("\n") + "\n\n" + ADDITION
    # Прежний текст обязан остаться дословно: иначе правка превращается в пересказ витрины.
    if not new.startswith(old.rstrip("\n")):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: прежний текст не узнаётся в новом - запись отменена")
        return 2
    with open(AFTER, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    print("после (проект): байт=%d строк=%d - сохранено %s"
          % (len(new.encode()), new.count("\n") + 1, AFTER))
    if not apply:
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
    print("после (чтение): байт=%d строк=%d ассетов=%d"
          % (len(got.encode()), got.count("\n") + 1, len(j3.get("assets") or [])))
    fails = []
    if got != new:
        fails.append("тело после GET не равно отправленному")
    if not got.startswith(old.rstrip("\n")):
        fails.append("прежние абзацы изменены")
    for probe in ("852 112 426", "516 353 248", "5824.1", "97.1", "24 out of 24",
                  "11 264", "cubin", "EOCD"):
        if probe not in got:
            fails.append("нет числа/термина в чтении: %s" % probe)
    if fails:
        print("РАСХОЖДЕНИЕ: " + "; ".join(fails))
        return 1
    print("тело дополнено, прежнее - дословно в начале, все контрольные числа прочитаны обратно")
    return 0


if __name__ == "__main__":
    sys.exit(main())
