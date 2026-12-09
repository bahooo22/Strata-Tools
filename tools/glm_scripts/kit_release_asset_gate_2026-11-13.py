#!/usr/bin/env python3
"""Приёмка ВЫПУЩЕННОГО ассета релиза по байтам - снаружи, без скачивания архива.

Чем эта мерка отличается от packaging/kit/ci/verify_zip.sh: тот скрипт живёт внутри
прогона и меряет файл, который только что упаковал pack_kit. Здесь же мерится то, что
фактически лежит на GitHub у пользователя, - и именно поэтому список обязательных
записей и нижняя граница записей здесь обязаны совпадать с verify_zip.sh (иначе две
меры расходятся, и зелёная одна из них ничего не значит).

Архив весит ~830 МиБ, поэтому он НЕ скачивается: читаются три куска диапазонами -
заголовок (4 байта), конец-по-середине (EOCD, 22 байта) и центральный каталог
(несколько килобайт). Из EOCD берётся смещение и размер каталога, из каталога - имена
всех записей. Тот же разбор работает и по локальному файлу (--file): это контроль
меры на настоящем архиве, без неё парсер мог бы «видеть» 26 записей в любом входе.

Авторство загрузки ассета меряется по времени его загрузки и по зелёному прогону, чьё окно
эту загрузку покрывает (с вердиктом шага «Публикация ассетом»), а не по совпадению
head_sha прогона с тегом или с tip: прежняя форма приписывала подтверждение красному
43415264688 и не находила зелёный 43444961732 (замер 13.11, 17:20Z).

Использование:
    python -X utf8 kit_release_asset_gate_2026-11-13.py                # релиз 2026-11-13
    python -X utf8 kit_release_asset_gate_2026-11-13.py <тег>          # другой тег
    python -X utf8 kit_release_asset_gate_2026-11-13.py --file <путь>  # локальный контроль

Коды: 0 - ассет на месте, формат и состав подтверждены; 1 - находки (битый формат,
неполный состав, прогон не зелёный); 2 - проверка не состоялась (нет релиза, нет сети,
пустой или нечитаемый вход).
"""
import json
import os
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "bahooo22/Strata"
GIT_REPO = r"C:\Projects\Strata-3060Ti\engine"
WORKFLOW_FILE = "kit-release.yml"
# Совпадают с verify_zip.sh: MIN_ENTRIES=20 и NEED_DEFAULT из 12 записей.
MIN_ENTRIES = 20
NEED = [
    "START.bat",
    "bin/strata-q36.exe",
    "bin/strata.exe",
    "bin/strata_kq.dll",
    "bin/ggml-cuda.dll",
    "bin/llama-server.exe",
    "kit/classify.py",
    "kit/detect.py",
    "kit/recommend.py",
    "build-measure.json",
    "elf-proof.json",
    "runtime-deps.json",
]
CD_LIMIT = 4 * 1024 * 1024   # больше - значит EOCD прочитан неверно, а не архив такой
PUB_STEP = "Публикация ассетом"   # имя шага в kit-release.yml, по нему ищется вердикт публикации
UA = {"User-Agent": "kit-release-acceptance", "Accept": "application/vnd.github+json"}


def die(msg):
    print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: %s" % msg)
    raise SystemExit(2)


def bad(msg):
    print("НАХОДКА: %s" % msg)
    return 1


def http(url, headers=None, raw=False):
    """Один контракт на весь файл: (status, body). Успешный ответ тоже несёт код -
    прежняя форма (body, headers) делала успех кортежем того же вида, что и ошибка
    (code, text), и проверки «если это ошибка» срабатывали на HTTP 200: живая
    приёмка релиза падала с KeyError на тексте заголовков (замер 13.11, 11:29Z)."""
    h = dict(UA)
    h.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
            data = r.read()
            return r.status, data if raw else json.loads(data.decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200].decode("utf-8", "replace")
    except Exception as e:  # сеть, DNS, таймаут - всё «не состоялось», а не «чисто»
        die("сбой запроса %s: %s" % (url.split("?")[0], e))


def names_from_cd(cd):
    """Имена и незапечённые размеры записей из центрального каталога; разбор по сигнатуре.

    Размеры берутся здесь же, потому что утверждения README о весе отдельных dll
    (`cublas64_13.dll`, `cublaslt64_13.dll`) проверяются именно по центральному каталогу
    выпущенного архива, а скачивание 830+ МиБ ради одной цифры не нужно."""
    names, sizes, off, seen = [], {}, 0, 0
    while off + 46 <= len(cd):
        if cd[off:off + 4] != b"PK\x01\x02":
            break
        n_name = struct.unpack_from("<H", cd, off + 28)[0]
        n_extra = struct.unpack_from("<H", cd, off + 30)[0]
        n_comment = struct.unpack_from("<H", cd, off + 32)[0]
        uncomp = struct.unpack_from("<I", cd, off + 24)[0]
        name = cd[off + 46:off + 46 + n_name].decode("utf-8", "replace")
        clean = re.sub(r"^\./", "", name.replace("\\", "/"))
        names.append(clean)
        sizes[clean] = uncomp
        seen += 1
        off += 46 + n_name + n_extra + n_comment
    if not seen:
        die("центральный каталог разобран на 0 записей при %d байтах - парсер не понял вход" % len(cd))
    return names, sizes


def entries_from_bytes(get_range, size):
    """Общая для файла и для сети мерка: get_range(a, b) -> байты [a, b] включительно."""
    head = get_range(0, 3)
    if head != b"PK\x03\x04":
        return None, "нет заголовка PK\\3\\4 (получено %s) - это не zip" % head.hex()
    tail = get_range(size - 22, size - 1)
    if tail[:4] != b"PK\x05\x06":
        return None, "нет EOCD 504b0506 за 22 байта до конца (получено %s) - архив не откроется" % tail[:4].hex()
    total, cd_size, cd_off = struct.unpack("<H", tail[10:12])[0], struct.unpack("<I", tail[12:16])[0], struct.unpack("<I", tail[16:20])[0]
    if cd_size > CD_LIMIT or cd_off + cd_size > size - 22:
        return None, "EOCD обещает каталог %d байт по смещению %d при файле %d - границы не сходятся" % (cd_size, cd_off, size)
    names, sizes = names_from_cd(get_range(cd_off, cd_off + cd_size - 1))
    if len(names) != total:
        return None, "EOCD заявляет %d записей, каталог отдал %d - листинг неполон" % (total, len(names))
    return {"declared": total, "parsed": len(names), "cd_bytes": cd_size,
            "names": names, "sizes": sizes}, None


def measure_local(path):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        die("файл пуст или недоступен: %s" % path)
    size = os.path.getsize(path)

    def get_range(a, b):
        with open(path, "rb") as f:
            f.seek(a)
            return f.read(b - a + 1)
    return size, get_range


def measure_remote(url, size):
    def get_range(a, b):
        st, body = http(url, {"Range": "bytes=%d-%d" % (a, b)}, raw=True)
        if st not in (200, 206) or not isinstance(body, bytes):
            die("диапазон %d-%d не отдан: HTTP %s %s" % (a, b, st, str(body)[:120]))
        if len(body) != b - a + 1:
            # сервер мог проигнорировать Range и отдать файл целиком: мерка обязана это заметить
            die("запрошен диапазон %d-%d (%d байт), сервер отдал %d байт - Range не работает"
                % (a, b, b - a + 1, len(body)))
        return body
    return size, get_range


def report(res, size, src, findings):
    print("вход: %s (%d байт)" % (src, size))
    print("  объявлено записей=%d разобрано=%d центральный каталог=%d байт"
          % (res["declared"], res["parsed"], res["cd_bytes"]))
    if res["parsed"] < MIN_ENTRIES:
        findings.append(bad("всего %d записей при нижней границе %d - упаковка неполная" % (res["parsed"], MIN_ENTRIES)))
    missing = [n for n in NEED if n not in res["names"]]
    sizes = res.get("sizes") or {}
    for n in res["names"]:
        print("    %s = %d байт" % (n, sizes.get(n, 0)))
    if missing:
        findings.append(bad("в архиве нет обязательных записей: %s" % ", ".join(missing)))
    else:
        print("  все %d обязательных записей на месте" % len(NEED))
    # Числа CUDA-рантайма из README сверяются по этим размерам, а не по памяти:
    # прогон печатает только МиБ, поэтому байтовое утверждение должно иметь первичник.
    rt = {n: s for n, s in sizes.items() if re.search(r"cublas|cudart|cufft|curand|nvrtc", n, re.I)}
    if rt:
        print("  CUDA-рантайм в архиве: %d файлов, %d байт всего" % (len(rt), sum(rt.values())))
        for n in sorted(rt, key=lambda k: -rt[k])[:6]:
            print("    %s = %d" % (n, rt[n]))
    return findings


def git(*args):
    p = subprocess.run(["git", "-C", GIT_REPO] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        die("git %s отказал: %s" % (" ".join(args), p.stderr.strip()[:200]))
    return p.stdout.strip()


def main(argv):
    findings = 0
    if argv and argv[0] == "--file":
        if len(argv) < 2:
            die("--file без пути до архива")
        size, get_range = measure_local(argv[1])
        res, err = entries_from_bytes(get_range, size)
        if err:
            print("НАХОДКА: %s: %s" % (argv[1], err))
            raise SystemExit(1)
        found = report(res, size, argv[1], [])
        raise SystemExit(1 if found else 0)

    tag = argv[0] if argv else "kit-2026-11-13"
    # Имя ассета = "gpu-infer-kit-<дата>.zip", тег = "kit-<дата>": без снятия префикса
    # получалось gpu-infer-kit-kit-<дата>.zip и живой ассет засчитан как отсутствующий.
    asset_name = "gpu-infer-kit-%s.zip" % (tag[4:] if tag.startswith("kit-") else tag)
    head, origin = git("rev-parse", "HEAD"), git("rev-parse", "origin/main")
    print("дерево: HEAD=%s origin/main=%s %s" % (head[:8], origin[:8], "совпадают" if head == origin else "РАЗЛИЧАЮТСЯ (незапушенные коммиты)"))

    st, rel = http("https://api.github.com/repos/%s/releases/tags/%s" % (REPO, tag))
    if st == 404:
        die("релиза с тегом %s в %s ещё нет - приёмать нечего" % (tag, REPO))
    if st != 200 or not isinstance(rel, dict):
        die("ответ API по релизу %s: HTTP %s %s" % (tag, st, str(rel)[:120]))
    print("релиз: id=%s tag=%s published_at=%s target_commitish=%s"
          % (rel.get("id"), rel.get("tag_name"), rel.get("published_at"), str(rel.get("target_commitish"))))
    # target_commitish у релиза - ИМЯ ВЕТКИ ("main"), а не коммит: сверять его с sha
    # бессмысленно, мера была ложнокрасной. Коммит тега берётся из git-ref.
    st_ref, ref = http("https://api.github.com/repos/%s/git/ref/tags/%s" % (REPO, tag))
    if st_ref != 200 or not isinstance(ref, dict):
        die("тег %s как git-ref недоступен (HTTP %s %s) - сверять коммит релиза нечем"
            % (tag, st_ref, str(ref)[:120]))
    tag_sha = ref["object"]["sha"]
    if ref["object"]["type"] != "commit":
        st_obj, obj = http("https://api.github.com/repos/%s/git/tags/%s" % (REPO, tag_sha))
        if st_obj != 200 or not isinstance(obj, dict):
            die("аннотированный тег %s (%s) не разобран: HTTP %s" % (tag, tag_sha[:8], st_obj))
        tag_sha = obj["object"]["sha"]
    print("коммит тега %s: %s (git-ref object type=%s)" % (tag, tag_sha[:8], ref["object"]["type"]))
    if tag_sha != origin:
        # Здесь только расстояние, без вердикта: к какому дереву относятся выпущенные
        # файлы, решает прогон-подтверждение ниже (он и есть автор байтов), а не tip
        # main. Отставание тега от tip - вопрос о передвижении тега, он за владельцем.
        ahead = git("rev-list", "--count", "%s..%s" % (tag_sha, origin))
        print("  тег отстаёт от tip main на %s коммит(ов) - передвигать тег решает владелец "
              "релиза, к ассету это отношения не имеет" % ahead)
    if head != origin:
        findings += bad("в релиз попало дерево без незапушенных коммитов этого вечера")

    assets = rel.get("assets") or []
    if not assets:
        die("у релиза %s нет ни одного ассета - публикация не состоялась" % tag)
    hit = [a for a in assets if a.get("name") == asset_name]
    other = [a for a in assets if re.search(r"^gpu-infer-kit-.*\.zip$", str(a.get("name")))]
    if not hit and len(other) == 1:
        # Имя архива pack_kit.ps1 (:720) берёт дату НЕ из тега, а из build-measure.json
        # (`started` прогона), поэтому за полночь имя ассета законно расходится с тегом:
        # совпало ровно одно имя из шаблонных - мерить его, а не объявлять отсутствующим.
        asset_name = str(other[0].get("name"))
        print("  имя ассета %s отличается от производного от тега - принято как проверяемое" % asset_name)
        hit = other
    if not hit:
        print("НАХОДКА: ассет %s отсутствует, есть: %s" % (asset_name, ", ".join(str(a.get("name")) for a in assets)))
        raise SystemExit(1)
    if len(hit) > 1:
        findings += bad("под имя %s подпало %d ассета - мерка не знает, какой из них комплект"
                        % (asset_name, len(hit)))
    a = hit[0]
    print("ассет: name=%s state=%s size=%d content_type=%s downloads=%s"
          % (a.get("name"), a.get("state"), a.get("size"), a.get("content_type"), a.get("download_count")))
    if a.get("state") != "uploaded":
        die("ассет в состоянии %s - загрузка не завершена" % a.get("state"))
    # content_type только печатается: GitHub ставит application/zip по расширению и на битом
    # tar-под-.zip, поэтому доказательством формата он быть не может - им меряют байты ниже.

    url = a["browser_download_url"]
    size, get_range = measure_remote(url, int(a["size"]))
    res, err = entries_from_bytes(get_range, size)
    if err:
        findings += bad("%s: %s" % (asset_name, err))
        print("ИТОГ: находок=%d" % findings)
        raise SystemExit(1)
    findings += len(report(res, size, url.split("?")[0], []))

    st_runs, runs = http("https://api.github.com/repos/%s/actions/workflows/%s/runs?per_page=50" % (REPO, WORKFLOW_FILE))
    if st_runs != 200 or not isinstance(runs, dict):
        die("список прогонов %s: HTTP %s" % (WORKFLOW_FILE, st_runs))
    rs = runs.get("workflow_runs") or []
    if not rs:
        die("у %s нет ни одного прогона - проверить нечего" % WORKFLOW_FILE)
    # Авторство загрузки ассета доказывается временем загрузки и прогоном, который в этот момент
    # работал, а не совпадением head_sha с тегом или с tip. Прежняя редакция искала
    # прогоны по дереву: замер 13.11, 17:20Z дал «success среди них нет» и назвал
    # красный 43415264688 (он падает на дешёвом гейте существования релиза за 47 с),
    # хотя ассет выложен зелёным прогоном 43444961732 на дереве 3483b929 - оно не
    # совпадает ни с тегом 370c93fa, ни с tip 371d29be. Мерка приписывала подтверждение
    # не тому, кто его дал, и не находила того, кто дал.
    upl = str((a.get("uploader") or {}).get("login"))
    ac = str(a.get("created_at"))
    print("загрузчик ассета: %s, создан=%s, обновлён=%s" % (upl, ac, a.get("updated_at")))
    green = [r for r in rs if r.get("conclusion") == "success"]

    def line(r):
        return "run_id=%s event=%s head_sha=%s окно=%s..%s" % (
            r.get("id"), r.get("event"), str(r.get("head_sha"))[:8],
            r.get("created_at"), r.get("updated_at"))

    print("прогонов %s в выборке=%d, из них success=%d" % (WORKFLOW_FILE, len(rs), len(green)))
    cover = [r for r in green if str(r.get("created_at")) <= ac <= str(r.get("updated_at"))]
    build_sha = None
    if upl != "github-actions[bot]":
        findings += bad("ассет загружен не Actions (загрузчик %s). Если архив выложен "
                        "вручную, это обязано быть сказано словами в теле релиза, а не "
                        "прикрыто номером прогона" % upl)
    elif not cover:
        findings += bad("время загрузки ассета %s не попадает ни в одно окно из %d зелёных "
                        "прогонов %s - выложенный архив не подтверждён ни одним прогоном: %s"
                        % (ac, len(green), WORKFLOW_FILE,
                           "; ".join(line(r) for r in green[:3]) or "зелёных прогонов нет"))
    else:
        r = cover[0]
        build_sha = str(r.get("head_sha"))
        st_j, jobs = http("https://api.github.com/repos/%s/actions/runs/%s/jobs?per_page=100"
                          % (REPO, r["id"]))
        if st_j != 200 or not isinstance(jobs, dict) or not jobs.get("jobs"):
            die("job прогона %s не отданы (HTTP %s %s) - шаг публикации не проверить"
                % (r["id"], st_j, str(jobs)[:120]))
        steps = [s for j in jobs["jobs"] for s in (j.get("steps") or [])]
        pub = [s for s in steps if PUB_STEP in str(s.get("name"))]
        if not pub:
            die("в прогоне %s нет шага с именем, содержащим «%s» (шагов %d) - мерка не "
                "знает, как называется публикация" % (r["id"], PUB_STEP, len(steps)))
        print("прогон-подтверждение: %s; шагов=%d, шаг публикации=%s с вердиктом=%s"
              % (line(r), len(steps), pub[0].get("name"), pub[0].get("conclusion")))
        if len(cover) > 1:
            print("  внимание: время загрузки покрывают %d зелёных прогона, взят первый"
                  % len(cover))
        if pub[0].get("conclusion") != "success":
            findings += bad("шаг «%s» в прогоне %s имеет вердикт %s - этот прогон ассет "
                            "не выкладывал" % (PUB_STEP, r["id"], pub[0].get("conclusion")))
    # Соответствие тега выпущенным файлам: тег обязан указывать на дерево прогона,
    # которому принадлежат байты, с точностью до путей, не влияющих на бинарники.
    if build_sha:
        paths = [p for p in git("diff", "--name-only", tag_sha, build_sha).splitlines() if p]
        hard = [p for p in paths if not p.startswith(".github/") and not p.endswith(".md")]
        if build_sha == tag_sha:
            print("  тег указывает ровно на дерево прогона, собранного из которого лежит "
                  "ассет")
        elif hard:
            findings += bad("тег = %s, прогон-подтверждение собран на %s; различаются пути, "
                            "влияющие на бинарники: %s" % (tag_sha[:8], build_sha[:8],
                                                           ", ".join(hard)))
        else:
            print("  тег=%s, дерево прогона=%s: расходятся на %d путь, и все - тексты (.md) "
                  "или CI (.github/); собранные бинарники тегу соответствуют, а README внутри "
                  "архива - редакция дерева прогона (см. размеры записей README выше)"
                  % (tag_sha[:8], build_sha[:8], len(paths)))
    print("ИТОГ: находок=%d записей=%d обязательных=%d" % (findings, res["parsed"], len(NEED)))
    raise SystemExit(1 if findings else 0)


if __name__ == "__main__":
    # Без guard импорт этой мерки из kit440 (разбор артефакта прогона) выполнял её main
    # целиком и сжигал живую приёмку релиза вместо разбора артефакта.
    main(sys.argv[1:])
