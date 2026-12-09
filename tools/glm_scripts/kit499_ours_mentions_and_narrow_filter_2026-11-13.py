#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добор к kit498: то, что прежняя мера не сняла, и узкий фильтр по нашей конфигурации.

kit498 закрыла широкие срезы (новые записи апстримов, упоминания по подстрокам, перекрёстные
ссылки, форки апстримов). Здесь четыре недостающих среза одним прогоном:

1. НАШИ репозитории (bahooo22/Strata, bahooo22/llama.cpp, bahooo22/gpu-unlock): сколько форков,
   звёзд и подписчиков всего и сколько появилось после границы. kit498 считала форки только
   апстримов, поэтому «кто нас форкает» оставлено без ответа.
2. Сообщения в наших девяти обсуждениях: комментарии issue и замечания ревью к PR, только те,
   что написаны после границы, с автором и длиной. kit498 снимала таймлайны и видела там только
   перекрёстные ссылки, а не текст ответов.
3. Упоминания по факту ссылки на наш репозиторий или @bahooo22, с фрагментом текста (text-match):
   подстрока «strata-q36» — это внутреннее имя движка у апстрима, она не доказывает, что упомянуты
   именно мы, поэтому здесь ищем адрес репозитория и ник.
4. Узкий фильтр по нашей конфигурации (3060 Ti / sm_86 / 8 ГиБ, Qwen3.6-35B-A3B и кванты
   Unsloth-UD, MoE-эксперты и их арена, окна 64k-160k и fit_max_tokens, KV-кванты, FA, MTP,
   пиннинг и large pages, детерминизм, OOM и старт, Windows) — по заголовку И телу, поэтому
   список апстримных записей снимается заново, уже с телами.

Широкие темы стенда в этом файле не повторяются: они в filter_issues_2026-11-11.py, который
использует kit498. Здесь только аппаратно-флаговая ось.

Коды возврата: 0 — все срезы сняты и находок нет; 1 — находки есть; 2 — хотя бы один запрос не
состоялся (тогда список причин печатается, и «пусто» читать нельзя).

Запуск:
    python -X utf8 kit499_ours_mentions_and_narrow_filter_2026-11-13.py --since 2026-11-11 \
        --out E:/tmp/upstream-narrow-2026-11-13.md --raw E:/tmp/upstream-narrow-2026-11-13.json
    python -X utf8 <этот файл> --selftest          # саботаж-контроль: ждём rc=2
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"

OURS = ["bahooo22/Strata", "bahooo22/llama.cpp", "bahooo22/gpu-unlock"]

# наши обсуждения: номер -> (репозиторий, является ли PR)
OUR_THREADS = {
    "Niko1221/Strata": [5466, 5467, 5468, 5464, 5465, 5391, 5448, 5069],
    "ggml-org/llama.cpp": [31850],
}

# чем ищем упоминание нас: адрес нашего репозитория и ник
MENTION_QUERIES = [
    ('адрес "github.com/bahooo22" (весь GitHub)', '"github.com/bahooo22"', False),
    ('ник "@bahooo22" через упоминание (весь GitHub)', 'mentions:bahooo22', False),
    ('адрес "bahooo22/gpu-unlock" (весь GitHub)', '"bahooo22/gpu-unlock"', False),
    ('адрес "bahooo22/Strata" в Niko1221/Strata', 'repo:Niko1221/Strata "bahooo22/Strata"', False),
    ('адрес "bahooo22/llama.cpp" в ggml-org/llama.cpp',
     'repo:ggml-org/llama.cpp "bahooo22/llama.cpp"', False),
]

CONFIG = {
    "железо 3060/sm_86/8ГБ": ["3060", "sm_86", "8 gb", "8gb", "ga102", "8 gi", "6 gb", "7 gb"],
    "движок q36/qwen3.6": ["q36", "strata-q36", "qwen3.6", "qwen36", "35b-a3b", "a3b"],
    "кванты UD/IQ3_S/IQ4_XS": ["ud-", "unsloth", "iq3_s", "iq4_xs", "q2_k", "q4_k_xl",
                               "q5_k_xl", "iq2_xs", "q6_k"],
    "эксперты MoE/арена": ["n-cpu-moe", "n_cpu_moe", "cpu expert", "experts cpu", "expert cache",
                           "expert arena", "expert_slots", "expert buffer", "htod", "moe cache",
                           "expert offload", "offload experts", "hot experts"],
    "окна и fit_max_tokens": ["64k", "80k", "96k", "128k", "160k", "256k", "512k", "32k",
                              "long context", "context length", "context window",
                              "fit_max_tokens", "max_tokens", "n_ctx"],
    "KV-кванты": ["kv cache", "kv-cache", "quantized kv", "kv q4", "q4_0 kv", "-ctk", "-ctv",
                  "cache type", "k8v4"],
    "flash attention": ["flash attention", "flash_attn", "-fa ", "fa on", "fa off",
                        "mma.m16n8k16"],
    "MTP/драфт": ["mtp", "dflash", "draft", "speculative", "--mtp-q4", "conf_steps",
                  "drafter", "multi-token"],
    "пиннинг/large pages": ["large pages", "mem_large_pages", "partial pin", "partial-pin",
                            "pinned", "cudaHostRegister", "page lock", "awe"],
    "детерминизм": ["determinis", "temp=0", "temperature 0", "temp 0", "reproducib",
                    "same output", "bit-exact"],
    "старт и OOM": ["failed to start", "illegal memory access", "cuda error", "out of memory",
                    "oom", "crash", "hard-powers-off", "dump", "engine died", "cannot be loaded",
                    "unable to load"],
    "Windows/CUDA": ["windows", "python.exe", "msvc", "win32", "cuda"],
}

PAGE_STOP = 8

# Ядро: то, что совпадает с нашей сборкой напрямую, а не с темой стенда в целом.
# Без «окон» и без «cuda/windows» — они дают шум, потому что есть у каждого отчёта.
CORE = {
    "наше железо (3060 / sm_86 / ga102)": ["3060", "sm_86", "ga102"],
    "8 ГиБ VRAM": ["8 gb", "8gb", "8 gi"],
    "наши флаги и API": ["fit_max_tokens", "vram-reserve-mib", "vram_reserve_mib",
                         "moe-cache-mib", "moe_cache_mib", "att-mb", "att_mb", "mtp-q4",
                         "conf_steps", "mem_large_pages", "partial_pin", "partial-pin",
                         "n-cpu-moe", "n_cpu_moe", "kv-q4", "draft-vocab"],
    "наш комплект и наши артефакты": ["gpu-infer-kit", "strata-q36.exe", "strata_kq",
                                      "kit-all", "gpu-unlock", "bahooo22"],
    "арена экспертов и оффлоад": ["expert arena", "expert cache", "expert_slots", "cold store",
                                  "cold-store", "hot expert", "cpu expert", "expert offload",
                                  "expert buffer"],
    "наши кванты": ["ud-iq3_s", "ud-iq4_xs", "ud-q2_k", "iq3_s", "iq4_xs"],
}


def core_of(text: str):
    hits = []
    for key, words in CORE.items():
        if any(w in text for w in words):
            hits.append(key)
    return hits


def token() -> str:
    import subprocess
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


class Sink:
    """Журнал запросов: отличает «не состояние» (rc=2) от «пусто».

    404 по умолчанию считается несостоявшимся запросом: иначе несуществующий репозиторий
    выглядит как «записей нет». Для эндпоинтов, где 404 — штатный ответ (обсуждение не PR),
    передаётся ok404=True, и тогда это состояние, а не отказ.
    """

    def __init__(self) -> None:
        self.dead: list = []

    def get(self, path: str, accept: str = "", retries: int = 2, ok404: bool = False):
        url = path if path.startswith("http") else API + path
        for attempt in range(retries + 1):
            req = urllib.request.Request(url, headers={
                "User-Agent": "strata-kit-ci/1.0",
                "Accept": accept or "application/vnd.github+json",
            })
            if TOK:
                req.add_header("Authorization", "token " + TOK)
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    raw = r.read()
                return (json.loads(raw or b"null"), 200, "")
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    if ok404:
                        return (None, 404, "404")
                    self.dead.append("%s -> HTTP 404 (нет такого объекта)" % path)
                    return (None, 404, "HTTP 404")
                if exc.code in (403, 429) and attempt < retries:
                    time.sleep(20)
                    continue
                if exc.code >= 500 and attempt < retries:
                    time.sleep(8)
                    continue
                self.dead.append("%s -> HTTP %s" % (path, exc.code))
                return (None, exc.code, "HTTP %s" % exc.code)
            except Exception as exc:                        # noqa: BLE001
                if attempt < retries:
                    time.sleep(10)
                    continue
                self.dead.append("%s -> %s" % (path, exc))
                return (None, 0, str(exc))
        return (None, 0, "исчерпаны повторы")


def since_iso(since: str) -> str:
    return since + "T00:00:00Z"


def list_with_bodies(sink: Sink, repo: str, since: str, log):
    """Список записей, созданных после границы, С ТЕЛАМИ (иначе узкий фильтр невозможен)."""
    items = []
    for page in range(1, PAGE_STOP + 1):
        path = ("/repos/%s/issues?state=all&sort=created&direction=desc&per_page=100&page=%d"
                % (repo, page))
        batch, code, _ = sink.get(path)
        if code != 200:
            log.append("НЕ СОСТОЯЛСЯ список %s страница %d" % (repo, page))
            break
        if not batch:
            break
        stop = False
        for it in batch:
            created = (it.get("created_at") or "")[:10]
            if created >= since:
                items.append(it)
            else:
                stop = True
        if stop or len(batch) < 100:
            break
    return items


def narrow_of(text: str):
    hits = []
    for key, words in CONFIG.items():
        if any(w in text for w in words):
            hits.append(key)
    return hits


def snippet(text: str, needles, ctx: int = 130) -> str:
    low = text.lower()
    for nd in needles:
        i = low.find(nd.lower())
        if i >= 0:
            a = max(0, i - ctx)
            b = min(len(text), i + len(nd) + ctx)
            return " ".join(text[a:b].split())
    return ""


def locate(sink: "Sink", item: dict):
    """Где именно стоит ник или адрес: в теле обсуждения или в одном из комментариев."""
    needles = ["@bahooo22", "%s/" % "bahooo22"]
    res = []
    obj, code, _ = sink.get("/repos/%s/issues/%d" % (item["repo"], item["number"]))
    if code == 200 and isinstance(obj, dict):
        s = snippet(obj.get("body") or "", needles)
        if s:
            res.append({"where": "тело обсуждения",
                        "who": (obj.get("user") or {}).get("login", ""), "text": s})
    com, code, _ = sink.get("/repos/%s/issues/%d/comments?per_page=100"
                            % (item["repo"], item["number"]))
    if code == 200 and isinstance(com, list):
        for c in com:
            s = snippet(c.get("body") or "", needles)
            if s:
                res.append({"where": "комментарий %s" % c.get("created_at", "")[:10],
                            "who": (c.get("user") or {}).get("login", ""), "text": s})
    return res


def row(it, hits, core):
    kind = "PR" if "pull_request" in it else "issue"
    return {
        "repo": it["repository_url"].split("/repos/")[1],
        "number": it["number"],
        "kind": kind,
        "state": it.get("state"),
        "created": (it.get("created_at") or "")[:10],
        "updated": (it.get("updated_at") or "")[:10],
        "author": (it.get("user") or {}).get("login", ""),
        "ours": (it.get("user") or {}).get("login", "") == "bahooo22",
        "comments": it.get("comments", 0),
        "signs": hits,
        "core": core,
        "title": (it.get("title") or "")[:150],
        "url": it.get("html_url") or "",
        "body_len": len(it.get("body") or ""),
    }


LEAKCHECK = pathlib.Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")


def canon_cjk():
    """Диапазон иероглифов берём у единой меры leakcheck, а не заводим свой:
    иначе очистка дайджеста и её приёмка разойдутся. Нет меры — проверка не
    состоялась, а не молчаливая подделка диапазона."""
    import importlib.util
    if not LEAKCHECK.exists():
        raise SystemExit("не состоялся: мера %s не найдена" % LEAKCHECK)
    spec = importlib.util.spec_from_file_location("leakcheck", LEAKCHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CJK


CJK_RE = canon_cjk()
# Канон ищет по одному символу; для замены подряд идущих одним маркером
# оборачиваем тот же класс в квантификатор, не меняя сам диапазон.
CJK_RUN = re.compile("[%s]+" % CJK_RE.pattern[1:-1])


def scrub(text: str):
    """Наш дайджест обязан быть без иероглифов: они приходят в чужих апстримных
    заголовках и в цитатах. Первичник (.json) остаётся сырьём — чистим только
    печатный носитель и считаем замены, чтобы мерку leakcheck нельзя было
    пройти молчанием. Возвращает (текст, число замен)."""
    return CJK_RUN.subn("[иероглифы убраны]", text)


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-11")
    ap.add_argument("--threads-since", default="",
                    help="граница для среза сообщений; по умолчанию --since. "
                         "Отдельная ранняя граница отвечает на «писали ли нам вообще»")
    ap.add_argument("--skip-narrow", action="store_true",
                   help="не снимать срез 4 (узкий фильтр) — повторный прогон только сообщений")
    ap.add_argument("--expand-mentions", action="store_true",
                    help="для каждой находки упоминания вытащить место, где стоит ник или адрес")
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--raw", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv[1:])
    sink = Sink()

    if a.selftest:
        # саботаж-контроль границы: отсутствующий объект обязан попасть в dead,
        # а штатный 404 «это не PR» — не обязан
        sink.get("/repos/bahooo22/kit499-nonexistent-repo/forks")
        bad = len(sink.dead)
        sink.get("/repos/Niko1221/Strata/pulls/5465/comments?per_page=100", ok404=True)
        good = len(sink.dead)
        print("саботаж-контроль: после отсутствующего объекта dead=%d, после штатного 404 "
              "«это не PR» dead=%d" % (bad, good))
        for d in sink.dead:
            print("  " + d)
        # саботаж-контроль очистки: подставной запуск иероглифов обязан исчезнуть
        # целиком, а чистая русская строка — не измениться ни на символ; иначе
        # scrub проходит мерку, молча съедая текст. Сами иероглифы в исходнике
        # заданы escape-последовательностями, чтобы не засорять наш же код.
        dirt = "данные \u4e00\u4e8c\u4e09 конец"
        clean = "данные без иероглифов конец"
        s_dirt, n_dirt = scrub(dirt)
        s_clean, n_clean = scrub(clean)
        left = len(CJK_RE.findall(s_dirt))
        print("очистка: замен=%d осталось=%d; на чистой строке замен=%d, "
              "длина совпала=%s" % (n_dirt, left, n_clean, len(s_clean) == len(clean)))
        # запросы без HTTP-статуса (DNS, таймаут) значат «запрос не состоялся»,
        # а не «контроль не сработал»: без сети проверка 404 не снята вообще
        if any("HTTP" not in d for d in sink.dead):
            print("ВЕРДИКТ: контроль НЕ СОСТОЯЛСЯ — запросы к API не прошли")
            return 2
        ok = (bad == 1 and good == bad) and (n_dirt == 1 and left == 0 and n_clean == 0)
        print("ВЕРДИКТ: %s" % ("контроль сработал" if ok else "контроль НЕ сработал"))
        return 0 if ok else 1

    since = a.since
    t_since = a.threads_since or since
    s_iso = since_iso(since)
    t_iso = since_iso(t_since)
    log: list = []
    out: dict = {"since": since, "ours": {}, "threads": {}, "mentions": {}, "narrow": {}}
    findings = 0

    # --- срез 1: наши репозитории -------------------------------------------------------
    for r in OURS:
        meta, code, _ = sink.get("/repos/%s" % r)
        if code != 200:
            log.append("НЕ СОСТОЯЛСЯ метаданные %s" % r)
            continue
        forks, code, _ = sink.get("/repos/%s/forks?sort=newest&per_page=100" % r)
        if code != 200:
            forks = []
            log.append("НЕ СОСТОЯЛСЯ форки %s" % r)
        new_forks = [(f["full_name"], (f.get("created_at") or "")[:10])
                     for f in forks if (f.get("created_at") or "")[:10] >= since]
        stars, code, _ = sink.get("/repos/%s/stargazers?per_page=100" % r,
                                  accept="application/vnd.github.v3.star+json")
        if code != 200:
            stars = []
            log.append("НЕ СОСТОЯЛСЯ звёзды %s" % r)
        new_stars = [s.get("starred_at", "")[:10] for s in stars
                     if (s.get("starred_at") or "")[:10] >= since]
        out["ours"][r] = {
            "forks_total": meta.get("forks_count"),
            "stars_total": meta.get("stargazers_count"),
            "watchers_total": meta.get("subscribers_count"),
            "pushed_at": meta.get("pushed_at"),
            "forks_listed": len(forks),
            "new_forks": new_forks,
            "stars_listed": len(stars),
            "new_stars": len(new_stars),
        }
        findings += len(new_forks) + len(new_stars)

    # --- срез 2: сообщения в наших обсуждениях -------------------------------------------
    for repo, nums in OUR_THREADS.items():
        for n in nums:
            key = "%s#%d" % (repo, n)
            com, code, _ = sink.get("/repos/%s/issues/%d/comments?per_page=100&since=%s"
                                    % (repo, n, t_iso))
            if code != 200:
                com = []
                log.append("НЕ СОСТОЯЛИСЬ комментарии %s" % key)
            mine = [c for c in com if (c.get("user") or {}).get("login") != "bahooo22"]
            rev, code, _ = sink.get("/repos/%s/pulls/%d/comments?per_page=100" % (repo, n),
                                    ok404=True)
            if code == 404:
                rev = []                                  # не PR — это состояние, а не отказ
            elif code != 200:
                rev = []
                log.append("НЕ СОСТОЯЛИСЬ замечания ревью %s" % key)
            else:
                rev = [x for x in rev
                       if (x.get("created_at") or "")[:10] >= t_since
                       and (x.get("user") or {}).get("login") != "bahooo22"]
            rv, code, _ = sink.get("/repos/%s/pulls/%d/reviews?per_page=100" % (repo, n),
                                   ok404=True)
            if code not in (200, 404):
                rv = []
                log.append("НЕ СОСТОЯЛИСЬ просмотры ревью %s" % key)
            elif code == 404:
                rv = []
            else:
                rv = [x for x in rv
                      if (x.get("submitted_at") or "")[:10] >= t_since
                      and (x.get("user") or {}).get("login") != "bahooo22"]
            rec = {"issue_comments": [{
                        "who": (c.get("user") or {}).get("login", ""),
                        "at": (c.get("created_at") or "")[:16].replace("T", " "),
                        "len": len(c.get("body") or ""),
                        "excerpt": " ".join((c.get("body") or "").split())[:180]}
                        for c in com if (c.get("user") or {}).get("login") != "bahooo22"],
                "review_comments": [{
                        "who": (x.get("user") or {}).get("login", ""),
                        "at": (x.get("created_at") or "")[:16].replace("T", " "),
                        "path": (x.get("path") or "")[:60],
                        "len": len(x.get("body") or ""),
                        "excerpt": " ".join((x.get("body") or "").split())[:180]}
                        for x in rev],
                "reviews": [{
                        "who": (x.get("user") or {}).get("login", ""),
                        "at": (x.get("submitted_at") or "")[:16].replace("T", " "),
                        "state": x.get("state"),
                        "excerpt": " ".join((x.get("body") or "").split())[:180]}
                        for x in rv]}
            out["threads"][key] = rec
            findings += len(rec["issue_comments"]) + len(rec["review_comments"]) + len(rec["reviews"])

    # --- срез 3: упоминания по адресу репозитория и нику ----------------------------------
    for label, q, _ in MENTION_QUERIES:
        path = "/search/issues?q=%s&per_page=30" % urllib.parse.quote(q)
        body, code, _ = sink.get(path, accept="application/vnd.github.v3.text-match+json")
        time.sleep(2.5)
        if code != 200 or not isinstance(body, dict):
            log.append("НЕ СОСТОЯЛСЯ поиск «%s»" % label)
            continue
        items = []
        for it in body.get("items") or []:
            tm = [{"prop": t.get("property"), "frag": " ".join((t.get("fragment") or "").split())[:200]}
                  for t in it.get("text_matches") or []]
            items.append({
                "repo": it["repository_url"].split("/repos/")[1],
                "number": it["number"],
                "kind": "PR" if "pull_request" in it else "issue",
                "state": it.get("state"),
                "created": (it.get("created_at") or "")[:10],
                "author": (it.get("user") or {}).get("login", ""),
                "title": (it.get("title") or "")[:140],
                "url": it.get("html_url") or "",
                "matches": tm})
        if a.expand_mentions:
            for it in items:
                if not it["matches"]:
                    it["where"] = locate(sink, it)
        out["mentions"][label] = {"total": body.get("total_count"), "items": items}
        findings += len(items)

    # --- срез 4: узкий фильтр по нашей конфигурации ---------------------------------------
    narrow_rows = []
    if a.skip_narrow:
        log.append("срез 4 (узкий фильтр) пропущен флагом --skip-narrow")
    else:
        for ups in ["Niko1221/Strata", "ggml-org/llama.cpp"]:
            items = list_with_bodies(sink, ups, since, log)
            hit = core_hit = foreign = 0
            for it in items:
                text = ((it.get("title") or "") + " " + (it.get("body") or "")).lower()
                hits = narrow_of(text)
                core = core_of(text)
                if not (hits or core):
                    continue
                narrow_rows.append(row(it, hits, core))
                hit += 1
                if core:
                    core_hit += 1
                if (it.get("user") or {}).get("login") != "bahooo22":
                    foreign += 1
            out.setdefault("narrow_scan", {})[ups] = {"scanned": len(items), "matched": hit,
                                                      "matched_core": core_hit,
                                                      "matched_foreign": foreign}
            log.append("просмотрено %s: создано после %s %d записей, узких попаданий %d, "
                       "из них прямых пересечений с нашей сборкой %d, чужих %d"
                       % (ups, since, len(items), hit, core_hit, foreign))

    core_rows = [r for r in narrow_rows if r["core"]]
    other_rows = [r for r in narrow_rows if not r["core"]]
    core_rows.sort(key=lambda r: (-len(r["core"]), r["repo"], -r["number"]))
    other_rows.sort(key=lambda r: (-len(r["signs"]), r["repo"], -r["number"]))
    out["narrow"]["core"] = core_rows
    out["narrow"]["other"] = other_rows
    findings += len(narrow_rows)

    # --- дайджест -------------------------------------------------------------------------
    L: list = ["# Добор: наши репозитории, сообщения, упоминания и узкий фильтр (с %s)\n" % since]
    L.append("## Наши репозитории: форки, звёзды, подписчики\n")
    for r, v in out["ours"].items():
        L.append("### %s — форков %s (новых с границы %d), звёзд %s (новых %d), следящих %s, "
                 "последний push %s" % (r, v["forks_total"], len(v["new_forks"]),
                                          v["stars_total"], v["new_stars"], v["watchers_total"],
                                          v["pushed_at"]))
        for name, day in v["new_forks"][:20]:
            L.append("- форк %s создан %s" % (name, day))
        L.append("")
    if not out["ours"]:
        L.append("(срез не снят)\n")

    L.append("## Сообщения в наших обсуждениях с %s (кроме наших собственных)\n" % t_since)
    for key, v in out["threads"].items():
        tot = len(v["issue_comments"]) + len(v["review_comments"]) + len(v["reviews"])
        L.append("### %s — чужих сообщений: %d (комментариев %d, замечаний к строкам %d, "
                 "решений ревью %d)" % (key, tot, len(v["issue_comments"]),
                                        len(v["review_comments"]), len(v["reviews"])))
        for c in v["issue_comments"]:
            L.append("- комментарий от %s %s, %d симв.: %s" % (c["who"], c["at"], c["len"],
                                                               c["excerpt"]))
        for c in v["review_comments"]:
            L.append("- замечание от %s %s по %s, %d симв.: %s" % (c["who"], c["at"], c["path"],
                                                                   c["len"], c["excerpt"]))
        for c in v["reviews"]:
            L.append("- решение ревью от %s %s (%s): %s" % (c["who"], c["at"], c["state"],
                                                            c["excerpt"]))
        L.append("")

    L.append("## Упоминания нас (адрес репозитория и ник, с фрагментом текста)\n")
    for label, v in out["mentions"].items():
        L.append("### %s — всего %s" % (label, v["total"]))
        for it in v["items"]:
            L.append("- %s %s#%d (%s, %s, %s) %s" % (it["kind"], it["repo"], it["number"],
                                                    it["state"], it["created"], it["author"],
                                                    it["title"]))
            for m in it["matches"]:
                L.append("    - фрагмент в «%s»: %s" % (m["prop"], m["frag"]))
            for w in it.get("where", []):
                L.append("    - найдено в %s, автор %s: %s" % (w["where"], w["who"], w["text"]))
        L.append("")

    L.append("## Узкий фильтр: новое в апстримах, касающееся нашей конфигурации\n")
    for k, v in out.get("narrow_scan", {}).items():
        L.append("- %s: создано после границы %d, попало в узкий фильтр %d, из них чужих %d, "
                 "прямых пересечений с нашей сборкой %d"
                 % (k, v["scanned"], v["matched"], v["matched_foreign"], v["matched_core"]))
    L.append("")

    def table(rows, cols):
        L.append("| репозиторий | тип | номер | состояние | создан | автор | комм. | %s | заголовок |"
                 % cols)
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for r in rows:
            who = r["author"] + (" (наш)" if r["ours"] else "")
            marks = ", ".join(r["core"] if cols == "прямые признаки" else r["signs"])
            L.append("| %s | %s | [#%d](%s) | %s | %s | %s | %d | %s | %s |"
                     % (r["repo"], r["kind"], r["number"], r["url"], r["state"], r["created"],
                        who, r["comments"], marks, r["title"]))

    L.append("### Прямое пересечение с нашей сборкой (наше железо, наши флаги, наши кванты): "
             "%d записей\n" % len(core_rows))
    if core_rows:
        table(core_rows, "прямые признаки")
    L.append("")

    freq: dict = {}
    for r in other_rows:
        for s in r["signs"]:
            freq[s] = freq.get(s, 0) + 1
    L.append("### Только по темам (без прямого пересечения): %d записей; частота тем\n"
             % len(other_rows))
    for s, c in sorted(freq.items(), key=lambda kv: -kv[1]):
        L.append("- %s: %d" % (s, c))
    L.append("")
    L.append("### Из них первые 25 по числу совпавших тем\n")
    if other_rows:
        table(other_rows[:25], "темы")
    L.append("")

    L.append("## Журнал срезов\n")
    for line in log:
        L.append("- " + line)
    L.append("")

    L.append("## Вердикт\n")
    L.append("находок по всем срезам=%d; несостоявшихся запросов=%d"
             % (findings, len(sink.dead)))
    for d in sink.dead:
        L.append("- не состоялся: " + d)
    L.append("- заменено последовательностей иероглифов в дайджесте: [cjk-счёт]"
             " (чужие апстримные заголовки и цитаты; первичник .json остаётся сырьём)")
    text = "\n".join(L) + "\n"
    text, cjk = scrub(text)
    text = text.replace("[cjk-счёт]", str(cjk))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
        print("байт=%d строк=%d -> %s" % (len(text.encode()), text.count("\n") + 1, a.out))
    if a.raw:
        a.raw.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print("первичник: %s" % a.raw)
    print("находок=%d несостоявшихся запросов=%d замен иероглифов=%d"
          % (findings, len(sink.dead), cjk))
    if sink.dead:
        print("ВЕРДИКТ: срез неполон — как минимум один запрос не состоялся")
        return 2
    print("ВЕРДИКТ: все срезы сняты")
    return 1 if findings else 0


TOK = ""

if __name__ == "__main__":
    TOK = token()
    print("токен: %s (%d симв.)" % ("есть" if TOK else "нет", len(TOK)))
    sys.exit(main(sys.argv))
